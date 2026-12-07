'''Lecture seule du contexte d'élevage pour le moteur d'analyse santé.

Extrait de ``health_analysis.py`` (comportement inchangé) : résolution de
l'animal / enclos / espèce, historique récent et stock d'entrepôt, consommé
par ``analyze_animal_health``.
'''
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any

from ._common import _find_cow_row

_SPECIES_NAMES: dict[str, dict[str, str]] = {
    "cows": {"en": "Cattle / Cow", "fr": "Bovins / Vache", "ar": "الأبقار"},
    "sheep": {"en": "Sheep", "fr": "Ovins / Mouton", "ar": "الأغنام"},
    "chicken": {"en": "Chicken / Poultry", "fr": "Poulet / Volaille", "ar": "الدجاج / الدواجن"},
    "camels": {"en": "Camel", "fr": "Chameau / Dromadaire", "ar": "الإبل / الجمل"},
    "turkey": {"en": "Turkey", "fr": "Dinde", "ar": "الديك الرومي"},
    "pigeons": {"en": "Pigeon", "fr": "Pigeon", "ar": "الحمام"},
    "fish": {"en": "Fish / Aquaculture", "fr": "Poisson / Pisciculture", "ar": "الأسماك"},
}


def _loc(lang: str, ar: str, fr: str, en: str) -> str:
    if lang == "ar":
        return ar
    if lang == "fr":
        return fr
    return en

