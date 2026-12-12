"""Règles de ration par phase : stockage, moteur de ration et endpoints.

Vérifie que le calcul de l'application suit les règles que l'utilisateur modifie
ou ajoute (inra_requirements.phase_rules), avec conflits structurés et journalisation
(section 5 du plan d'implémentation).
"""
from __future__ import annotations

import copy
import json
import pathlib
import tempfile

import pytest

from backend.core.db import DB
from backend.core.logic import DEFAULT_SETTINGS, optimize_ration
from services import nutrition
from services.ration_planner import DEFAULT_PHASE_RULES, phase_for_group, phase_rules_for
from backend.api import FarmApi


def _api(folder: str):
    db = DB(pathlib.Path(folder) / "herd.db")
    db.ensure_default_cow_groups()
    # frontend="test" : sans le thread heartbeat, qui garde un handle SQLite
    # ouvert et casse le nettoyage TemporaryDirectory sous Windows (WinError 32).
    return db, FarmApi(db, frontend="test")


# --------------------------------------------------------------------------- stockage
def test_set_inra_requirement_upserts_and_survives_reseed():
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "herd.db"
        db = DB(path)
        modified = copy.deepcopy(DEFAULT_PHASE_RULES)
        modified["days"]["peak_max"] = 80
        modified["phases"]["1"]["pdin_ufl"] = [110.0, 140.0]
        db.set_inra_requirement("phase_rules", modified)
        db.con.close()

        db2 = DB(path)  # le re-seed (INSERT OR IGNORE) ne doit pas écraser
        assert db2.inra_requirements()["phase_rules"]["phases"]["1"]["pdin_ufl"] == [110.0, 140.0]
        assert db2.inra_requirements()["phase_rules"]["days"]["peak_max"] == 80

        db2.set_inra_requirement("phase_rules", DEFAULT_PHASE_RULES)
        assert db2.inra_requirements()["phase_rules"]["phases"]["1"]["pdin_ufl"] == [115.0, 145.0]
        db2.con.close()


def test_save_ration_logs_phase_conflicts():
    with tempfile.TemporaryDirectory() as folder:
        db, _api_obj = _api(folder)
        try:
            db.sync_fodder_feeds_to_ration()
            feed = next(row for row in db.rows("feeds") if row.get("fodder_idx") == 10)
            conflicts = [{
                "key": "hay_pct", "label": "Foin", "unit": "% de la MS",
                "required": {"min": 14.0, "max": 18.0}, "achieved": 0.0,
                "reason": "meilleure valeur atteignable avec les aliments en stock",
            }]
            db.save_ration("Vaches", [{"id": feed["id"], "kg_brut": 5.0}],
                           "2026-11-24", None, None, conflicts)
            row = db.con.execute("SELECT phase_conflicts FROM rations ORDER BY id DESC LIMIT 1").fetchone()
            assert json.loads(row["phase_conflicts"]) == conflicts

            # sans conflits : colonne vide
            db.save_ration("Vaches", [{"id": feed["id"], "kg_brut": 5.0}], "2026-11-25")
            row = db.con.execute("SELECT phase_conflicts FROM rations ORDER BY id DESC LIMIT 1").fetchone()
            assert row["phase_conflicts"] is None
        finally:
            db.con.close()


# --------------------------------------------------------------------------- moteur (logic)
def _feeds(phase, ratio_shift=0.0):
    """Trois aliments (concentré/foin/fourrage) calés sur les cibles de la phase.

    Chaque kg MS apporte ``ufl`` (UFL/kg MS) et ``pdin`` (ratio × ufl), donc la
    ration complète atteint le ratio et la concentration de la phase ; seuls les
    parts de MS et les coûts varient.
    """
    rules = phase_rules_for(phase)
    ufl = float(rules["ufl_per_kg_dm"])
    pdin = float(rules["pdin_ufl"][0]) * ufl
    pdie = float(rules["pdin_ufl"][0]) * 0.9 * ufl
    specs = [
        {"id": 1, "name": "Concentré", "category": "concentrate", "ms": 85.0, "cb": 18.0, "price": 1.0},
        {"id": 2, "name": "Foin", "category": "hay", "ms": 90.0, "cb": 28.0, "price": 0.5},
        {"id": 3, "name": "Ensilage", "category": "forage", "ms": 35.0, "cb": 35.0, "price": 0.2},
    ]
    out = []
    for i, spec in enumerate(specs):
        out.append({
            **spec,
            "ufl": ufl + ratio_shift * i,
            "pdin": pdin + (ratio_shift * i) * float(rules["pdin_ufl"][0]),
            "pdie": pdie,
            "p": 100.0,
            "ca": 20.0,
            "stock_units": 100.0,
        })
    return out


