"""Custom user-trained assistant knowledge: facts, conditions, and calculations.

Entries are stored per-language (``ar``, ``fr``, ``en``) in SQLite without
requiring cross-language translation: an entry added in Arabic responds in
Arabic, an entry added in French responds in French, and an entry added in
English responds in English.
"""
from __future__ import annotations

import ast
import math
import re
from datetime import date, timedelta
from typing import Any

from backend.core import logic as L

SUPPORTED_ENTRY_TYPES = ("fact", "condition", "calculation")
SUPPORTED_LANGS = ("ar", "fr", "en")

_AR_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_AR_ALEF_RE = re.compile(r"[أإآ]")
_AR_DIGITS_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫،", "01234567890123456789..")
_FR_ACCENTS_MAP = str.maketrans(
    "àâäáãåçéèêëíìîïñóòôöõúùûüýÿœæ",
    "aaaaaaceeeeiiiinooooouuuuyyoa",
)
_PUNCT_RE = re.compile(r"[^\w\u0600-\u06FF]+", re.UNICODE)
_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_AR_PREFIXES = ("ال", "وال", "بال", "كال", "لال", "فال", "و", "ب", "ل", "ف", "ك")

_STOPWORDS = {
    # French
    "le", "la", "les", "un", "une", "des", "de", "du", "d", "l", "et", "ou",
    "est", "sont", "a", "au", "aux", "en", "dans", "pour", "par", "sur", "avec",
    "ce", "cet", "cette", "ces", "mon", "ma", "mes", "quel", "quelle", "quels",
    "quelles", "comment", "combien", "pourquoi", "quand", "si", "que", "qui",
    "il", "elle", "je", "tu", "nous", "vous", "me", "moi",
    # English
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to", "for",
    "of", "and", "or", "with", "what", "how", "when", "why", "if", "my", "do",
    # Arabic
    "في", "من", "الى", "على", "عن", "مع", "هل", "ما", "ماذا", "كيف", "كم",
    "لماذا", "متى", "اذا", "لو", "ان", "هو", "هي", "هذا", "هذه", "التي", "الذي",
    "او", "و", "لي", "انا", "عند", "عندي", "كل",
}

_SAFE_FUNCS: dict[str, Any] = {
    "round": round,
    "min": min,
    "max": max,
    "abs": abs,
    "sqrt": math.sqrt,
    "int": int,
    "float": float,
    "pow": pow,
}

