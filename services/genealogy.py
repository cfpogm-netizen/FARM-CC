"""Genealogy helpers: offspring lookup and pedigree walking."""
from __future__ import annotations

from services.core import parse_date


def get_offspring(dam_id, animals):
    """Return the animals whose dam_id points at ``dam_id``."""
    if dam_id is None:
        return []
    return [animal for animal in animals or [] if animal.get("dam_id") == dam_id]


def get_pedigree(animal_id, animals, depth=3):
    """Return a nested ancestry tree for ``animal_id``.

    Each node is ``{"animal": <row or None>, "sire": <node>, "dam": <node>}``.
    Missing or cyclic ancestors resolve to a node with ``animal`` set to None so the
    tree keeps a regular shape for the UI.
    """
    by_id = {animal.get("id"): animal for animal in animals or [] if animal.get("id") is not None}
    return _walk(animal_id, by_id, max(int(depth), 0), set())


def _walk(animal_id, by_id, remaining_depth, seen):
    empty = {"animal": None, "sire": None, "dam": None}
    if animal_id is None or animal_id in seen:
        return dict(empty)
    animal = by_id.get(animal_id)
    if animal is None or remaining_depth <= 0:
        return {"animal": animal, "sire": None, "dam": None}
    seen = seen | {animal_id}
    return {
        "animal": animal,
        "dam": _walk(animal.get("dam_id"), by_id, remaining_depth - 1, seen),
        "sire": _walk(animal.get("sire_id"), by_id, remaining_depth - 1, seen),
    }


def flatten_pedigree(node, level=0):
    """Flatten a pedigree tree into display rows ordered by generation level."""
    if not node:
        return []
    animal = node.get("animal") or {}
    rows = [{
        "level": level,
        "id": animal.get("id"),
        "number": animal.get("number"),
        "sex": animal.get("sex"),
        "birth_date": parse_date(animal.get("birth_date")),
    }]
    rows.extend(flatten_pedigree(node.get("dam"), level + 1))
    rows.extend(flatten_pedigree(node.get("sire"), level + 1))
    return rows
