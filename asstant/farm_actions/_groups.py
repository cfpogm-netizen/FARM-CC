"""Cow-group discovery and resolution helpers."""
from __future__ import annotations

import re
from typing import Any, Callable

def _group_rows(db: Any) -> list[dict[str, Any]]:
    """Return cow/ration groups, seeding the starter groups when needed."""
    try:
        db.ensure_default_cow_groups()
    except Exception:
        pass
    try:
        return db.rows("cow_groups", "name")
    except Exception:
        return []


def _group_names(groups: list[dict[str, Any]]) -> str:
    return ", ".join(str(g.get("name") or "") for g in groups if g.get("name")) or "—"


def _contains_phrase(text: str, needle: str) -> bool:
    """Whole-word/phrase containment (so G1 does not match G10)."""
    if not needle:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", text) is not None


def _group_tokens(name: str) -> list[str]:
    return [
        token for token in re.split(r"[^\w\u0600-\u06FF]+", str(name or "").lower())
        if len(token) >= 4
    ]


def _find_group_in_text(
    groups: list[dict[str, Any]], text: str
) -> dict[str, Any] | None:
    """Find a group whose name (or most of its name tokens) appears in ``text``."""
    for group in groups:
        name = str(group.get("name") or "").strip().lower()
        if name and _contains_phrase(text, name):
            return group
    for group in groups:
        tokens = _group_tokens(group.get("name"))
        if tokens and sum(1 for token in tokens if _contains_phrase(text, token)) >= max(1, len(tokens) // 2):
            return group
    return None


def _group_request_label(entities: dict[str, Any], context: dict[str, Any]) -> str:
    """Best available label for a group the user asked for (even if missing)."""
    wanted = str(entities.get("group_id") or "").strip()
    if wanted:
        return wanted
    message = str(context.get("message") or "")
    code = re.search(r"\b([A-Za-z]{1,4})\s*-?\s*(\d{1,3})\b", message)
    if code:
        return f"{code.group(1)}{code.group(2)}"
    named = re.search(
        r"(?:group|groupe|lot|bande|مجموعة|المجموعة|فوج)\s*#?\s*"
        r"([A-Za-z0-9_\-\u0600-\u06FF]{1,24})",
        message,
        flags=re.IGNORECASE,
    )
    if named and named.group(1).lower() not in {
        "the", "le", "la", "les", "of", "de", "du", "for", "pour", "من", "في",
    }:
        return named.group(1)
    return ""


def _resolve_group(
    db: Any,
    entities: dict[str, Any],
    context: dict[str, Any],
    lang: str,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Resolve an explicit group code/name, or fall back to the configured group.

    A code such as ``G4`` / ``T1`` / ``B12`` is only accepted when a group with
    that exact name (or id) exists.  It is never mapped to a positional group:
    asking for a missing group must report it, not silently return another one.
    """
    groups = _group_rows(db)
    if not groups:
        return None, groups
    wanted = str(entities.get("group_id") or "").strip()
    message = str(context.get("message") or "")
    lower = message.lower()

    if wanted:
        # 1. Exact group name/code (never the internal database id: a code
        #    such as G4 must match a group actually named G4).
        for group in groups:
            if str(group.get("name") or "").strip().lower() == wanted.lower():
                return group, groups
        # 2. Code/name embedded in a longer label ("Lot G4", "Groupe T1").
        for group in groups:
            name = str(group.get("name") or "").strip().lower()
            if name and _contains_phrase(name, wanted.lower()):
                return group, groups
        # 3. A full group name mentioned elsewhere in the sentence.
        found = _find_group_in_text(groups, lower)
        if found is not None:
            return found, groups
        # 4. "group 4" -> accept G4 / T4 / Lot 4 only if such a name exists.
        if wanted.isdigit():
            aliases = [f"{prefix}{wanted}" for prefix in ("G", "T", "B", "LOT", "GROUPE", "GROUP")]
            aliases += [f"{prefix} {wanted}" for prefix in ("G", "T", "B", "Lot", "Groupe", "Group")]
            for group in groups:
                name = str(group.get("name") or "").strip().lower()
                if any(_contains_phrase(name, alias) for alias in aliases):
                    return group, groups
            ending = [
                group for group in groups
                if re.search(rf"(?<!\d){re.escape(wanted)}(?!\d)$", str(group.get("name") or ""))
            ]
            if len(ending) == 1:
                return ending[0], groups
            return None, groups
        # 5. Code-like but unresolved ("G4", "T1", "B12"): never guess.
        if re.fullmatch(r"[A-Za-z]{1,5}\s*-?\s*\d{1,3}", wanted):
            number = re.search(r"\d{1,3}", wanted)
            if number:
                ending = [
                    group for group in groups
                    if re.search(rf"(?<!\d){re.escape(number.group())}(?!\d)$", str(group.get("name") or ""))
                ]
                if len(ending) == 1:
                    return ending[0], groups
            return None, groups

        # 6. "30 L group" -> closest milk target.
        milk_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:l\b|litres?|liters?|لتر)", lower)
        if milk_match:
            target = float(milk_match.group(1).replace(",", "."))
            closest = min(groups, key=lambda g: abs(float(g.get("milk_target") or 0) - target))
            if abs(float(closest.get("milk_target") or 0) - target) <= max(2.0, target * 0.15):
                return closest, groups

        # 7. Qualitative descriptions.
        if re.search(r"\b(high|haute|haut|عالي|عالية|أعلى)\b", lower):
            return max(groups, key=lambda g: float(g.get("milk_target") or 0)), groups
        if re.search(r"\b(dry|tarie|taries|جاف|جافة|جفاف)\b", lower):
            return min(groups, key=lambda g: float(g.get("milk_target") or 0)), groups
        if re.search(r"\b(medium|moyenne|moyen|متوسط|متوسطة)\b", lower):
            ordered = sorted(groups, key=lambda g: float(g.get("milk_target") or 0))
            return ordered[len(ordered) // 2], groups

        # An explicit group reference that matched nothing must not fall back.
        return None, groups

    # No group token was extracted: look for a known group name/code in the text.
    found = _find_group_in_text(groups, lower)
    if found is not None:
        return found, groups
    code_tokens = re.findall(r"\b([A-Za-z]{1,4})\s*-?\s*(\d{1,3})\b", message)
    for prefix, number in code_tokens:
        token = f"{prefix}{number}".lower()
        for group in groups:
            name = str(group.get("name") or "").strip().lower()
            if name == token or _contains_phrase(name, token):
                return group, groups
    if code_tokens:
        # The user wrote a group-like code, but no group carries that name.
        return None, groups

    # "30 L group" -> closest milk target.
    milk_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:l\b|litres?|liters?|لتر)", lower)
    if milk_match:
        target = float(milk_match.group(1).replace(",", "."))
        closest = min(groups, key=lambda g: abs(float(g.get("milk_target") or 0) - target))
        if abs(float(closest.get("milk_target") or 0) - target) <= max(2.0, target * 0.15):
            return closest, groups

    # Qualitative descriptions.
    if re.search(r"\b(high|haute|haut|عالي|عالية|أعلى)\b", lower):
        return max(groups, key=lambda g: float(g.get("milk_target") or 0)), groups
    if re.search(r"\b(dry|tarie|taries|جاف|جافة|جفاف)\b", lower):
        return min(groups, key=lambda g: float(g.get("milk_target") or 0)), groups
    if re.search(r"\b(medium|moyenne|moyen|متوسط|متوسطة)\b", lower):
        ordered = sorted(groups, key=lambda g: float(g.get("milk_target") or 0))
        return ordered[len(ordered) // 2], groups

    # No group mentioned at all: use the configured group, else the first one.
    try:
        configured = db.settings().get("ration_group")
        if configured not in (None, "", 0):
            for group in groups:
                if str(group.get("id")) == str(configured):
                    return group, groups
    except Exception:
        pass
    return groups[0], groups
