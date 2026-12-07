"""M3: sync the health engine knowledge base into assistant knowledge cards.

Generates ``asstant/dataset/<lang>/knowledge/disease_kb.json`` for french,
arabic and english (english is dormant but kept ready). Run it after any
KB edit so the assistant cards never drift from the authoritative vet KB::

    server/.venv/Scripts/python.exe server/asstant/dataset/health_system/scripts/export_assistant_cards.py

Cards carry the raw (vet-reviewed, English) KB text; the assistant renders
them through its existing band-2 science-advisory path. Card ids equal the
KB disease ids, so re-running the script after a KB change is idempotent.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[4]  # server/
ROOT = SERVER.parent  # repo root
HS = SERVER / "asstant" / "dataset" / "health_system"
sys.path.insert(0, str(HS))

from health_engine import database, ensure_db  # noqa: E402

DATASET = SERVER / "asstant" / "dataset"
CATEGORY = "disease_kb"
LANGS = ("french", "arabic", "english")


def _card(rec) -> dict:
    keywords = [rec.name.lower()] + [s.tag for s in rec.symptoms][:8] + [rec.species]
    advice = rec.treatment_methods + (f"\nNotes: {rec.notes}" if rec.notes else "")
    return {
        "card_id": rec.id,
        "topic_id": f"disease_{rec.id}",
        "category": CATEGORY,
        "title": rec.name,
        "keywords": keywords,
        "scientific_principle": rec.definition,
        "practical_advice": advice,
        "algeria_context": "",
        "source_reference": "Vet knowledge base — health_engine (offline, vet-reviewed seed)",
    }


def main() -> None:
    """Write one ``disease_kb.json`` card set per assistant language from the KB."""
    conn = ensure_db()  # default KB (rebuilt from the full seed dir by M2 training)
    try:
        recs = database.list_diseases(conn)
        for lang in LANGS:
            doc = {"language": lang, "category": CATEGORY, "cards": [_card(r) for r in recs]}
            out = DATASET / lang / "knowledge" / f"{CATEGORY}.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {out.relative_to(ROOT)} ({len(recs)} cards)")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