VARIABLE_CATALOG: list[dict[str, Any]] = [
    {"name": "cows_count", "label_fr": "Nombre de vaches", "label_ar": "عدد الأبقار", "category": "herd", "sample": 20},
    {"name": "heifers_count", "label_fr": "Nombre de génisses", "label_ar": "عدد العجلات", "category": "herd", "sample": 6},
    {"name": "calves_count", "label_fr": "Nombre de veaux", "label_ar": "عدد العجول", "category": "herd", "sample": 8},
    {"name": "total_animals", "label_fr": "Total animaux", "label_ar": "إجمالي الحيوانات", "category": "herd", "sample": 34},
    {"name": "lactating_cows", "label_fr": "Vaches en lactation", "label_ar": "الأبقار الحلوب", "category": "herd", "sample": 15},
    {"name": "dry_cows", "label_fr": "Vaches taries", "label_ar": "الأبقار الجافة", "category": "herd", "sample": 3},
    {"name": "pregnant_cows", "label_fr": "Vaches gestantes", "label_ar": "الأبقار الحوامل", "category": "herd", "sample": 10},
    {"name": "milk_today", "label_fr": "Lait du jour (L)", "label_ar": "حليب اليوم (ل)", "category": "milk", "sample": 320.0},
    {"name": "milk_avg_7d", "label_fr": "Moyenne lait 7j (L/j)", "label_ar": "متوسط الحليب 7 أيام (ل/يوم)", "category": "milk", "sample": 310.0},
    {"name": "milk_avg_30d", "label_fr": "Moyenne lait 30j (L/j)", "label_ar": "متوسط الحليب 30 يومًا (ل/يوم)", "category": "milk", "sample": 300.0},
    {"name": "milk_per_cow", "label_fr": "Lait / vache / jour (L)", "label_ar": "الحليب / بقرة / يوم (ل)", "category": "milk", "sample": 21.3},
    {"name": "milk_price", "label_fr": "Prix du lait (DA/L)", "label_ar": "سعر الحليب (دج/ل)", "category": "milk", "sample": 65.0},
    {"name": "milk_drop_pct_7d", "label_fr": "Baisse lait 7j (%)", "label_ar": "نسبة انخفاض الحليب 7 أيام (%)", "category": "milk", "sample": 0.0},
    {"name": "scc_max", "label_fr": "Cellules somatiques max", "label_ar": "أعلى خلايا جسدية", "category": "health", "sample": 120000.0},
    {"name": "active_withdrawals_count", "label_fr": "Lait à écarter (nb)", "label_ar": "حليب مستبعد (العدد)", "category": "health", "sample": 0},
    {"name": "overdue_tasks_count", "label_fr": "Tâches en retard", "label_ar": "المهام المتأخرة", "category": "alerts", "sample": 0},
    {"name": "alert_ia_count", "label_fr": "Alertes IA", "label_ar": "تنبيهات التلقيح", "category": "alerts", "sample": 1},
    {"name": "alert_dg_count", "label_fr": "Alertes diagnostic gestation", "label_ar": "تنبيهات فحص الحمل", "category": "alerts", "sample": 1},
    {"name": "alert_calving_count", "label_fr": "Vêlages proches", "label_ar": "ولادات قريبة", "category": "alerts", "sample": 1},
    {"name": "alert_dry_count", "label_fr": "Tarissements proches", "label_ar": "تجفيف قريب", "category": "alerts", "sample": 1},
    {"name": "alert_weaning_count", "label_fr": "Sevrages proches", "label_ar": "فطام قريب", "category": "alerts", "sample": 0},
    {"name": "revenue_30d", "label_fr": "Recettes 30j (DA)", "label_ar": "مداخيل 30 يومًا (دج)", "category": "finance", "sample": 500000.0},
    {"name": "expenses_30d", "label_fr": "Dépenses 30j (DA)", "label_ar": "مصاريف 30 يومًا (دج)", "category": "finance", "sample": 280000.0},
    {"name": "margin_30d", "label_fr": "Marge nette 30j (DA)", "label_ar": "الهامش الصافي 30 يومًا (دج)", "category": "finance", "sample": 220000.0},
    {"name": "feed_cost_30d", "label_fr": "Coût alimentation 30j (DA)", "label_ar": "تكلفة العلف 30 يومًا (دج)", "category": "finance", "sample": 180000.0},
    {"name": "feed_cost_share_pct", "label_fr": "Part alimentation (%)", "label_ar": "نسبة تكلفة العلف (%)", "category": "finance", "sample": 64.3},
    {"name": "species_animals_count", "label_fr": "Effectif autres espèces", "label_ar": "عدد الأنواع الأخرى", "category": "herd", "sample": 45},
    {"name": "species_sick_count", "label_fr": "Malades (autres espèces)", "label_ar": "الحالات المريضة (الأنواع الأخرى)", "category": "health", "sample": 0},
    {"name": "species_withdrawals_count", "label_fr": "Attentes actives (autres espèces)", "label_ar": "مدد الانتظار (الأنواع الأخرى)", "category": "health", "sample": 0},
    {"name": "species_production_30d", "label_fr": "Production espèces 30j", "label_ar": "إنتاج الأنواع 30 يومًا", "category": "species", "sample": 120.0},
    {"name": "species_production_revenue_30d", "label_fr": "Recettes production espèces 30j (DA)", "label_ar": "مداخيل إنتاج الأنواع 30 يومًا (دج)", "category": "finance", "sample": 45000.0},
    {"name": "crops_active_count", "label_fr": "Cultures actives", "label_ar": "المحاصيل النشطة", "category": "crops", "sample": 2},
    {"name": "crops_area_ha", "label_fr": "Surface cultivée (ha)", "label_ar": "المساحة المزروعة (هـ)", "category": "crops", "sample": 5.5},
    {"name": "crops_harvested_30d_kg", "label_fr": "Récolte nette 30j (kg)", "label_ar": "الحصاد الصافي 30 يومًا (كغ)", "category": "crops", "sample": 1500.0},
    {"name": "warehouse_items_count", "label_fr": "Articles en entrepôt", "label_ar": "أصناف المستودع", "category": "warehouse", "sample": 12},
    {"name": "warehouse_low_stock_count", "label_fr": "Articles en stock bas", "label_ar": "أصناف بمخزون منخفض", "category": "warehouse", "sample": 1},
    {"name": "warehouse_total_value", "label_fr": "Valeur totale entrepôt (DA)", "label_ar": "قيمة مخزون المستودع (دج)", "category": "warehouse", "sample": 125000.0},
    {"name": "x", "label_fr": "1er nombre de la question", "label_ar": "أول رقم في السؤال", "category": "input", "sample": 10.0},
    {"name": "y", "label_fr": "2e nombre de la question", "label_ar": "ثاني رقم في السؤال", "category": "input", "sample": 5.0},
    {"name": "z", "label_fr": "3e nombre de la question", "label_ar": "ثالث رقم في السؤال", "category": "input", "sample": 2.0},
]

