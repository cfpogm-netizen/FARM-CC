"""Generic pedigree & shared-ancestor detection functions."""
from __future__ import annotations

from typing import Any, Callable, Iterable


def validate_parent_links(
    entities: Iterable[dict] | None,
    candidate: dict,
    *,
    species_key: str = "animal_type_code",
    female_check: Callable[[Any], bool] | None = None,
    male_check: Callable[[Any], bool] | None = None,
) -> dict:
    """Validate candidate parent links against self-parenting, cycles, cross-species, and sex rules."""
    cand = dict(candidate or {})
    raw_cid = cand.get("id")
    cand_id = int(raw_cid) if raw_cid not in (None, "", 0, "0") else None
    cand_species = str(cand.get(species_key) or "").strip()
    cand_tag = str(cand.get("tag_or_batch") or "").strip()
    cand_tag_low = cand_tag.lower()

    def _opt_int(val: Any) -> int | None:
        if val in (None, "", 0, "0"):
            return None
        try:
            return int(val)
        except (TypeError, ValueError):
            return None

    dam_id = _opt_int(cand.get("dam_id"))
    sire_id = _opt_int(cand.get("sire_id"))
    dam_ref = str(cand.get("dam_ref") or "").strip()
    sire_ref = str(cand.get("sire_ref") or "").strip()
    dam_ref_low = dam_ref.lower()
    sire_ref_low = sire_ref.lower()

    all_rows = [dict(e) for e in (entities or ()) if isinstance(e, dict)]
    all_by_id = {int(e["id"]): e for e in all_rows if e.get("id") is not None}
    same_sp_by_id: dict[int, dict] = {}
    same_sp_by_tag: dict[str, dict] = {}
    other_sp_by_tag: dict[str, dict] = {}

    for e in all_rows:
        sp_val = str(e.get(species_key) or "").strip()
        tag_low = str(e.get("tag_or_batch") or "").strip().lower()
        is_same = (not cand_species) or (sp_val == cand_species)
        if is_same:
            if e.get("id") is not None:
                same_sp_by_id[int(e["id"])] = e
            if tag_low:
                same_sp_by_tag[tag_low] = e
        elif tag_low:
            other_sp_by_tag[tag_low] = e

    # Self-parenting check by ID or tag reference
    if cand_id is not None and (dam_id == cand_id or sire_id == cand_id):
        raise ValueError("Un sujet ne peut pas être son propre parent.")
    if cand_tag_low and ((dam_ref_low and dam_ref_low == cand_tag_low) or (sire_ref_low and sire_ref_low == cand_tag_low)):
        raise ValueError("Un sujet ne peut pas être son propre parent.")

    # Cross-species / missing check for explicit IDs
    for pid, role_lbl in ((dam_id, "mère"), (sire_id, "père")):
        if pid is None:
            continue
        p_row = all_by_id.get(pid)
        if not p_row:
            raise ValueError(f"Parent ({role_lbl}) introuvable.")
        if cand_species and str(p_row.get(species_key) or "").strip() != cand_species:
            raise ValueError("Impossible de lier un parent d'une autre espèce.")

    dam_row = same_sp_by_id.get(dam_id) if dam_id is not None else (same_sp_by_tag.get(dam_ref_low) if dam_ref_low else None)
    sire_row = same_sp_by_id.get(sire_id) if sire_id is not None else (same_sp_by_tag.get(sire_ref_low) if sire_ref_low else None)

    if dam_id is None and dam_ref_low and not dam_row and dam_ref_low in other_sp_by_tag:
        raise ValueError("Impossible de lier un parent d'une autre espèce.")
    if sire_id is None and sire_ref_low and not sire_row and sire_ref_low in other_sp_by_tag:
        raise ValueError("Impossible de lier un parent d'une autre espèce.")

    if cand_id is not None:
        if (dam_row and dam_row.get("id") == cand_id) or (sire_row and sire_row.get("id") == cand_id):
            raise ValueError("Un sujet ne peut pas être son propre parent.")

    # Same entity selected as both dam and sire
    if (
        (dam_id is not None and sire_id is not None and dam_id == sire_id)
        or (dam_row and sire_row and dam_row.get("id") is not None and dam_row.get("id") == sire_row.get("id"))
        or (dam_ref_low and sire_ref_low and dam_ref_low == sire_ref_low)
    ):
        raise ValueError("La mère et le père ne peuvent pas être le même sujet.")

    # Explicit sex mismatch on resolved parents
    if dam_row and male_check and male_check(dam_row.get("sex")):
        raise ValueError("Le sujet sélectionné comme mère est de sexe mâle.")
    if sire_row and female_check and female_check(sire_row.get("sex")):
        raise ValueError("Le sujet sélectionné comme père est de sexe femelle.")

    # Prevent flipping sex of an existing parent whose offspring already link them in that role
    if cand_id is not None:
        cand_sex = cand.get("sex")
        if male_check and male_check(cand_sex):
            for other in same_sp_by_id.values():
                if other.get("id") == cand_id:
                    continue
                if other.get("dam_id") == cand_id or (cand_tag_low and str(other.get("dam_ref") or "").strip().lower() == cand_tag_low):
                    raise ValueError("Ce sujet est déjà enregistré comme mère d'au moins un descendant.")
        if female_check and female_check(cand_sex):
            for other in same_sp_by_id.values():
                if other.get("id") == cand_id:
                    continue
                if other.get("sire_id") == cand_id or (cand_tag_low and str(other.get("sire_ref") or "").strip().lower() == cand_tag_low):
                    raise ValueError("Ce sujet est déjà enregistré comme père d'au moins un descendant.")

    # Ancestry cycle check (traverse upward from dam_row / sire_row)
    if cand_id is not None or cand_tag_low:
        visited: set[str] = set()
        queue: list[dict] = [p for p in (dam_row, sire_row) if p is not None]
        while queue:
            cur = queue.pop(0)
            cur_id = cur.get("id")
            cur_tag = str(cur.get("tag_or_batch") or "").strip().lower()
            if cand_id is not None and cur_id == cand_id:
                raise ValueError("Cycle généalogique détecté : un descendant ne peut pas être ancêtre.")
            if cand_tag_low and cur_tag and cur_tag == cand_tag_low:
                raise ValueError("Cycle généalogique détecté : un descendant ne peut pas être ancêtre.")
            v_key = f"id:{cur_id}" if cur_id is not None else f"tag:{cur_tag}"
            if v_key in visited:
                continue
            visited.add(v_key)
            for pid_k, pref_k in (("dam_id", "dam_ref"), ("sire_id", "sire_ref")):
                np_id = _opt_int(cur.get(pid_k))
                np_ref = str(cur.get(pref_k) or "").strip().lower()
                nxt = same_sp_by_id.get(np_id) if np_id is not None else (same_sp_by_tag.get(np_ref) if np_ref else None)
                if nxt is not None:
                    queue.append(nxt)
                elif cand_tag_low and np_ref and np_ref == cand_tag_low:
                    raise ValueError("Cycle généalogique détecté : un descendant ne peut pas être ancêtre.")

    return {"ok": True}