def _phase_rules(phase, **overrides):
    rules = copy.deepcopy(phase_rules_for(phase))
    rules["ufl_per_kg_dm_tolerance"] = 0.05
    rules.update(overrides)
    return rules


def test_optimize_ration_honors_phase_rules_when_feasible():
    group = {"weight": 650, "milk_target": 15}
    result = optimize_ration(_feeds(1), DEFAULT_SETTINGS, group,
                             phase_rules=_phase_rules(1))
    assert result["status"] == "optimal", result.get("message")
    assert result["phase_targets"]["pdin_ufl"] == [115.0, 145.0]
    assert result["phase_targets"]["concentrate_pct"] == [58.0, 62.0]
    checks = {c["key"]: c for c in result["phase_checks"]}
    assert set(checks) == {"concentrate_pct", "hay_pct", "pdin_ufl", "ufl_per_kg_dm"}
    for check in checks.values():
        assert check["ok"], check
        lo, hi = check["required"]["min"], check["required"]["max"]
        assert lo - 1e-6 <= check["achieved"] <= hi + 1e-6


def test_optimize_ration_phase_conflict_is_structured_with_proposal():
    group = {"weight": 650, "milk_target": 15}
    # aucun aliment « foin » en stock : la phase 1 exige 14–18 % de foin
    feeds = [f for f in _feeds(1) if f["category"] != "hay"]
    result = optimize_ration(feeds, DEFAULT_SETTINGS, group,
                             phase_rules=_phase_rules(1))
    assert result["status"] == "infeasible"
    keys = {c["key"] for c in result["phase_conflicts"]}
    assert "hay_pct" in keys
    for conflict in result["phase_conflicts"]:
        assert conflict["required"]["min"] is not None and conflict["reason"]
        assert conflict["key"] in ("concentrate_pct", "hay_pct", "pdin_ufl", "ufl_per_kg_dm")
    proposal = result["phase_proposal"]
    assert proposal["hay_pct"] == 0.0
    assert set(proposal) >= {"concentrate_pct", "hay_pct", "remainder_pct",
                             "pdin_ufl", "ufl_per_kg_dm", "ufl_per_kg_dm_tolerance"}
    # la ration de repli satisfait au moins les contraintes de base
    assert result["total_ms"] > 0


def test_optimize_ration_without_phase_rules_is_unchanged():
    group = {"weight": 650, "milk_target": 15}
    result = optimize_ration(_feeds(1), DEFAULT_SETTINGS, group)
    assert result["status"] == "optimal"
    for key in ("phase_targets", "phase_checks", "phase_conflicts", "phase_proposal"):
        assert key not in result


# --------------------------------------------------------------------------- service (nutrition)
def test_ration_report_uses_user_modified_phase_rules():
    group = {"physio_state": "early_lactation", "weight": 650, "milk_target": 15}
    # L'utilisateur resserre la phase 1 : PDIN/UFL [100, 110] — les aliments
    # (ratio 115) ne peuvent plus satisfaire la règle : preuve que la règle
    # modifiée circule dans le calcul de l'application.
    reference = {"phase_rules": {"phases": {"1": {"pdin_ufl": [100.0, 110.0]}}}}
    report = nutrition.ration_report(_feeds(1), group, cfg=DEFAULT_SETTINGS,
                                     reference=reference)
    assert report["phase"] == 1
    assert report["phase_state"] == "early_lactation"
    assert report["phase_targets"]["pdin_ufl"] == [100.0, 110.0]
    assert report["status"] == "infeasible"
    assert any(c["key"] == "pdin_ufl" for c in report.get("phase_conflicts", []))

    # règle d'origine : pas de conflit, phase contrôlée
    report_ok = nutrition.ration_report(_feeds(1), group, cfg=DEFAULT_SETTINGS,
                                        reference=None)
    assert report_ok["phase"] == 1
    assert report_ok["phase_targets"]["pdin_ufl"] == [115.0, 145.0]
    assert all(c["ok"] for c in report_ok["phase_checks"])


def test_ration_report_group_without_state_has_no_phase():
    group = {"weight": 650, "milk_target": 15}
    report = nutrition.ration_report(_feeds(1), group, cfg=DEFAULT_SETTINGS,
                                     reference=None)
    assert "phase" not in report or report.get("phase") is None


