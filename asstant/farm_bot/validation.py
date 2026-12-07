"""Dataset and knowledge validation helpers."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ._common import (
    DEFAULT_CATALOG_PATH,
    DEFAULT_KNOWLEDGE_PATH,
    farm_actions,
)
from .assistant import FarmAssistant

_REQUIRED_REPORT_BLOCKS = ("header", "status_good", "status_warning", "status_critical")


_TOOL_TYPES = {"static", "manual_guide", "action", "report"}


_REPORT_BLOCK_RE = re.compile(r"<!--\s*block:([a-z_]+)\s*-->")


_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


_AUXILIARY_TOOLS_FILES = {
    "science_benchmarks.json",
    "intervention_rules.json",
    "heartbeat_rules.json",
}


def validate_dataset_tree(dataset_dir: str | Path | None = None) -> dict[str, Any]:
    """Validate the dev-only ``dataset/`` source tree before ``build_jev_router.py``
    compiles it (release builds ship no tree, so a missing folder is not an error).

    Checks:
      * ``config.json`` — active/disabled languages, language codes
      * ``tools/*.json`` — intent_id, known ``action_id`` (ACTION_REGISTRY),
        report templates, no duplicate intents
      * ``<lang>/training.json`` — phrases for every intent declared in tools
      * ``<lang>/responds/*.json`` — parseable, well-shaped templates
      * ``<lang>/reports/*.md`` — required block markers for the report engine
    """
    root = Path(dataset_dir) if dataset_dir else Path(__file__).resolve().parent.parent / "dataset"
    result: dict[str, Any] = {"present": False, "dir": str(root), "issues": []}
    if not root.is_dir():
        return result
    result["present"] = True
    issues: list[str] = result["issues"]

    def load_json(path: Path) -> Any:
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(f"{path.name}: unreadable ({exc})")
            return None

    cfg = load_json(root / "config.json")
    active: list[str] = []
    if isinstance(cfg, dict):
        active = [str(x) for x in (cfg.get("active_languages") or [])]
        if not active:
            issues.append("config.json: active_languages is empty")
        disabled = [str(x) for x in (cfg.get("disabled_languages") or [])]
        overlap = set(active) & set(disabled)
        if overlap:
            issues.append(f"config.json: languages both active and disabled: {sorted(overlap)}")
        codes = cfg.get("language_codes") or {}
        missing_codes = [lc for lc in active if not str(codes.get(lc, ""))]
        if missing_codes:
            issues.append(f"config.json: language_codes missing for {missing_codes}")
    else:
        issues.append("config.json: missing or unreadable")
        # Fall back to whatever language folders exist so the rest still runs.
        active = sorted(
            p.name for p in root.iterdir()
            if p.is_dir() and (p / "training.json").is_file()
        )

    # tools/*.json
    intent_ids: list[str] = []
    report_templates: set[str] = set()
    tools_dir = root / "tools"
    if tools_dir.is_dir():
        for tf in sorted(tools_dir.glob("*.json")):
            if tf.name in _AUXILIARY_TOOLS_FILES:
                load_json(tf)
                continue
            doc = load_json(tf)
            if not isinstance(doc, dict):
                continue
            for item in doc.get("intents") or []:
                iid = str(item.get("intent_id") or "").strip()
                if not iid:
                    issues.append(f"{tf.name}: intent entry missing intent_id")
                    continue
                intent_ids.append(iid)
                itype = str(item.get("type") or "")
                if itype not in _TOOL_TYPES:
                    issues.append(f"{tf.name}/{iid}: unknown type '{itype}'")
                aid = str(item.get("action_id") or "")
                # manual_guide entries become catalog topics (card flow, no
                # registry dispatch); every other type must name a handler.
                if aid and itype != "manual_guide" and aid not in farm_actions.ACTION_REGISTRY:
                    issues.append(f"{tf.name}/{iid}: unknown action_id '{aid}'")
                if itype == "report":
                    tpl = str(item.get("report_template") or "")
                    if not tpl:
                        issues.append(f"{tf.name}/{iid}: report type without report_template")
                    else:
                        report_templates.add(tpl)

        # Validate intervention_rules.json and heartbeat_rules.json references
        ir_doc = load_json(tools_dir / "intervention_rules.json") if (tools_dir / "intervention_rules.json").is_file() else {}
        if isinstance(ir_doc, dict):
            for r in ir_doc.get("rules") or []:
                aid = str(r.get("action_id") or "").strip()
                if aid and aid not in farm_actions.ACTION_REGISTRY:
                    issues.append(f"intervention_rules.json/{r.get('rule_id')}: unknown action_id '{aid}'")

        hb_doc = load_json(tools_dir / "heartbeat_rules.json") if (tools_dir / "heartbeat_rules.json").is_file() else {}
        if isinstance(hb_doc, dict):
            for r in hb_doc.get("rules") or []:
                rid = str(r.get("rule_id") or "")
                if not r.get("title_fr") or not r.get("title_ar"):
                    issues.append(f"heartbeat_rules.json/{rid}: missing title_fr or title_ar")
                if not r.get("body_fr") or not r.get("body_ar"):
                    issues.append(f"heartbeat_rules.json/{rid}: missing body_fr or body_ar")
                ph_fr = set(_PLACEHOLDER_RE.findall(str(r.get("body_fr") or "")))
                ph_ar = set(_PLACEHOLDER_RE.findall(str(r.get("body_ar") or "")))
                if ph_fr != ph_ar:
                    issues.append(f"heartbeat_rules.json/{rid}: placeholder mismatch fr={sorted(ph_fr)} ar={sorted(ph_ar)}")
    else:
        issues.append("tools/: directory missing")

    dupes = sorted({i for i in intent_ids if intent_ids.count(i) > 1})
    if dupes:
        issues.append(f"tools/: duplicate intent_id {dupes}")

    # <lang>/reports/*.md — block markers + placeholder parity across active languages
    for tpl in sorted(report_templates):
        lang_placeholders: dict[str, set[str]] = {}
        for lang in active:
            md = root / lang / "reports" / f"{tpl}.md"
            if not md.is_file():
                issues.append(f"{lang}/reports/{tpl}.md missing")
                continue
            try:
                text = md.read_text(encoding="utf-8")
            except OSError as exc:
                issues.append(f"{lang}/reports/{tpl}.md unreadable ({exc})")
                continue
            blocks = _REPORT_BLOCK_RE.findall(text)
            seen: set[str] = set()
            dup = [b for b in blocks if b in seen or seen.add(b)]
            if dup:
                issues.append(f"{lang}/reports/{tpl}.md: duplicate block(s) {sorted(set(dup))}")
            missing = [b for b in _REQUIRED_REPORT_BLOCKS if b not in blocks]
            if missing:
                issues.append(f"{lang}/reports/{tpl}.md: missing block(s) {missing}")
            lang_placeholders[lang] = set(_PLACEHOLDER_RE.findall(text))
        if len(lang_placeholders) >= 2:
            vals = list(lang_placeholders.values())
            for ph_set in vals[1:]:
                if ph_set != vals[0]:
                    issues.append(f"reports/{tpl}.md: placeholder mismatch across active languages")
                    break

    # <lang>/training.json — every declared intent needs phrases
    for lang in active:
        tdoc = load_json(root / lang / "training.json")
        if not isinstance(tdoc, dict):
            issues.append(f"{lang}/training.json missing or unreadable")
            continue
        intents = tdoc.get("intents") or {}
        for iid in intent_ids:
            phrases = [p for p in (intents.get(iid) or []) if str(p).strip()]
            if not phrases:
                issues.append(f"{lang}/training.json: no phrases for '{iid}'")

    # <lang>/knowledge/*.json — scientific cards + cross-language parity
    cards_by_lang: dict[str, set[str]] = {}
    for lang in active:
        kdir = root / lang / "knowledge"
        lang_cards: set[str] = set()
        if kdir.is_dir():
            for kf in sorted(kdir.glob("*.json")):
                kdoc = load_json(kf)
                if not isinstance(kdoc, dict):
                    continue
                for card in kdoc.get("cards") or []:
                    cid = str(card.get("card_id") or "").strip()
                    if not cid:
                        issues.append(f"{lang}/knowledge/{kf.name}: card missing card_id")
                        continue
                    lang_cards.add(cid)
                    for req in ("topic_id", "title", "scientific_principle", "practical_advice"):
                        if not str(card.get(req) or "").strip():
                            issues.append(f"{lang}/knowledge/{kf.name}/{cid}: missing '{req}'")
        cards_by_lang[lang] = lang_cards
    if len(cards_by_lang) >= 2:
        langs_list = sorted(cards_by_lang)
        base_set = cards_by_lang[langs_list[0]]
        for other_lang in langs_list[1:]:
            if cards_by_lang[other_lang] != base_set:
                diff = sorted(base_set ^ cards_by_lang[other_lang])
                issues.append(f"knowledge/: card_id parity mismatch vs {langs_list[0]} ({other_lang}): {diff}")

    # <lang>/responds/*.json — parseable, well-shaped
    for lang in active:
        rdir = root / lang / "responds"
        if not rdir.is_dir():
            issues.append(f"{lang}/responds/ missing")
            continue
        for rf in sorted(rdir.glob("*.json")):
            doc = load_json(rf)
            if not isinstance(doc, dict):
                continue
            for iid, entry in (doc.get("intents") or {}).items():
                if not isinstance(entry, dict):
                    issues.append(f"{lang}/responds/{rf.name}: '{iid}' entry is not an object")
                    continue
                templates = entry.get("templates")
                if templates is not None:
                    for state, val in (templates if isinstance(templates, dict) else {}).items():
                        if not isinstance(val, (str, dict)):
                            issues.append(
                                f"{lang}/responds/{rf.name}/{iid}: template '{state}' "
                                "must be a string or locale map"
                            )

    # Optional structured domain reference folders (Fodder/, Fodder cultivation/)
    ref_counts: dict[str, int] = {}
    for folder_name in ("Fodder", "Fodder cultivation"):
        fdir = root / folder_name
        count = 0
        if fdir.is_dir():
            for jf in sorted(fdir.glob("*.json")):
                doc = load_json(jf)
                if isinstance(doc, dict):
                    count += 1
                elif doc is not None:
                    issues.append(f"{folder_name}/{jf.name}: root JSON must be an object")
        ref_counts[folder_name] = count

    result.update(
        active_languages=active,
        intents=len(set(intent_ids)),
        knowledge_cards=sum(len(v) for v in cards_by_lang.values()),
        report_templates=sorted(report_templates),
        reference_packs=ref_counts,
    )
    return result


def validate_knowledge(
    knowledge_path: str | Path = DEFAULT_KNOWLEDGE_PATH,
    catalog_path: str | Path | None = DEFAULT_CATALOG_PATH,
) -> dict[str, Any]:
    """Validate runtime knowledge (compiled dataset payload or legacy JSONs)
    against farm_actions.ACTION_REGISTRY; when the dev-only ``dataset/`` source
    tree is present it is validated too."""
    bot = FarmAssistant(knowledge_path=knowledge_path, catalog_path=catalog_path)
    issues: list[str] = []
    groups: set[str] = set()
    for name, item in bot._intents_by_name.items():
        grp = str(item.get("group") or "").strip()
        if not grp:
            issues.append(f"Intent '{name}' is missing 'group'")
        else:
            groups.add(grp)
        action_id = str(item.get("action_id") or "")
        if action_id not in bot.action_registry:
            issues.append(f"Intent '{name}' references unknown action_id '{action_id}'")
        exs = list(item.get("examples") or []) + list(item.get("questions") or [])
        if len(exs) < 4:
            issues.append(f"Intent '{name}' has only {len(exs)} examples (recommend >= 8)")
        if not item.get("templates"):
            issues.append(f"Intent '{name}' is missing 'templates'")

    for tid, topic in bot._topics_by_id.items():
        if not topic.get("group"):
            issues.append(f"Catalog topic '{tid}' is missing 'group'")
        if not topic.get("title"):
            issues.append(f"Catalog topic '{tid}' is missing 'title'")
        if not (list(topic.get("questions") or []) + list(topic.get("examples") or [])):
            issues.append(f"Catalog topic '{tid}' has no questions")

    tree = validate_dataset_tree()
    issues.extend(tree["issues"])

    return {
        "valid": len(issues) == 0,
        "intents": len(bot._intents_by_name),
        "groups": len(groups),
        "examples": len(bot._questions),
        "catalog_topics": len(bot._topics_by_id),
        "actions": sorted(bot.action_registry.keys()),
        "dataset_tree": tree,
        "issues": issues,
    }
