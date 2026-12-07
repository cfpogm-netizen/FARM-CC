"""SQLite veterinary Knowledge Base: init, JSON seed loader/exporter, FTS5 search,
and the ``case_history`` audit table (spec: ``diseases`` + ``case_history``).

Safety rule enforced by design: this module is the *only* writer of disease
content. The ML model (``ml_model.py``) never touches ``diseases``.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schema import DiseaseRecord, Symptom

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS diseases(
  id TEXT PRIMARY KEY,
  species TEXT NOT NULL CHECK(species IN ('cow', 'sheep', 'chicken')),
  name TEXT NOT NULL,
  definition TEXT NOT NULL DEFAULT '',
  symptoms_json TEXT NOT NULL DEFAULT '[]',
  treatment_methods TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  urgency_level TEXT NOT NULL DEFAULT 'medium'
    CHECK(urgency_level IN ('low', 'medium', 'high', 'critical_notifiable'))
);
CREATE INDEX IF NOT EXISTS idx_diseases_species ON diseases(species);

CREATE TABLE IF NOT EXISTS case_history(
  case_id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id TEXT,
  species TEXT NOT NULL,
  input_symptoms TEXT NOT NULL DEFAULT '',
  predicted_disease_id TEXT,
  confirmed_disease_id TEXT,
  is_verified INTEGER NOT NULL DEFAULT 0,
  timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_case_history_species ON case_history(species, timestamp);

CREATE TABLE IF NOT EXISTS symptom_tags(
  tag TEXT PRIMARY KEY,
  description TEXT NOT NULL DEFAULT ''
);
"""

_FTS_SQL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS diseases_fts USING fts5("
    "name, definition, treatment_methods, notes, symptoms_json,"
    "content='diseases', content_rowid='rowid')"
)


