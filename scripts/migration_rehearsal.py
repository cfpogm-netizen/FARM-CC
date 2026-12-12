"""Répétition de migration (phase 9) : copie de la base de production, ouverture
avec DB() (les migrations s'exécutent automatiquement), vérification que les
lignes existantes ne sont pas altérées, puis backup. Exécution hors-ligne, sans GUI."""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.core.db import DB

_APP_DB = Path(__file__).resolve().parent.parent / "Data" / "troupeau.db"
PROD = _APP_DB if _APP_DB.exists() else Path.home() / ".gestion_troupeau" / "troupeau.db"


def _counts(db):
    out = {}
    for table in ("animals", "cows", "heifers", "calves", "events", "cow_milk",
                  "pens", "weights", "repro_events", "feeds", "rations", "milk_records",
                  "costs", "alerts", "reports", "notifications",
                  "effectif_monthly", "expected_births"):
        try:
            out[table] = db.con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except Exception:
            out[table] = None
    return out


def main():
    workdir = Path(tempfile.mkdtemp(prefix="migration_rehearsal_"))
    copy = workdir / "troupeau_rehearsal.db"
    shutil.copy2(PROD, copy)
    before = _counts(DB(copy))

    # réouverture : les migrations v2 s'exécutent, les données ne doivent pas bouger
    db = DB(copy)
    after = _counts(db)
    drift = {k: (v, after[k]) for k, v in before.items() if v != after[k]}
    assert not drift, f"lignes modifiées par les migrations : {drift}"

    backup = workdir / "backup_after_migration.db"
    db.backup(backup)
    assert backup.exists() and backup.stat().st_size > 0
    check = DB(backup)
    assert _counts(check) == after
    check.con.close()
    db.con.close()

    print(json.dumps({"rows": after, "backup": str(backup), "migrations_applied": True},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
