"""Test de charge phase 9 : ~5 000 pesées et ~2 000 événements de reproduction.

Les fonctions principales doivent rester interactives. Les bornes sont volontairement
larges (le jeu de données est léger pour SQLite) : elles détectent une dérive
quadratique, pas une optimisation de micro-seconde. Les durées mesurées sont
affichées avec pytest -s et consignées dans CHANGELOG.md.
"""
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from db import DB
from services.core import gmq_per_category
from services.repro import repro_alerts
from services.reports import herd_report

N_ANIMALS = 50
WEIGHTS_PER_ANIMAL = 100          # → 5 000 pesées
EXTRA_EVENTS_PER_ANIMAL = 40      # + 1 vêlage → 2 050 événements


def _build(db):
    pens = [db.add_pen(f"P{i}", None, "COW", 100) for i in range(1, 6)]
    animal_ids = []
    for i in range(1, N_ANIMALS + 1):
        aid = db.insert("animals", {"number": f"A-{i:02d}", "birth_date": "2022-01-15", "sex": "F",
                                    "current_category_code": "COW", "current_pen_id": pens[i % 5]})
        animal_ids.append(aid)
        db.insert("repro_events", {"animal_id": aid, "event_type": "calving", "date": "2022-11-15"})
    weight_rows = []
    event_rows = []
    for n, aid in enumerate(animal_ids):
        start = date(2023, 1, 1) + timedelta(days=n)
        for d in range(WEIGHTS_PER_ANIMAL):
            weight_rows.append(("heifer", aid, (start + timedelta(days=d)).isoformat(), 60 + d / 50))
        for k in range(EXTRA_EVENTS_PER_ANIMAL):
            event_type = ("heat", "insemination", "pregnancy_check")[k % 3]
            event_rows.append((aid, event_type, (date(2023, 1, 1) + timedelta(weeks=k)).isoformat()))
    db.con.executemany(
        "INSERT INTO weights(animal_type, animal_id, day, weight) VALUES(?,?,?,?)", weight_rows)
    db.con.executemany("INSERT INTO repro_events(animal_id, event_type, date) VALUES(?,?,?)",
                       event_rows)
    db.con.commit()
    return animal_ids


def _timeit(label, fn):
    start = time.perf_counter()
    result = fn()
    elapsed = time.perf_counter() - start
    print(f"  {label}: {elapsed:.2f}s", flush=True)
    return elapsed, result


def test_performance_large_dataset():
    folder = tempfile.TemporaryDirectory()
    db = DB(Path(folder.name) / "herd.db")
    try:
        _build(db)
        assert db.con.execute("SELECT COUNT(*) FROM weights").fetchone()[0] == N_ANIMALS * WEIGHTS_PER_ANIMAL
        assert db.con.execute("SELECT COUNT(*) FROM repro_events").fetchone()[0] == \
            N_ANIMALS * (EXTRA_EVENTS_PER_ANIMAL + 1)

        # rapport de troupeau (toutes sections + période précédente)
        reference = date(2026, 11, 16)
        elapsed, report = _timeit("herd_report (mensuel)", lambda: herd_report(db, "monthly", reference))
        assert elapsed < 60
        assert report["sections"]["herd"]["head_count"] == N_ANIMALS

        # chargement des animaux prêts pour les alertes + calcul des alertes de repro
        elapsed, animals = _timeit("repro_animals()", lambda: db.repro_animals())
        assert elapsed < 30
        elapsed, alerts = _timeit("repro_alerts()", lambda: repro_alerts(animals, reference))
        assert elapsed < 30
        assert isinstance(alerts, list)

        # recalcul des catégories du troupeau entier
        elapsed, updates = _timeit("refresh_categories()",
                                   lambda: db.refresh_categories(db.repro_animals(), reference))
        assert elapsed < 30
        assert updates == []      # catégories déjà correctes → aucun changement

        # GMQ d'un animal sur l'ensemble de ses pesées
        animal_id = animals[0]["id"]
        weights = [dict(r) for r in db.con.execute(
            "SELECT day, weight, details FROM weights WHERE animal_id=? ORDER BY day,id", (animal_id,))]
        elapsed, rows = _timeit("gmq_per_category (1 animal)",
                                lambda: gmq_per_category(animals[0], weights))
        assert elapsed < 10
        assert rows, "GMQ par catégorie doit produire des lignes"
    finally:
        db.con.close()
        folder.cleanup()