def collect_ancestors(tree_node: dict | None) -> dict[str, dict]:
    acc: dict[str, dict] = {}
    if not tree_node:
        return acc
    tag = str(tree_node.get("tag_or_batch") or "").strip()
    key = f"id:{tree_node['id']}" if tree_node.get("id") is not None else f"ref:{tag.lower()}"
    if tag:
        acc[key] = {
            "id": tree_node.get("id"),
            "tag_or_batch": tag,
            "name": tree_node.get("name") or "",
        }
    acc.update(collect_ancestors(tree_node.get("dam")))
    acc.update(collect_ancestors(tree_node.get("sire")))
    return acc


def collect_ancestor_refs(
    entities_by_tag: dict,
    tag: str,
    limit: int = 6,
    parent_fields: tuple[str, str] = ("sire_ref", "dam_ref"),
) -> set[str]:
    """Cycle-safe ancestor reference traversal up to ``limit`` generations."""
    seen: set[str] = set()
    stack = [str(tag or "").strip()]
    depth = 0
    while stack and depth <= limit:
        nxt: list[str] = []
        for tid in stack:
            a = entities_by_tag.get(tid)
            if not a:
                continue
            for field in parent_fields:
                p = str(a.get(field) or "").strip()
                if p and p not in seen:
                    seen.add(p)
                    nxt.append(p)
        stack = nxt
        depth += 1
    return seen


