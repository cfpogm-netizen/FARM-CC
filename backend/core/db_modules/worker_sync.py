"""File de synchronisation hors ligne ouvrier, tâches spéciales et collectes de terrain."""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import math
import os
import secrets
import shutil
import sqlite3
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from backend.core import logic as L
from backend.core.logic import DEFAULT_SETTINGS
from services.core import (
    NURSRIE_PEN_CODE,
    get_category as _get_category,
    is_nursrie_eligible,
    nursrie_max_age_days,
)
from services.ration_planner import timeframe_for_state
from backend.code_preload import (
    normalize_straw_type as _preload_normalize_straw_type,
    validate_insemination_entry as _preload_validate_insemination,
)
from backend.code_preload.default_values import STRAW_TYPE_KEYS
from .schema import (
    ANIMAL_TYPES,
    CATEGORY_FR_NAMES,
    HEALTH_EVENT_TYPES,
    LEGACY_EVENT_FIELDS,
    SCHEMA,
    TABLES,
)


class WorkerSyncDbMixin:
    def enqueue_worker_sync(self, device_id: str, kind: str, payload: dict) -> int:
        did = str(device_id or "").strip()[:128]
        k = str(kind or "note").strip()[:40] or "note"
        now_iso = self._utc_now().isoformat()
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO worker_sync_queue(worker_device_id, kind, payload_json, synced, created_at) "
                "VALUES(?,?,?,0,?)",
                (did, k, json.dumps(payload, ensure_ascii=False, default=str), now_iso),
            )
            self.con.commit()
            return int(cur.lastrowid)

    def pending_worker_sync(self, device_id: str) -> list[dict]:
        did = str(device_id or "").strip()[:128]
        with self._lock:
            rows = self.con.execute(
                "SELECT id, kind, payload_json, created_at FROM worker_sync_queue "
                "WHERE worker_device_id=? AND synced=0 ORDER BY id ASC",
                (did,),
            ).fetchall()
        out = []
        for r in rows:
            try:
                payload = json.loads(r["payload_json"])
            except Exception:
                payload = {}
            out.append({"id": int(r["id"]), "kind": str(r["kind"]),
                        "payload": payload, "created_at": str(r["created_at"])})
        return out

    def mark_worker_sync_done(self, queue_ids: list[int]) -> int:
        ids = [int(i) for i in queue_ids if i is not None]
        if not ids:
            return 0
        with self._lock:
            cur = self.con.execute(
                "UPDATE worker_sync_queue SET synced=1 WHERE id IN (%s)" % ",".join("?" * len(ids)),
                ids,
            )
            self.con.commit()
            return cur.rowcount

    def _drain_legacy_sync_queue(self) -> None:
        """One-time cleanup: rows queued before the apply path existed were
        never applied. Applying them now would mis-date milk (the collector
        logs against *today*), so they are marked synced=1 to clear the dead
        letter. Guarded by a settings marker so it runs once."""
        try:
            cfg = self.settings()
            if str(cfg.get("worker_sync_legacy_drained") or "").strip():
                return
        except Exception:
            return
        with self._lock:
            self.con.execute("UPDATE worker_sync_queue SET synced=1 WHERE synced=0")
            self.con.execute(
                "INSERT INTO settings(key,value) VALUES('worker_sync_legacy_drained','1') "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
            self.con.commit()

    def _resolve_client_dt(self, client_timestamp: str | None = None) -> datetime:
        """Parse an offline client ISO timestamp/date, falling back to server UTC now."""
        raw = str(client_timestamp or "").strip()
        if raw:
            try:
                norm = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
                dt = datetime.fromisoformat(norm)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except Exception:
                pass
            try:
                d = date.fromisoformat(raw[:10])
                return datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=timezone.utc)
            except Exception:
                pass
        return self._utc_now()

    def apply_worker_sync(self, device_id: str, kind: str, payload: dict,
                          client_item_id: str = "",
                          client_timestamp: str = "") -> dict:
        """Apply one worker action to the real tables (idempotent).

        The action is recorded in ``worker_sync_queue`` with ``synced=1`` as an
        audit trail; ``client_item_id`` (the tablet's outbox item id) makes
        replays safe — an id that was already applied is skipped, so milk and
        job logs are never counted twice.
        Returns {"applied": bool, "skipped": "duplicate"|"error"|None}.
        """
        did = str(device_id or "").strip()[:128]
        cid = str(client_item_id or "").strip()[:64]
        k = str(kind or "note").strip()[:40] or "note"
        p = payload if isinstance(payload, dict) else {}
        ts = str(client_timestamp or p.get("client_timestamp") or p.get("created_at") or "").strip()
        if cid and self._client_item_applied(did, cid):
            return {"applied": False, "skipped": "duplicate"}
        try:
            if k == "task_complete":
                self._apply_task_complete(did, p, client_timestamp=ts)
            elif k == "job_log":
                self._apply_job_log(did, p, client_timestamp=ts)
            elif k == "field_log":
                self._apply_field_log(did, p, client_timestamp=ts)
            elif k == "species_log":
                self.worker_collect_species_production(
                    did, p.get("entries") or p.get("species_entries") or [p],
                    client_timestamp=ts,
                )
            # other kinds (animal_note, …) are recorded only — no target table
        except Exception:
            return {"applied": False, "skipped": "error"}
        self._record_applied(did, k, p, cid, client_timestamp=ts)
        return {"applied": True, "skipped": None}

    def _client_item_applied(self, device_id: str, client_item_id: str) -> bool:
        """True when this tablet outbox id already reached the server."""
        cid = str(client_item_id or "").strip()[:64]
        if not cid:
            return False
        with self._lock:
            row = self.con.execute(
                "SELECT id FROM worker_sync_queue "
                "WHERE worker_device_id=? AND client_item_id=? LIMIT 1",
                (str(device_id or "").strip()[:128], cid),
            ).fetchone()
        return row is not None

    def _record_applied(self, device_id: str, kind: str, payload: dict,
                        client_item_id: str, client_timestamp: str = "") -> None:
        ts_val = client_timestamp or (payload.get("client_timestamp") if isinstance(payload, dict) else "")
        now_iso = self._resolve_client_dt(ts_val).isoformat()
        with self._lock:
            self.con.execute(
                "INSERT INTO worker_sync_queue(worker_device_id, kind, payload_json, "
                "synced, created_at, client_item_id) VALUES(?,?,?,1,?,?)",
                (str(device_id or "").strip()[:128], str(kind or "note")[:40] or "note",
                 json.dumps(payload, ensure_ascii=False, default=str), now_iso,
                 str(client_item_id or "").strip()[:64] or None),
            )
            self.con.commit()

    def _apply_task_complete(self, device_id: str, p: dict,
                             client_timestamp: str = "") -> None:
        tid = p.get("task_id")
        if tid is None:
            return
        tid = int(tid)
        who = self._worker_name(device_id) or device_id or "Worker"
        now_iso = self._resolve_client_dt(
            client_timestamp or p.get("client_timestamp") or p.get("completed_at")
        ).isoformat()
        title = ""
        with self._lock:
            row = self.con.execute(
                "SELECT title, completed FROM care_tasks WHERE id=?", (tid,)
            ).fetchone()
            if row is None:
                return
            title = str(row["title"] or "")
            if int(row["completed"] or 0) == 0:
                self.con.execute(
                    "UPDATE care_tasks SET completed=1, completed_by=?, completed_at=? "
                    "WHERE id=?",
                    (who, now_iso, tid),
                )
                self.con.commit()
        try:
            self.add_notification(
                key=f"care_task_{tid}",
                category="task",
                severity="info",
                title="Tâche terminée",
                message=f"Le worker {who} a terminé la tâche « {title} ».",
            )
        except Exception:
            pass

    def _apply_job_log(self, device_id: str, p: dict,
                       client_timestamp: str = "") -> None:
        code = str(p.get("job_code") or "").strip()[:40]
        if not code:
            return
        ts = str(client_timestamp or p.get("client_timestamp") or p.get("created_at") or "").strip()
        # Milk collections go through the validating collector; non-cattle
        # production goes through worker_collect_species_production.
        if code == "milk" and (p.get("entries") or p.get("groups")):
            self.worker_collect_milk(device_id, p.get("entries") or [], p.get("groups"), client_timestamp=ts)
            return
        if code == "species_production" or isinstance(p.get("species_entries"), list) or (
            isinstance(p.get("entries"), list)
            and any(isinstance(e, dict) and str(e.get("animal_type_code") or "").strip() not in ("", "cow", "cows")
                    for e in p.get("entries"))
        ):
            sp_entries = p.get("species_entries") if isinstance(p.get("species_entries"), list) else (
                p.get("entries") if isinstance(p.get("entries"), list) else [p]
            )
            self.worker_collect_species_production(device_id, sp_entries, client_timestamp=ts)
            return
        values = p.get("values") if isinstance(p.get("values"), dict) else p
        self.worker_job_log(device_id, code, values, client_timestamp=ts)

    def _apply_field_log(self, device_id: str, p: dict,
                         client_timestamp: str = "") -> None:
        sub = str(p.get("kind") or "").strip()
        if sub != "special_item":
            return
        tid = p.get("task_id")
        iid = p.get("item_id")
        if tid is None or iid is None:
            return
        ts = str(client_timestamp or p.get("client_timestamp") or "").strip()
        self.worker_special_item_done(
            int(tid), int(iid), bool(p.get("done", True)), device_id,
            client_timestamp=ts,
        )

    def _species_worker_entries(self, day_iso: str | None = None) -> list[dict]:
        """Active/sick non-cattle animal batches enriched with withdrawal checks."""
        today_str = (day_iso or self._utc_now().date().isoformat())[:10]
        try:
            with self._lock:
                rows = self.con.execute(
                    """SELECT sa.id, sa.animal_type_code, sa.tag_or_batch, sa.name, sa.pen_id,
                              sa.count, sa.status,
                              COALESCE(at.name_fr, sa.animal_type_code) AS species_name_fr,
                              COALESCE(at.name_ar, sa.animal_type_code) AS species_name_ar,
                              COALESCE(at.unit_label, 'têtes') AS unit_label,
                              COALESCE(p.name, p.code, '') AS pen_name
                       FROM species_animals sa
                       JOIN animal_types at ON LOWER(at.code) = LOWER(sa.animal_type_code)
                       LEFT JOIN pens p ON p.id = sa.pen_id
                       WHERE at.enabled=1 AND LOWER(sa.animal_type_code) != 'cows'
                         AND LOWER(COALESCE(sa.status,'active')) IN ('active', 'sick', 'quarantine')
                       ORDER BY at.sort_order, sa.animal_type_code, sa.tag_or_batch, sa.id"""
                ).fetchall()
                wd_rows = self.con.execute(
                    """SELECT animal_type_code, animal_ref_id, pen_id, withdrawal_until
                       FROM species_health_logs
                       WHERE withdrawal_until IS NOT NULL AND withdrawal_until != ''
                         AND withdrawal_until >= ?""",
                    (today_str,),
                ).fetchall()
        except Exception:
            return []

        wd_by_animal: dict[tuple[str, int], str] = {}
        wd_by_pen: dict[tuple[str, int], str] = {}
        for w in wd_rows:
            sp = str(w["animal_type_code"] or "").strip().lower()
            until = str(w["withdrawal_until"] or "")
            if w["animal_ref_id"] is not None:
                key = (sp, int(w["animal_ref_id"]))
                if until > wd_by_animal.get(key, ""):
                    wd_by_animal[key] = until
            elif w["pen_id"] is not None:
                key_p = (sp, int(w["pen_id"]))
                if until > wd_by_pen.get(key_p, ""):
                    wd_by_pen[key_p] = until

        out: list[dict] = []
        for r in rows:
            sp = str(r["animal_type_code"] or "").strip().lower()
            aid = int(r["id"])
            pid = int(r["pen_id"]) if r["pen_id"] is not None else None
            st = str(r["status"] or "active").strip().lower()
            wd_until = wd_by_animal.get((sp, aid)) or (wd_by_pen.get((sp, pid)) if pid is not None else None)
            allowed, reason, reason_ar = 1, "", ""
            if wd_until:
                allowed = 0
                reason = f"Délai d'attente actif ({wd_until})"
                reason_ar = f"فترة انتظار سارية ({wd_until})"
            elif st in ("sick", "quarantine"):
                allowed = 0
                reason = "Animal malade / isolé" if st == "sick" else "Quarantaine"
                reason_ar = "مريض / معزول" if st == "sick" else "حجر صحي"
            out.append({
                "id": aid,
                "animal_type_code": str(r["animal_type_code"]),
                "species_name_fr": str(r["species_name_fr"]),
                "species_name_ar": str(r["species_name_ar"]),
                "unit_label": str(r["unit_label"] or "têtes"),
                "tag_or_batch": str(r["tag_or_batch"]),
                "name": str(r["name"] or r["tag_or_batch"]),
                "pen_id": pid,
                "pen_name": str(r["pen_name"] or ""),
                "count": int(r["count"] or 1),
                "status": st,
                "allowed": allowed,
                "reason": reason,
                "reason_ar": reason_ar,
            })
        return out

    def worker_jobs(self) -> list[dict]:
        """All daily job definitions (recurring routines) for the tablet.

        The milk job carries its per-cow eligibility list (`cows`) so the
        tablet can block collection from cows not allowed to be milked, plus
        `species_animals` for enabled non-cattle species."""
        self._sync_milk_cows()
        self._drain_legacy_sync_queue()
        with self._lock:
            rows = self.con.execute(
                "SELECT id, code, title_fr, title_ar, kind, unit, icon, "
                "sort_order, active FROM worker_jobs WHERE active=1 ORDER BY sort_order, id"
            ).fetchall()
            cows = self.con.execute(
                "SELECT id, cow_code, cow_name, allowed, reason, reason_ar, expected_kg, group_name, pen_name "
                "FROM worker_milk_cows WHERE job_code='milk' ORDER BY sort_order, id"
            ).fetchall()
        out = [dict(r) for r in rows]
        cows_d = [dict(c) for c in cows]
        species_d = self._species_worker_entries()
        for j in out:
            if j.get("kind") == "milk" or j.get("code") == "milk":
                j["cows"] = cows_d
                # Ordered list of pens (barns) so the tablet renders one table
                # per pen, in the server's order.
                seen: list[str] = []
                for c in cows_d:
                    pn = str(c.get("pen_name") or "").strip()
                    if pn and pn not in seen:
                        seen.append(pn)
                j["pens"] = seen
            if j.get("code") in ("milk", "feed", "count", "water", "pen_check"):
                j["species_animals"] = species_d
        return out

    def worker_special_tasks(self, device_id: str | None = None) -> list[dict]:
        """Special (targeted) tasks with their attached item lists.

        Without ``device_id``: every task (server side). With a tablet's
        ``device_id``: only the tasks aimed at that worker, plus the ones
        assigned to nobody (whole team)."""
        sql = ("SELECT id, title_fr, title_ar, kind, pen_id, notes, due_date, "
               "status, created_at, done_by, done_at, assigned_device_id, assigned_name "
               "FROM worker_special_tasks ")
        params: tuple = ()
        if device_id is not None:
            sql += "WHERE COALESCE(assigned_device_id, '') IN ('', ?) "
            params = (str(device_id),)
        sql += ("ORDER BY CASE WHEN status='done' THEN 1 ELSE 0 END, "
                "CASE status WHEN 'open' THEN 0 ELSE 1 END, id")
        with self._lock:
            rows = self.con.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            with self._lock:
                items = self.con.execute(
                    "SELECT id, animal_id, animal_number, kind, done FROM worker_special_items "
                    "WHERE task_id=? ORDER BY id", (d["id"],)
                ).fetchall()
            d["items"] = [dict(i) for i in items]
            out.append(d)
        return out

    def worker_job_log(self, device_id: str, job_code: str, values: dict,
                       client_timestamp: str = "") -> int:
        """Record a daily-job completion (offline-first; synced via queue)."""
        did = str(device_id or "").strip()[:128]
        code = str(job_code or "").strip()[:40]
        ts = client_timestamp or (values.get("client_timestamp") if isinstance(values, dict) else "")
        now_iso = self._resolve_client_dt(ts).isoformat()
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO worker_job_log(worker_device_id, job_code, values_json, created_at) "
                "VALUES(?,?,?,?)",
                (did, code, json.dumps(values, ensure_ascii=False, default=str), now_iso),
            )
            self.con.commit()
            return int(cur.lastrowid)

    def _worker_name(self, device_id: str) -> str:
        try:
            with self._lock:
                wrow = self.con.execute(
                    "SELECT user_name FROM workers WHERE device_id=?", (str(device_id or ""),)
                ).fetchone()
            if wrow is not None:
                return str(wrow["user_name"] or "").strip()
        except Exception:
            pass
        return ""

    def worker_job_log_entry(self, log_id: int) -> dict | None:
        """Return a worker_job_log row with parsed entries (for the detail modal)."""
        row = self.con.execute(
            "SELECT * FROM worker_job_log WHERE id=?", (int(log_id),)
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        try:
            payload = json.loads(d.get("values_json") or "{}")
        except Exception:
            payload = {}
        d["entries"] = payload.get("entries") or []
        d["total_kg"] = payload.get("total_kg")
        return d

    def worker_collect_species_production(self, device_id: str, entries: list,
                                          client_timestamp: str = "") -> tuple[int, list[dict]]:
        """Validate & log multi-species production entries from worker devices."""
        did = str(device_id or "").strip()[:128]
        eff_dt = self._resolve_client_dt(client_timestamp)
        now_iso = eff_dt.isoformat()
        day_iso = eff_dt.date().isoformat()

        known_codes = {"sheep", "chicken", "turkey", "pigeons", "camels", "fish"}
        try:
            with self._lock:
                at_rows = self.con.execute("SELECT code FROM animal_types").fetchall()
            known_codes.update(
                str(r["code"]).strip().lower() for r in at_rows
                if r["code"] and str(r["code"]).strip().lower() not in ("cows", "cow")
            )
        except Exception:
            pass

        species_entries = self._species_worker_entries(day_iso=day_iso)
        by_id = {int(s["id"]): s for s in species_entries}
        by_tag = {
            (str(s["animal_type_code"]).lower(), str(s["tag_or_batch"]).lower()): s
            for s in species_entries
        }
        any_by_tag = {str(s["tag_or_batch"]).lower(): s for s in species_entries}

        food_metrics = {"milk", "eggs", "meat", "honey", "cheese", "production"}
        kept: list[dict] = []
        rejected: list[dict] = []

        for e in entries or []:
            if not isinstance(e, dict):
                continue
            sp_code = str(e.get("animal_type_code") or e.get("species") or "").strip().lower()
            tag = str(e.get("tag_or_batch") or e.get("lot_or_batch") or e.get("animal_number") or "").strip()
            ref_id = e.get("animal_ref_id") if e.get("animal_ref_id") is not None else e.get("animal_id")
            sa = None
            if ref_id is not None:
                try:
                    sa = by_id.get(int(ref_id))
                except (TypeError, ValueError):
                    sa = None
            if sa is None and sp_code and tag:
                sa = by_tag.get((sp_code, tag.lower()))
            if sa is None and tag:
                sa = any_by_tag.get(tag.lower())
            if sa is not None:
                if not sp_code:
                    sp_code = str(sa["animal_type_code"]).lower()
                if not tag:
                    tag = str(sa["tag_or_batch"])
            if not sp_code or sp_code in ("cow", "cows") or sp_code not in known_codes:
                rejected.append({
                    "animal_type_code": sp_code,
                    "tag_or_batch": tag,
                    "reason": "unknown_species",
                    "reason_ar": "نوع غير معروف",
                })
                continue

            metric = str(e.get("metric_type") or "production").strip()[:40] or "production"
            raw_qty = e.get("quantity") if e.get("quantity") is not None else e.get("kg")
            try:
                qty = float(raw_qty)
            except (TypeError, ValueError):
                qty = 0.0
            if qty <= 0:
                continue

            if sa is not None and int(sa["allowed"]) == 0 and metric.lower() in food_metrics:
                rejected.append({
                    "animal_type_code": sp_code,
                    "tag_or_batch": tag,
                    "reason": sa["reason"],
                    "reason_ar": sa["reason_ar"],
                })
                continue

            unit = str(e.get("unit") or ("eggs" if metric == "eggs" else "kg")).strip()[:20] or "kg"
            pen_id = e.get("pen_id")
            if pen_id is None and sa is not None:
                pen_id = sa.get("pen_id")
            kept.append({
                "animal_type_code": sp_code,
                "pen_id": int(pen_id) if pen_id is not None and str(pen_id).strip() != "" else None,
                "metric_type": metric,
                "quantity": round(qty, 2),
                "unit": unit,
                "lot_or_batch": tag or None,
                "quality_notes": str(e.get("quality_notes") or "").strip()[:240] or None,
                "notes": str(e.get("notes") or "").strip()[:240] or None,
            })

        logged = 0
        if kept:
            who = self._worker_name(did) or did or "Worker"
            payload = {"entries": kept, "client_timestamp": now_iso}
            with self._lock:
                cur = self.con.execute(
                    "INSERT INTO worker_job_log(worker_device_id, job_code, values_json, created_at) "
                    "VALUES(?,?,?,?)",
                    (did, "species_production", json.dumps(payload, ensure_ascii=False, default=str), now_iso),
                )
                logged = int(cur.lastrowid)
                for k in kept:
                    note_txt = k["notes"] or f"Collecte worker ({who})"
                    self.con.execute(
                        "INSERT INTO species_production_logs("
                        "animal_type_code, pen_id, log_date, metric_type, quantity, unit, "
                        "quality_notes, disposition, lot_or_batch, notes"
                        ") VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (
                            k["animal_type_code"], k["pen_id"], day_iso,
                            k["metric_type"], k["quantity"], k["unit"],
                            k["quality_notes"], "harvested", k["lot_or_batch"], note_txt,
                        ),
                    )
                self.con.commit()
                try:
                    self._emit_write_hook("species_production_logs")
                except Exception:
                    pass
            summary = ", ".join(
                f"{k['animal_type_code']}" + (f" ({k['lot_or_batch']})" if k["lot_or_batch"] else "")
                + f": {k['quantity']} {k['unit']}"
                for k in kept
            )
            try:
                self.add_notification(
                    key=f"species_prod_{did}_{logged}",
                    category="production",
                    severity="info",
                    title="Collecte multi-espèces",
                    message=f"Le worker {who} a enregistré : {summary}.",
                )
            except Exception:
                pass
        return logged, rejected

    def worker_collect_milk(self, device_id: str, entries: list,
                            groups: list | None = None,
                            client_timestamp: str = "") -> tuple[int, list[dict]]:
        """Validate + record a milk collection (with optional non-cattle entries).

        Each entry is {cow_code, kg}. A cow with allowed=0 (dry, withdrawal,
        sick, heifer…) is rejected and never logged. When ``groups`` is given
        (tablet grouped report: [{name, entries, total_kg}]), it is flattened
        into the per-cow entries and the group names are recorded as the barn.
        Returns (logged_id, rejected).
        """
        did = str(device_id or "").strip()[:128]
        eff_dt = self._resolve_client_dt(client_timestamp)
        # Flatten a grouped report into a flat entry list if provided.
        group_names: list[str] = []
        if isinstance(groups, list) and groups:
            flat: list[dict] = []
            for g in groups:
                if not isinstance(g, dict):
                    continue
                gname = str(g.get("name") or "").strip()
                if gname and gname not in group_names:
                    group_names.append(gname)
                for e in (g.get("entries") if isinstance(g.get("entries"), list) else []):
                    if isinstance(e, dict):
                        flat.append(e)
            if flat:
                entries = flat

        cattle_entries: list[dict] = []
        species_entries: list[dict] = []
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            sp_c = str(e.get("animal_type_code") or "").strip().lower()
            if sp_c and sp_c not in ("cow", "cows"):
                species_entries.append(e)
            else:
                cattle_entries.append(e)

        with self._lock:
            rows = self.con.execute(
                "SELECT cow_code, allowed, reason, reason_ar, group_name, pen_name FROM worker_milk_cows "
                "WHERE job_code='milk'"
            ).fetchall()
        allowed: dict[str, tuple[bool, str, str, str, str]] = {
            str(r["cow_code"]): (int(r["allowed"]) == 1,
                                 str(r["reason"] or ""), str(r["reason_ar"] or ""),
                                 str(r["group_name"] or ""), str(r["pen_name"] or ""))
            for r in rows
        }
        kept: list[dict] = []
        rejected: list[dict] = []
        for e in cattle_entries:
            code = str(e.get("cow_code") or "").strip()[:40]
            try:
                kg = float(e.get("kg"))
            except (TypeError, ValueError):
                kg = 0.0
            if kg < 0:
                kg = 0.0
            info = allowed.get(code)
            if info is None:
                rejected.append({"cow_code": code, "reason": "unknown", "reason_ar": "غير معروف"})
                continue
            if not info[0]:
                rejected.append({"cow_code": code, "reason": info[1], "reason_ar": info[2]})
                continue
            if kg <= 0:
                continue  # nothing entered for an allowed cow → skip silently
            kept.append({"cow_code": code, "kg": round(kg, 2),
                         "group_name": info[3], "pen_name": info[4]})
        logged = 0
        if kept:
            now_iso = eff_dt.isoformat()
            total_kg = round(sum(k["kg"] for k in kept), 2)
            who = self._worker_name(did) or did or "Worker"
            # Barn(s): explicit group names if the tablet sent them, else the
            # distinct pens the kept cows actually belong to (pen_name → group).
            barn = ", ".join(group_names) if group_names else ", ".join(
                dict.fromkeys((k["pen_name"] or k["group_name"]) for k in kept
                              if (k["pen_name"] or k["group_name"])))
            payload = {"entries": [{"cow_code": k["cow_code"], "kg": k["kg"]} for k in kept],
                       "total_kg": total_kg, "groups": groups or [], "barn": barn}
            with self._lock:
                cur = self.con.execute(
                    "INSERT INTO worker_job_log(worker_device_id, job_code, values_json, created_at) "
                    "VALUES(?,?,?,?)",
                    (did, "milk", json.dumps(payload, ensure_ascii=False, default=str), now_iso),
                )
                self.con.commit()
                logged = int(cur.lastrowid)
                # Persist into the REAL production table so the collection feeds
                # milk reports / dashboard. One row per (cow, day); the worker's kg
                # is added to any existing liters for that day (cumulative milking).
                day_iso = eff_dt.date().isoformat()
                for k in kept:
                    try:
                        self.con.execute(
                            "INSERT INTO cow_milk(cow_number, day, liters) VALUES(?,?,?) "
                            "ON CONFLICT(cow_number, day) DO UPDATE SET liters = liters + excluded.liters",
                            (k["cow_code"], day_iso, k["kg"]),
                        )
                    except Exception:
                        pass
                # Record the collection in the herd-level "Relevés laitiers"
                # (milk) table: add to the day's delivered liters + who/where.
                try:
                    mrow = self.con.execute(
                        "SELECT id, delivered FROM milk WHERE day=?", (day_iso,)
                    ).fetchone()
                    if mrow is not None:
                        new_del = float(mrow["delivered"] or 0) + total_kg
                        self.con.execute(
                            "UPDATE milk SET delivered=?, worker=?, barn=? WHERE id=?",
                            (round(new_del, 2), who, barn or None,
                             mrow["id"]))
                    else:
                        self.con.execute(
                            "INSERT INTO milk(day, delivered, worker, barn) VALUES(?,?,?,?)",
                            (day_iso, total_kg, who, barn or None))
                except Exception:
                    pass
                self.con.commit()
                try:
                    self._emit_write_hook("cow_milk")
                    self._emit_write_hook("milk")
                except Exception:
                    pass
            # Server-side notification: "<worker> a collecté <total> L" + details.
            uname = ""
            try:
                with self._lock:
                    wrow = self.con.execute(
                        "SELECT user_name FROM workers WHERE device_id=?", (did,)
                    ).fetchone()
                if wrow is not None:
                    uname = str(wrow["user_name"] or "").strip()
            except Exception:
                uname = ""
            who = uname or did or "Worker"
            details = ", ".join(f"{k['cow_code']}: {k['kg']} L" for k in kept)
            msg = f"Le worker {who} a collecté {total_kg} L de lait. Détails: {details}."
            try:
                self.add_notification(
                    key=f"milk_{did}_{logged}",
                    category="milk",
                    severity="info",
                    title="Collecte du lait",
                    message=msg,
                )
            except Exception:
                pass
        if species_entries:
            sp_logged, sp_rejected = self.worker_collect_species_production(
                did, species_entries, client_timestamp=eff_dt.isoformat()
            )
            if not logged and sp_logged:
                logged = sp_logged
            rejected.extend(sp_rejected)
        return logged, rejected

    def worker_special_item_done(self, task_id: int, item_id: int, done: bool,
                                 device_id: str = "",
                                 client_timestamp: str = "") -> bool:
        """Toggle one special-task item.

        When every item of the task is checked the task is marked done,
        attributed to the worker who finished it (done_by / done_at), and a
        notification is emitted so the server app shows the completion."""
        did = str(device_id or "").strip()[:128]
        done_iso = self._resolve_client_dt(client_timestamp).isoformat()
        with self._lock:
            cur = self.con.execute(
                "UPDATE worker_special_items SET done=? WHERE id=? AND task_id=?",
                (1 if done else 0, int(item_id), int(task_id)),
            )
            # If all items done → mark task done + attribute to the worker
            remaining = self.con.execute(
                "SELECT COUNT(*) AS c FROM worker_special_items WHERE task_id=? AND done=0",
                (int(task_id),),
            ).fetchone()
            just_finished = bool(remaining and int(remaining["c"]) == 0)
            if just_finished:
                who = self._worker_name(did) or did or "Worker"
                self.con.execute(
                    "UPDATE worker_special_tasks SET status='done', done_by=?, done_at=? "
                    "WHERE id=?",
                    (who, done_iso, int(task_id)),
                )
            elif not done:
                # unchecking after completion reopens the task
                self.con.execute(
                    "UPDATE worker_special_tasks SET status='open', done_by='', done_at='' "
                    "WHERE id=?",
                    (int(task_id),),
                )
            task_row = self.con.execute(
                "SELECT id, title_fr, title_ar FROM worker_special_tasks WHERE id=?",
                (int(task_id),),
            ).fetchone()
            self.con.commit()
            updated = cur.rowcount > 0
        if updated and just_finished and task_row is not None:
            title = str(task_row["title_fr"] or task_row["title_ar"] or "")
            try:
                self.add_notification(
                    key=f"special_done_{int(task_id)}",
                    category="task",
                    severity="info",
                    title="Tâche spéciale terminée",
                    message=f"Le worker {who} a terminé la tâche « {title} ».",
                )
            except Exception:
                pass
        return updated

    def add_worker_special_task(self, title_fr: str, title_ar: str, kind: str, pen_id,
                                notes: str, due_date: str, items: list[dict] | None,
                                device_id: str = "", assigned_device_id: str = "",
                                assigned_name: str = "") -> int:
        """Create a targeted task for a farm worker (shown on their tablet).

        `items` is the checklist the worker ticks off: one entry per animal
        (`{"animal_id", "animal_number", "kind"}`). A task must own at least one
        item — that is what the tablet marks as done to complete the task.

        `assigned_device_id` is the tablet the task is sent to (empty = every
        tablet). `device_id` is only used to record who created the task."""
        who = self._worker_name(device_id) or ""
        target = str(assigned_device_id or "").strip()
        target_name = str(assigned_name or "").strip()
        now_iso = self._utc_now().isoformat()
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO worker_special_tasks(title_fr, title_ar, kind, pen_id, notes, "
                "due_date, status, created_at, assigned_device_id, assigned_name) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (str(title_fr or "").strip(), str(title_ar or title_fr or "").strip(),
                 str(kind or "vet").strip()[:24], pen_id, str(notes or "").strip()[:500],
                 str(due_date or "").strip()[:10], "open", now_iso, target or None,
                 target_name or None),
            )
            tid = int(cur.lastrowid)
            for it in items or []:
                self.con.execute(
                    "INSERT INTO worker_special_items(task_id, animal_id, animal_number, kind, done) "
                    "VALUES(?,?,?,?,0)",
                    (tid, it.get("animal_id"), str(it.get("animal_number") or ""),
                     str(it.get("kind") or "cow")[:20]),
                )
            self.con.commit()
        try:
            self.add_notification(
                key=f"special_new_{tid}",
                category="task",
                severity="info",
                title="Nouvelle tâche worker",
                message=(f"Tâche « {str(title_fr or title_ar or '').strip()} » créée"
                         + (f" par {who}" if who else "")
                         + (f" et envoyée à {target_name}."
                            if target_name else " et envoyée aux tablettes.")),
            )
        except Exception:
            pass
        return tid

    def delete_worker_special_task(self, task_id: int) -> bool:
        """Delete a target task that has not been executed yet.

        An executed task is kept: it is the worker's history entry (done_by /
        done_at) shown in the Tasks page."""
        tid = int(task_id)
        with self._lock:
            row = self.con.execute(
                "SELECT status FROM worker_special_tasks WHERE id=?", (tid,)
            ).fetchone()
            if row is None:
                raise ValueError("Tâche introuvable.")
            if str(row["status"] or "open") == "done":
                raise ValueError("Tâche déjà exécutée par un worker : elle est conservée dans l'historique.")
            self.con.execute("DELETE FROM worker_special_items WHERE task_id=?", (tid,))
            self.con.execute("DELETE FROM worker_special_tasks WHERE id=?", (tid,))
            self.con.commit()
            return True

    def _milk_cows_missing_pen(self) -> bool:
        """True when any milk cow has no pen_name yet (forces a re-sync so
        existing rows get backfilled after the pen_name column was added)."""
        try:
            with self._lock:
                r = self.con.execute(
                    "SELECT COUNT(*) AS c FROM worker_milk_cows "
                    "WHERE job_code='milk' AND (pen_name IS NULL OR pen_name='')"
                ).fetchone()
            return bool(r and int(r["c"]) > 0)
        except Exception:
            return False

    def _sync_milk_cows(self) -> None:
        """(Re)build the milk-pen cow list from the REAL `cows` table.

        Eligibility is derived with logic.cow_status(): a cow is blocked when
        it is dry (dry_date passed, or calving within dry_before_calving days)
        or has no known lactation. Expected yield = average of its latest
        cow_milk records. Runs once per day (guarded by a settings stamp); the
        demo seed is replaced automatically as soon as the herd has cows.
        """
        today = self._utc_now().date()
        today_iso = today.isoformat()
        with self._lock:
            stamped = self.con.execute(
                "SELECT value FROM settings WHERE key='milk_cows_synced_date'"
            ).fetchone()
            cows = self.con.execute("SELECT * FROM cows ORDER BY number").fetchall()
            existing = self.con.execute(
                "SELECT COUNT(*) AS c FROM worker_milk_cows WHERE job_code='milk'"
            ).fetchone()
            group_names = {int(r["id"]): str(r["name"] or "") for r in
                           self.con.execute("SELECT id, name FROM cow_groups").fetchall()}
            # Physical pen per cow: animals.current_pen_id → pens.name (fallback code).
            pen_names = {int(r["id"]): str(r["name"] or r["code"] or "") for r in
                         self.con.execute("SELECT id, name, code FROM pens").fetchall()}
            pen_by_number: dict[str, int] = {}
            for a in self.con.execute(
                    "SELECT number, current_pen_id FROM animals").fetchall():
                if a["current_pen_id"] is not None:
                    pen_by_number[str(a["number"] or "")] = int(a["current_pen_id"])
        if not cows:
            return
        if (stamped and str(stamped["value"]) == today_iso
                and existing and int(existing["c"]) > 0
                and not self._milk_cows_missing_pen()):
            return
        cfg = self.settings()
        dry_before = int(cfg.get("dry_before_calving", 60) or 60)
        # Recent milk average per cow (latest records first).
        recent: dict[str, list[float]] = {}
        try:
            with self._lock:
                for r in self.con.execute(
                    "SELECT cow_number, liters FROM cow_milk ORDER BY id DESC LIMIT 5000"
                ).fetchall():
                    try:
                        recent.setdefault(str(r["cow_number"]), []).append(float(r["liters"] or 0))
                    except (TypeError, ValueError):
                        continue
        except Exception:
            recent = {}
        rows = []
        for cow in cows:
            num = str(cow["number"] or "").strip()
            if not num:
                continue
            try:
                st = L.cow_status(dict(cow), today, cfg)
            except Exception:
                st = {}
            dry_date = L.parse_date(cow["dry_date"])
            is_dry = bool(dry_date and dry_date <= today)
            d_calv = st.get("days_to_calving")
            if not is_dry and d_calv is not None and d_calv <= dry_before:
                is_dry = True
            if is_dry:
                allowed, reason, reason_ar = 0, "Tarissement", "جفاف"
            elif st.get("lact_avg") is None:
                allowed, reason, reason_ar = 0, "Pas de lactation", "بدون إنتاج"
            else:
                allowed, reason, reason_ar = 1, "", ""
            vals = recent.get(num) or []
            exp = round(sum(vals) / len(vals), 1) if vals else 0.0
            race = (cow["race"] or "").strip()
            name = (race + " · " + num) if race else ("N° " + num)
            gname = ""
            try:
                gid = cow["group_id"]
                if gid is not None:
                    gname = group_names.get(int(gid), "")
            except (KeyError, TypeError, ValueError):
                gname = ""
            # Physical pen the cow currently occupies (individual-pen basis).
            pname = ""
            try:
                pid = pen_by_number.get(num)
                if pid is not None:
                    pname = pen_names.get(pid, "")
            except (KeyError, TypeError, ValueError):
                pname = ""
            if not pname:
                pname = gname  # fall back to the ration group / barn
            rows.append((num, name, allowed, reason, reason_ar, exp, gname, pname))
        with self._lock:
            self.con.execute("DELETE FROM worker_milk_cows WHERE job_code='milk'")
            for order, (code, name, ok, reason, reason_ar, exp, gname, pname) in enumerate(rows, 1):
                self.con.execute(
                    "INSERT INTO worker_milk_cows(job_code,cow_code,cow_name,allowed,reason,reason_ar,expected_kg,sort_order,group_name,pen_name) "
                    "VALUES('milk',?,?,?,?,?,?,?,?,?)",
                    (code, name, ok, reason, reason_ar, exp, order, gname, pname))
            self.con.execute(
                "INSERT INTO settings(key,value) VALUES('milk_cows_synced_date',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (today_iso,))
            self.con.commit()

    def _seed_worker_jobs(self) -> None:
        """Seed default daily jobs + a demo special task on first run."""
        defaults = [
            ("milk", "Collecte du lait", "جمع الحليب", "milk", "L", "milk", 1),
            ("feed", "Alimentation", "التغذية", "feed", "kg", "feed", 2),
            ("count", "Comptage des animaux", "عدّ الحيوانات", "count", "têtes", "animals", 3),
            ("water", "Eau & abreuvement", "الماء والسقي", "water", "L", "water", 4),
            ("pen_check", "Contrôle des parcs", "فحص الحظائر", "check", "", "pens", 5),
        ]
        with self._lock:
            for code, fr, ar, kind, unit, icon, order in defaults:
                self.con.execute(
                    "INSERT OR IGNORE INTO worker_jobs(code,title_fr,title_ar,kind,unit,icon,sort_order,active) "
                    "VALUES(?,?,?,?,?,?,?,1)", (code, fr, ar, kind, unit, icon, order))
            # Demo special task with attached cow list (only if none exist)
            cnt = self.con.execute("SELECT COUNT(*) AS c FROM worker_special_tasks").fetchone()
            if not cnt or int(cnt["c"]) == 0:
                now_iso = self._utc_now().isoformat()
                cur = self.con.execute(
                    "INSERT INTO worker_special_tasks(title_fr,title_ar,kind,pen_id,notes,due_date,status,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("Emmener cette liste de vaches au vétérinaire",
                     "أخذ هذه القائمة من الأبقار إلى الطبيب البيطري",
                     "vet", 1, "Liste de contrôle vétérinaire — isolement requis.",
                     now_iso[:10], "open", now_iso),
                )
                tid = int(cur.lastrowid)
                for cow_id, num in [(1, "FR 215"), (2, "FR 402"), (3, "G 118")]:
                    self.con.execute(
                        "INSERT INTO worker_special_items(task_id,animal_id,animal_number,kind,done) "
                        "VALUES(?,?,?,?,0)", (tid, cow_id, num, "cow"))
            # Demo milk-pen cow list: some allowed, some blocked (dry / withdrawal / heifer)
            cnt = self.con.execute("SELECT COUNT(*) AS c FROM worker_milk_cows").fetchone()
            if not cnt or int(cnt["c"]) == 0:
                demo = [
                    ("FR 215", "N° 215", 1, "", "", 12.5, 1),
                    ("FR 402", "N° 402", 1, "", "", 10.0, 2),
                    ("FR 318", "N° 318", 0, "Tarissement", "جفاف", 0.0, 3),
                    ("FR 507", "N° 507", 0, "Délai d'attente (lait)", "فترة سحب الحليب", 0.0, 4),
                    ("G 118", "Génisse 118", 0, "Génisse non allaitante", "عجلة غير مرضعة", 0.0, 5),
                    ("FR 620", "N° 620", 1, "", "", 14.2, 6),
                ]
                for code, name, ok, reason, reason_ar, exp, order in demo:
                    self.con.execute(
                        "INSERT INTO worker_milk_cows(job_code,cow_code,cow_name,allowed,reason,reason_ar,expected_kg,sort_order) "
                        "VALUES('milk',?,?,?,?,?,?,?)",
                        (code, name, ok, reason, reason_ar, exp, order))
            self.con.commit()