_SAMPLE_VARS: dict[str, Any] = {v["name"]: v["sample"] for v in VARIABLE_CATALOG}
_SAMPLE_VARS.update({"n1": 10.0, "n2": 5.0, "n3": 2.0})


def normalize_text(text: str) -> str:
    s = str(text or "").strip().lower().translate(_AR_DIGITS_MAP)
    s = _AR_DIACRITICS_RE.sub("", s)
    s = _AR_ALEF_RE.sub("ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    s = s.translate(_FR_ACCENTS_MAP)
    s = _PUNCT_RE.sub(" ", s)
    return " ".join(s.split())


def detect_lang(text: str, default: str = "fr") -> str:
    s = str(text or "")
    if re.search(r"[\u0600-\u06FF]", s):
        return "ar"
    norm = normalize_text(s)
    en_hits = sum(1 for w in ("the", "how", "what", "when", "calculate", "if", "cows", "milk") if f" {w} " in f" {norm} ")
    fr_hits = sum(1 for w in ("le", "la", "les", "comment", "combien", "calcul", "si", "vache", "lait") if f" {w} " in f" {norm} ")
    if en_hits > fr_hits:
        return "en"
    if fr_hits > 0:
        return "fr"
    return default if default in SUPPORTED_LANGS else "fr"


def _stem_token(tok: str) -> str:
    if len(tok) > 3 and re.search(r"[\u0600-\u06FF]", tok):
        for p in _AR_PREFIXES:
            if tok.startswith(p) and len(tok) - len(p) >= 2:
                return tok[len(p):]
    if len(tok) > 4 and tok.endswith("s"):
        return tok[:-1]
    return tok


def _tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    toks = [t for t in norm.split() if t and t not in _STOPWORDS and not _NUMBER_RE.fullmatch(t)]
    if not toks:
        toks = [t for t in norm.split() if t and not _NUMBER_RE.fullmatch(t)]
    return [_stem_token(t) for t in toks]


def _char_ngrams(text: str, n: int = 3) -> set[str]:
    s = f" {normalize_text(text)} "
    if len(s) <= n:
        return {s}
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def score_phrase_match(query: str, candidate: str) -> float:
    nq = normalize_text(query)
    nc = normalize_text(candidate)
    if not nq or not nc:
        return 0.0
    if nq == nc:
        return 1.0
    if nc in nq or nq in nc:
        ratio = min(len(nq), len(nc)) / max(len(nq), len(nc))
        return 0.80 + 0.18 * ratio
    qt = set(_tokenize(query))
    ct = set(_tokenize(candidate))
    if qt and ct:
        inter = len(qt & ct)
        if inter:
            prec = inter / len(qt)
            rec = inter / len(ct)
            f1 = (2 * prec * rec) / (prec + rec)
            if f1 >= 0.35:
                return min(0.92, 0.45 + 0.47 * f1)
    qg = _char_ngrams(nq)
    cg = _char_ngrams(nc)
    if qg and cg:
        jacc = len(qg & cg) / len(qg | cg)
        if jacc >= 0.28:
            return min(0.84, 0.30 + 0.60 * jacc)
    return 0.0


# ------------------------------------------------------------------ Safe AST evaluator
_ALLOWED_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a ** b,
}
_ALLOWED_UNARYOPS = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
    ast.Not: lambda a: not a,
}
_ALLOWED_CMPS = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
}