def detect_shared_ancestor_refs(
    entities_by_tag: dict,
    entity: dict,
    limit: int = 6,
    parent_fields: tuple[str, str] = ("sire_ref", "dam_ref"),
) -> list[str]:
    p1 = str(entity.get(parent_fields[0]) or "").strip()
    p2 = str(entity.get(parent_fields[1]) or "").strip()
    if not p1 or not p2:
        return []
    s1 = collect_ancestor_refs(entities_by_tag, p1, limit=limit, parent_fields=parent_fields) | {p1}
    s2 = collect_ancestor_refs(entities_by_tag, p2, limit=limit, parent_fields=parent_fields) | {p2}
    return sorted(s1 & s2)


def build_pedigree_tree(
    entities: list[dict] | None = None,
    selected_id: Any = None,
    max_depth: int = 2,
) -> dict:
    """Build multi-generation pedigree tree, inbreeding alert, and direct offspring list."""
    items = list(entities or ())
    by_id = {int(a["id"]): a for a in items if a.get("id") is not None}
    by_tag = {str(a.get("tag_or_batch") or "").strip().lower(): a for a in items if a.get("tag_or_batch")}

    selected = None
    if selected_id not in (None, "", 0, "0"):
        try:
            selected = by_id.get(int(selected_id))
        except (TypeError, ValueError):
            selected = by_tag.get(str(selected_id).strip().lower())
    if selected is None:
        selected = next(
            (a for a in items if a.get("dam_id") or a.get("sire_id") or a.get("dam_ref") or a.get("sire_ref")),
            items[0] if items else None,
        )

    def _resolve_parent(child: dict, id_key: str, ref_key: str) -> dict | None:
        pid = child.get(id_key)
        if pid not in (None, "", 0, "0"):
            found = by_id.get(int(pid))
            if found:
                return found
        pref = str(child.get(ref_key) or "").strip()
        if pref:
            found = by_tag.get(pref.lower())
            if found:
                return found
            return {"id": None, "tag_or_batch": pref, "name": "", "external": True}
        return None

    def _build_node(node: dict | None, depth: int, seen: set[str]) -> dict | None:
        if not node or depth > max_depth:
            return None
        key = f"id:{node['id']}" if node.get("id") is not None else f"ref:{str(node.get('tag_or_batch') or '').lower()}"
        if key in seen:
            return None
        next_seen = seen | {key}
        dam_raw = _resolve_parent(node, "dam_id", "dam_ref") if depth < max_depth and not node.get("external") else None
        sire_raw = _resolve_parent(node, "sire_id", "sire_ref") if depth < max_depth and not node.get("external") else None
        return {
            "id": node.get("id"),
            "tag_or_batch": node.get("tag_or_batch") or "",
            "name": node.get("name") or "",
            "birth_or_stock_date": node.get("birth_or_stock_date"),
            "dam": _build_node(dam_raw, depth + 1, next_seen),
            "sire": _build_node(sire_raw, depth + 1, next_seen),
        }

    pedigree = None
    inbreeding = {"detected": False, "shared_ancestors": []}
    offspring: list[dict] = []
    if selected:
        root_tree = _build_node(selected, 0, set())
        pedigree = {
            "animal": {
                "id": selected.get("id"),
                "tag_or_batch": selected.get("tag_or_batch") or "",
                "name": selected.get("name") or "",
                "birth_or_stock_date": selected.get("birth_or_stock_date"),
            },
            "dam": root_tree.get("dam") if root_tree else None,
            "sire": root_tree.get("sire") if root_tree else None,
        }
        mat_anc = collect_ancestors(pedigree["dam"])
        pat_anc = collect_ancestors(pedigree["sire"])
        shared_keys = [k for k in mat_anc if k in pat_anc]
        if shared_keys:
            inbreeding = {
                "detected": True,
                "shared_ancestors": [mat_anc[k] for k in shared_keys],
            }
        sel_id = selected.get("id")
        sel_tag = str(selected.get("tag_or_batch") or "").strip().lower()
        for a in items:
            if sel_id is not None and a.get("id") == sel_id:
                continue
            if (
                (sel_id is not None and (a.get("dam_id") == sel_id or a.get("sire_id") == sel_id))
                or (sel_tag and str(a.get("dam_ref") or "").strip().lower() == sel_tag)
                or (sel_tag and str(a.get("sire_ref") or "").strip().lower() == sel_tag)
            ):
                offspring.append(a)

    return {
        "selected": selected,
        "pedigree": pedigree,
        "inbreeding": inbreeding,
        "offspring": offspring,
    }