def _safe_rows(db: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if db is None:
        return []
    try:
        cur = db.con.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    except sqlite3.Error:
        return []

def _safe_one(db: Any, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    rows = _safe_rows(db, sql, params)
    return rows[0] if rows else None

def _calc_age_str(birth_iso: str | None, today: date, lang: str) -> str:
    if not birth_iso:
        return "—"
    try:
        b = date.fromisoformat(str(birth_iso)[:10])
    except ValueError:
        return "—"
    days = max(0, (today - b).days)
    if days < 60:
        return _loc(lang, f"{days} يوم", f"{days} j", f"{days} d")
    months = days // 30
    if months < 24:
        return _loc(lang, f"{months} شهر", f"{months} mois", f"{months} mo")
    years = round(days / 365.25, 1)
    return _loc(lang, f"{years} سنة", f"{years} ans", f"{years} yr")

def _lookup_farm_context(
    db: Any,
    species: str,
    entities: dict[str, Any],
    today: date,
    lang: str,
) -> dict[str, Any]:
    """Strictly read-only query of animal, history, recent context, and warehouse stock."""
    today_iso = today.isoformat()
    since_14 = (today - timedelta(days=14)).isoformat()
    since_7 = (today - timedelta(days=7)).isoformat()
    since_21 = (today - timedelta(days=21)).isoformat()

    tag = str(entities.get("animal_tag") or entities.get("cow_id") or "").strip() or None
    pen_code = str(entities.get("pen_code") or "").strip() or None
    habitat_raw = str(entities.get("habitat_name") or "").strip() or None

    animal_record: dict[str, Any] | None = None
    pen_record: dict[str, Any] | None = None
    cattle_kind: str | None = None
    cattle_id: int | None = None
    species_animal_id: int | None = None
    resolved_species = species

    if db is not None:
        # 1. Try resolving pen/pond if specified
        if pen_code or habitat_raw:
            pen_record = _safe_one(
                db,
                "SELECT * FROM pens WHERE LOWER(code)=LOWER(?) OR LOWER(name)=LOWER(?) "
                "OR LOWER(name) LIKE LOWER(?) LIMIT 1",
                (pen_code or "", pen_code or habitat_raw or "", f"%{pen_code or habitat_raw or ''}%"),
            )

        # 2. Try cattle lookup when species is cows (or tag matches cattle directly)
        if species == "cows" or (tag and not entities.get("species")):
            cow_raw = _find_cow_row(db, tag) if tag else None
            if cow_raw is not None:
                cow = dict(cow_raw)
                cattle_kind = "cow"
                cattle_id = int(cow["id"])
                resolved_species = "cows"
                uni = _safe_one(
                    db,
                    "SELECT id, birth_date, sex, current_category_code, current_pen_id "
                    "FROM animals WHERE LOWER(number)=LOWER(?)",
                    (cow["number"],),
                )
                wt = _safe_one(
                    db,
                    "SELECT weight, day FROM weights WHERE animal_type='cow' AND animal_id=? ORDER BY day DESC LIMIT 1",
                    (cattle_id,),
                )
                if uni and uni.get("current_pen_id") and pen_record is None:
                    pen_record = _safe_one(db, "SELECT * FROM pens WHERE id=?", (uni["current_pen_id"],))
                animal_record = {
                    "kind": "cow",
                    "id": cattle_id,
                    "tag": str(cow["number"]),
                    "species": "cows",
                    "breed": cow.get("race") or "—",
                    "sex": (uni or {}).get("sex") or "F",
                    "age": _calc_age_str((uni or {}).get("birth_date"), today, lang),
                    "weight_kg": wt.get("weight") if wt else None,
                    "lactation_no": cow.get("lactation_no"),
                    "pen_id": (pen_record or {}).get("id") or (uni or {}).get("current_pen_id"),
                    "pen_label": (pen_record or {}).get("name") or (pen_record or {}).get("code"),
                }
            elif tag:
                for tbl, knd in (("heifers", "heifer"), ("calves", "calf")):
                    row = _safe_one(db, f"SELECT * FROM {tbl} WHERE LOWER(number)=LOWER(?)", (tag,))
                    if row is not None:
                        cattle_kind = knd
                        cattle_id = int(row["id"])
                        resolved_species = "cows"
                        uni = _safe_one(
                            db,
                            "SELECT id, birth_date, sex, current_pen_id FROM animals WHERE LOWER(number)=LOWER(?)",
                            (row["number"],),
                        )
                        wt = _safe_one(
                            db,
                            "SELECT weight, day FROM weights WHERE animal_type=? AND animal_id=? ORDER BY day DESC LIMIT 1",
                            (knd, cattle_id),
                        )
                        if uni and uni.get("current_pen_id") and pen_record is None:
                            pen_record = _safe_one(db, "SELECT * FROM pens WHERE id=?", (uni["current_pen_id"],))
                        animal_record = {
                            "kind": knd,
                            "id": cattle_id,
                            "tag": str(row["number"]),
                            "species": "cows",
                            "breed": "—",
                            "sex": row.get("sex") or (uni or {}).get("sex") or ("F" if knd == "heifer" else "—"),
                            "age": _calc_age_str(row.get("birth") or (uni or {}).get("birth_date"), today, lang),
                            "weight_kg": wt.get("weight") if wt else None,
                            "pen_id": (pen_record or {}).get("id") or (uni or {}).get("current_pen_id"),
                            "pen_label": (pen_record or {}).get("name") or (pen_record or {}).get("code"),
                        }
                        break

        # 3. Try multi-species lookup in species_animals
        if animal_record is None:
            sa_row = None
            if tag:
                if entities.get("species"):
                    sa_row = _safe_one(
                        db,
                        "SELECT sa.*, p.code AS pen_code, p.name AS pen_name "
                        "FROM species_animals sa LEFT JOIN pens p ON p.id=sa.pen_id "
                        "WHERE sa.animal_type_code=? AND LOWER(sa.tag_or_batch)=LOWER(?) LIMIT 1",
                        (species, tag),
                    )
                else:
                    sa_row = _safe_one(
                        db,
                        "SELECT sa.*, p.code AS pen_code, p.name AS pen_name "
                        "FROM species_animals sa LEFT JOIN pens p ON p.id=sa.pen_id "
                        "WHERE LOWER(sa.tag_or_batch)=LOWER(?) LIMIT 1",
                        (tag,),
                    )
            elif pen_record is not None:
                sa_row = _safe_one(
                    db,
                    "SELECT sa.*, p.code AS pen_code, p.name AS pen_name "
                    "FROM species_animals sa LEFT JOIN pens p ON p.id=sa.pen_id "
                    "WHERE sa.pen_id=? AND sa.status='active' "
                    "ORDER BY CASE WHEN sa.animal_type_code=? THEN 0 ELSE 1 END, sa.id LIMIT 1",
                    (pen_record["id"], species),
                )
            elif species != "cows":
                sa_row = _safe_one(
                    db,
                    "SELECT sa.*, p.code AS pen_code, p.name AS pen_name "
                    "FROM species_animals sa LEFT JOIN pens p ON p.id=sa.pen_id "
                    "WHERE sa.animal_type_code=? AND sa.status='active' ORDER BY sa.id LIMIT 1",
                    (species,),
                )

            if sa_row is not None:
                species_animal_id = int(sa_row["id"])
                resolved_species = str(sa_row.get("animal_type_code") or species)
                if pen_record is None and sa_row.get("pen_id"):
                    pen_record = _safe_one(db, "SELECT * FROM pens WHERE id=?", (sa_row["pen_id"],))
                animal_record = {
                    "kind": "species_animal",
                    "id": species_animal_id,
                    "tag": str(sa_row.get("tag_or_batch") or sa_row.get("name") or tag or "—"),
                    "species": resolved_species,
                    "breed": sa_row.get("breed") or "—",
                    "sex": sa_row.get("sex") or "—",
                    "age": _calc_age_str(sa_row.get("birth_or_stock_date"), today, lang),
                    "weight_kg": sa_row.get("avg_weight_kg"),
                    "count": sa_row.get("count") or 1,
                    "pen_id": sa_row.get("pen_id") or (pen_record or {}).get("id"),
                    "pen_label": sa_row.get("pen_name") or sa_row.get("pen_code") or (pen_record or {}).get("name") or (pen_record or {}).get("code"),
                }

        # Fallback pen from species default if none resolved yet
        if pen_record is None and resolved_species != "cows":
            pen_record = _safe_one(
                db,
                "SELECT * FROM pens WHERE animal_type_code=? ORDER BY id LIMIT 1",
                (resolved_species,),
            )

        # 4. Medical History, Vaccinations, and Active Withdrawals
        medical_events: list[dict[str, Any]] = []
        vaccinations: list[dict[str, Any]] = []
        active_withdrawals: list[dict[str, Any]] = []
        recent_pen_events: list[dict[str, Any]] = []
        pen_occupancy = 0

        if resolved_species == "cows" and cattle_id is not None and cattle_kind is not None:
            evs = _safe_rows(
                db,
                "SELECT event_type, event_date, details, withdrawal_until, somatic_cell_count "
                "FROM events WHERE animal_type=? AND animal_id=? "
                "AND event_type IN ('disease','treatment','vet_visit','vaccination','mastitis','somatic_cell_count') "
                "ORDER BY event_date DESC, id DESC LIMIT 12",
                (cattle_kind, cattle_id),
            )
            for ev in evs:
                if ev["event_type"] == "vaccination":
                    vaccinations.append(ev)
                else:
                    medical_events.append(ev)
                if ev.get("withdrawal_until") and str(ev["event_date"]) <= today_iso <= str(ev["withdrawal_until"]):
                    active_withdrawals.append(ev)
        elif resolved_species != "cows":
            params: list[Any] = [resolved_species]
            cond = "animal_type_code=?"
            if species_animal_id is not None:
                cond += " AND (animal_ref_id=? OR animal_ref_id IS NULL)"
                params.append(species_animal_id)
            elif pen_record is not None:
                cond += " AND (pen_id=? OR pen_id IS NULL)"
                params.append(pen_record["id"])
            s_logs = _safe_rows(
                db,
                f"SELECT event_type, event_date, title, treatment, withdrawal_until, vet_name, notes "
                f"FROM species_health_logs WHERE {cond} ORDER BY event_date DESC, id DESC LIMIT 12",
                tuple(params),
            )
            for ev in s_logs:
                et = str(ev.get("event_type") or "").lower()
                if "vaccin" in et or "vaccin" in str(ev.get("title") or "").lower():
                    vaccinations.append(ev)
                else:
                    medical_events.append(ev)
                if ev.get("withdrawal_until") and str(ev["event_date"]) <= today_iso <= str(ev["withdrawal_until"]):
                    active_withdrawals.append(ev)
        else:
            # General cattle query without specific tag
            evs = _safe_rows(
                db,
                "SELECT e.event_type, e.event_date, e.details, e.withdrawal_until, e.somatic_cell_count, "
                "COALESCE((SELECT number FROM cows WHERE id=e.animal_id), '') AS cow_number "
                "FROM events e WHERE e.event_type IN ('disease','treatment','vet_visit','vaccination','mastitis','somatic_cell_count') "
                "ORDER BY e.event_date DESC, e.id DESC LIMIT 12",
            )
            for ev in evs:
                if ev["event_type"] == "vaccination":
                    vaccinations.append(ev)
                else:
                    medical_events.append(ev)
                if ev.get("withdrawal_until") and str(ev["event_date"]) <= today_iso <= str(ev["withdrawal_until"]):
                    active_withdrawals.append(ev)

        campaigns = _safe_rows(
            db,
            "SELECT title, campaign_type, campaign_date, details FROM health_campaigns ORDER BY campaign_date DESC LIMIT 5",
        )

        # 5. Enclosure / Pen / Pond Outbreak Check
        if pen_record is not None:
            pid = pen_record["id"]
            if resolved_species == "cows":
                recent_pen_events = _safe_rows(
                    db,
                    "SELECT e.event_type, e.event_date, e.details, a.number AS animal_tag "
                    "FROM events e "
                    "JOIN cows c ON e.animal_type='cow' AND c.id=e.animal_id "
                    "JOIN animals a ON LOWER(a.number)=LOWER(c.number) "
                    "WHERE a.current_pen_id=? AND e.event_date >= ? "
                    "AND e.event_type IN ('disease','treatment','mastitis','vet_visit') "
                    "ORDER BY e.event_date DESC LIMIT 10",
                    (pid, since_14),
                )
                occ = _safe_one(db, "SELECT COUNT(*) AS n FROM animals WHERE current_pen_id=?", (pid,))
                pen_occupancy = int((occ or {}).get("n") or 0)
            else:
                recent_pen_events = _safe_rows(
                    db,
                    "SELECT event_type, event_date, title AS details, treatment "
                    "FROM species_health_logs WHERE pen_id=? AND event_date >= ? ORDER BY event_date DESC LIMIT 10",
                    (pid, since_14),
                )
                occ = _safe_one(
                    db,
                    "SELECT COALESCE(SUM(count),0) AS n FROM species_animals WHERE pen_id=? AND status='active'",
                    (pid,),
                )
                pen_occupancy = int((occ or {}).get("n") or 0)
        elif resolved_species != "cows":
            recent_pen_events = _safe_rows(
                db,
                "SELECT event_type, event_date, title AS details, treatment "
                "FROM species_health_logs WHERE animal_type_code=? AND event_date >= ? ORDER BY event_date DESC LIMIT 10",
                (resolved_species, since_14),
            )
            occ = _safe_one(
                db,
                "SELECT COALESCE(SUM(count),0) AS n FROM species_animals WHERE animal_type_code=? AND status='active'",
                (resolved_species,),
            )
            pen_occupancy = int((occ or {}).get("n") or 0)
        else:
            recent_pen_events = _safe_rows(
                db,
                "SELECT event_type, event_date, details FROM events WHERE event_date >= ? "
                "AND event_type IN ('disease','treatment','mastitis') ORDER BY event_date DESC LIMIT 10",
                (since_14,),
            )
            occ = _safe_one(db, "SELECT COUNT(*) AS n FROM cows")
            pen_occupancy = int((occ or {}).get("n") or 0)

        # 6. Recent Production & Feed / Nutrition Context
        prod_drop_pct: float | None = None
        latest_scc: float | None = None
        prod_summary = ""
        if resolved_species == "cows":
            if animal_record and animal_record.get("kind") == "cow":
                m_cur = _safe_one(
                    db,
                    "SELECT AVG(liters) AS avg_l, MAX(somatic_cell_count) AS max_scc "
                    "FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) AND day >= ?",
                    (animal_record["tag"], since_7),
                )
                m_prv = _safe_one(
                    db,
                    "SELECT AVG(liters) AS avg_l FROM cow_milk "
                    "WHERE LOWER(cow_number)=LOWER(?) AND day >= ? AND day < ?",
                    (animal_record["tag"], since_21, since_7),
                )
                if m_cur and m_cur.get("max_scc"):
                    latest_scc = float(m_cur["max_scc"])
                if not latest_scc:
                    for ev in medical_events:
                        if ev.get("somatic_cell_count"):
                            latest_scc = float(ev["somatic_cell_count"])
                            break
                if m_cur and m_prv and m_cur.get("avg_l") and m_prv.get("avg_l") and float(m_prv["avg_l"]) > 0:
                    cur_v, prv_v = float(m_cur["avg_l"]), float(m_prv["avg_l"])
                    prod_drop_pct = round(((cur_v - prv_v) / prv_v) * 100.0, 1)
                    prod_summary = f"{cur_v:.1f} L/d vs {prv_v:.1f} L/d ({prod_drop_pct:+.1f}%)"
            else:
                m_cur = _safe_one(
                    db,
                    "SELECT AVG(delivered / CASE WHEN lactating>0 THEN lactating ELSE 1 END) AS avg_l "
                    "FROM milk WHERE day >= ?",
                    (since_7,),
                )
                m_prv = _safe_one(
                    db,
                    "SELECT AVG(delivered / CASE WHEN lactating>0 THEN lactating ELSE 1 END) AS avg_l "
                    "FROM milk WHERE day >= ? AND day < ?",
                    (since_21, since_7),
                )
                if m_cur and m_prv and m_cur.get("avg_l") and m_prv.get("avg_l") and float(m_prv["avg_l"]) > 0:
                    cur_v, prv_v = float(m_cur["avg_l"]), float(m_prv["avg_l"])
                    prod_drop_pct = round(((cur_v - prv_v) / prv_v) * 100.0, 1)
                    prod_summary = f"{cur_v:.1f} L/cow vs {prv_v:.1f} L/cow ({prod_drop_pct:+.1f}%)"
        else:
            p_cur = _safe_one(
                db,
                "SELECT AVG(quantity) AS avg_q, MAX(unit) AS unit FROM species_production_logs "
                "WHERE animal_type_code=? AND log_date >= ?",
                (resolved_species, since_7),
            )
            p_prv = _safe_one(
                db,
                "SELECT AVG(quantity) AS avg_q FROM species_production_logs "
                "WHERE animal_type_code=? AND log_date >= ? AND log_date < ?",
                (resolved_species, since_21, since_7),
            )
            if p_cur and p_prv and p_cur.get("avg_q") and p_prv.get("avg_q") and float(p_prv["avg_q"]) > 0:
                cur_v, prv_v = float(p_cur["avg_q"]), float(p_prv["avg_q"])
                unit = str(p_cur.get("unit") or "")
                prod_drop_pct = round(((cur_v - prv_v) / prv_v) * 100.0, 1)
                prod_summary = f"{cur_v:.1f} {unit} vs {prv_v:.1f} {unit} ({prod_drop_pct:+.1f}%)"

        recent_feeds = _safe_rows(
            db,
            "SELECT log_date, feed_name, quantity, unit, notes FROM species_nutrition_logs "
            "WHERE animal_type_code=? AND log_date >= ? ORDER BY log_date DESC LIMIT 5",
            (resolved_species, since_14),
        )
        if not recent_feeds and resolved_species == "cows":
            recent_feeds = _safe_rows(
                db,
                "SELECT date AS log_date, group_name AS feed_name, notes FROM rations "
                "WHERE date >= ? ORDER BY date DESC LIMIT 4",
                (since_14,),
            )

        # 7. Warehouse Veterinary Medications & Supplements Stock
        warehouse_meds = _safe_rows(
            db,
            "SELECT id, name, category, animal_type_code, quantity, unit, expiry_date, location "
            "FROM warehouse_items WHERE category IN ('medicine','supplement') AND quantity > 0 "
            "ORDER BY CASE WHEN animal_type_code=? THEN 0 WHEN animal_type_code IS NULL OR animal_type_code='' THEN 1 ELSE 2 END, "
            "CASE WHEN category='medicine' THEN 0 ELSE 1 END, quantity DESC LIMIT 8",
            (resolved_species,),
        )
    else:
        medical_events = []
        vaccinations = []
        active_withdrawals = []
        campaigns = []
        recent_pen_events = []
        pen_occupancy = 0
        prod_drop_pct = None
        latest_scc = None
        prod_summary = ""
        recent_feeds = []
        warehouse_meds = []

    return {
        "species": resolved_species,
        "species_label": _SPECIES_NAMES.get(resolved_species, _SPECIES_NAMES["cows"]).get(lang, resolved_species),
        "tag": (animal_record or {}).get("tag") or tag,
        "animal_record": animal_record,
        "pen_record": pen_record,
        "pen_occupancy": pen_occupancy,
        "medical_events": medical_events,
        "vaccinations": vaccinations,
        "active_withdrawals": active_withdrawals,
        "campaigns": campaigns,
        "recent_pen_events": recent_pen_events,
        "prod_drop_pct": prod_drop_pct,
        "latest_scc": latest_scc,
        "prod_summary": prod_summary,
        "recent_feeds": recent_feeds,
        "warehouse_meds": warehouse_meds,
    }