# --------------------------------------------------------------------------- résolution de phase
def test_phase_for_group_override_state_and_none():
    assert phase_for_group({"physio_state": "mid_lactation"}) == 2
    assert phase_for_group({"physio_state": "dry_period"}) == 4
    assert phase_for_group({"physio_state": "weaned_calf"}) is None
    assert phase_for_group(None) is None

    # règle personnalisée ajoutée dans Paramètres (phase 5)
    rules = {"phase_rules": {"phases": {"5": {"pdin_ufl": [70.0, 120.0],
                                             "ufl_per_kg_dm": 0.45,
                                             "concentrate_pct": 30, "hay_pct": 30}}}}
    assert phase_for_group({"physio_state": "mid_lactation", "phase_override": "5"},
                           rules) == 5
    # une phase inexistante retombe sur l'attribution automatique
    assert phase_for_group({"physio_state": "mid_lactation", "phase_override": "9"},
                           rules) == 2


# --------------------------------------------------------------------------- endpoints
def _core_phases(current):
    """Phases 1–4 prêtes à envoyer (issues des règles courantes), complétées si besoin."""
    out = {}
    for key in ("1", "2", "3", "4"):
        base = current["phases"].get(key) or DEFAULT_PHASE_RULES["phases"][key]
        out[key] = {
            "pdin_ufl": list(base["pdin_ufl"]),
            "ufl_per_kg_dm": base["ufl_per_kg_dm"],
            "concentrate_pct": base["concentrate_pct"],
            "hay_pct": base["hay_pct"],
        }
    return out


def test_api_ration_rules_roundtrip_add_and_remove():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            current = api.ration_rules()["rules"]
            assert current["phases"]["1"]["pdin_ufl"] == [115.0, 145.0]

            payload = {
                "days": {"peak_max": 80},
                "ufl_per_kg_dm_tolerance": 0.08,
                "phases": _core_phases(current),
            }
            payload["phases"]["5"] = {"pdin_ufl": [70.0, 120.0], "ufl_per_kg_dm": 0.45,
                                      "concentrate_pct": 30, "hay_pct": 30}
            saved = api.save_ration_rules(payload)
            assert saved["rules"]["days"]["peak_max"] == 80
            assert saved["rules"]["ufl_per_kg_dm_tolerance"] == 0.08
            assert saved["rules"]["phases"]["5"]["pdin_ufl"] == [70.0, 120.0]
            assert saved["rules"]["phases"]["5"]["remainder_pct"] == 40.0
            # reste d'un core inchangé (phases 2–4 non soumises)
            assert saved["rules"]["phases"]["2"]["ufl_per_kg_dm"] == 0.60

            # le choix est réellement stocké
            db2 = DB(pathlib.Path(folder) / "herd.db")
            assert db2.inra_requirements()["phase_rules"]["phases"]["5"]["ufl_per_kg_dm"] == 0.45
            db2.con.close()

            # supprimer la phase 5 = ne plus l'envoyer
            payload2 = {"phases": _core_phases(saved["rules"])}
            saved2 = api.save_ration_rules(payload2)
            assert "5" not in saved2["rules"]["phases"]
        finally:
            db.con.close()


def test_api_save_ration_rules_rejects_invalid_payloads():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            current = api.ration_rules()["rules"]
            good = _core_phases(current)

            bad = copy.deepcopy(good)
            bad["1"]["pdin_ufl"] = [150.0, 100.0]
            with pytest.raises(ValueError, match="PDIN/UFL"):
                api.save_ration_rules({"phases": bad})

            bad = copy.deepcopy(good)
            bad["1"]["pdin_ufl"] = ["a", 140]
            with pytest.raises(ValueError, match="numériques"):
                api.save_ration_rules({"phases": bad})

            bad = copy.deepcopy(good)
            bad["1"]["concentrate_pct"] = 70
            bad["1"]["hay_pct"] = 40
            with pytest.raises(ValueError, match="parts"):
                api.save_ration_rules({"phases": bad})

            bad = copy.deepcopy(good)
            bad.pop("2")
            with pytest.raises(ValueError, match="obligatoire"):
                api.save_ration_rules({"phases": bad})

            with pytest.raises(ValueError, match="Tolérance"):
                api.save_ration_rules({"phases": good, "ufl_per_kg_dm_tolerance": 0.9})

            with pytest.raises(ValueError, match="positif"):
                api.save_ration_rules({"days": {"peak_max": 0}, "phases": good})
        finally:
            db.con.close()


def test_api_reset_ration_rules_restores_defaults():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            current = api.ration_rules()["rules"]
            payload = {"days": {"peak_max": 80}, "phases": _core_phases(current)}
            api.save_ration_rules(payload)
            assert api.ration_rules()["rules"]["days"]["peak_max"] == 80

            api.reset_ration_rules()
            rules = api.ration_rules()["rules"]
            assert rules["days"]["peak_max"] == 90
            assert rules["ufl_per_kg_dm_tolerance"] == 0.05
            assert rules["phases"] == DEFAULT_PHASE_RULES["phases"]
        finally:
            db.con.close()
