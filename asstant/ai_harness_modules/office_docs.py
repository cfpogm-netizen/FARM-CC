"""AI Office Markdown workspace helpers and technician notes."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config_sandbox import (
    HISTORY_AGENT_DIR,
    MAX_WORKSPACE_FILE_BYTES,
    OFFICE_CATEGORIES,
    _SYSTEM_OFFICE_FILENAMES,
    HarnessSecurityError,
    _default_office_root,
    _utcnow_iso,
    resolve_safe_path,
)


def ensure_office_workspace(office_root: Path | None = None) -> Path:
    root = _default_office_root(office_root)
    root.mkdir(parents=True, exist_ok=True)
    for cat in OFFICE_CATEGORIES:
        (root / cat).mkdir(parents=True, exist_ok=True)
    (root / HISTORY_AGENT_DIR).mkdir(parents=True, exist_ok=True)
    return root


def _parse_office_frontmatter(content: str) -> tuple[dict[str, str], str]:
    raw = str(content or "").replace("\r\n", "\n")
    if not raw.startswith("---\n"):
        return {}, raw
    end_idx = raw.find("\n---\n", 4)
    if end_idx == -1:
        return {}, raw
    fm_block = raw[4:end_idx]
    body = raw[end_idx + 5:]
    meta: dict[str, str] = {}
    for line in fm_block.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip().lower()
        val = v.strip().strip('"').strip("'")
        if key:
            meta[key] = val
    return meta, body


def _strip_inline_md(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"\*([^*]+)\*", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return s.strip()


def _strip_technical_refs(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"(?i)\b(?:addons|asstant/ai_office|downloads)/[^\s,;)\]]+", "", s)
    s = re.sub(r"(?i)\b(?:daily_briefings|accounting_notes|hardware_guides|history_agent|technician_notes|analysis)/", "", s)
    s = re.sub(r"(?i)\b([a-z0-9_.-]+)\.md\b", lambda m: m.group(1).replace("_", " ").replace("-", " "), s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()


def _humanize_stem(stem: str) -> str:
    cleaned = re.sub(r"^(?:note_)?\d{8}(?:_\d{4,6})?[_-]?", "", str(stem or "").strip())
    cleaned = cleaned.replace("_", " ").replace("-", " ").strip()
    if not cleaned:
        cleaned = str(stem or "").replace("_", " ").replace("-", " ").strip()
    return (cleaned[:1].upper() + cleaned[1:]) if cleaned else "Note"


def _extract_md_title(content: str, fallback: str) -> str:
    meta, body = _parse_office_frontmatter(content)
    if meta.get("title"):
        t = _strip_technical_refs(_strip_inline_md(meta["title"]))
        if t:
            return t[:120]
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("#"):
            title = _strip_technical_refs(_strip_inline_md(s.lstrip("#").strip()))
            if title:
                return title[:120]
    for line in body.splitlines():
        s = line.strip()
        if s and not s.startswith("---") and not s.startswith("```") and not s.startswith("|"):
            plain = _strip_technical_refs(_strip_inline_md(re.sub(r"^[-*>]\s+", "", s)))
            if plain:
                return plain[:120]
    return _humanize_stem(fallback)[:120]


def _normalize_service_key(raw_service: str) -> str:
    s = str(raw_service or "").strip().lower()
    mapping = {
        "soil": "soil",
        "sol": "soil",
        "analyses_sol": "soil",
        "daily": "daily",
        "daily_briefings": "daily",
        "herd": "daily",
        "troupeau": "daily",
        "accounting": "accounting",
        "accounting_notes": "accounting",
        "finance": "accounting",
        "comptabilite": "accounting",
        "equipment": "equipment",
        "hardware": "equipment",
        "hardware_guides": "equipment",
        "sensors": "equipment",
        "capteurs": "equipment",
        "technician": "technician",
        "technician_notes": "technician",
        "note": "technician",
        "general": "general",
        "analysis": "general",
    }
    return mapping.get(s, "")


def _infer_office_service(rel_path: str, cat: str, meta: dict[str, str], body: str) -> str:
    explicit = _normalize_service_key(meta.get("service", ""))
    if explicit:
        return explicit
    low_path = rel_path.lower()
    low_head = f"{low_path}\n{body[:900].lower()}"
    if cat == "technician_notes" or meta.get("author", "").lower() == "technician":
        return "technician"
    if cat == "accounting_notes":
        return "accounting"
    if cat == "hardware_guides":
        return "equipment"
    if cat == "daily_briefings":
        return "daily"
    if any(kw in low_head for kw in ("soil", "analyse de sol", "analyses du sol", "laboratoire du sol", "تحاليل التربة", "تحليل التربة", "npk", "vwc", "matric", "salinit", "lessivage")):
        return "soil"
    if any(kw in low_head for kw in ("bilan quotidien", "troupeau", "lait", "cheptel", "القطيع", "الحليب")):
        return "daily"
    if any(kw in low_head for kw in ("comptab", "marge", "coût", "finance", "المحاسبة", "التكاليف")):
        return "accounting"
    if any(kw in low_head for kw in ("capteur", "sonde", "pilote", "lora", "modbus", "مستشعر", "الأجهزة")):
        return "equipment"
    return "general"


def _is_system_office_doc(rel_path: str, cat: str, meta: dict[str, str]) -> bool:
    if cat == HISTORY_AGENT_DIR or rel_path.lower().startswith(f"{HISTORY_AGENT_DIR}/"):
        return True
    name = Path(rel_path).name.lower()
    if name in _SYSTEM_OFFICE_FILENAMES or name.startswith("_"):
        return True
    if meta.get("system", "").lower() in ("1", "true", "yes"):
        return True
    if meta.get("hidden_from_technician", "").lower() in ("1", "true", "yes"):
        return True
    if meta.get("kind", "").lower() in ("system", "developer", "internal"):
        return True
    return False


def _extract_md_preview(content: str, title: str = "", limit: int = 170) -> str:
    _meta, body = _parse_office_frontmatter(content)
    lines: list[str] = []
    in_code = False
    title_norm = title.strip().lower()
    for raw_line in body.splitlines():
        s = raw_line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s:
            continue
        if s in ("---", "***") or re.match(r"^\|[-:\s|]+\|$", s):
            continue
        if s.startswith("#"):
            heading_txt = _strip_technical_refs(_strip_inline_md(s.lstrip("#").strip()))
            if heading_txt and heading_txt.lower() != title_norm:
                lines.append(heading_txt)
            continue
        if s.startswith("|") and s.endswith("|"):
            cells = [_strip_technical_refs(_strip_inline_md(c.strip())) for c in s.strip("|").split("|")]
            row_txt = " · ".join(c for c in cells if c)
            if row_txt:
                lines.append(row_txt)
            continue
        cleaned = _strip_technical_refs(_strip_inline_md(re.sub(r"^(?:[-*>+]|\d+\.)\s+", "", s)))
        if cleaned and cleaned.lower() != title_norm:
            lines.append(cleaned)
        if sum(len(x) for x in lines) >= limit + 40:
            break
    joined = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if len(joined) <= limit:
        return joined
    cut = joined[:limit].rsplit(" ", 1)[0].strip()
    return (cut or joined[:limit]).rstrip(".,;:") + "…"


def sanitize_office_content_for_technician(content: str, title: str = "") -> str:
    """Return clean Markdown/prose stripped of developer frontmatter and technical file paths."""
    _meta, body = _parse_office_frontmatter(content)
    out_lines: list[str] = []
    in_code = False
    code_buf: list[str] = []
    title_norm = title.strip().lower()
    skipped_top_title = False
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("```"):
            if in_code:
                block_txt = "\n".join(code_buf)
                # Omit developer diffs / code / path snippets from technician reader
                is_dev_code = any(tok in block_txt for tok in ("diff --git", "@@", "Addons/", "def ", "SELECT ", "import ", "asstant/"))
                if not is_dev_code and block_txt.strip():
                    out_lines.append(block_txt.strip())
                code_buf = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue
        if not skipped_top_title and s.startswith("# "):
            h_txt = _strip_technical_refs(_strip_inline_md(s[2:].strip()))
            if not title_norm or h_txt.lower() == title_norm:
                skipped_top_title = True
                continue
        if re.search(r"(?i)(Addons/|asstant/ai_office/|history_agent/|\.md\b)", line) and not s.startswith("|"):
            cleaned_line = _strip_technical_refs(line)
            if cleaned_line and len(cleaned_line) >= 4:
                out_lines.append(cleaned_line)
            continue
        out_lines.append(_strip_technical_refs(line) if ".md" in line.lower() or "addons/" in line.lower() else line)
    return "\n".join(out_lines).strip()


def _office_doc_summary(rel: str, name: str, cat: str, text: str, updated_iso: str) -> dict[str, Any]:
    meta, body = _parse_office_frontmatter(text)
    title = _extract_md_title(text, Path(name).stem)
    service = _infer_office_service(rel, cat, meta, body)
    is_sys = _is_system_office_doc(rel, cat, meta)
    author_role = "technician" if (meta.get("author", "").lower() == "technician" or cat == "technician_notes") else "ai"
    priority = meta.get("priority", "normal").lower() if meta.get("priority") else "normal"
    return {
        "path": rel,
        "name": name,
        "category": cat,
        "service": service,
        "title": title,
        "author_role": author_role,
        "priority": priority,
        "is_system": is_sys,
        "size_bytes": len(text.encode("utf-8")),
        "updated_at": updated_iso,
        "date_iso": updated_iso[:10],
        "preview": _extract_md_preview(text, title=title),
    }


def list_office_files(
    office_root: Path | None = None,
    category: str | None = None,
    *,
    service: str | None = None,
    include_agent_history: bool = False,
    include_system: bool = True,
) -> list[dict[str, Any]]:
    root = ensure_office_workspace(office_root)
    cat_filter = str(category or "").strip().lower()
    svc_filter = _normalize_service_key(service or "")
    if cat_filter == HISTORY_AGENT_DIR and not include_agent_history:
        return []
    files: list[dict[str, Any]] = []
    root_res = root.resolve()
    for p in sorted(root_res.rglob("*.md")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(root_res).as_posix()
        parts = rel.split("/")
        cat = parts[0] if len(parts) > 1 else "root"
        if cat == HISTORY_AGENT_DIR and not include_agent_history:
            continue
        if cat_filter and cat != cat_filter:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            stat_res = p.stat()
            updated = datetime.fromtimestamp(stat_res.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except OSError:
            continue
        summary = _office_doc_summary(rel, p.name, cat, text, updated)
        if not include_system and summary["is_system"]:
            continue
        if svc_filter and summary["service"] != svc_filter:
            continue
        files.append(summary)
    files.sort(key=lambda f: (0 if f["category"] != "root" else 1, f["updated_at"]), reverse=False)
    files.sort(key=lambda f: f["updated_at"], reverse=True)
    return files


def read_office_file(rel_path: str, office_root: Path | None = None) -> dict[str, Any]:
    root = ensure_office_workspace(office_root)
    rel = str(rel_path or "").strip()
    if not rel.lower().endswith(".md"):
        raise HarnessSecurityError("Document introuvable ou non autorisé dans le Bureau IA.")
    target = resolve_safe_path(root, rel)
    if not target.is_file():
        raise FileNotFoundError(f"Document introuvable : {rel}")
    content = target.read_text(encoding="utf-8", errors="replace")
    stat_res = target.stat()
    rel_clean = target.relative_to(root.resolve()).as_posix()
    cat = rel_clean.split("/")[0] if "/" in rel_clean else "root"
    updated = datetime.fromtimestamp(stat_res.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    summary = _office_doc_summary(rel_clean, target.name, cat, content, updated)
    return {
        **summary,
        "content": content,
        "clean_content": sanitize_office_content_for_technician(content, title=summary["title"]),
    }


def create_technician_note(
    title: str,
    content: str,
    *,
    service: str = "general",
    priority: str = "normal",
    rel_path: str | None = None,
    office_root: Path | None = None,
) -> dict[str, Any]:
    """Create or update a farm technician note stored under ``technician_notes/*.md``."""
    clean_title = _strip_technical_refs(str(title or "").strip())
    clean_body = str(content or "").strip()
    if not clean_title:
        raise ValueError("Veuillez saisir un objet pour la note.")
    if not clean_body:
        raise ValueError("Veuillez saisir le texte de la note.")
    svc = _normalize_service_key(service) or "technician"
    prio = "urgent" if str(priority or "").strip().lower() in ("urgent", "high", "prioritaire") else "normal"
    created_iso = _utcnow_iso()
    md_doc = (
        f"---\n"
        f"title: {clean_title}\n"
        f"service: {svc}\n"
        f"author: technician\n"
        f"priority: {prio}\n"
        f"created_at: {created_iso}\n"
        f"---\n\n"
        f"# {clean_title}\n\n"
        f"{clean_body}\n"
    )
    if rel_path:
        target_rel = str(rel_path).strip()
    else:
        slug = re.sub(r"[^a-z0-9]+", "_", clean_title.lower()).strip("_")[:40] or "note"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        short_id = uuid.uuid4().hex[:4]
        target_rel = f"technician_notes/note_{stamp}_{short_id}_{slug}.md"
    write_office_file(target_rel, md_doc, category="technician_notes", append=False, office_root=office_root)
    return read_office_file(target_rel, office_root=office_root)


def list_technician_notes_for_ai(office_root: Path | None = None, limit: int = 5) -> list[dict[str, str]]:
    """Return recent farm technician notes so the AI assistant reads and acts on them."""
    files = list_office_files(
        office_root=office_root,
        category="technician_notes",
        include_agent_history=False,
        include_system=False,
    )
    out: list[dict[str, str]] = []
    for f in files[: max(1, int(limit or 5))]:
        try:
            doc = read_office_file(f["path"], office_root=office_root)
            out.append({
                "path": doc["path"],
                "title": doc["title"],
                "service": doc["service"],
                "priority": doc.get("priority", "normal"),
                "date": doc.get("date_iso", ""),
                "note": doc.get("clean_content", "")[:600],
            })
        except Exception:
            continue
    return out


def write_office_file(rel_path: str, content: str, *, category: str | None = None,
                      append: bool = False, office_root: Path | None = None) -> dict[str, Any]:
    root = ensure_office_workspace(office_root)
    raw_rel = str(rel_path or "").strip().replace("\\", "/").lstrip("/")
    if not raw_rel:
        raise HarnessSecurityError("Nom de document requis.")
    ext = Path(raw_rel).suffix.lower()
    if ext and ext != ".md":
        raise HarnessSecurityError("Format non pris en charge dans cet espace.")
    if not ext:
        raw_rel += ".md"
    if "/" not in raw_rel:
        cat = str(category or "analysis").strip().lower()
        if cat not in OFFICE_CATEGORIES:
            cat = "analysis"
        raw_rel = f"{cat}/{raw_rel}"
    target = resolve_safe_path(root, raw_rel)
    text = str(content or "")
    if len(text.encode("utf-8")) > MAX_WORKSPACE_FILE_BYTES:
        raise HarnessSecurityError("Le document dépasse la taille maximale autorisée (256 Ko).")
    target.parent.mkdir(parents=True, exist_ok=True)
    if append and target.is_file():
        prev = target.read_text(encoding="utf-8", errors="replace")
        final_text = (prev.rstrip() + "\n\n" + text.lstrip()) if prev.strip() else text
    else:
        final_text = text
    target.write_text(final_text, encoding="utf-8")
    rel_clean = target.relative_to(root.resolve()).as_posix()
    cat_out = rel_clean.split("/")[0] if "/" in rel_clean else "root"
    updated = _utcnow_iso()
    summary = _office_doc_summary(rel_clean, target.name, cat_out, final_text, updated)
    return {
        "written": True,
        **summary,
    }


def delete_office_file(rel_path: str, office_root: Path | None = None) -> dict[str, Any]:
    root = ensure_office_workspace(office_root)
    rel = str(rel_path or "").strip().replace("\\", "/")
    if rel.upper() == "README.MD" or rel.lower().endswith("/bienvenue.md"):
        raise HarnessSecurityError("Ce document interne est protégé.")
    if rel.lower().startswith(f"{HISTORY_AGENT_DIR}/"):
        raise HarnessSecurityError("L'historique interne de l'assistant est protégé.")
    if not rel.lower().endswith(".md"):
        raise HarnessSecurityError("Seuls les documents de cet espace peuvent être supprimés.")
    target = resolve_safe_path(root, rel)
    if not target.is_file():
        raise FileNotFoundError(f"Document introuvable : {rel}")
    target.unlink()
    return {"deleted": True, "path": rel}
