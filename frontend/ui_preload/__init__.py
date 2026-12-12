"""Empty / blank UI building block catalog for frontend/ui_preload/.

Mirrors the neutral JS shells declared in ``frontend/ui_preload/blocks.js`` so
Python services, the Addon SDK, and the AI Harness can inspect available blank
UI blocks and compose new pages or widgets cleanly.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

FRONTEND_BLOCKS_JS_PATH = Path(__file__).resolve().parent / "blocks.js"

FRONTEND_UI_CATALOG: dict[str, dict[str, Any]] = {
    "emptyState": {
        "js": "GT.preload.emptyState",
        "css_class": ".empty-state",
        "options": ["title", "text", "cls"],
        "description": "Empty neutral state placeholder box.",
    },
    "head": {
        "js": "GT.preload.head",
        "css_class": ".page-head",
        "options": ["title", "subline", "actions", "cls"],
        "description": "Empty page header shell (title, subtitle, right actions).",
    },
    "section": {
        "js": "GT.preload.section",
        "css_class": ".section",
        "options": ["title", "body", "aside", "cls"],
        "description": "Empty titled page section container.",
    },
    "panel": {
        "js": "GT.preload.panel",
        "css_class": ".panel",
        "options": ["title", "aside", "actions", "body", "foot", "cls"],
        "description": "Empty bordered card panel with header, body, and optional footer.",
    },
    "toolbar": {
        "js": "GT.preload.toolbar",
        "css_class": ".toolbar",
        "options": ["left", "note", "actions", "grow", "cls", "role", "ariaLabel"],
        "description": "Empty horizontal action and filter toolbar.",
    },
    "tabs": {
        "js": "GT.preload.tabs",
        "css_class": ".tabs",
        "options": ["items", "active", "dataAttr", "cls", "ariaLabel"],
        "description": "Empty tab bar container.",
    },
    "quickBar": {
        "js": "GT.preload.quickBar",
        "css_class": ".toolbar.sp-quick-bar",
        "options": ["items", "active", "ariaLabel"],
        "description": "Empty route chip navigation strip.",
    },
    "kpiStrip": {
        "js": "GT.preload.kpiStrip",
        "css_class": ".kpi-strip",
        "options": ["items", "three", "stack", "cls"],
        "description": "Empty multi-column KPI strip.",
    },
    "kpiCard": {
        "js": "GT.preload.kpiCard",
        "css_class": ".gt-wcard-metrics",
        "options": ["items", "cls"],
        "description": "Empty compact metric grid cards.",
    },
    "table": {
        "js": "GT.preload.table",
        "css_class": ".table-wrap > table.t",
        "options": ["columns", "rows", "emptyTitle", "emptyText", "rowClass", "cls"],
        "description": "Empty data table with header alignment and empty-state row.",
    },
    "formFields": {
        "js": "GT.preload.formFields",
        "css_class": ".settings-grid > .fld",
        "options": ["fields", "values", "submitLabel", "gridCls"],
        "description": "Empty responsive input/select/textarea grid.",
    },
    "calcPanel": {
        "js": "GT.preload.calcPanel",
        "css_class": ".panel [data-calc-form]",
        "options": ["title", "fields", "values", "previewHtml", "results", "actions", "standaloneForm"],
        "description": "Empty calculator panel combining form inputs, live preview, and result KPIs.",
    },
    "chartShell": {
        "js": "GT.preload.chartShell",
        "css_class": ".chart",
        "options": ["kind", "points", "items", "colors", "height", "label", "emptyTitle", "emptyText"],
        "description": "Empty SVG chart wrapper around Charts.line / Charts.bars.",
    },
    "widgetCard": {
        "js": "GT.preload.widgetCard",
        "css_class": ".gt-wcard",
        "options": [
            "addon", "theme", "icon", "title", "subtitle", "headerHtml",
            "heroValue", "heroUnit", "heroNote", "metrics", "bodyHtml",
            "actionsHtml", "footerHtml", "footLeft", "pageRoute",
            "animated", "focusable", "emptySlots",
        ],
        "description": "Empty animated dashboard/slot widget shell supporting glass, forest, and surface themes.",
    },
    "functionPanel": {
        "js": "GT.preload.functionPanel",
        "css_class": ".gt-fn-panel",
        "options": [
            "addon", "id", "theme", "icon", "title", "subtitle", "badge",
            "actions", "body", "foot", "collapsible", "collapsed", "compact", "cls",
        ],
        "description": "Dynamic responsive function panel container for embedding into existing pages.",
    },
    "shapeBadge": {
        "js": "GT.preload.shapeBadge",
        "css_class": ".shape-badge",
        "options": ["shape", "containerType", "label", "length_m", "width_m", "depth_m", "dimParts"],
        "description": "Neutral geometry SVG badge (rectangle, square, l_shape, circle_oval).",
    },
    "modeSelector": {
        "js": "GT.preload.modeSelector",
        "css_class": ".sp-mode-grid",
        "options": ["name", "options", "selectedValue", "radioAttr", "toggle", "gridCls", "cardCls", "cls"],
        "description": "Neutral radio card selector shell with optional switch.",
    },
    "headcountCard": {
        "js": "GT.preload.headcountCard",
        "css_class": ".sp-headcount-card",
        "options": ["label", "formattedCount", "count", "unit", "note", "deltas", "deltaAttr", "inputAttr", "inputValue", "inputLabel", "applyAttr", "applyLabel", "settingsRoute", "settingsLabel", "displayAttr", "cls"],
        "description": "Neutral count display and quick adjustment card.",
    },
    "groupPartitionView": {
        "js": "GT.preload.groupPartitionView",
        "css_class": ".sp-group-view",
        "options": ["buckets", "groupingMode", "modeLabel", "activeBucketId", "unit", "batchLabel", "summaryText", "emptyTitle", "emptyText", "filterAttr", "clearFilterAttr", "clearLabel", "createAttr", "createLabel", "settingsRoute", "settingsLabel", "criteriaFormatter", "cls"],
        "description": "Neutral unconditional & conditional group cards view.",
    },
    "criteriaConfigurator": {
        "js": "GT.preload.criteriaConfigurator",
        "css_class": ".sp-criteria-box",
        "options": ["groupingMode", "modeName", "modeOptions", "modeAttr", "scalePresets", "scalePresetLabel", "scalePresetAttr", "dimensions", "dimensionAttr", "dimensionsTitle", "optionSections", "customDimensionsTitle", "customDimensions", "customLabels", "alwaysShowCriteria", "showCustomBuilder", "cls"],
        "description": "Neutral grouping criteria & option configurator.",
    },
    "alertBanner": {
        "js": "GT.preload.alertBanner",
        "css_class": ".alert-band",
        "options": ["title", "message", "severity", "icon", "role", "cls"],
        "description": "Neutral alert banner shell.",
    },
    "inseminationRecordsPanel": {
        "js": "GT.preload.inseminationRecordsPanel",
        "css_class": ".ia-records-shell",
        "options": ["alert", "records", "columns", "emptyTitle", "emptyText", "formId", "formTitle", "errorId", "fields", "values", "fieldsHtml", "extraFieldsHtml", "gridCls", "submitLabel", "cancelLabel", "cancelId", "editing", "cls"],
        "description": "Neutral breeding attempt records table, alert slot, and entry form shell.",
    },
    "subjectTag": {
        "js": "GT.preload.subjectTag",
        "css_class": ".tag",
        "options": ["number", "href", "dataGo", "phase", "size", "plain", "alertCount", "tip", "ariaLabel", "cls", "attrs", "tagName"],
        "description": "Neutral identification tag icon shell.",
    },
}


def list_ui_blocks() -> list[dict[str, Any]]:
    return [{"name": key, **spec} for key, spec in FRONTEND_UI_CATALOG.items()]


def get_ui_block_spec(name: str) -> dict[str, Any] | None:
    return FRONTEND_UI_CATALOG.get(str(name or "").strip())


__all__ = [
    "FRONTEND_BLOCKS_JS_PATH",
    "FRONTEND_UI_CATALOG",
    "list_ui_blocks",
    "get_ui_block_spec",
]
