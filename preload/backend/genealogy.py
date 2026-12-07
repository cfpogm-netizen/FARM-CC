"""Generic pedigree & shared-ancestor detection functions."""
from __future__ import annotations

from typing import Any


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