def _eval_node(node: ast.AST, env: dict[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float, bool, str)):
            return node.value
        raise ValueError("Constante non autorisée dans l'expression.")
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in ("true", "True"):
            return True
        if node.id in ("false", "False"):
            return False
        raise ValueError(f"Variable inconnue : {node.id}")
    if isinstance(node, ast.BinOp):
        op_fn = _ALLOWED_BINOPS.get(type(node.op))
        if op_fn is None:
            raise ValueError("Opérateur arithmétique non autorisé.")
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if isinstance(node.op, ast.Pow) and isinstance(right, (int, float)) and abs(right) > 12:
            raise ValueError("Exposant trop élevé.")
        return op_fn(left, right)
    if isinstance(node, ast.UnaryOp):
        op_fn = _ALLOWED_UNARYOPS.get(type(node.op))
        if op_fn is None:
            raise ValueError("Opérateur unaire non autorisé.")
        return op_fn(_eval_node(node.operand, env))
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            res = True
            for val in node.values:
                res = _eval_node(val, env)
                if not res:
                    return False
            return bool(res)
        if isinstance(node.op, ast.Or):
            for val in node.values:
                res = _eval_node(val, env)
                if res:
                    return True
            return False
        raise ValueError("Opérateur logique non autorisé.")
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, env)
        for op, comp in zip(node.ops, node.comparators):
            cmp_fn = _ALLOWED_CMPS.get(type(op))
            if cmp_fn is None:
                raise ValueError("Opérateur de comparaison non autorisé.")
            right = _eval_node(comp, env)
            if not cmp_fn(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        return _eval_node(node.body, env) if _eval_node(node.test, env) else _eval_node(node.orelse, env)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
            raise ValueError("Fonction non autorisée dans l'expression.")
        if node.keywords:
            raise ValueError("Arguments nommés non autorisés.")
        fn = _SAFE_FUNCS[node.func.id]
        args = [_eval_node(a, env) for a in node.args]
        return fn(*args)
    raise ValueError("Expression non autorisée.")


def _normalize_expr_syntax(expr: str) -> str:
    s = str(expr or "").strip().translate(_AR_DIGITS_MAP)
    # Friendly logical operators for users writing conditions
    s = re.sub(r"\bAND\b|&&", " and ", s, flags=re.IGNORECASE)
    s = re.sub(r"\bOR\b|\|\|", " or ", s, flags=re.IGNORECASE)
    s = re.sub(r"\bNOT\b", " not ", s, flags=re.IGNORECASE)
    s = s.replace("×", "*").replace("÷", "/")
    return s


def safe_eval_expr(expr: str, variables: dict[str, Any], mode: str = "math") -> Any:
    cleaned = _normalize_expr_syntax(expr)
    if not cleaned:
        raise ValueError("Expression vide.")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Syntaxe invalide : {exc.msg}") from None
    try:
        val = _eval_node(tree, variables)
    except ZeroDivisionError:
        raise ValueError("Division par zéro dans la formule.") from None
    if mode == "bool":
        return bool(val)
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, (int, float)):
        if not math.isfinite(float(val)):
            raise ValueError("Résultat numérique non fini.")
        return float(val)
    return val