def init_db(db_path: str | Path) -> sqlite3.Connection:
    """Create (if needed) the schema and return an open connection."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    conn.execute(_FTS_SQL)
    conn.commit()
    return conn


def load_seed(db: sqlite3.Connection, seed_path: str | Path) -> int:
    """Upsert JSON seed files into SQLite; rebuild the FTS index.

    ``seed_path`` may be a single JSON file or a directory — in the directory
    case every ``*.json`` inside is loaded in sorted order. Returns the number
    of disease rows upserted.
    """
    seed_path = Path(seed_path)
    files = sorted(seed_path.glob("*.json")) if seed_path.is_dir() else [seed_path]
    count = 0
    for f in files:
        raw = json.loads(f.read_text(encoding="utf-8"))
        rows = raw.get("diseases", raw) if isinstance(raw, dict) else raw
        for r in rows:
            rec = DiseaseRecord.from_dict(r)
            upsert_disease(db, rec)
            count += 1
    _rebuild_fts(db)
    db.commit()
    return count


def upsert_disease(db: sqlite3.Connection, rec: DiseaseRecord) -> None:
    """Insert or update one disease row (id is the upsert key)."""
    db.execute(
        """
        INSERT INTO diseases(id, species, name, definition, symptoms_json,
                             treatment_methods, notes, urgency_level)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          species = excluded.species,
          name = excluded.name,
          definition = excluded.definition,
          symptoms_json = excluded.symptoms_json,
          treatment_methods = excluded.treatment_methods,
          notes = excluded.notes,
          urgency_level = excluded.urgency_level
        """,
        (rec.id, rec.species, rec.name, rec.definition,
         json.dumps([s.to_dict() for s in rec.symptoms], ensure_ascii=False),
         rec.treatment_methods, rec.notes, rec.urgency_level),
    )
    for s in rec.symptoms:
        db.execute(
            "INSERT OR IGNORE INTO symptom_tags(tag, description) VALUES(?, ?)",
            (s.tag, s.text),
        )


def _row_to_record(row: sqlite3.Row) -> DiseaseRecord:
    return DiseaseRecord(
        id=row["id"],
        species=row["species"],
        name=row["name"],
        definition=row["definition"],
        symptoms=[Symptom.from_dict(s) for s in json.loads(row["symptoms_json"])],
        treatment_methods=row["treatment_methods"],
        notes=row["notes"],
        urgency_level=row["urgency_level"],
    )


def get_disease(db: sqlite3.Connection, disease_id: str) -> DiseaseRecord | None:
    """Fetch one disease row by id, or ``None`` when it does not exist."""
    row = db.execute("SELECT * FROM diseases WHERE id = ?", (disease_id,)).fetchone()
    return _row_to_record(row) if row else None


def list_diseases(db: sqlite3.Connection, species: str | None = None) -> list[DiseaseRecord]:
    """All disease rows, optionally restricted to one species."""
    if species:
        rows = db.execute("SELECT * FROM diseases WHERE species = ? ORDER BY id", (species,))
    else:
        rows = db.execute("SELECT * FROM diseases ORDER BY species, id")
    return [_row_to_record(r) for r in rows.fetchall()]


def search_kb(
    db: sqlite3.Connection,
    query: str,
    species: str | None = None,
    limit: int = 10,
) -> list[DiseaseRecord]:
    """Full-text (FTS5) search over name/definition/treatment/notes/symptoms.

    Falls back to LIKE when FTS returns nothing (e.g. single word that is a
    stopword, or an FTS-syntax token).
    """
    q = " ".join(query.split())
    out: list[DiseaseRecord] = []
    if q:
        fts_query = " OR ".join(f'"{t}"' for t in q.lower().split())
        sql = (
            "SELECT d.* FROM diseases_fts f JOIN diseases d ON d.rowid = f.rowid"
            " WHERE diseases_fts MATCH ?"
        )
        args: list[Any] = [fts_query]
        if species:
            sql += " AND d.species = ?"
            args.append(species)
        sql += " ORDER BY rank LIMIT ?"
        args.append(limit)
        out = [_row_to_record(r) for r in db.execute(sql, args).fetchall()]
        if not out:
            like = f"%{q}%"
            sql2 = ("SELECT * FROM diseases WHERE name LIKE ? OR definition LIKE ?"
                    " OR treatment_methods LIKE ? OR notes LIKE ? OR symptoms_json LIKE ?")
            args2 = [like] * 5
            if species:
                sql2 += " AND species = ?"
                args2.append(species)
            sql2 += " LIMIT ?"
            args2.append(limit)
            out = [_row_to_record(r) for r in db.execute(sql2, args2).fetchall()]
    return out


def export_kb(db: sqlite3.Connection) -> list[dict[str, Any]]:
    """Export the whole KB as JSON-serializable dicts (review / re-import)."""
    return [rec.to_dict() for rec in list_diseases(db)]


def import_kb(db: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    """Import dicts produced by :func:`export_kb` (or ingestion output)."""
    count = 0
    for r in rows:
        upsert_disease(db, DiseaseRecord.from_dict(r))
        count += 1
    _rebuild_fts(db)
    db.commit()
    return count


def _rebuild_fts(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO diseases_fts(diseases_fts) VALUES('rebuild')")


def log_case(
    db: sqlite3.Connection,
    *,
    animal_id: str | None,
    species: str,
    input_symptoms: str,
    predicted_disease_id: str | None = None,
    confirmed_disease_id: str | None = None,
    is_verified: bool = False,
    timestamp: str | None = None,
) -> int:
    """Append one diagnosis case to ``case_history``; returns the case_id."""
    cur = db.execute(
        """
        INSERT INTO case_history(animal_id, species, input_symptoms,
                                 predicted_disease_id, confirmed_disease_id,
                                 is_verified, timestamp)
        VALUES(?, ?, ?, ?, ?, ?, ?)
        """,
        (animal_id, species, input_symptoms, predicted_disease_id,
         confirmed_disease_id, int(bool(is_verified)),
         timestamp or datetime.now(timezone.utc).isoformat()),
    )
    db.commit()
    return int(cur.lastrowid or 0)


def list_cases(
    db: sqlite3.Connection,
    limit: int = 20,
    species: str | None = None,
) -> list[dict[str, Any]]:
    """Most recent ``case_history`` rows (newest first), optionally by species."""
    sql = "SELECT * FROM case_history"
    args: list[Any] = []
    if species:
        sql += " WHERE species = ?"
        args.append(species)
    sql += " ORDER BY case_id DESC LIMIT ?"
    args.append(limit)
    return [dict(r) for r in db.execute(sql, args).fetchall()]


def ensure_db(db_path: str | Path, seed_path: str | Path | None = None) -> sqlite3.Connection:
    """Open the DB and lazily load the seed if the KB is empty (first run).

    ``seed_path`` may be a file or a directory of seed JSON files.
    """
    conn = init_db(db_path)
    if conn.execute("SELECT COUNT(*) AS n FROM diseases").fetchone()["n"] == 0:
        if seed_path:
            load_seed(conn, seed_path)
        else:
            default_seed = Path(__file__).parent / "seed"
            if default_seed.is_dir():
                load_seed(conn, default_seed)
    return conn
