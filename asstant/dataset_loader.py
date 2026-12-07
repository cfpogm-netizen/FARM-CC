"""Loader & compiler for the modular ``dataset/`` tree (dev/build time only).

The tree layout::

    dataset/
      config.json                     active_languages / disabled_languages, tiers, UI templates
      tools/<group>.json              intent registry: intent_id -> {group, type, action_id, ...}
      tools/science_benchmarks.json   authoritative dairy benchmarks (FAO/INRA/ONIL/MADR/ITElv)
      tools/intervention_rules.json   contextual real-time UI intervention rules
      tools/heartbeat_rules.json      proactive background heartbeat alert rules
      <lang>/training.json            {intent_id: [phrases]} -- the MLP training corpus
      <lang>/responds/<group>.json    localized templates / manual-guide cards
      <lang>/reports/<name>.md        multi-block report templates (<!-- block:name -->)
      <lang>/knowledge/<pillar>.json  scientific & Algeria-specific advisory cards
      health_system/                  offline veterinary knowledge & diagnostic engine
      Fodder/                         feed composition, energy/nutrients, animal needs, feed kinds
      Fodder cultivation/             fodder crops, harvest timing & farmer field/storage guide

:func:`load_dataset` parses the tree; :func:`compile_dataset` folds it into the
single **stripped** knowledge document that ``scripts/build_jev_router.py``
encrypts into ``assistant.bin`` (payload ``dataset.enc``, see
``asstant/bundle_crypto``).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

#: Max canonical phrases kept per intent per active language in the compiled payload.
#: ``0`` means "keep every phrase" so the release bundle's exact-match / DYM index
#: matches the full dev tree (no dev-vs-release coverage gap).
SUGGESTION_DIGEST_SIZE = 0
_AUXILIARY_TOOLS_FILES = {
    "science_benchmarks.json",
    "intervention_rules.json",
    "heartbeat_rules.json",
}


def _read_optional_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_fodder_reference(base: str | Path) -> dict[str, dict[str, Any]]:
    """Load structured reference JSON files from ``Fodder/`` and ``Fodder cultivation/``."""
    root = Path(base)
    out: dict[str, dict[str, Any]] = {}
    for key, folder_name in (("fodder", "Fodder"), ("fodder_cultivation", "Fodder cultivation")):
        fdir = root / folder_name
        section: dict[str, Any] = {}
        if fdir.is_dir():
            for jf in sorted(fdir.glob("*.json")):
                section[jf.stem] = json.loads(jf.read_text(encoding="utf-8"))
        out[key] = section
    return out


def load_dataset(base: str | Path) -> dict[str, Any]:
    """Parse the ``dataset/`` tree into a working dict."""
    base = Path(base)
    cfg = json.loads((base / "config.json").read_text(encoding="utf-8"))

    tools: dict[str, dict[str, Any]] = {}
    tools_dir = base / "tools"
    if tools_dir.is_dir():
        for path in sorted(tools_dir.glob("*.json")):
            if path.name in _AUXILIARY_TOOLS_FILES:
                continue
            doc = json.loads(path.read_text(encoding="utf-8"))
            for spec in doc.get("intents") or []:
                iid = str(spec.get("intent_id") or "").strip()
                if iid and iid not in tools:
                    spec.setdefault("group", str(doc.get("group") or path.stem))
                    tools[iid] = spec

    benchmarks = _read_optional_json(tools_dir / "science_benchmarks.json")
    interventions = _read_optional_json(tools_dir / "intervention_rules.json")
    heartbeat_rules = _read_optional_json(tools_dir / "heartbeat_rules.json")

    language_dirs = sorted(
        d.name for d in base.iterdir()
        if d.is_dir() and (d / "training.json").exists()
    )
    training: dict[str, dict[str, list[str]]] = {}
    responds: dict[str, dict[str, dict[str, Any]]] = {}
    reports: dict[str, dict[str, str]] = {}
    knowledge: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for lang in language_dirs:
        tdoc = json.loads((base / lang / "training.json").read_text(encoding="utf-8"))
        training[lang] = {
            str(k).strip(): list(v or [])
            for k, v in (tdoc.get("intents") or {}).items()
            if str(k).strip()
        }
        rdir = base / lang / "responds"
        if rdir.is_dir():
            for rpath in sorted(rdir.glob("*.json")):
                doc = json.loads(rpath.read_text(encoding="utf-8"))
                group = str(doc.get("group") or rpath.stem)
                responds.setdefault(lang, {})[group] = doc
        mdir = base / lang / "reports"
        rep: dict[str, str] = {}
        if mdir.is_dir():
            for mpath in sorted(mdir.glob("*.md")):
                rep[mpath.stem] = mpath.read_text(encoding="utf-8")
        reports[lang] = rep
        kdir = base / lang / "knowledge"
        pillars: dict[str, list[dict[str, Any]]] = {}
        if kdir.is_dir():
            for kpath in sorted(kdir.glob("*.json")):
                kdoc = json.loads(kpath.read_text(encoding="utf-8"))
                pillars[kpath.stem] = [dict(c) for c in (kdoc.get("cards") or []) if isinstance(c, dict)]
        knowledge[lang] = pillars

    return {
        "config": cfg,
        "tools": tools,
        "benchmarks": benchmarks,
        "interventions": interventions,
        "heartbeat_rules": heartbeat_rules,
        "training": training,
        "responds": responds,
        "reports": reports,
        "knowledge": knowledge,
    }


def _digest(phrases: list[str], limit: int = SUGGESTION_DIGEST_SIZE) -> list[str]:
    out: list[str] = []
    for p in phrases or []:
        raw = str(p or "").strip()
        if raw and raw not in out:
            out.append(raw)
        if limit and len(out) >= limit:
            break
    return out


def compile_dataset(
    ds: dict[str, Any],
    tools_by_intent: dict[str, dict[str, Any]] | None = None,
    active_lcs: list[str] | None = None,
) -> dict[str, Any]:
    """Fold the loaded tree into the stripped ``assistant_dataset_v1`` document."""
    cfg = ds["config"]
    lc_map = dict(cfg.get("language_codes") or {})
    if active_lcs is None:
        active_lcs = [str(lc_map.get(n, n)) for n in (cfg.get("active_languages") or [])]
    active_names = set(cfg.get("active_languages") or [])
    tools_by_intent = tools_by_intent if tools_by_intent is not None else ds["tools"]

    conf = cfg.get("confidence") or {}
    ui = cfg.get("ui_templates") or {}
    runtime_cfg: dict[str, Any] = {
        "confidence_threshold": float(conf.get("execute_min", 0.60)),
        "suggestion_min_threshold": float(conf.get("suggest_min", 0.25)),
        "did_you_mean_min": float(conf.get("did_you_mean_min", 0.42)),
        "max_suggestions": int(conf.get("max_suggestions", 2)),
        "short_query_rules": dict(cfg.get("short_query_rules") or {}),
        "active_languages": list(cfg.get("active_languages") or []),
        "disabled_languages": list(cfg.get("disabled_languages") or []),
        "language_codes": lc_map,
        "app_profile": cfg.get("app_profile") or {},
        "synonyms": cfg.get("synonyms") or {},
        "did_you_mean": ui.get("did_you_mean") or {},
        "fallback": ui.get("fallback") or {},
        "disabled": ui.get("disabled") or {},
        "suggested_commands": ui.get("suggested_commands") or {},
        "nav_targets": cfg.get("nav_targets") or {},
        "setting_aliases": cfg.get("setting_aliases") or {},
    }

    lang_names = sorted(ds["training"].keys())
    training = ds["training"]
    responds = ds["responds"]

    intents: list[dict[str, Any]] = []
    topics: list[dict[str, Any]] = []
    for iid, spec in tools_by_intent.items():
        base = {
            "intent": iid,
            "group": str(spec.get("group") or iid),
            "group_label": spec.get("group_label") or iid,
            "action_id": str(spec.get("action_id") or ""),
            "required_params": list(spec.get("required_params") or []),
            "type": str(spec.get("type") or "action"),
            "nav_target": str(spec.get("nav_target") or ""),
        }
        if spec.get("thresholds") is not None:
            base["thresholds"] = spec["thresholds"]
        if spec.get("report_template"):
            base["report_template"] = str(spec["report_template"])

        digest: list[str] = []
        for lang in lang_names:
            if lang in active_names:
                digest.extend(_digest(training.get(lang, {}).get(iid, [])))
        base["examples"] = digest

        if base["type"] == "manual_guide":
            base.pop("examples")
            topic = {
                "id": iid,
                "group": base["group"],
                "nav_target": base["nav_target"],
                "questions": digest,
            }
            for field in ("badge", "title", "subtitle", "summary", "steps", "nav_label"):
                merged: dict[str, Any] = {}
                for lang in lang_names:
                    card = (responds.get(lang, {}).get("manual_guides", {}).get("intents") or {}).get(iid, {}).get("card") or {}
                    value = card.get(field)
                    if value not in (None, "", []):
                        merged[lc_map.get(lang, lang)] = value
                if merged:
                    topic[field] = merged
            topics.append(topic)
            continue

        base["templates"] = _merge_templates(responds, lang_names, iid, lc_map)
        intents.append(base)

    # Active-language scientific knowledge cards (pre-embedded during bundle build).
    knowledge_cards: list[dict[str, Any]] = []
    for lang in lang_names:
        if lang not in active_names:
            continue
        lc = str(lc_map.get(lang, lang))
        pillars = (ds.get("knowledge") or {}).get(lang) or {}
        for pillar_name, cards in sorted(pillars.items()):
            for card in cards:
                entry = dict(card)
                entry["lang"] = lc
                entry.setdefault("category", pillar_name)
                knowledge_cards.append(entry)

    payload = {
        "format": "assistant_dataset_v1",
        "version": str(cfg.get("version") or ""),
        "active_languages": list(cfg.get("active_languages") or []),
        "disabled_languages": list(cfg.get("disabled_languages") or []),
        "language_codes": lc_map,
        "config": runtime_cfg,
        "intents": intents,
        "topics": topics,
        "reports": {
            lc_map.get(lang, lang): {name: text for name, text in ds["reports"].get(lang, {}).items()}
            for lang in lang_names
        },
        "benchmarks": ds.get("benchmarks") or {},
        "interventions": ds.get("interventions") or {},
        "heartbeat_rules": ds.get("heartbeat_rules") or {},
        "knowledge_cards": knowledge_cards,
    }
    return payload


def _merge_templates(
    responds: dict[str, dict[str, dict[str, Any]]],
    lang_names: list[str],
    iid: str,
    lc_map: dict[str, str],
) -> dict[str, dict[str, str]]:
    """Merge per-language ``templates`` (state -> text) into ``{state: {lc: text}}``."""
    merged: dict[str, dict[str, str]] = {}
    for lang, groups in responds.items():
        lc = str(lc_map.get(lang, lang))
        for _group, doc in groups.items():
            entry = (doc.get("intents") or {}).get(iid) or {}
            for state, text in (entry.get("templates") or {}).items():
                if text:
                    merged.setdefault(str(state), {})[lc] = str(text)
    return merged