def validate_expr(expr: str, mode: str = "math") -> None:
    safe_eval_expr(expr, _SAMPLE_VARS, mode=mode)


# ------------------------------------------------------------------ Live farm context
def extract_numbers(text: str) -> list[float]:
    s = str(text or "").translate(_AR_DIGITS_MAP)
    nums: list[float] = []
    for m in _NUMBER_RE.findall(s):
        try:
            nums.append(float(m))
        except ValueError:
            pass
    return nums


def collect_farm_variables(db, today: date | None = None, user_message: str = "") -> dict[str, Any]:
    ref_today = today or date.today()
    vars_map: dict[str, Any] = {v["name"]: 0.0 for v in VARIABLE_CATALOG}
    nums = extract_numbers(user_message)
    vars_map["x"] = nums[0] if len(nums) >= 1 else 0.0
    vars_map["y"] = nums[1] if len(nums) >= 2 else 0.0
    vars_map["z"] = nums[2] if len(nums) >= 3 else 0.0
    vars_map["n1"] = vars_map["x"]
    vars_map["n2"] = vars_map["y"]
    vars_map["n3"] = vars_map["z"]

    if db is None:
        return vars_map

    cfg = db.settings()
    cows = db.rows("cows")
    heifers = db.rows("heifers")
    calves = db.rows("calves")
    milk_rows = db.rows("milk", "day")

    vars_map["cows_count"] = len(cows)
    vars_map["heifers_count"] = len(heifers)
    vars_map["calves_count"] = len(calves)
    vars_map["total_animals"] = len(cows) + len(heifers) + len(calves)

    dry_cows = 0
    pregnant_cows = 0
    for c in cows:
        if c.get("iaf"):
            pregnant_cows += 1
        elif c.get("dry_date") and (L._d(c, "dry_date") or ref_today) <= ref_today:
            dry_cows += 1
    vars_map["dry_cows"] = dry_cows
    vars_map["pregnant_cows"] = pregnant_cows

    latest_milk = milk_rows[-1] if milk_rows else None
    milk_today = float(latest_milk.get("delivered") or 0.0) if latest_milk else 0.0
    lactating = float(latest_milk.get("lactating") or 0.0) if latest_milk else max(0, len(cows) - dry_cows)
    vars_map["lactating_cows"] = lactating
    vars_map["milk_today"] = round(milk_today, 2)
    vars_map["milk_price"] = float(cfg.get("milk_price") or 0.0)

    per_cow = L.herd_recent_avg(milk_rows, ref_today, 30)
    if per_cow is None:
        per_cow = L.herd_recent_avg(milk_rows, ref_today, 7)
    start_7 = (ref_today - timedelta(days=7)).isoformat()
    start_30_milk = (ref_today - timedelta(days=30)).isoformat()
    vals_7 = [float(r["delivered"]) for r in milk_rows if str(r.get("day") or "") >= start_7 and r.get("delivered") not in (None, "")]
    vals_30 = [float(r["delivered"]) for r in milk_rows if str(r.get("day") or "") >= start_30_milk and r.get("delivered") not in (None, "")]
    avg7_liters = (sum(vals_7) / len(vals_7)) if vals_7 else 0.0
    avg30_liters = (sum(vals_30) / len(vals_30)) if vals_30 else 0.0
    vars_map["milk_avg_7d"] = round(avg7_liters, 2)
    vars_map["milk_avg_30d"] = round(avg30_liters, 2)
    vars_map["milk_per_cow"] = round(float(per_cow or 0.0), 2)
    if avg7_liters > 0 and milk_today > 0:
        vars_map["milk_drop_pct_7d"] = round(max(0.0, (avg7_liters - milk_today) / avg7_liters * 100.0), 2)

    stats = L.herd_stats(cows, calves, heifers, ref_today, cfg)
    vars_map["alert_ia_count"] = len(stats.get("alert_ia") or [])
    vars_map["alert_dg_count"] = len(stats.get("alert_dg") or [])
    vars_map["alert_calving_count"] = len(stats.get("alert_calving") or [])
    vars_map["alert_dry_count"] = len(stats.get("alert_dry") or [])
    vars_map["alert_weaning_count"] = len(stats.get("alert_weaning") or [])

    events = db.health_events()
    scc_vals = [float(e["somatic_cell_count"]) for e in events if e.get("somatic_cell_count") is not None]
    vars_map["scc_max"] = max(scc_vals) if scc_vals else 0.0
    vars_map["active_withdrawals_count"] = len(db.active_withdrawals(ref_today))
    vars_map["overdue_tasks_count"] = len([
        t for t in db.rows("care_tasks", "due_date")
        if not t.get("completed") and L._d(t, "due_date") and L._d(t, "due_date") < ref_today
    ])

    start_30 = (ref_today - timedelta(days=30)).isoformat()
    tx = [r for r in db.rows("transactions", "day") if str(r.get("day") or "") >= start_30]
    costs = [r for r in db.rows("costs", "date") if str(r.get("date") or "") >= start_30]
    payments = [p for p in db.rows("milk_center_payments", "day") if str(p.get("day") or "") >= start_30]
    tx_income = sum(
        float(r.get("amount") or 0.0) for r in tx
        if str(r.get("tx_type") or "expense").strip().lower() == "income"
    )
    tx_expense_rows = [
        r for r in tx
        if str(r.get("tx_type") or "expense").strip().lower() != "income"
    ]
    cost_income = sum(
        float(r.get("amount") or 0.0) for r in costs
        if str(r.get("tx_type") or "expense").strip().lower() == "income"
    )
    cost_expense_rows = [
        r for r in costs
        if str(r.get("tx_type") or "expense").strip().lower() != "income"
    ]
    revenue_30d = sum(float(p.get("amount_paid") or 0.0) for p in payments) + tx_income + cost_income
    tx_exp = sum(float(r.get("amount") or 0.0) for r in tx_expense_rows)
    cost_exp = sum(float(r.get("amount") or 0.0) for r in cost_expense_rows)
    expenses_30d = tx_exp + cost_exp
    feed_exp = sum(
        float(r.get("amount") or 0.0) for r in tx_expense_rows
        if "alim" in str(r.get("category") or "").lower() or "feed" in str(r.get("category") or "").lower() or "علف" in str(r.get("category") or "")
    ) + sum(
        float(r.get("amount") or 0.0) for r in cost_expense_rows
        if "feed" in str(r.get("category") or "").lower() or "alim" in str(r.get("category") or "").lower() or "علف" in str(r.get("category") or "")
    )
    vars_map["revenue_30d"] = round(revenue_30d, 2)
    vars_map["expenses_30d"] = round(expenses_30d, 2)
    vars_map["margin_30d"] = round(revenue_30d - expenses_30d, 2)
    vars_map["feed_cost_30d"] = round(feed_exp, 2)
    vars_map["feed_cost_share_pct"] = round((feed_exp / expenses_30d * 100.0) if expenses_30d > 0 else 0.0, 2)

    # Multi-species, crops, and warehouse metrics
    try:
        sp_rows = [dict(r) for r in db.con.execute("SELECT count, status FROM species_animals").fetchall()]
        active_sp = [r for r in sp_rows if str(r.get("status") or "active").lower() not in {"sold", "dead", "deceased", "culled", "archived"}]
        vars_map["species_animals_count"] = sum(int(r.get("count") or 1) for r in active_sp)
        vars_map["species_sick_count"] = sum(int(r.get("count") or 1) for r in active_sp if str(r.get("status") or "").lower() == "sick")
    except Exception:
        pass
    try:
        today_iso = ref_today.isoformat()
        wrow = db.con.execute(
            "SELECT COUNT(*) AS n FROM species_health_logs "
            "WHERE withdrawal_until IS NOT NULL AND TRIM(withdrawal_until)!='' AND event_date<=? AND ?<=withdrawal_until",
            (today_iso, today_iso),
        ).fetchone()
        vars_map["species_withdrawals_count"] = int(wrow["n"] or 0) if wrow else 0
    except Exception:
        pass
    try:
        prow = db.con.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS qty, COALESCE(SUM(revenue_amount), 0) AS rev "
            "FROM species_production_logs WHERE log_date >= ?",
            (start_30,),
        ).fetchone()
        if prow:
            vars_map["species_production_30d"] = round(float(prow["qty"] or 0.0), 2)
            vars_map["species_production_revenue_30d"] = round(float(prow["rev"] or 0.0), 2)
    except Exception:
        pass
    try:
        crow = db.con.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(area_ha), 0) AS area FROM crop_cultivations WHERE status='active'"
        ).fetchone()
        if crow:
            vars_map["crops_active_count"] = int(crow["n"] or 0)
            vars_map["crops_area_ha"] = round(float(crow["area"] or 0.0), 2)
        hrow = db.con.execute(
            "SELECT COALESCE(SUM(net_yield_kg), 0) AS kg FROM crop_harvests WHERE harvest_date >= ?",
            (start_30,),
        ).fetchone()
        if hrow:
            vars_map["crops_harvested_30d_kg"] = round(float(hrow["kg"] or 0.0), 2)
    except Exception:
        pass
    try:
        wh_rows = [dict(r) for r in db.con.execute("SELECT quantity, min_stock_threshold, unit_cost FROM warehouse_items").fetchall()]
        vars_map["warehouse_items_count"] = len(wh_rows)
        vars_map["warehouse_low_stock_count"] = sum(
            1 for w in wh_rows
            if float(w.get("min_stock_threshold") or 0) > 0 and float(w.get("quantity") or 0) <= float(w.get("min_stock_threshold") or 0)
        )
        vars_map["warehouse_total_value"] = round(
            sum(float(w.get("quantity") or 0.0) * float(w.get("unit_cost") or 0.0) for w in wh_rows), 2
        )
    except Exception:
        pass

    return vars_map


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _format_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def _render_template(template: str, variables: dict[str, Any]) -> str:
    formatted = {
        k: (_format_num(v) if isinstance(v, float) else v)
        for k, v in variables.items()
    }
    return str(template or "").format_map(_SafeDict(formatted))


