"""Always-Alive Heartbeat Monitor & Proactive Notification Engine.

Watches database writes (via lightweight write hooks + ``PRAGMA data_version``
change detection) and runs targeted zootechnical & economic micro-audits
against ``science_benchmarks.json`` and ``heartbeat_rules.json`` packed inside
``assistant.bin``.  Respects a 24-hour per-(rule, subject) cooldown unless the
metric worsens significantly, localizes notifications (FR / AR), and attaches
actionable deep-link payloads (``intent_id``, ``cow_id``, ``report_type``,
``ask_query``) so clicking a notification opens the assistant with the exact
diagnostic view.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from backend.core import logic as L

from . import farm_actions
from .farm_bot import get_default_assistant


_TABLE_DOMAIN = {
    "milk": "milk",
    "cow_milk": "milk",
    "feeds": "ration",
    "rations": "ration",
    "fodder_rations": "ration",
    "cow_groups": "ration",
    "transactions": "finance",
    "costs": "finance",
    "milk_center_payments": "finance",
    "events": "health",
    "health_campaigns": "health",
    "cows": "daily",
    "heifers": "daily",
}


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + str(key) + "}"


def eval_metric_condition(value: float | None, op: str, threshold: Any) -> bool:
    """Evaluate a rule condition (>, <, >=, <=, ==, !=, between, percent_drop_vs_7d_avg)."""
    if value is None:
        return False
    op_n = str(op or ">").strip().lower()
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False

    if op_n == "between":
        if isinstance(threshold, (list, tuple)) and len(threshold) >= 2:
            lo, hi = float(threshold[0]), float(threshold[1])
            return lo <= v <= hi
        if isinstance(threshold, dict):
            lo = float(threshold.get("min", 0.0))
            hi = float(threshold.get("max", 0.0))
            return lo <= v <= hi
        return False

    try:
        th = float(threshold)
    except (TypeError, ValueError):
        return False

    if op_n in (">", "gt", "percent_drop_vs_7d_avg"):
        return v > th
    if op_n in (">=", "gte"):
        return v >= th
    if op_n in ("<", "lt"):
        return v < th
    if op_n in ("<=", "lte"):
        return v <= th
    if op_n in ("==", "=", "eq"):
        return abs(v - th) < 1e-6
    if op_n in ("!=", "<>", "ne"):
        return abs(v - th) >= 1e-6
    return False


def _worsened_significantly(
    new_val: float, prev_val: float | None, op: str, delta_pct: float
) -> bool:
    if prev_val is None:
        return True
    op_n = str(op or ">").strip().lower()
    if op_n in ("<", "<=", "lt", "lte"):
        diff = float(prev_val) - float(new_val)
    else:
        diff = float(new_val) - float(prev_val)
    if diff <= 0:
        return False
    base = abs(float(prev_val))
    if base > 1e-6:
        return (diff / base) * 100.0 >= float(delta_pct)
    return diff >= float(delta_pct)


def _format_rule_text(template: str, ctx: dict[str, Any]) -> str:
    return str(template or "").format_map(_SafeFormatDict(ctx))


_NOTIFIABLE_NAMES_CACHE: list[str] | None = None


def _notifiable_disease_names() -> list[str]:
    """Lower-cased names of ``critical_notifiable`` diseases in the vet KB.

    Lazily imports the offline health engine (``server/asstant/dataset/health_system``)
    and caches the result for the process lifetime; returns an empty list when
    the engine is unavailable so the heartbeat degrades gracefully.
    """
    global _NOTIFIABLE_NAMES_CACHE
    if _NOTIFIABLE_NAMES_CACHE is not None:
        return _NOTIFIABLE_NAMES_CACHE
    names: list[str] = []
    try:
        import sys

        root = Path(__file__).resolve().parent.parent
        hs = root / "asstant" / "dataset" / "health_system"
        if hs.is_dir() and str(hs) not in sys.path:
            sys.path.insert(0, str(hs))
        import health_engine

        conn = health_engine.ensure_db()
        try:
            for rec in health_engine.database.list_diseases(conn):
                if rec.urgency_level == "critical_notifiable" and rec.name:
                    names.append(str(rec.name).lower())
        finally:
            conn.close()
    except Exception:
        names = []
    _NOTIFIABLE_NAMES_CACHE = names
    return names


class HeartbeatMonitor:
    """Proactive background & write-hook monitor for dairy farm operations."""

    def __init__(
        self,
        db: Any,
        *,
        bot: Any = None,
        today_fn: Callable[[], date] | None = None,
        now_fn: Callable[[], datetime] | None = None,
        interval_seconds: float = 30.0,
    ) -> None:
        self.db = db
        self._bot = bot
        self.today_fn = today_fn or date.today
        self.now_fn = now_fn or datetime.now
        self.interval_seconds = max(5.0, float(interval_seconds))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_data_version: int | None = None
        self._last_daily_pulse_date: str | None = None
        self._pending_domains: set[str] = set()
        if hasattr(db, "register_write_hook"):
            db.register_write_hook(self.on_db_write)

    def _assistant(self):
        return self._bot if self._bot is not None else get_default_assistant()

    def _rules_doc(self) -> dict[str, Any]:
        bot = self._assistant()
        doc = getattr(bot, "_heartbeat_rules", None) or {}
        if not doc and hasattr(bot, "_knowledge"):
            doc = (bot._knowledge or {}).get("heartbeat_rules") or {}
        return dict(doc)

    def _interventions_doc(self) -> dict[str, Any]:
        bot = self._assistant()
        doc = getattr(bot, "_interventions", None) or {}
        if not doc and hasattr(bot, "_knowledge"):
            kn = bot._knowledge or {}
            doc = kn.get("interventions") or kn.get("intervention_rules") or {}
        return dict(doc)

    def _benchmarks(self) -> dict[str, Any]:
        bot = self._assistant()
        bm = getattr(bot, "_benchmarks", None) or {}
        if not bm and hasattr(bot, "_knowledge"):
            kn = bot._knowledge or {}
            bm = kn.get("benchmarks") or kn.get("science_benchmarks") or {}
        if bm:
            return dict(bm)
        return farm_actions._default_science_benchmarks()

    def _lang(self) -> str:
        try:
            lang = str(self.db.settings().get("language") or "fr").lower()
            return "ar" if lang == "ar" else "fr"
        except Exception:
            return "fr"

    def on_db_write(self, table: str) -> None:
        domain = _TABLE_DOMAIN.get(str(table or "").strip())
        if domain:
            with self._lock:
                self._pending_domains.add(domain)

    def _should_emit(
        self,
        db: Any,
        rule_id: str,
        subject_key: str,
        metric_value: float,
        op: str,
        cooldown_hours: float,
        worsening_delta_pct: float,
        now_dt: datetime,
    ) -> bool:
        row = db.con.execute(
            "SELECT metric_value, created_at FROM alert_history "
            "WHERE rule_id=? AND subject_key=? ORDER BY id DESC LIMIT 1",
            (rule_id, subject_key),
        ).fetchone()
        if row is None:
            return True
        prev_val = row["metric_value"]
        created_raw = row["created_at"]
        try:
            prev_dt = datetime.fromisoformat(str(created_raw).replace(" ", "T"))
        except Exception:
            prev_dt = None
        if prev_dt is not None:
            elapsed_h = (now_dt - prev_dt).total_seconds() / 3600.0
            if elapsed_h >= float(cooldown_hours):
                return True
        return _worsened_significantly(metric_value, prev_val, op, worsening_delta_pct)

    def _emit_alert(
        self,
        db: Any,
        rule: dict[str, Any],
        *,
        subject_key: str,
        metric_value: float,
        ctx: dict[str, Any],
        lang: str,
        now_dt: datetime,
        cow_id: int | None = None,
        report_type: str | None = None,
        cooldown_hours: float = 24.0,
        worsening_delta_pct: float = 10.0,
    ) -> dict[str, Any] | None:
        rule_id = str(rule.get("id") or rule.get("rule_id") or "")
        if not rule_id or rule.get("enabled") is False:
            return None
        op = str(rule.get("op") or ">")
        r_cooldown = float(rule.get("cooldown_hours") if rule.get("cooldown_hours") is not None else cooldown_hours)
        if not self._should_emit(
            db, rule_id, subject_key, metric_value, op, r_cooldown, worsening_delta_pct, now_dt
        ):
            return None

        title_tpl = rule.get(f"title_{lang}") or rule.get("title_fr") or rule_id
        body_tpl = rule.get(f"body_{lang}") or rule.get("body_fr") or ""
        title = _format_rule_text(title_tpl, ctx)
        body = _format_rule_text(body_tpl, ctx)
        severity = str(rule.get("severity") or "info")
        if severity == "advice":
            severity = "info"
        intent_id = str(rule.get("intent_id") or "evaluate_farm_operations")
        ask_query = str(
            rule.get(f"ask_query_{lang}")
            or rule.get("ask_query_fr")
            or ("قيّم مزرعتي" if lang == "ar" else "évalue ma ferme")
        )
        navigate_to = str(rule.get("navigate_to") or "#/alerts")
        rep_type = report_type or ("farm_audit_report" if intent_id == "evaluate_farm_operations" else intent_id)
        created_iso = now_dt.isoformat(timespec="seconds")

        cur = db.con.execute(
            "INSERT INTO alert_history("
            "rule_id, subject_key, metric, metric_value, severity, title, body, "
            "intent_id, cow_id, report_type, ask_query, navigate_to, lang, is_read, created_at"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)",
            (
                rule_id,
                subject_key,
                str(rule.get("metric") or ""),
                float(metric_value),
                severity,
                title,
                body,
                intent_id,
                cow_id,
                rep_type,
                ask_query,
                navigate_to,
                lang,
                created_iso,
            ),
        )
        db.con.commit()
        return {
            "id": int(cur.lastrowid),
            "rule_id": rule_id,
            "subject_key": subject_key,
            "metric": str(rule.get("metric") or ""),
            "metric_value": round(float(metric_value), 2),
            "severity": severity,
            "title": title,
            "body": body,
            "intent_id": intent_id,
            "cow_id": cow_id,
            "report_type": rep_type,
            "ask_query": ask_query,
            "navigate_to": navigate_to,
            "lang": lang,
            "is_read": 0,
            "created_at": created_iso,
        }

    def _rule_by_id(self, rules_doc: dict[str, Any], rule_id: str) -> dict[str, Any] | None:
        for r in rules_doc.get("rules") or []:
            if str(r.get("id") or r.get("rule_id") or "") == rule_id:
                return r
        return None

    def _threshold_for_rule(
        self, rule: dict[str, Any], bm: dict[str, Any], breed: str | None = None
    ) -> Any:
        if breed and isinstance(rule.get("breed_overrides"), dict):
            ov = rule["breed_overrides"].get(breed)
            if ov is not None:
                return ov
        return rule.get("threshold")

    def _evaluate_milk(
        self, db: Any, today: date, now_dt: datetime, lang: str, rules_doc: dict[str, Any], bm: dict[str, Any]
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        cooldown = float(rules_doc.get("cooldown_hours", 24.0))
        worsen = float(rules_doc.get("worsening_delta_pct", 10.0))
        drop_rule = self._rule_by_id(rules_doc, "hb_milk_drop_15")
        if not drop_rule or drop_rule.get("enabled") is False:
            return alerts

        lact_bm = bm.get("lactation") or {}
        thresh = float(drop_rule.get("threshold") if drop_rule.get("threshold") is not None else lact_bm.get("acute_drop_pct", 15.0))

        # 1) Herd-level milk drop check (last 3 days vs prior 7-day rolling baseline)
        milk_rows = db.rows("milk", "day")
        if len(milk_rows) >= 4:
            per_cow_series: list[tuple[str, float]] = []
            for r in milk_rows:
                lac = float(r.get("lactating") or 0.0)
                if lac <= 0:
                    continue
                total_l = float(r.get("delivered") or 0.0) + float(r.get("calves_milk") or 0.0) + float(r.get("self_milk") or 0.0)
                per_cow_series.append((str(r["day"]), total_l / lac))
            if len(per_cow_series) >= 4:
                recent = [v for _, v in per_cow_series[-3:]]
                prev = [v for _, v in per_cow_series[-10:-3]] or [v for _, v in per_cow_series[:-3]]
                if prev:
                    recent_avg = sum(recent) / len(recent)
                    base_avg = sum(prev) / len(prev)
                    if base_avg > 0:
                        drop_pct = ((base_avg - recent_avg) / base_avg) * 100.0
                        if eval_metric_condition(drop_pct, drop_rule.get("op", ">"), thresh):
                            subj = "القطيع" if lang == "ar" else "Troupeau"
                            emitted = self._emit_alert(
                                db, drop_rule, subject_key="herd", metric_value=drop_pct,
                                ctx={
                                    "subject": subj,
                                    "val": f"{drop_pct:.1f}",
                                    "recent": f"{recent_avg:.1f}",
                                    "baseline": f"{base_avg:.1f}",
                                },
                                lang=lang, now_dt=now_dt, cow_id=None,
                                report_type="farm_audit_report",
                                cooldown_hours=cooldown, worsening_delta_pct=worsen,
                            )
                            if emitted:
                                alerts.append(emitted)

        # 2) Individual cow milk drop check
        cows_by_num = {str(c.get("number") or ""): c for c in db.rows("cows")}
        cm_by_cow: dict[str, list[float]] = {}
        for row in db.rows("cow_milk", "day"):
            num = str(row.get("cow_number") or "")
            if num and row.get("liters") is not None:
                cm_by_cow.setdefault(num, []).append(float(row["liters"]))
        for num, series in cm_by_cow.items():
            if len(series) < 4:
                continue
            recent = series[-3:]
            prev = series[-10:-3] or series[:-3]
            if not prev:
                continue
            recent_avg = sum(recent) / len(recent)
            base_avg = sum(prev) / len(prev)
            if base_avg <= 0:
                continue
            cow = cows_by_num.get(num) or {}
            drop_pct = ((base_avg - recent_avg) / base_avg) * 100.0
            cow_thresh = float(self._threshold_for_rule(drop_rule, bm, cow.get("race")) or thresh)
            if eval_metric_condition(drop_pct, drop_rule.get("op", ">"), cow_thresh):
                cow_id = cow.get("id")
                subj = (f"البقرة {num}" if lang == "ar" else f"Vache {num}")
                emitted = self._emit_alert(
                    db, drop_rule, subject_key=f"cow:{num}", metric_value=drop_pct,
                    ctx={
                        "subject": subj,
                        "cow_id": num,
                        "val": f"{drop_pct:.1f}",
                        "recent": f"{recent_avg:.1f}",
                        "baseline": f"{base_avg:.1f}",
                    },
                    lang=lang, now_dt=now_dt, cow_id=cow_id,
                    report_type="cow_health_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)
        return alerts

    def _evaluate_ration(
        self, db: Any, today: date, now_dt: datetime, lang: str, rules_doc: dict[str, Any], bm: dict[str, Any]
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        cooldown = float(rules_doc.get("cooldown_hours", 24.0))
        worsen = float(rules_doc.get("worsening_delta_pct", 10.0))

        feeds = db.rows("feeds")
        active_feeds = [f for f in feeds if float(f.get("qty") or 0.0) > 0]
        if not active_feeds:
            return alerts

        conc_kg = 0.0
        for f in active_feeds:
            qty = float(f.get("qty") or 0.0)
            cat = str(f.get("category") or "").lower()
            name_l = str(f.get("name") or "").lower()
            if cat == "concentrate" or any(k in name_l for k in ("concentr", "vl", "orge", "maïs grain", "mais grain", "son", "soja", "مركز", "شعير", "نخالة")):
                conc_kg += qty

        # Estimate milk yield per cow: prefer selected ration group or average lactating group or recent milk avg
        cfg = db.settings()
        groups = db.rows("cow_groups", "id")
        milk_target = 0.0
        subj = "القطيع" if lang == "ar" else "Troupeau"
        sel_gid = cfg.get("ration_group")
        sel_group = next((g for g in groups if str(g.get("id")) == str(sel_gid)), None)
        if sel_group is None:
            sel_group = next((g for g in groups if float(g.get("milk_target") or 0.0) > 0), None)
        if sel_group is not None:
            milk_target = float(sel_group.get("milk_target") or 0.0)
            subj = str(sel_group.get("name") or subj)
        if milk_target <= 0:
            milk_rows = db.rows("milk", "day")
            if milk_rows:
                last = milk_rows[-1]
                lac = float(last.get("lactating") or 0.0)
                if lac > 0:
                    tot = float(last.get("delivered") or 0.0) + float(last.get("calves_milk") or 0.0) + float(last.get("self_milk") or 0.0)
                    milk_target = tot / lac
        if milk_target <= 0:
            return alerts

        ratio = conc_kg / milk_target
        sara_rule = self._rule_by_id(rules_doc, "hb_sara_concentrate_high")
        if sara_rule and sara_rule.get("enabled") is not False:
            th = float(sara_rule.get("threshold") if sara_rule.get("threshold") is not None else 0.55)
            if eval_metric_condition(ratio, sara_rule.get("op", ">"), th):
                emitted = self._emit_alert(
                    db, sara_rule, subject_key=f"ration:{subj}", metric_value=ratio,
                    ctx={"subject": subj, "val": f"{ratio:.2f}"},
                    lang=lang, now_dt=now_dt, report_type="farm_audit_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        under_rule = self._rule_by_id(rules_doc, "hb_concentrate_underfed")
        if under_rule and under_rule.get("enabled") is not False and milk_target >= 10.0:
            th = float(under_rule.get("threshold") if under_rule.get("threshold") is not None else 0.30)
            if eval_metric_condition(ratio, under_rule.get("op", "<"), th):
                emitted = self._emit_alert(
                    db, under_rule, subject_key=f"ration:{subj}", metric_value=ratio,
                    ctx={"subject": subj, "val": f"{ratio:.2f}"},
                    lang=lang, now_dt=now_dt, report_type="farm_audit_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        return alerts

    def _evaluate_finance(
        self, db: Any, today: date, now_dt: datetime, lang: str, rules_doc: dict[str, Any], bm: dict[str, Any]
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        cooldown = float(rules_doc.get("cooldown_hours", 24.0))
        worsen = float(rules_doc.get("worsening_delta_pct", 10.0))

        start = (today - timedelta(days=30)).isoformat()
        payments = [p for p in db.rows("milk_center_payments") if str(p.get("day") or "") >= start]
        revenue = sum(float(p.get("amount_paid") or 0.0) for p in payments)
        if revenue <= 0:
            cfg = db.settings()
            milk_price = float(cfg.get("milk_price") or 0.0)
            if milk_price > 0:
                milk_rows = [m for m in db.rows("milk") if str(m.get("day") or "") >= start]
                liters = sum(float(m.get("delivered") or 0.0) for m in milk_rows)
                revenue = liters * milk_price

        costs = [c for c in db.rows("costs") if str(c.get("date") or "") >= start]
        txs = [t for t in db.rows("transactions") if str(t.get("day") or "") >= start]
        revenue += sum(
            float(t.get("amount") or 0.0)
            for t in txs
            if str(t.get("tx_type") or "expense").strip().lower() == "income"
        )
        revenue += sum(
            float(c.get("amount") or 0.0)
            for c in costs
            if str(c.get("tx_type") or "expense").strip().lower() == "income"
        )
        feed_cost = sum(
            float(c.get("amount") or 0.0)
            for c in costs
            if str(c.get("tx_type") or "expense").strip().lower() != "income"
            and str(c.get("category") or "").lower() == "feed"
        )
        feed_cost += sum(
            float(t.get("amount") or 0.0)
            for t in txs
            if str(t.get("tx_type") or "expense").strip().lower() != "income"
            and any(k in str(t.get("category") or "").lower() for k in ("feed", "aliment", "fourrage", "concentr", "علف", "أعلاف"))
        )
        if revenue <= 0 or feed_cost <= 0:
            return alerts

        iofc = revenue - feed_cost
        feed_share_pct = (feed_cost / revenue) * 100.0

        iofc_rule = self._rule_by_id(rules_doc, "hb_iofc_negative")
        if iofc_rule and iofc_rule.get("enabled") is not False:
            th = float(iofc_rule.get("threshold") if iofc_rule.get("threshold") is not None else 0.0)
            if eval_metric_condition(iofc, iofc_rule.get("op", "<"), th):
                emitted = self._emit_alert(
                    db, iofc_rule, subject_key="herd", metric_value=iofc,
                    ctx={"subject": "Troupeau", "val": f"{iofc:,.0f}"},
                    lang=lang, now_dt=now_dt, report_type="daily_profit_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        share_rule = self._rule_by_id(rules_doc, "hb_feed_cost_share_60")
        if share_rule and share_rule.get("enabled") is not False:
            th = float(share_rule.get("threshold") if share_rule.get("threshold") is not None else 60.0)
            if eval_metric_condition(feed_share_pct, share_rule.get("op", ">"), th):
                emitted = self._emit_alert(
                    db, share_rule, subject_key="herd", metric_value=feed_share_pct,
                    ctx={"subject": "Troupeau", "val": f"{feed_share_pct:.1f}"},
                    lang=lang, now_dt=now_dt, report_type="farm_audit_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        return alerts

    def _evaluate_health(
        self, db: Any, today: date, now_dt: datetime, lang: str, rules_doc: dict[str, Any], bm: dict[str, Any]
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        cooldown = float(rules_doc.get("cooldown_hours", 24.0))
        worsen = float(rules_doc.get("worsening_delta_pct", 10.0))

        scc_rule = self._rule_by_id(rules_doc, "hb_scc_mastitis_warning")
        if scc_rule and scc_rule.get("enabled") is not False:
            th = float(scc_rule.get("threshold") if scc_rule.get("threshold") is not None else 200000.0)
            cutoff = (today - timedelta(days=14)).isoformat()
            cows_by_id = {int(c["id"]): c for c in db.rows("cows")}
            latest_scc: dict[int, tuple[str, float]] = {}
            for ev in db.rows("events", "event_date"):
                if str(ev.get("animal_type") or "") != "cow":
                    continue
                if str(ev.get("event_date") or "") < cutoff:
                    continue
                scc = ev.get("somatic_cell_count")
                if scc is None:
                    continue
                cid = int(ev.get("animal_id") or 0)
                latest_scc[cid] = (str(ev["event_date"]), float(scc))
            for cid, (_, scc_val) in latest_scc.items():
                if eval_metric_condition(scc_val, scc_rule.get("op", ">"), th):
                    cow = cows_by_id.get(cid) or {}
                    num = str(cow.get("number") or cid)
                    subj = f"البقرة {num}" if lang == "ar" else f"Vache {num}"
                    emitted = self._emit_alert(
                        db, scc_rule, subject_key=f"cow:{num}", metric_value=scc_val,
                        ctx={"subject": subj, "cow_id": num, "val": f"{int(round(scc_val)):,}"},
                        lang=lang, now_dt=now_dt, cow_id=cid, report_type="cow_health_report",
                        cooldown_hours=cooldown, worsening_delta_pct=worsen,
                    )
                    if emitted:
                        alerts.append(emitted)

        not_rule = self._rule_by_id(rules_doc, "hb_notifiable_case_48h")
        if not_rule and not_rule.get("enabled") is not False:
            th = float(not_rule.get("threshold") if not_rule.get("threshold") is not None else 0.0)
            names = _notifiable_disease_names()
            if names:
                since_date = (today - timedelta(days=1)).isoformat()
                since_dt = (now_dt - timedelta(hours=48)).isoformat(timespec="seconds")
                hits: dict[str, int] = {}
                for ev in db.rows("events", "event_date"):
                    if str(ev.get("event_type") or "") != "disease":
                        continue
                    if str(ev.get("event_date") or "") < since_date:
                        continue
                    created = str(ev.get("created_at") or "")
                    if created and created < since_dt:
                        continue
                    details = str(ev.get("details") or "").lower()
                    for n in names:
                        if n in details:
                            hits[n] = hits.get(n, 0) + 1
                count = sum(hits.values())
                if count and eval_metric_condition(count, not_rule.get("op", ">"), th):
                    ctx = {"count": str(count), "diseases": ", ".join(sorted(hits))}
                    emitted = self._emit_alert(
                        db, not_rule, subject_key="herd:notifiable_48h",
                        metric_value=float(count), ctx=ctx, lang=lang, now_dt=now_dt,
                        report_type="cow_health_report",
                        cooldown_hours=cooldown, worsening_delta_pct=worsen,
                    )
                    if emitted:
                        alerts.append(emitted)
        return alerts

    def _evaluate_daily(
        self, db: Any, today: date, now_dt: datetime, lang: str, rules_doc: dict[str, Any], bm: dict[str, Any]
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        cooldown = float(rules_doc.get("cooldown_hours", 24.0))
        worsen = float(rules_doc.get("worsening_delta_pct", 10.0))

        cfg = db.settings()
        cows = db.rows("cows")
        calves = db.rows("calves")
        heifers = db.rows("heifers")
        stats = L.herd_stats(cows, calves, heifers, today, cfg)

        # Open days > 100
        open_rule = self._rule_by_id(rules_doc, "hb_open_days_100")
        if open_rule and open_rule.get("enabled") is not False:
            th = float(open_rule.get("threshold") if open_rule.get("threshold") is not None else 100.0)
            overdue_cows: list[tuple[str, int]] = []
            for c in cows:
                st = L.cow_status(c, today, cfg)
                if st.get("phase") in ("pregnant", "dry"):
                    continue
                lc = L._d(c, "last_calving")
                if lc is None:
                    continue
                open_days = (today - lc).days
                if eval_metric_condition(open_days, open_rule.get("op", ">"), th):
                    overdue_cows.append((str(c.get("number") or c["id"]), open_days))
            if overdue_cows:
                max_od = max(od for _, od in overdue_cows)
                names = ", ".join(num for num, _ in overdue_cows[:5])
                loss_da = sum(max(0, od - int(th)) * 300 for _, od in overdue_cows)
                emitted = self._emit_alert(
                    db, open_rule, subject_key="herd_open_days", metric_value=float(max_od),
                    ctx={"count": len(overdue_cows), "subject": names, "loss_da": f"{loss_da:,}", "val": max_od},
                    lang=lang, now_dt=now_dt, report_type="farm_audit_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        # Dry-off due
        dry_rule = self._rule_by_id(rules_doc, "hb_dry_off_due")
        if dry_rule and dry_rule.get("enabled") is not False:
            dry_nums = list(stats.get("alert_dry") or [])
            if eval_metric_condition(len(dry_nums), dry_rule.get("op", ">"), float(dry_rule.get("threshold") or 0.0)):
                emitted = self._emit_alert(
                    db, dry_rule, subject_key="herd_dry_off", metric_value=float(len(dry_nums)),
                    ctx={"count": len(dry_nums), "subject": ", ".join(dry_nums[:5]), "val": len(dry_nums)},
                    lang=lang, now_dt=now_dt, report_type="urgent_alerts",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        # Vaccine / health campaign due within 14 days
        vac_rule = self._rule_by_id(rules_doc, "hb_vaccine_due")
        if vac_rule and vac_rule.get("enabled") is not False:
            due_titles: list[str] = []
            for camp in db.rows("health_campaigns"):
                cdate = L.parse_date(camp.get("campaign_date"))
                if cdate is None:
                    continue
                delta = (cdate - today).days
                if -30 <= delta <= 14:
                    due_titles.append(str(camp.get("title") or camp.get("campaign_type") or ""))
            if eval_metric_condition(len(due_titles), vac_rule.get("op", ">"), float(vac_rule.get("threshold") or 0.0)):
                emitted = self._emit_alert(
                    db, vac_rule, subject_key="herd_vaccines", metric_value=float(len(due_titles)),
                    ctx={"count": len(due_titles), "subject": ", ".join(due_titles[:4]), "val": len(due_titles)},
                    lang=lang, now_dt=now_dt, report_type="cow_health_report",
                    cooldown_hours=cooldown, worsening_delta_pct=worsen,
                )
                if emitted:
                    alerts.append(emitted)

        return alerts

    def evaluate_domain(self, domain: str, db: Any | None = None) -> list[dict[str, Any]]:
        target_db = db or self.db
        today = self.today_fn()
        now_dt = self.now_fn()
        lang = self._lang()
        rules_doc = self._rules_doc()
        bm = self._benchmarks()
        if domain == "milk":
            return self._evaluate_milk(target_db, today, now_dt, lang, rules_doc, bm)
        if domain == "ration":
            return self._evaluate_ration(target_db, today, now_dt, lang, rules_doc, bm)
        if domain == "finance":
            return self._evaluate_finance(target_db, today, now_dt, lang, rules_doc, bm)
        if domain == "health":
            return self._evaluate_health(target_db, today, now_dt, lang, rules_doc, bm)
        if domain == "daily":
            return self._evaluate_daily(target_db, today, now_dt, lang, rules_doc, bm)
        return []

    def pulse(self, *, force: bool = False, include_daily: bool = True, db: Any | None = None) -> list[dict[str, Any]]:
        """Run pending domain checks (and daily morning pulse if due or forced)."""
        target_db = db or self.db
        with self._lock:
            domains = set(self._pending_domains)
            self._pending_domains.clear()
        today_iso = self.today_fn().isoformat()
        if force:
            domains.update({"milk", "ration", "finance", "health", "daily"})
        elif include_daily and self._last_daily_pulse_date != today_iso:
            domains.add("daily")
            self._last_daily_pulse_date = today_iso

        emitted: list[dict[str, Any]] = []
        for dom in ("milk", "ration", "finance", "health", "daily"):
            if dom in domains:
                emitted.extend(self.evaluate_domain(dom, db=target_db))
        return emitted

    def evaluate_interventions(
        self, trigger_point: str, metrics: dict[str, Any] | None = None, *, lang: str | None = None
    ) -> list[dict[str, Any]]:
        """Evaluate UI intervention rules for a specific app screen/event hook."""
        eff_lang = lang if lang in ("fr", "ar") else self._lang()
        doc = self._interventions_doc()
        rules = doc.get("rules") or []
        m = dict(metrics or {})
        hits: list[dict[str, Any]] = []
        for rule in rules:
            if rule.get("enabled") is False:
                continue
            if str(rule.get("trigger_point") or "") != str(trigger_point):
                continue
            cond = rule.get("condition") or {}
            metric_key = str(cond.get("metric") or "")
            val = m.get(metric_key)
            if eval_metric_condition(val, cond.get("op", ">"), cond.get("value")):
                tpl = rule.get(f"prompt_{eff_lang}") or rule.get("prompt_fr") or ""
                msg = _format_rule_text(tpl, {**m, "val": val})
                hits.append({
                    "id": str(rule.get("id") or ""),
                    "trigger_point": trigger_point,
                    "mode": str(rule.get("mode") or "inline_banner"),
                    "severity": str(rule.get("severity") or "warning"),
                    "message": msg,
                    "ask_query": str(rule.get(f"ask_query_{eff_lang}") or rule.get("ask_query_fr") or ""),
                    "navigate_to": str(rule.get("navigate_to") or ""),
                    "metric": metric_key,
                    "value": val,
                })
        return hits

    def simulate_rules(
        self, metrics: dict[str, Any], *, lang: str = "fr", breed: str | None = None,
        trigger_point: str | None = None,
    ) -> dict[str, Any]:
        """Pure dry-run evaluation for Developer Studio sandbox (writes nothing to DB)."""
        eff_lang = "ar" if lang == "ar" else "fr"
        rules_doc = self._rules_doc()
        bm = self._benchmarks()
        triggered_heartbeat: list[dict[str, Any]] = []
        for rule in rules_doc.get("rules") or []:
            if rule.get("enabled") is False:
                continue
            metric = str(rule.get("metric") or "")
            if metric not in metrics or metrics[metric] is None:
                continue
            val = float(metrics[metric])
            th = self._threshold_for_rule(rule, bm, breed=breed)
            if eval_metric_condition(val, rule.get("op", ">"), th):
                ctx = {
                    "subject": metrics.get("subject") or ("البقرة 104" if eff_lang == "ar" else "Vache 104"),
                    "val": f"{val:.2f}" if isinstance(metrics[metric], float) and abs(val) < 10 else f"{val:.1f}",
                    "recent": metrics.get("recent", "21.0"),
                    "baseline": metrics.get("baseline", "28.0"),
                    "count": metrics.get("count", 1),
                    "loss_da": metrics.get("loss_da", 1500),
                }
                triggered_heartbeat.append({
                    "rule_id": str(rule.get("id") or ""),
                    "severity": str(rule.get("severity") or "info"),
                    "metric": metric,
                    "metric_value": val,
                    "threshold": th,
                    "title": _format_rule_text(rule.get(f"title_{eff_lang}") or rule.get("title_fr") or "", ctx),
                    "body": _format_rule_text(rule.get(f"body_{eff_lang}") or rule.get("body_fr") or "", ctx),
                    "intent_id": str(rule.get("intent_id") or "evaluate_farm_operations"),
                    "ask_query": str(rule.get(f"ask_query_{eff_lang}") or rule.get("ask_query_fr") or ""),
                    "navigate_to": str(rule.get("navigate_to") or "#/alerts"),
                })

        triggered_interventions: list[dict[str, Any]] = []
        doc = self._interventions_doc()
        tps = [trigger_point] if trigger_point else list(doc.get("trigger_points") or [])
        for tp in tps:
            triggered_interventions.extend(self.evaluate_interventions(tp, metrics, lang=eff_lang))

        return {
            "lang": eff_lang,
            "heartbeat_alerts": triggered_heartbeat,
            "interventions": triggered_interventions,
        }

    def start(self) -> None:
        """Start the lightweight periodic watcher (uses PRAGMA data_version)."""
        if self._thread and self._thread.is_alive():
            return
        db_path = getattr(self.db, "path", None)
        if not db_path or str(db_path) == ":memory:":
            return
        self._stop_event.clear()

        def _loop() -> None:
            from backend.core.db import DB as _DBCls
            worker_db = None
            try:
                if self._stop_event.is_set() or not Path(db_path).exists():
                    return
                try:
                    worker_db = _DBCls(Path(db_path))
                except Exception:
                    return
                while not self._stop_event.wait(self.interval_seconds):
                    if not Path(db_path).exists():
                        break
                    try:
                        dv = int(worker_db.con.execute("PRAGMA data_version").fetchone()[0])
                        changed = self._last_data_version is not None and dv != self._last_data_version
                        self._last_data_version = dv
                        if changed or self._pending_domains:
                            if changed:
                                with self._lock:
                                    self._pending_domains.update({"milk", "ration", "finance", "health"})
                            self.pulse(include_daily=True, db=worker_db)
                        else:
                            self.pulse(include_daily=True, db=worker_db)
                    except Exception:
                        pass
            finally:
                if worker_db is not None:
                    try:
                        worker_db.con.close()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=_loop, name="farm-heartbeat", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
