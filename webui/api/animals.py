"""AnimalsMixin — Troupeau, lait, reproduction (#/herd, #/animal).

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import Any, HEALTH_LABELS, KIND_TABLE, L, REPRO_LABELS, _num, date, expose, fe, json, re


class AnimalsMixin:
    """Troupeau, lait, reproduction (#/herd, #/animal)."""
    # --------------------------------------------------------------- herd
    @expose
    def herd(self, kind: str = "cow") -> list:
        if kind in ("cow", "heifer", "calf"):
            _, cows, heifers, calves = self._herd()
            return {"cow": cows, "heifer": heifers, "calf": calves}[kind]
        sp_code = str(kind or "").strip()
        sp_type = self.db.con.execute(
            "SELECT code FROM animal_types WHERE LOWER(code)=LOWER(?) LIMIT 1",
            (sp_code,),
        ).fetchone()
        if sp_type is None:
            raise KeyError(kind)
        canon = str(sp_type["code"])
        rows = self.db.con.execute(
            """SELECT sa.*, p.name AS pen_name, p.code AS pen_code
               FROM species_animals sa
               LEFT JOIN pens p ON p.id = sa.pen_id
               WHERE LOWER(sa.animal_type_code)=LOWER(?)
               ORDER BY sa.status='active' DESC, sa.tag_or_batch ASC, sa.id ASC""",
            (canon,),
        ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "kind": canon,
                "species_code": canon,
                "number": str(r["tag_or_batch"] or r["name"] or r["id"]),
                "tag_or_batch": str(r["tag_or_batch"] or ""),
                "name": str(r["name"] or ""),
                "pen_id": r["pen_id"],
                "pen_name": r["pen_name"] or "",
                "pen_code": r["pen_code"] or "",
                "count": int(r["count"] or 1),
                "status": str(r["status"] or "active"),
                "phase": "open" if str(r["status"] or "active") == "active" else "dry",
            }
            for r in rows
        ]

    @expose
    def search(self, text: str) -> list:
        text = (text or "").strip().lower()
        if not text:
            return []
        _, cows, heifers, calves = self._herd()
        hits = [r for r in cows + heifers + calves if text in str(r["number"]).lower()]
        out = [{"id": r["id"], "kind": r["kind"], "number": r["number"], "phase": r["phase"]} for r in hits[:12]]
        if len(out) < 12:
            sp_rows = self.db.con.execute(
                """SELECT sa.id, sa.animal_type_code, sa.tag_or_batch, sa.name, sa.status
                   FROM species_animals sa
                   JOIN animal_types at ON at.code = sa.animal_type_code
                   WHERE at.enabled=1 AND sa.animal_type_code != 'cows'
                     AND (LOWER(sa.tag_or_batch) LIKE ? OR LOWER(COALESCE(sa.name, '')) LIKE ?)
                   ORDER BY sa.status='active' DESC, sa.id DESC
                   LIMIT ?""",
                (f"%{text}%", f"%{text}%", 12 - len(out)),
            ).fetchall()
            for r in sp_rows:
                out.append({
                    "id": int(r["id"]),
                    "kind": r["animal_type_code"],
                    "number": r["tag_or_batch"],
                    "phase": "open" if (r["status"] or "active") == "active" else "dry",
                })
        return out

    @staticmethod
    def _parse_qr_payload(code: str) -> dict:
        raw = (code or "").strip()
        if not raw:
            return {"raw": "", "kind": None, "id": None, "number": ""}
        import re
        # 1) Deep-link / URL form: #/animal/cow/12 or #/animal/sheep/12
        m = re.search(r"animal/([a-z0-9_-]+)/(\d+)", raw, re.I)
        if m:
            return {"raw": raw, "kind": m.group(1).lower(), "id": int(m.group(2)), "number": ""}
        # 2) JSON form: {"kind":"cow","number":"104"} / {"id":5,"type":"sheep"} / {"tag":"104"}
        if raw.startswith("{") and raw.endswith("}"):
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    k = obj.get("kind") or obj.get("type")
                    k = k.lower().strip() if isinstance(k, str) and k.strip() else None
                    aid = obj.get("id")
                    try:
                        aid = int(aid) if aid is not None else None
                    except (TypeError, ValueError):
                        aid = None
                    num = obj.get("number") or obj.get("tag") or obj.get("ear_tag") or obj.get("cow") or ""
                    return {"raw": raw, "kind": k, "id": aid, "number": str(num).strip()}
            except json.JSONDecodeError:
                pass
        # 3) Prefixed form: ID:104 / TAG:104 / N°:104 / GT:cow:104 / GT:sheep:OV-1 / sheep:OV-1
        m3 = re.match(r"^(?:id|tag|no|n°|boucle|ear_?tag)\s*[:=]\s*(.+)$", raw, re.I)
        if m3:
            return {"raw": raw, "kind": None, "id": None, "number": m3.group(1).strip()}
        m_gt = re.match(r"^gt:([a-z0-9_-]+)\s*[:/#-]\s*(.+)$", raw, re.I)
        if m_gt:
            return {"raw": raw, "kind": m_gt.group(1).lower(), "id": None, "number": m_gt.group(2).strip()}
        m2 = re.match(r"^(cow|heifer|calf)\s*[:/#-]\s*(.+)$", raw, re.I)
        if m2:
            return {"raw": raw, "kind": m2.group(1).lower(), "id": None, "number": m2.group(2).strip()}
        m_sp = re.match(r"^([a-z0-9_-]+)\s*:\s*(.+)$", raw, re.I)
        if m_sp:
            return {"raw": raw, "kind": m_sp.group(1).lower(), "id": None, "number": m_sp.group(2).strip()}
        return {"raw": raw, "kind": None, "id": None, "number": raw}

    def _species_qr_rows(self, kind: str | None = None) -> list[dict]:
        q = """SELECT sa.id, sa.animal_type_code, sa.tag_or_batch, sa.status
               FROM species_animals sa
               JOIN animal_types at ON at.code = sa.animal_type_code
               WHERE at.enabled=1 AND sa.animal_type_code != 'cows'"""
        params: tuple = ()
        if kind:
            q += " AND sa.animal_type_code=?"
            params = (kind,)
        rows = self.db.con.execute(q, params).fetchall()
        return [
            {
                "id": int(r["id"]),
                "kind": r["animal_type_code"],
                "number": r["tag_or_batch"],
                "phase": "open" if (r["status"] or "active") == "active" else "dry",
            }
            for r in rows
        ]

    @expose
    def lookup_qr(self, code: str) -> dict:
        parsed = self._parse_qr_payload(code)
        raw = parsed["raw"]
        if not raw:
            return {"query": "", "match": None, "candidates": []}
        _, cows, heifers, calves = self._herd()
        species_rows = self._species_qr_rows(parsed["kind"] if parsed["kind"] and parsed["kind"] not in KIND_TABLE else None)
        all_rows = cows + heifers + calves + species_rows
        slim = lambda r: {"id": r["id"], "kind": r["kind"], "number": r["number"], "phase": r["phase"]}

        if parsed["kind"] and parsed["id"] is not None:
            hit = next((r for r in all_rows if r["kind"] == parsed["kind"] and r["id"] == parsed["id"]), None)
            if hit:
                item = slim(hit)
                return {"query": raw, "match": item, "candidates": [item]}

        target = parsed["number"].strip().lstrip("#").lower()
        if not target:
            return {"query": raw, "match": None, "candidates": []}

        if parsed["kind"] in KIND_TABLE:
            pool = {"cow": cows, "heifer": heifers, "calf": calves}[parsed["kind"]]
        elif parsed["kind"]:
            pool = [r for r in species_rows if r["kind"] == parsed["kind"]]
        else:
            pool = all_rows
        exact = [r for r in pool if str(r["number"]).strip().lstrip("#").lower() == target]
        if len(exact) == 1:
            item = slim(exact[0])
            return {"query": raw, "match": item, "candidates": [item]}
        if len(exact) > 1:
            exact_cows = [r for r in exact if r["kind"] == "cow"]
            if len(exact_cows) == 1 and parsed["kind"] is None:
                item = slim(exact_cows[0])
                return {"query": raw, "match": item, "candidates": [item]}
            return {"query": raw, "match": None, "candidates": [slim(r) for r in exact[:12]]}

        partial = [
            r for r in pool
            if target in str(r["number"]).strip().lower() or str(r["number"]).strip().lower() in target
        ]
        if len(partial) == 1:
            item = slim(partial[0])
            return {"query": raw, "match": item, "candidates": [item]}
        return {"query": raw, "match": None, "candidates": [slim(r) for r in partial[:12]]}

    @expose
    def animal(self, kind: str, animal_id: int) -> dict:
        if kind not in KIND_TABLE:
            return fe.get_species_animal_profile(self.db, kind, int(animal_id), today=self.today)
        table = KIND_TABLE[kind]
        raw = next((r for r in self.db.rows(table) if r["id"] == animal_id), None)
        if raw is None:
            raise ValueError("Animal introuvable.")
        cfg = self._cfg()
        events = self.db.events_for_animal(kind, animal_id)
        latest_weight = self.db.latest_weight(kind, animal_id)
        if kind == "cow":
            raw = {**raw, "weight": latest_weight}
        out: dict[str, Any] = {"kind": kind, "record": raw}
        if kind == "cow":
            enriched_raw = self.db.enrich_insemination_counts([raw], [])[0][0]
            row = self._cow_row(enriched_raw, cfg, latest_weight)
            history = L.cow_history(raw, self.today, cfg, events)
            milk_rows = self.db.cow_milk_rows(raw["number"])
            stats = L.cow_milk_stats(milk_rows, self.today)
            proj = L.cow_lactation_projection(milk_rows, raw.get("last_calving"), self.today)
            out.update(summary=row, history=history,
                       inseminations=self.db.inseminations_for_animal("cow", animal_id),
                       milk={"stats": {k: v for k, v in stats.items() if k != "series"},
                             "series": [{"day": d.isoformat(), "liters": v} for d, v in stats["series"][-90:]],
                             "projection": proj},
                       offspring=[self._calf_row(c, cfg) for c in self.db.rows("calves") if c.get("mother") == raw["number"]],
                       indicators={k: L.cow_status(enriched_raw, self.today, cfg)[k] for k in ("ivc1", "vi1", "vif", "ivv", "lact_months")})
        elif kind == "heifer":
            enriched_raw = self.db.enrich_insemination_counts([], [raw])[1][0]
            out["summary"] = self._heifer_row(enriched_raw, cfg)
            out["history"] = self._plain_history(events)
            out["inseminations"] = self.db.inseminations_for_animal("heifer", animal_id)
        elif kind == "calf":
            summary = self._calf_row(raw, cfg)
            raw = {**raw, "pen_id": str(summary["pen_id"]) if summary.get("pen_id") is not None else ""}
            out["record"] = raw
            out["summary"] = summary
            out["history"] = self._plain_history(events)
        out["weights"] = [{"day": w["day"], "weight": w["weight"], "details": w.get("details")}
                          for w in self.db.rows("weights", "day")
                          if w["animal_type"] == kind and w["animal_id"] == animal_id]
        out["tasks"] = [t for t in self.db.rows("care_tasks", "due_date")
                        if t["animal_type"] == kind and t["animal_id"] == animal_id]
        out["health"] = [e for e in events if e["event_type"] in HEALTH_LABELS]
        out["events"] = list(events)
        return out

    @expose
    def animal_inseminations(self, kind: str, animal_id: int) -> dict:
        if kind == "calf":
            raise ValueError("Les inséminations ne concernent pas les veaux.")
        aid = int(animal_id)
        if kind not in {"cow", "heifer"}:
            return fe.list_species_inseminations(self.db, kind, aid)
        table = KIND_TABLE[kind]
        raw = next((r for r in self.db.rows(table) if r["id"] == aid), None)
        if raw is None:
            raise ValueError("Animal introuvable.")
        cfg = self._cfg()
        items = self.db.inseminations_for_animal(kind, aid)
        if kind == "cow":
            enriched = self.db.enrich_insemination_counts([raw], [])[0][0]
            st = L.cow_status(enriched, self.today, cfg)
        else:
            enriched = self.db.enrich_insemination_counts([], [raw])[1][0]
            st = L.heifer_status(enriched, self.today, cfg)
        return {
            "kind": kind,
            "animal_id": aid,
            "number": raw["number"],
            "pregnant": bool(enriched.get("_pregnant_confirmed") or raw.get("iaf")),
            "n_ia": st["n_ia"],
            "alerts": st["alerts"],
            "alert_repeat": "ALERTE 4 INSÉMINATIONS" in st["alerts"],
            "items": items,
        }

    @expose
    def save_animal_insemination(self, kind: str, animal_id: int, data: dict) -> dict:
        if kind == "calf":
            raise ValueError("Les inséminations ne concernent pas les veaux.")
        if kind in {"cow", "heifer"}:
            return self.db.save_insemination(kind, int(animal_id), data or {})
        return fe.save_species_insemination(self.db, kind, int(animal_id), data or {})

    @expose
    def delete_animal_insemination(self, kind: str, animal_id: int, event_id: int) -> bool:
        if kind == "calf":
            raise ValueError("Les inséminations ne concernent pas les veaux.")
        if kind in {"cow", "heifer"}:
            self.db.delete_insemination(kind, int(animal_id), int(event_id))
            return True
        return fe.delete_species_insemination(self.db, kind, int(animal_id), int(event_id))

    def _plain_history(self, events: list[dict]) -> list:
        out = []
        for e in events:
            d = L._d(e, "event_date")
            label = REPRO_LABELS.get(e["event_type"]) or HEALTH_LABELS.get(e["event_type"]) or e["event_type"]
            if e.get("details"):
                label += f" — {e['details']}"
            kind = "health" if e["event_type"] in HEALTH_LABELS else e["event_type"]
            out.append({"date": d, "label": label, "kind": kind, "forecast": False})
        return out

    # --------------------------------------------------------------- milk
    @expose
    def milk(self, year: int | None = None) -> dict:
        cfg = self._cfg()
        rows = self.db.rows("milk", "day")
        year = int(year or self.today.year)
        monthly = L.milk_monthly(rows, year, cfg)
        series = [{"day": d.isoformat(), "liters": v} for d, v in L.milk_series(rows, 90)]
        per_day = []
        for r in rows[-60:]:
            v = L.milk_per_animal(r)
            per_day.append({"day": r["day"], "per_cow": round(v, 1) if v is not None else None,
                            "delivered": r.get("delivered"), "lactating": r.get("lactating")})
        ranking = []
        cow_ids = {c["number"]: c["id"] for c in self.db.rows("cows")}
        by_cow: dict[str, list] = {}
        for r in self.db.all_cow_milk():
            by_cow.setdefault(r["cow_number"], []).append(r)
        for number, recs in by_cow.items():
            st = L.cow_milk_stats(recs, self.today)
            if st["n"] and number in cow_ids:
                ranking.append({"id": cow_ids[number], "number": number, "avg7": st["avg7"], "avg30": st["avg30"],
                                "best": st["best"], "last": st["last"][1] if st["last"] else None,
                                "last_day": st["last"][0].isoformat() if st["last"] else None})
        ranking.sort(key=lambda r: (r["avg7"] is None, -(r["avg7"] or 0)))
        return {"year": year, "monthly": monthly, "series": series, "per_day": per_day, "ranking": ranking,
                "trends": L.milk_trends(rows),
                "recent_avg": L.herd_recent_avg(rows, self.today, 30), "milk_price": cfg.get("milk_price")}

    @expose
    def save_herd_milk(self, day: str, lactating, delivered, calves_count=None, calves_milk=None, self_milk=None) -> int:
        parsed = L.parse_date(day)
        if parsed is None:
            raise ValueError("Date invalide.")
        data = {"day": parsed.isoformat(), "lactating": _num(lactating, "Vaches en lactation"),
                "delivered": _num(delivered, "Lait livré"),
                "calves_count": _num(calves_count, "Veaux", allow_empty=True),
                "calves_milk": _num(calves_milk, "Lait des veaux", allow_empty=True),
                "self_milk": _num(self_milk, "Autoconsommation", allow_empty=True)}
        for key in ("lactating", "delivered", "calves_count", "calves_milk", "self_milk"):
            if data[key] is not None and data[key] < 0:
                raise ValueError("Les quantités ne peuvent pas être négatives.")
        existing = next((r for r in self.db.rows("milk") if r["day"] == data["day"]), None)
        if existing:
            self.db.update("milk", existing["id"], data)
            return existing["id"]
        return self.db.insert("milk", data)

    @expose
    def save_cow_milk(self, number: str, day: str, liters) -> bool:
        parsed = L.parse_date(day)
        if parsed is None:
            raise ValueError("Date invalide.")
        value = _num(liters, "Litres")
        if value < 0 or value > 100:
            raise ValueError("Litres : valeur attendue entre 0 et 100.")
        self.db.set_cow_milk(number, parsed.isoformat(), value)
        return True

    # ------------------------------------------------------- reproduction
    @expose
    def repro(self) -> dict:
        cfg, cows, heifers, calves = self._herd()
        raw_cows, raw_heifers = self._enriched_cows_heifers()
        stats = L.herd_stats(raw_cows, self.db.rows("calves"), raw_heifers, self.today, cfg)
        pipeline = {"open": [], "heat": [], "inseminated": [], "pregnant": [], "dry": []}
        for c in cows:
            pipeline[c["phase"]].append(c)
        for key in pipeline:
            pipeline[key].sort(key=lambda r: (r["days_to_calving"] is None, r["days_to_calving"] or 0, r["number"]))
        calendar = L.upcoming_calvings(raw_cows, raw_heifers, self.today, cfg, 9)
        due = sorted((r for r in cows + heifers if r.get("exp_calving")), key=lambda r: r["exp_calving"])
        recent = [self._event_line(e) for e in reversed(self.db.all_events()) if e["event_type"] in REPRO_LABELS][:25]
        return {"pipeline": pipeline, "calendar": calendar, "due": due[:30], "recent": recent,
                "kpis": {k: stats[k] for k in ("avg_ivc1", "avg_vi1", "avg_vif", "avg_ivv")},
                "alerts": {k: stats[k] for k in ("alert_ia", "alert_ia_repeat", "alert_dg", "alert_dry", "alert_calving", "alert_heifer_dg", "alert_heifer_ia_repeat")},
                "heifers": heifers}

    def _event_line(self, e: dict) -> dict:
        kind = next((k for k, t in KIND_TABLE.items() if k == e["animal_type"]), e["animal_type"])
        return {"id": e["id"], "date": e["event_date"], "type": e["event_type"],
                "label": REPRO_LABELS.get(e["event_type"]) or HEALTH_LABELS.get(e["event_type"]) or e["event_type"],
                "animal_type": kind, "animal_id": e["animal_id"],
                "number": self._animal_number(e["animal_type"], e["animal_id"]),
                "details": e.get("details"), "result": e.get("result"), "sire": e.get("sire"),
                "straw_serial": e.get("straw_serial") or e.get("sire"), "straw_type": e.get("straw_type"),
                "withdrawal_until": e.get("withdrawal_until"), "scc": e.get("somatic_cell_count")}

    @expose
    def add_repro_event(self, p: dict) -> int:
        kind, animal_id, event_type = p.get("animal_type", "cow"), int(p["animal_id"]), p.get("event_type")
        if event_type not in REPRO_LABELS:
            raise ValueError("Type d'événement de reproduction invalide.")
        if event_type == "calving":
            weight = _num(p.get("calf_weight"), "Poids du veau", allow_empty=True)
            if weight is not None and not 1 <= weight <= 100:
                raise ValueError("Le poids du veau doit être compris entre 1 et 100 kg.")
            return self.db.record_calving(animal_id, p["event_date"], (p.get("calf_number") or "").strip(),
                                          p.get("calf_sex") or None, weight, p.get("calving_ease") or None,
                                          p.get("details") or None, animal_type=kind)
        eid = self.db.add_event(kind, animal_id, event_type, p["event_date"], p.get("details") or None,
                                sire=p.get("sire") or None, inseminator=p.get("inseminator") or None,
                                result=p.get("result") or None,
                                straw_serial=p.get("straw_serial") or None,
                                straw_type=p.get("straw_type") or None)
        if event_type == "insemination" and kind in {"cow", "heifer"}:
            self.db.sync_animal_insemination_slots(kind, animal_id)
        return eid