def _badge_for_type(entry_type: str, lang: str) -> str:
    labels = {
        "fact": {"ar": "معلومة مُدرَّبة", "fr": "Connaissance", "en": "Trained Fact"},
        "condition": {"ar": "قاعدة شرطية", "fr": "Condition", "en": "Condition Rule"},
        "calculation": {"ar": "حساب مخصّص", "fr": "Calcul", "en": "Calculation"},
    }
    return (labels.get(entry_type) or labels["fact"]).get(lang, "Trained")


def execute_entry(entry: dict[str, Any], db, today: date | None = None, user_message: str = "") -> dict[str, Any]:
    """Execute a trained entry (fact / condition / calculation) in its own language."""
    lang = str(entry.get("lang") or "fr")
    if lang not in SUPPORTED_LANGS:
        lang = "fr"
    etype = str(entry.get("entry_type") or "fact")
    title = str(entry.get("title") or "").strip()
    variables = collect_farm_variables(db, today=today, user_message=user_message)
    badge = _badge_for_type(etype, lang)

    if etype == "condition":
        cond_expr = str(entry.get("condition_expr") or "").strip()
        cond_met = bool(safe_eval_expr(cond_expr, variables, mode="bool")) if cond_expr else True
        env = {**variables, "condition_met": cond_met}
        chosen = str(entry.get("content") or "").strip() if cond_met else str(entry.get("else_content") or "").strip()
        if not chosen:
            if lang == "ar":
                chosen = "الشرط مُحقَّق ({cond})." if cond_met else "الشرط غير مُحقَّق ({cond})."
            elif lang == "en":
                chosen = "Condition is TRUE ({cond})." if cond_met else "Condition is FALSE ({cond})."
            else:
                chosen = "La condition est VRAIE ({cond})." if cond_met else "La condition est FAUSSE ({cond})."
            env["cond"] = cond_expr
        reply = _render_template(chosen, env)
        status_txt = (
            ("مُحقَّق" if cond_met else "غير مُحقَّق") if lang == "ar"
            else (("TRUE" if cond_met else "FALSE") if lang == "en" else ("VRAI" if cond_met else "FAUX"))
        )
        card = {
            "badge": badge,
            "title": title,
            "subtitle": cond_expr,
            "summary": reply,
            "fields": [
                {"label": "الحالة" if lang == "ar" else ("Status" if lang == "en" else "Résultat"), "value": status_txt},
            ],
        }
        return {
            "reply": reply,
            "action": "custom_training_condition",
            "data": {
                "status": "ok",
                "intent": f"custom_condition_{entry.get('id')}",
                "group": "custom_training",
                "lang": lang,
                "condition_met": cond_met,
                "card": card,
                "entry": entry,
            },
        }

    if etype == "calculation":
        formula = str(entry.get("formula_expr") or "").strip()
        unit = str(entry.get("unit") or "").strip()
        raw_val = safe_eval_expr(formula, variables, mode="math")
        res_str = _format_num(float(raw_val)) if isinstance(raw_val, (int, float)) else str(raw_val)
        res_with_unit = f"{res_str} {unit}".strip()
        env = {**variables, "result": res_str, "unit": unit, "result_unit": res_with_unit}
        tpl = str(entry.get("content") or "").strip()
        if tpl:
            reply = _render_template(tpl, env)
        else:
            if lang == "ar":
                reply = f"{title}: {res_with_unit}"
            elif lang == "en":
                reply = f"{title}: {res_with_unit}"
            else:
                reply = f"{title} : {res_with_unit}"
        card = {
            "badge": badge,
            "title": title,
            "subtitle": formula,
            "summary": reply,
            "fields": [
                {"label": "النتيجة" if lang == "ar" else ("Result" if lang == "en" else "Résultat"), "value": res_with_unit},
            ],
        }
        return {
            "reply": reply,
            "action": "custom_training_calculation",
            "data": {
                "status": "ok",
                "intent": f"custom_calculation_{entry.get('id')}",
                "group": "custom_training",
                "lang": lang,
                "result": raw_val,
                "unit": unit,
                "card": card,
                "entry": entry,
            },
        }

    # Default: fact
    tpl = str(entry.get("content") or "").strip()
    reply = _render_template(tpl, variables)
    card = {
        "badge": badge,
        "title": title,
        "summary": reply,
        "fields": [],
    }
    return {
        "reply": reply,
        "action": "custom_training_fact",
        "data": {
            "status": "ok",
            "intent": f"custom_fact_{entry.get('id')}",
            "group": "custom_training",
            "lang": lang,
            "card": card,
            "entry": entry,
        },
    }


def match_and_execute(
    db,
    user_message: str,
    today: date | None = None,
    ui_lang: str = "fr",
    min_score: float = 0.42,
) -> dict[str, Any] | None:
    if db is None or not hasattr(db, "list_assistant_training"):
        return None
    q = str(user_message or "").strip()
    if not q:
        return None
    entries = db.list_assistant_training(enabled_only=True)
    if not entries:
        return None

    q_lang = detect_lang(q, default=ui_lang)
    best_entry: dict[str, Any] | None = None
    best_score = 0.0

    for entry in entries:
        phrases = [str(entry.get("title") or "").strip()]
        phrases.extend(str(x).strip() for x in (entry.get("triggers") or []) if str(x).strip())
        entry_best = 0.0
        for p in phrases:
            sc = score_phrase_match(q, p)
            if sc > entry_best:
                entry_best = sc
        if entry_best <= 0.0:
            continue
        if entry.get("lang") == q_lang:
            entry_best = min(1.0, entry_best + 0.04)
        if entry_best > best_score:
            best_score = entry_best
            best_entry = entry

    if best_entry is None or best_score < min_score:
        return None

    res = execute_entry(best_entry, db, today=today, user_message=q)
    res["confidence"] = round(min(0.99, best_score), 4)
    return res
