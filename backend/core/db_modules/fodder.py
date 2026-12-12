"""Module Fourrages : migration, paramètres, lots, aliments, rations, parcelles et fournisseurs."""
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


class FodderDbMixin:
    def _apply_fodder_migration(self) -> None:
        """Create fodder planning tables and seed reference feeds/rations/settings if empty."""
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS fodder_settings(
              id INTEGER PRIMARY KEY CHECK(id=1),
              data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS fodder_cow_groups(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              label TEXT NOT NULL,
              count REAL NOT NULL DEFAULT 1,
              last_calving TEXT,
              ai_date TEXT,
              sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_calves(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              label TEXT NOT NULL,
              birth_date TEXT,
              count REAL NOT NULL DEFAULT 1,
              sex TEXT NOT NULL DEFAULT 'M',
              measured_weight REAL,
              sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_feeds(
              idx INTEGER PRIMARY KEY,
              name TEXT NOT NULL,
              name_ar TEXT,
              name_fr TEXT,
              unit TEXT NOT NULL,
              kg_per_unit REAL NOT NULL,
              price_per_kg REAL NOT NULL DEFAULT 0,
              stock_units REAL NOT NULL DEFAULT 0,
              dry_matter_pct REAL NOT NULL DEFAULT 88,
              actual_consumed_units REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_rations(
              phase_idx INTEGER NOT NULL,
              feed_idx INTEGER NOT NULL,
              kg_per_head_day REAL NOT NULL DEFAULT 0,
              days_limit REAL,
              PRIMARY KEY(phase_idx, feed_idx)
            );
            CREATE TABLE IF NOT EXISTS fodder_plots(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              label TEXT NOT NULL,
              crop_feed_idx INTEGER NOT NULL DEFAULT 3,
              area_ha REAL NOT NULL DEFAULT 0,
              sowing_date TEXT,
              harvest_date TEXT,
              yield_fresh_t_ha REAL NOT NULL DEFAULT 0,
              yield_dm_t_ha REAL NOT NULL DEFAULT 0,
              storage_loss_pct REAL NOT NULL DEFAULT 10
            );
            CREATE TABLE IF NOT EXISTS fodder_suppliers(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              phone TEXT,
              payment_term_days INTEGER NOT NULL DEFAULT 30,
              note TEXT
            );
            CREATE TABLE IF NOT EXISTS fodder_supply_lines(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              supplier_id INTEGER NOT NULL,
              feed_idx INTEGER NOT NULL,
              share_pct REAL NOT NULL DEFAULT 100,
              agreed_price_per_kg REAL NOT NULL DEFAULT 0,
              delivered_units REAL NOT NULL DEFAULT 0,
              delivery_date TEXT,
              paid_amount REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_dismissed_alerts(
              alert_key TEXT PRIMARY KEY,
              dismissed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Lien parcelle -> entrepôt central (export de récolte, consolidation 3.0)
        self._ensure_column("fodder_plots", "exported_to_warehouse", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("fodder_plots", "warehouse_item_id", "INTEGER")
        self._seed_fodder_defaults()

    def _seed_fodder_defaults(self, force: bool = False) -> None:
        from services import fodder_engine as fe
        if force or self.con.execute("SELECT COUNT(*) FROM fodder_settings").fetchone()[0] == 0:
            self.con.execute(
                "INSERT INTO fodder_settings(id, data) VALUES(1, ?) "
                "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                (json.dumps(fe.default_settings(), ensure_ascii=False),),
            )
        if force or self.con.execute("SELECT COUNT(*) FROM fodder_feeds").fetchone()[0] == 0:
            if force:
                self.con.execute("DELETE FROM fodder_feeds")
            self.con.executemany(
                "INSERT INTO fodder_feeds(idx, name, name_ar, name_fr, unit, kg_per_unit, price_per_kg, stock_units, dry_matter_pct, actual_consumed_units) "
                "VALUES(:idx, :name, :name_ar, :name_fr, :unit, :kg_per_unit, :price_per_kg, :stock_units, :dry_matter_pct, :actual_consumed_units)",
                fe.DEFAULT_FEEDS,
            )
        if force or self.con.execute("SELECT COUNT(*) FROM fodder_rations").fetchone()[0] == 0:
            if force:
                self.con.execute("DELETE FROM fodder_rations")
            rations = fe.default_rations()
            limits = fe.DEFAULT_LIMITS
            rows = []
            for p_idx, feed_vals in enumerate(rations):
                lim_map = limits.get(p_idx) or {}
                for f_idx, kg_val in enumerate(feed_vals):
                    lim = lim_map.get(f_idx)
                    if kg_val != 0 or lim is not None:
                        rows.append((p_idx, f_idx, float(kg_val), float(lim) if lim is not None else None))
            self.con.executemany(
                "INSERT INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day, days_limit) VALUES(?,?,?,?)",
                rows,
            )

    def fodder_get_state(self) -> dict:
        from services import fodder_engine as fe
        defaults = fe.default_settings()
        row = self.con.execute("SELECT data FROM fodder_settings WHERE id=1").fetchone()
        settings = dict(defaults)
        if row and row["data"]:
            try:
                loaded = json.loads(row["data"])
                if isinstance(loaded, dict):
                    settings.update(loaded)
            except (json.JSONDecodeError, TypeError):
                pass
        # Always normalize 6-element arrays
        for arr_key in ("calf_gmq_target_g", "calf_sale_price_per_kg"):
            val = settings.get(arr_key)
            if not isinstance(val, list) or len(val) != 6:
                settings[arr_key] = list(defaults[arr_key])

        feeds = [dict(r) for r in self.con.execute("SELECT * FROM fodder_feeds ORDER BY idx")]
        # Le stock et le coût unitaire vivent dans l'entrepôt central
        # (warehouse_items, marque de lot « fodder-migration-<idx> ») : on les
        # réinjecte dans l'état pour que le moteur planifie sur le stock réel,
        # pas sur le stock legacy (zéroé après migration).
        wh_by_idx: dict[int, dict] = {}
        for r in self.con.execute(
            "SELECT batch_id, quantity, unit_cost FROM warehouse_items WHERE batch_id LIKE 'fodder-migration-%'"
        ):
            b = dict(r)
            marker = str(b.get("batch_id") or "")
            if marker.startswith("fodder-migration-"):
                try:
                    wh_by_idx[int(marker[len("fodder-migration-"):])] = b
                except ValueError:
                    continue
        for f in feeds:
            wh = wh_by_idx.get(int(f["idx"]))
            if not wh:
                continue
            kg = float(wh.get("quantity") or 0.0)
            kgu = float(f.get("kg_per_unit") or 0.0)
            f["warehouse_stock_kg"] = kg
            f["stock_units"] = round(kg / kgu, 6) if kgu > 0 else 0.0
            uc = float(wh.get("unit_cost") or 0.0)
            f["warehouse_unit_cost"] = uc
            if uc > 0:
                f["price_per_kg"] = uc
        n_f = len(feeds)
        rations = [[0.0] * n_f for _ in range(9)]
        limits: dict[int, dict[int, float]] = {}
        for r in self.con.execute("SELECT phase_idx, feed_idx, kg_per_head_day, days_limit FROM fodder_rations"):
            p_i, f_i = int(r["phase_idx"]), int(r["feed_idx"])
            if 0 <= p_i < 9 and 0 <= f_i < n_f:
                rations[p_i][f_i] = float(r["kg_per_head_day"] or 0.0)
                if r["days_limit"] is not None:
                    limits.setdefault(p_i, {})[f_i] = float(r["days_limit"])

        cows = [dict(r) for r in self.con.execute("SELECT * FROM fodder_cow_groups ORDER BY sort_order, id")]
        calves = [dict(r) for r in self.con.execute("SELECT * FROM fodder_calves ORDER BY sort_order, id")]
        plots = [dict(r) for r in self.con.execute("SELECT * FROM fodder_plots ORDER BY id")]
        suppliers = [dict(r) for r in self.con.execute("SELECT * FROM fodder_suppliers ORDER BY id")]
        supply_lines = [dict(r) for r in self.con.execute("SELECT * FROM fodder_supply_lines ORDER BY id")]
        dismissed = [r["alert_key"] for r in self.con.execute("SELECT alert_key FROM fodder_dismissed_alerts ORDER BY dismissed_at, alert_key")]
        return {
            "settings": settings,
            "feeds": feeds,
            "rations": rations,
            "limits": limits,
            "cows": cows,
            "calves": calves,
            "plots": plots,
            "suppliers": suppliers,
            "supply_lines": supply_lines,
            "dismissed_alerts": dismissed,
        }

    def fodder_save_settings(self, updates: dict) -> dict:
        from services import fodder_engine as fe
        cur = self.fodder_get_state()["settings"]
        defaults = fe.default_settings()
        for k, v in (updates or {}).items():
            if k not in defaults:
                continue
            if k in ("calf_gmq_target_g", "calf_sale_price_per_kg"):
                if isinstance(v, list) and len(v) == 6:
                    cur[k] = [float(x or 0) for x in v]
            elif k in ("ref_date", "actual_period_start", "actual_period_end"):
                cur[k] = str(v or "")
            elif k in ("horizon_days", "gestation", "dry_days", "high_lactation_days", "cycle_days", "forecast_births", "alert_days", "sale_alert_days", "weaning_age_days"):
                cur[k] = int(float(v)) if v not in (None, "") else defaults[k]
            else:
                cur[k] = float(v) if v not in (None, "") else 0.0
        self.con.execute(
            "INSERT INTO fodder_settings(id, data) VALUES(1, ?) "
            "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (json.dumps(cur, ensure_ascii=False),),
        )
        self.con.commit()
        return cur

    def fodder_save_cow_group(self, payload: dict) -> int:
        gid = payload.get("id")
        label = str(payload.get("label") or "").strip() or "V"
        count = max(0.0, float(payload.get("count") if payload.get("count") not in (None, "") else 1.0))
        last_calving = str(payload.get("last_calving") or "").strip() or None
        ai_date = str(payload.get("ai_date") or "").strip() or None
        sort_order = int(payload.get("sort_order") or 0)
        if gid:
            self.con.execute(
                "UPDATE fodder_cow_groups SET label=?, count=?, last_calving=?, ai_date=?, sort_order=? WHERE id=?",
                (label, count, last_calving, ai_date, sort_order, int(gid)),
            )
            self.con.commit()
            return int(gid)
        cur = self.con.execute(
            "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
            (label, count, last_calving, ai_date, sort_order),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_cow_group(self, gid: int) -> None:
        self.con.execute("DELETE FROM fodder_cow_groups WHERE id=?", (int(gid),))
        self.con.commit()

    def fodder_clear_cows(self) -> None:
        self.con.execute("DELETE FROM fodder_cow_groups")
        self.con.commit()

    def fodder_import_cows(self, rows: list[dict], replace: bool = False) -> int:
        if replace:
            self.con.execute("DELETE FROM fodder_cow_groups")
        n = 0
        for r in rows:
            label = str(r.get("label") or "").strip() or f"V{n + 1}"
            count = max(0.0, float(r.get("count") if r.get("count") not in (None, "") else 1.0))
            last_calving = str(r.get("last_calving") or "").strip() or None
            ai_date = str(r.get("ai_date") or "").strip() or None
            self.con.execute(
                "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                (label, count, last_calving, ai_date, n),
            )
            n += 1
        self.con.commit()
        return n

    def fodder_save_calf(self, payload: dict) -> int:
        cid = payload.get("id")
        lang = self.settings().get("language", "fr")
        default_lbl = "Lot" if lang == "fr" else "دفعة"
        label = str(payload.get("label") or "").strip() or default_lbl
        birth_date = str(payload.get("birth_date") or "").strip() or None
        count = max(0.0, float(payload.get("count") if payload.get("count") not in (None, "") else 1.0))
        sex = "F" if str(payload.get("sex") or "M").upper().startswith("F") else "M"
        mw = payload.get("measured_weight")
        measured_weight = float(mw) if mw not in (None, "") and float(mw) > 0 else None
        sort_order = int(payload.get("sort_order") or 0)
        if cid:
            self.con.execute(
                "UPDATE fodder_calves SET label=?, birth_date=?, count=?, sex=?, measured_weight=?, sort_order=? WHERE id=?",
                (label, birth_date, count, sex, measured_weight, sort_order, int(cid)),
            )
            self.con.commit()
            return int(cid)
        cur = self.con.execute(
            "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
            (label, birth_date, count, sex, measured_weight, sort_order),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_calf(self, cid: int) -> None:
        self.con.execute("DELETE FROM fodder_calves WHERE id=?", (int(cid),))
        self.con.commit()

    def fodder_clear_calves(self) -> None:
        self.con.execute("DELETE FROM fodder_calves")
        self.con.commit()

    def fodder_import_calves(self, rows: list[dict], replace: bool = False) -> int:
        if replace:
            self.con.execute("DELETE FROM fodder_calves")
        lang = self.settings().get("language", "fr")
        prefix = "Lot" if lang == "fr" else "دفعة"
        n = 0
        for r in rows:
            label = str(r.get("label") or "").strip() or f"{prefix} {n + 1}"
            birth_date = str(r.get("birth_date") or "").strip() or None
            count = max(0.0, float(r.get("count") if r.get("count") not in (None, "") else 1.0))
            sex = "F" if str(r.get("sex") or "M").upper().startswith("F") else "M"
            mw = r.get("measured_weight")
            measured_weight = float(mw) if mw not in (None, "") and float(mw) > 0 else None
            self.con.execute(
                "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                (label, birth_date, count, sex, measured_weight, n),
            )
            n += 1
        self.con.commit()
        return n

    def fodder_save_feed(self, payload: dict) -> int:
        idx = int(payload["idx"])
        existing = self.con.execute("SELECT * FROM fodder_feeds WHERE idx=?", (idx,)).fetchone()
        if not existing:
            raise ValueError("Feed introuvable.")
        unit = str(payload.get("unit") if payload.get("unit") is not None else existing["unit"]).strip() or existing["unit"]
        kg_per_unit = max(0.01, float(payload.get("kg_per_unit") if payload.get("kg_per_unit") not in (None, "") else existing["kg_per_unit"]))
        price_per_kg = max(0.0, float(payload.get("price_per_kg") if payload.get("price_per_kg") not in (None, "") else existing["price_per_kg"]))
        # Le stock vit désormais dans l'entrepôt central (warehouse_items) : les
        # modifications de stock_units envoyées depuis le stockage animal sont
        # ignorées — toute variation de stock passe par l'entrepôt (ajustements).
        dry_matter_pct = max(0.0, min(100.0, float(payload.get("dry_matter_pct") if payload.get("dry_matter_pct") not in (None, "") else existing["dry_matter_pct"])))
        actual_consumed_units = max(0.0, float(payload.get("actual_consumed_units") if payload.get("actual_consumed_units") not in (None, "") else existing["actual_consumed_units"]))
        self.con.execute(
            "UPDATE fodder_feeds SET unit=?, kg_per_unit=?, price_per_kg=?, dry_matter_pct=?, actual_consumed_units=? WHERE idx=?",
            (unit, kg_per_unit, price_per_kg, dry_matter_pct, actual_consumed_units, idx),
        )
        # Le coût unitaire vit dans l'entrepôt : on propage le prix du catalogue
        # sur l'article lié (marque « fodder-migration-<idx> ») seulement si son
        # coût est encore inconnu (0) — un prix d'entrepôt explicite fait foi.
        if price_per_kg > 0:
            self.con.execute(
                "UPDATE warehouse_items SET unit_cost=? WHERE batch_id=? AND unit_cost=0",
                (price_per_kg, f"fodder-migration-{idx}"),
            )
        self.con.commit()
        self.sync_fodder_feeds_to_ration()
        return idx

    def fodder_save_ration(self, phase_idx: int, feed_idx: int, kg_per_head_day: float, days_limit: float | None = None, update_limit: bool = False) -> None:
        p_i, f_i = int(phase_idx), int(feed_idx)
        if not (0 <= p_i < 9):
            raise ValueError("Phase invalide.")
        qty = max(0.0, float(kg_per_head_day or 0.0))
        existing = self.con.execute(
            "SELECT days_limit FROM fodder_rations WHERE phase_idx=? AND feed_idx=?",
            (p_i, f_i),
        ).fetchone()
        lim = (float(days_limit) if days_limit not in (None, "") else None) if update_limit else (existing["days_limit"] if existing else None)
        self.con.execute(
            "INSERT INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day, days_limit) VALUES(?,?,?,?) "
            "ON CONFLICT(phase_idx, feed_idx) DO UPDATE SET kg_per_head_day=excluded.kg_per_head_day, days_limit=excluded.days_limit",
            (p_i, f_i, qty, lim),
        )
        self.con.commit()
        self._emit_write_hook("fodder_rations")

    def fodder_save_plot(self, payload: dict) -> int:
        pid = payload.get("id")
        lang = self.settings().get("language", "fr")
        default_lbl = "Nouvelle parcelle" if lang == "fr" else "قطعة جديدة"
        label = str(payload.get("label") or "").strip() or default_lbl
        crop_feed_idx = int(payload.get("crop_feed_idx") if payload.get("crop_feed_idx") not in (None, "") else 3)
        area_ha = max(0.0, float(payload.get("area_ha") or 0.0))
        sowing_date = str(payload.get("sowing_date") or "").strip() or None
        harvest_date = str(payload.get("harvest_date") or "").strip() or None
        yield_fresh = max(0.0, float(payload.get("yield_fresh_t_ha") or 0.0))
        yield_dm = max(0.0, float(payload.get("yield_dm_t_ha") or 0.0))
        loss = max(0.0, min(100.0, float(payload.get("storage_loss_pct") if payload.get("storage_loss_pct") not in (None, "") else 10.0)))
        if pid:
            self.con.execute(
                "UPDATE fodder_plots SET label=?, crop_feed_idx=?, area_ha=?, sowing_date=?, harvest_date=?, yield_fresh_t_ha=?, yield_dm_t_ha=?, storage_loss_pct=? WHERE id=?",
                (label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh, yield_dm, loss, int(pid)),
            )
            self.con.commit()
            return int(pid)
        cur = self.con.execute(
            "INSERT INTO fodder_plots(label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh_t_ha, yield_dm_t_ha, storage_loss_pct) VALUES(?,?,?,?,?,?,?,?)",
            (label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh, yield_dm, loss),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_plot(self, pid: int) -> None:
        self.con.execute("DELETE FROM fodder_plots WHERE id=?", (int(pid),))
        self.con.commit()

    def fodder_save_supplier(self, payload: dict) -> int:
        sid = payload.get("id")
        lang = self.settings().get("language", "fr")
        default_name = "Nouveau fournisseur" if lang == "fr" else "مورد جديد"
        name = str(payload.get("name") or "").strip() or default_name
        phone = str(payload.get("phone") or "").strip()
        term = max(0, int(float(payload.get("payment_term_days") if payload.get("payment_term_days") not in (None, "") else 30)))
        note = str(payload.get("note") or "").strip()
        if sid:
            self.con.execute(
                "UPDATE fodder_suppliers SET name=?, phone=?, payment_term_days=?, note=? WHERE id=?",
                (name, phone, term, note, int(sid)),
            )
            self.con.commit()
            return int(sid)
        cur = self.con.execute(
            "INSERT INTO fodder_suppliers(name, phone, payment_term_days, note) VALUES(?,?,?,?)",
            (name, phone, term, note),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_supplier(self, sid: int) -> None:
        self.con.execute("DELETE FROM fodder_supply_lines WHERE supplier_id=?", (int(sid),))
        self.con.execute("DELETE FROM fodder_suppliers WHERE id=?", (int(sid),))
        self.con.commit()

    def fodder_save_supply_line(self, payload: dict) -> int:
        lid = payload.get("id")
        supplier_id = int(payload["supplier_id"])
        feed_idx = int(payload["feed_idx"])
        share_pct = max(0.0, min(100.0, float(payload.get("share_pct") if payload.get("share_pct") not in (None, "") else 100.0)))
        agreed_price = max(0.0, float(payload.get("agreed_price_per_kg") or 0.0))
        delivered_units = max(0.0, float(payload.get("delivered_units") or 0.0))
        delivery_date = str(payload.get("delivery_date") or "").strip() or None
        paid_amount = max(0.0, float(payload.get("paid_amount") or 0.0))
        if lid:
            self.con.execute(
                "UPDATE fodder_supply_lines SET supplier_id=?, feed_idx=?, share_pct=?, agreed_price_per_kg=?, delivered_units=?, delivery_date=?, paid_amount=? WHERE id=?",
                (supplier_id, feed_idx, share_pct, agreed_price, delivered_units, delivery_date, paid_amount, int(lid)),
            )
            self.con.commit()
            return int(lid)
        cur = self.con.execute(
            "INSERT INTO fodder_supply_lines(supplier_id, feed_idx, share_pct, agreed_price_per_kg, delivered_units, delivery_date, paid_amount) VALUES(?,?,?,?,?,?,?)",
            (supplier_id, feed_idx, share_pct, agreed_price, delivered_units, delivery_date, paid_amount),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_supply_line(self, lid: int) -> None:
        self.con.execute("DELETE FROM fodder_supply_lines WHERE id=?", (int(lid),))
        self.con.commit()

    def fodder_dismiss_alert(self, key: str) -> None:
        self.con.execute(
            "INSERT OR IGNORE INTO fodder_dismissed_alerts(alert_key) VALUES(?)",
            (str(key),),
        )
        self.con.commit()

    def fodder_restore_alerts(self) -> None:
        self.con.execute("DELETE FROM fodder_dismissed_alerts")
        self.con.commit()

    def fodder_seed_demo(self, lang: str | None = None) -> dict:
        from services import fodder_engine as fe
        eff_lang = lang if lang in ("fr", "ar") else self.settings().get("language", "fr")
        demo = fe.demo_seed(lang=eff_lang)
        self.con.execute("DELETE FROM fodder_cow_groups")
        self.con.execute("DELETE FROM fodder_calves")
        self.con.execute("DELETE FROM fodder_plots")
        self.con.execute("DELETE FROM fodder_supply_lines")
        self.con.execute("DELETE FROM fodder_suppliers")
        self.con.execute("DELETE FROM fodder_dismissed_alerts")
        for idx, c in enumerate(demo["cows"]):
            self.con.execute(
                "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                (c["label"], c["count"], c["last_calving"], c["ai_date"], idx),
            )
        for idx, c in enumerate(demo["calves"]):
            self.con.execute(
                "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                (c["label"], c["birth_date"], c["count"], c["sex"], c["measured_weight"], idx),
            )
        for p in demo["plots"]:
            self.con.execute(
                "INSERT INTO fodder_plots(label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh_t_ha, yield_dm_t_ha, storage_loss_pct) VALUES(?,?,?,?,?,?,?,?)",
                (p["label"], p["crop_feed_idx"], p["area_ha"], p["sowing_date"], p["harvest_date"], p["yield_fresh_t_ha"], p["yield_dm_t_ha"], p["storage_loss_pct"]),
            )
        sup_id_map: dict[int, int] = {}
        for s in demo["suppliers"]:
            cur = self.con.execute(
                "INSERT INTO fodder_suppliers(name, phone, payment_term_days, note) VALUES(?,?,?,?)",
                (s["name"], s["phone"], s["payment_term_days"], s["note"]),
            )
            sup_id_map[int(s["id"])] = int(cur.lastrowid)
        for ln in demo["supply_lines"]:
            real_sid = sup_id_map.get(int(ln["supplier_id"]))
            if real_sid:
                self.con.execute(
                    "INSERT INTO fodder_supply_lines(supplier_id, feed_idx, share_pct, agreed_price_per_kg, delivered_units, delivery_date, paid_amount) VALUES(?,?,?,?,?,?,?)",
                    (real_sid, ln["feed_idx"], ln["share_pct"], ln["agreed_price_per_kg"], ln["delivered_units"], ln["delivery_date"] or None, ln["paid_amount"]),
                )
        self.con.commit()
        return {"cows": len(demo["cows"]), "calves": len(demo["calves"]), "plots": len(demo["plots"]), "suppliers": len(demo["suppliers"])}

    def fodder_seed_from_herd(self) -> dict:
        """Populate fodder cows and calves/heifers cohorts from real DB herd tables."""
        self.con.execute("DELETE FROM fodder_cow_groups")
        self.con.execute("DELETE FROM fodder_calves")
        cow_count = 0
        calf_count = 0
        for row in self.rows("cows", "number"):
            ias = [row.get(f"ia{i}") for i in range(1, 8) if row.get(f"ia{i}")]
            ai = row.get("iaf") or (ias[-1] if ias else None)
            self.con.execute(
                "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                (row["number"], 1.0, row.get("last_calving") or None, ai or None, cow_count),
            )
            cow_count += 1
        # Map latest recorded weights for calves/heifers if any
        latest_w: dict[tuple[str, int], float] = {}
        for w in self.con.execute("SELECT animal_type, animal_id, weight FROM weights ORDER BY day ASC, id ASC"):
            if w["animal_type"] and w["animal_id"] is not None:
                latest_w[(str(w["animal_type"]), int(w["animal_id"]))] = float(w["weight"])
        for row in self.rows("heifers", "number"):
            ias = [row.get(f"ia{i}") for i in range(1, 6) if row.get(f"ia{i}")]
            ai = row.get("iaf") or (ias[-1] if ias else None)
            if ai:
                # Inseminated heifer: enters dry-off 60d before calving and forecasts calf
                self.con.execute(
                    "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                    (row["number"], 1.0, None, ai, cow_count),
                )
                cow_count += 1
            elif row.get("birth"):
                mw = latest_w.get(("heifer", int(row["id"])))
                self.con.execute(
                    "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                    (row["number"], row["birth"], 1.0, "F", mw, calf_count),
                )
                calf_count += 1
        for row in self.rows("calves", "number"):
            sex = "F" if str(row.get("sex") or "").lower().startswith("f") else "M"
            mw = latest_w.get(("calf", int(row["id"])))
            self.con.execute(
                "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                (row["number"], row.get("birth") or None, 1.0, sex, mw, calf_count),
            )
            calf_count += 1
        self.con.commit()
        return {"cows": cow_count, "calves": calf_count}

    def fodder_reset_defaults(self) -> None:
        self._seed_fodder_defaults(force=True)
        self.con.execute("DELETE FROM fodder_dismissed_alerts")
        self.con.commit()
        self.sync_fodder_feeds_to_ration()

    def sync_fodder_feeds_to_ration(self) -> None:
        """Synchronize feeds from fodder stock (`fodder_feeds`) into `feeds` with INRA nutrient profiles."""
        from services import fodder_engine as fe
        self._seed_fodder_defaults(force=False)
        ff_rows = [dict(r) for r in self.con.execute("SELECT * FROM fodder_feeds ORDER BY idx")]
        existing = [dict(r) for r in self.con.execute("SELECT * FROM feeds ORDER BY id")]
        by_fidx = {int(r["fodder_idx"]): r for r in existing if r.get("fodder_idx") is not None}
        by_name = {str(r.get("name") or "").strip(): r for r in existing}
        nut_keys = ("uel", "ufl", "pdin", "pdie", "p", "ca", "cb")

        for ff in ff_rows:
            idx = int(ff["idx"])
            nut = fe.FODDER_NUTRIENTS.get(idx, {})
            ms_val = float(ff.get("dry_matter_pct") or 88.0)
            price_val = float(ff.get("price_per_kg") or 0.0)
            row = by_fidx.get(idx) or by_name.get(str(ff.get("name") or "").strip())
            if row is not None:
                has_nutrients = any(float(row.get(k) or 0.0) != 0.0 for k in ("ufl", "pdin", "pdie", "p", "ca", "cb"))
                fields: dict[str, Any] = {
                    "fodder_idx": idx,
                    "name": ff["name"],
                    "name_ar": ff.get("name_ar") or ff["name"],
                    "name_fr": ff.get("name_fr") or ff["name"],
                    "ms": ms_val,
                    "dm_pct": ms_val,
                    "price": price_val,
                    "price_per_kg": price_val,
                }
                if not has_nutrients and nut:
                    for k in nut_keys:
                        fields[k] = float(nut.get(k, 0.0))
                cols = ", ".join(f"{k}=?" for k in fields)
                self.con.execute(
                    f"UPDATE feeds SET {cols} WHERE id=?",
                    (*fields.values(), row["id"]),
                )
            else:
                self.con.execute(
                    "INSERT INTO feeds(fodder_idx, name, name_ar, name_fr, ms, dm_pct, uel, ufl, pdin, pdie, p, ca, cb, price, price_per_kg, qty) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
                    (
                        idx,
                        ff["name"],
                        ff.get("name_ar") or ff["name"],
                        ff.get("name_fr") or ff["name"],
                        ms_val,
                        ms_val,
                        float(nut.get("uel", 0.0)),
                        float(nut.get("ufl", 0.0)),
                        float(nut.get("pdin", 0.0)),
                        float(nut.get("pdie", 0.0)),
                        float(nut.get("p", 0.0)),
                        float(nut.get("ca", 0.0)),
                        float(nut.get("cb", 0.0)),
                        price_val,
                        price_val,
                    ),
                )
        self.con.commit()
        self._backfill_feed_categories()

    def ensure_default_cow_groups(self) -> None:
        """Seed starter dairy cow groups when `cow_groups` is empty so ration optimization works out of the box."""
        if self.con.execute("SELECT COUNT(*) FROM cow_groups").fetchone()[0] > 0:
            self.sync_group_pens()
            return
        is_ar = self.settings().get("language", "fr") == "ar"
        groups = [
            ("إنتاج عالٍ (30 لتر)" if is_ar else "Haute production (30 L)", 650.0, 30.0, 18.0, 25.0,
             "early_lactation"),
            ("إنتاج متوسط (20 لتر)" if is_ar else "Production moyenne (20 L)", 600.0, 20.0, 15.0, 22.0,
             "mid_lactation"),
            ("أبقار جافة (0 لتر)" if is_ar else "Vaches taries (0 L)", 620.0, 0.0, 10.0, 15.0,
             "dry_period"),
        ]
        self.con.executemany(
            "INSERT OR IGNORE INTO cow_groups(name, weight, milk_target, intake_min, intake_max, physio_state) "
            "VALUES(?,?,?,?,?,?)",
            groups,
        )
        self.con.commit()
        self.sync_group_pens()
