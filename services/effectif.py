"""Moteur « effectif » : effectifs mensuels, naissances prévues et calcul jour par jour.

Règles volontairement explicites :

* l'effectif de base est **uniquement** lu dans ``effectif_monthly`` ;
* les naissances prévues sont **uniquement** lues dans ``expected_births`` ;
* aucune hypothèse « 35 vaches », « 19 génisses » ou « un veau par vêlage »
  n'est faite ici : ``number_of_births`` est toujours fourni par l'utilisateur ;
* les naissances créent des cohortes qui vieillissent C1 → C2 → C3 → C4 → C5
  selon les mêmes seuils d'âge que ``services.core.get_category`` ;
* les transitions de lactation (pic → décroissance → tarissement → pré-vêlage)
  sont calculées à partir des dates de vêlage réelles d'un animal.

Le module ne dépend pas de Qt : il est testable seul.
"""
from __future__ import annotations

import calendar
import csv
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

from services.core import months_between, parse_date

#: Catégories officielles du troupeau (mêmes codes que ``categories``).
CATEGORY_CODES = ("C1", "C2", "C3", "C4", "C5", "C6", "COW")

#: Libellés réutilisant exactement les clés déjà présentes dans ``localization.AR``.
CATEGORY_LABELS = {
    "C1": "C1 — Veaux (0–3 mois)",
    "C2": "C2 — Génisses 1 (3–6 mois)",
    "C3": "C3 — Génisses 2 (6–9 mois)",
    "C4": "C4 — Génisses (9–12 mois)",
    "C5": "C5 — Génisses ≥ 12 mois",
    "C6": "C6 — Génisses gestantes",
    "COW": "COW — Vaches laitières",
}

#: Phases de lactation d'un animal dont on connaît la date de vêlage.
#: Les seuils sont configurables (settings ``phase1_max_days``, ``phase2_max_days``,
#: ``phase3_max_days``, ``dry_before_calving``). Une vache au-delà de
#: ``phase3_max_days`` sans gestation reste en « lactation avancée ».
LACTATION_PHASES = ("peak", "declining", "late", "dry")
PHASE_LABELS = {
    "peak": "Pic de lactation",
    "declining": "Lactation décroissante",
    "late": "Lactation avancée",
    "dry": "Tarissement",
}

#: En-têtes du modèle CSV (traduits au moment de l'export).
TEMPLATE_COLUMNS = ("Type", "Mois", "Catégorie", "Effectif", "Date",
                    "Nombre de naissances", "Observations")

_AGE_LIMITS = (("C1", 3), ("C2", 6), ("C3", 9), ("C4", 12))

_MONTH_HEADERS = {"month", "mois", "الشهر"}
_CATEGORY_HEADERS = {"category", "categorie", "الفئة", "الفئه"}
_HEADCOUNT_HEADERS = {"head count", "headcount", "effectif", "count", "العدد", "عدد"}
_DATE_HEADERS = {"date", "day", "jour", "التاريخ"}
_BIRTHCOUNT_HEADERS = {"number of births", "births", "nombre de naissances",
                       "عدد الولادات", "عدد المواليد"}
_NOTES_HEADERS = {"notes", "observations", "ملاحظات"}
_TYPE_HEADERS = {"type", "النوع"}
_EFFECTIF_TYPES = {"effectif", "effectif mensuel", "monthly", "herd", "عدد", "عدد القطيع"}
_BIRTH_TYPES = {"birth", "births", "naissance", "naissances", "ولادة", "ولادات"}


# --------------------------------------------------------------------------- clés
def _key(value) -> str:
    """Clé de comparaison : sans accent, sans ponctuation, en majuscules."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.upper()
    text = re.sub(r"[^A-Z0-9\u0600-\u06FF]+", " ", text)
    return " ".join(text.split())


#: Les alias sont normalisés avec ``_key`` : la comparaison est cohérente pour
#: les en-têtes français, anglais et arabes.
_MONTH_HEADERS = {_key(value) for value in _MONTH_HEADERS}
_CATEGORY_HEADERS = {_key(value) for value in _CATEGORY_HEADERS}
_HEADCOUNT_HEADERS = {_key(value) for value in _HEADCOUNT_HEADERS}
_DATE_HEADERS = {_key(value) for value in _DATE_HEADERS}
_BIRTHCOUNT_HEADERS = {_key(value) for value in _BIRTHCOUNT_HEADERS}
_NOTES_HEADERS = {_key(value) for value in _NOTES_HEADERS}
_TYPE_HEADERS = {_key(value) for value in _TYPE_HEADERS}
_EFFECTIF_TYPES = {_key(value) for value in _EFFECTIF_TYPES}
_BIRTH_TYPES = {_key(value) for value in _BIRTH_TYPES}


_CATEGORY_KEYS = {}
for _code in CATEGORY_CODES:
    _CATEGORY_KEYS[_key(_code)] = _code
    _CATEGORY_KEYS[_key(CATEGORY_LABELS[_code])] = _code
_CATEGORY_KEYS.update({
    "VEAUX": "C1", "VEAU": "C1", "CALVES": "C1", "CALF": "C1",
    "GENISSES 1": "C2", "GENISSE 1": "C2", "HEIFERS 1": "C2",
    "GENISSES 2": "C3", "GENISSE 2": "C3", "HEIFERS 2": "C3",
    "GENISSES 9 12 MOIS": "C4", "GENISSES 9 12": "C4",
    "GENISSES 12 MOIS": "C5", "GENISSES 12": "C5", "REPLACEMENT": "C5",
    "GENISSES GESTANTES": "C6", "PREGNANT HEIFERS": "C6",
    "VACHES": "COW", "VACHE": "COW", "COWS": "COW", "VACHES LAITIERES": "COW",
    "عجول": "C1", "عجول رضيعة": "C1", "عجول نامية": "C2",
    "عجلات": "C5", "عجلات الاستبدال": "C5", "عجلات حاملات": "C6",
    "أبقار": "COW", "ابقار": "COW", "أبقار حلوب": "COW", "ابقار حلوب": "COW",
})


def normalize_month(value) -> str:
    """Retourne ``AAAA-MM`` depuis un mois, une date ou un texte courant."""
    if value in (None, ""):
        raise ValueError("Le mois est obligatoire (format AAAA-MM).")
    if isinstance(value, datetime):
        return f"{value.year:04d}-{value.month:02d}"
    if isinstance(value, date):
        return f"{value.year:04d}-{value.month:02d}"
    text = str(value).strip()
    for fmt in ("%Y-%m", "%Y/%m", "%m/%Y", "%m-%Y", "%Y%m"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m")
        except ValueError:
            pass
    raise ValueError(f"Mois invalide : {value!r} (format attendu AAAA-MM).")


def month_start(month) -> date:
    year, number = (int(part) for part in normalize_month(month).split("-"))
    return date(year, number, 1)


def month_end(month) -> date:
    start = month_start(month)
    return date(start.year, start.month, calendar.monthrange(start.year, start.month)[1])


def month_key(value) -> str:
    return normalize_month(value)


def months_between_keys(start, end) -> list[str]:
    """Liste des mois ``AAAA-MM`` de ``start`` à ``end`` (bornes incluses)."""
    first, last = month_start(start), month_start(end)
    current, result = first, []
    while current <= last:
        result.append(f"{current.year:04d}-{current.month:02d}")
        current = date(current.year + (current.month // 12), current.month % 12 + 1, 1)
    return result


def normalize_category(value) -> str:
    """Accepte un code (C1…COW) ou un libellé français/arabe."""
    key = _key(value)
    if key in _CATEGORY_KEYS:
        return _CATEGORY_KEYS[key]
    for code in CATEGORY_CODES:
        if key.startswith(_key(code) + " "):
            return code
    raise ValueError(f"Catégorie invalide : {value!r}.")


def normalize_count(value, label="effectif") -> int:
    """Entier positif ou nul, avec virgule décimale tolérée."""
    if value in (None, ""):
        raise ValueError(f"Le {label} est obligatoire.")
    try:
        number = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"Le {label} doit être un nombre entier positif.")
    if not number.is_integer() or number < 0:
        raise ValueError(f"Le {label} doit être un nombre entier positif.")
    return int(number)


def add_months(value, count: int) -> date:
    """Ajoute des mois en gardant le dernier jour du mois cible."""
    day = parse_date(value)
    month_index = day.month - 1 + count
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


# --------------------------------------------------------------------------- catégories
def category_for_age(birth_date, on_date) -> str | None:
    """Catégorie d'âge C1…C5, alignée sur ``services.core.get_category``."""
    birth, day = parse_date(birth_date), parse_date(on_date)
    if birth is None or day is None or day < birth:
        return None
    months = months_between(birth, day)
    if months is None:
        return None
    for code, limit in _AGE_LIMITS:
        if months < limit:
            return code
    return "C5"


def category_label(code) -> str:
    return CATEGORY_LABELS.get(str(code or "").upper(), str(code or ""))


def lactation_phase(days_in_milk=None, days_to_calving=None, cfg=None) -> str | None:
    """Phase de lactation d'une vache à partir de ses dates réelles.

    ``days_in_milk`` : jours depuis le dernier vêlage.
    ``days_to_calving`` : jours jusqu'au vêlage prévu (négatif = en retard).

    Le tarissement (``dry``) prend la priorité sur toutes les autres phases
    lorsqu'un vêlage est prévu dans les ``dry_before_calving`` prochains jours.
    """
    cfg = cfg or {}
    phase1_max = int(cfg.get("phase1_max_days", 90))
    phase2_max = int(cfg.get("phase2_max_days", 225))
    dry_before = int(cfg.get("dry_before_calving", 60))
    if days_to_calving is not None and 0 < days_to_calving <= dry_before:
        return "dry"
    if days_in_milk is None or days_in_milk < 0:
        return None
    if days_in_milk <= phase1_max:
        return "peak"
    if days_in_milk <= phase2_max:
        return "declining"
    return "late"


def phase_transitions(calving_date, next_calving_date=None, cfg=None) -> list[dict]:
    """Découpe un cycle en phases : pic, décroissance, lactation avancée, tarissement.

    Utilisé pour montrer comment un animal passe d'une phase à l'autre. Si la
    date du vêlage suivant n'est pas connue, on utilise
    ``phase3_max_days + dry_before_calving`` (300 + 60 = 360 jours par défaut).
    """
    cfg = cfg or {}
    calving = parse_date(calving_date)
    if calving is None:
        return []
    phase1_max = int(cfg.get("phase1_max_days", 90))
    phase2_max = int(cfg.get("phase2_max_days", 225))
    phase3_max = int(cfg.get("phase3_max_days", 300))
    dry_before = int(cfg.get("dry_before_calving", 60))
    next_calving = parse_date(next_calving_date) or calving + timedelta(days=phase3_max + dry_before)
    if next_calving <= calving:
        return []

    dry_start = next_calving - timedelta(days=dry_before)
    peak_end = min(calving + timedelta(days=phase1_max), dry_start - timedelta(days=1))
    declining_end = min(calving + timedelta(days=phase2_max), dry_start - timedelta(days=1))
    if declining_end < peak_end:
        declining_end = peak_end
    ranges = [
        ("peak", calving, peak_end),
        ("declining", peak_end + timedelta(days=1), declining_end),
        ("late", declining_end + timedelta(days=1), dry_start - timedelta(days=1)),
        ("dry", dry_start, next_calving),
    ]
    return [{"phase": phase, "start": start, "end": end}
            for phase, start, end in ranges if end >= start]


# --------------------------------------------------------------------------- séries
def _monthly_map(monthly_rows) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for row in monthly_rows or []:
        try:
            month = normalize_month(row.get("month"))
            category = normalize_category(row.get("category"))
            count = normalize_count(row.get("head_count"), "effectif")
        except (TypeError, ValueError):
            continue
        result.setdefault(month, {})[category] = count
    return result


def _birth_map(birth_rows) -> dict[date, int]:
    result: dict[date, int] = {}
    for row in birth_rows or []:
        day = parse_date(row.get("date"))
        if day is None:
            continue
        try:
            count = normalize_count(row.get("number_of_births"), "nombre de naissances")
        except (TypeError, ValueError):
            continue
        result[day] = result.get(day, 0) + count
    return result


def _base_for(monthly: dict[str, dict[str, int]], month: str) -> tuple[dict[str, int], str | None]:
    """Effectif de base du mois, avec report du dernier mois connu."""
    reference = max((key for key in monthly if key <= month), default=None)
    if reference is None:
        return {code: 0 for code in CATEGORY_CODES}, None
    counts = {code: 0 for code in CATEGORY_CODES}
    counts.update(monthly[reference])
    return counts, reference


def daily_series(monthly_rows, birth_rows, start, end, include_births=True) -> list[dict]:
    """Série jour par jour, à partir des seules tables d'effectif et de naissances.

    Chaque jour contient ``counts`` (par catégorie), ``total``, ``births``
    (naissances du jour) et ``base_month`` (mois d'effectif utilisé).

    Le comptage d'un mois est un instantané de début de mois : seules les
    naissances à partir de ce mois sont ajoutées, pour ne pas compter deux fois
    les veaux déjà repris dans un comptage mensuel saisi plus tard.
    """
    first, last = parse_date(start), parse_date(end)
    if first is None or last is None:
        raise ValueError("Les bornes de la période sont obligatoires.")
    if last < first:
        raise ValueError("La fin de la période ne peut pas précéder son début.")
    monthly = _monthly_map(monthly_rows)
    births = _birth_map(birth_rows)
    events = sorted((day, count) for day, count in births.items() if day <= last) if include_births else []

    series = []
    day = first
    while day <= last:
        month = f"{day.year:04d}-{day.month:02d}"
        counts, base_month = _base_for(monthly, month)
        if include_births:
            # Un comptage mensuel est un instantané du début de mois : les
            # naissances antérieures au mois de base sont déjà comprises dans le
            # comptage (sinon un mois saisi après coup compterait deux fois les
            # mêmes veaux).
            snapshot = month_start(base_month) if base_month else None
            for birth_day, count in events:
                if birth_day > day:
                    break
                if snapshot and birth_day < snapshot:
                    continue
                code = category_for_age(birth_day, day)
                if code:
                    counts[code] = counts.get(code, 0) + count
        series.append({
            "date": day,
            "month": month,
            "counts": counts,
            "total": sum(counts.values()),
            "births": births.get(day, 0) if include_births else 0,
            "base_month": base_month,
        })
        day += timedelta(days=1)
    return series


def series_summary(series) -> dict:
    if not series:
        return {"first": None, "last": None, "min": None, "max": None, "average": None, "births": 0}
    totals = [day["total"] for day in series]
    return {
        "first": series[0], "last": series[-1],
        "min": min(totals), "max": max(totals),
        "average": round(sum(totals) / len(totals), 1),
        "births": sum(day.get("births", 0) for day in series),
    }


def category_totals(counts) -> dict[str, int]:
    return {code: int((counts or {}).get(code, 0)) for code in CATEGORY_CODES}


# --------------------------------------------------------------------------- validation
def validate(monthly_rows, birth_rows, start, end) -> list[dict]:
    """Avertissements traduisibles : message source fixe + détail factuel."""
    first, last = parse_date(start), parse_date(end)
    if first is None or last is None:
        return [{"level": "error", "message": "Les bornes de la période sont obligatoires.", "detail": ""}]
    if last < first:
        return [{"level": "error", "message": "La fin de la période ne peut pas précéder son début.", "detail": ""}]

    monthly = _monthly_map(monthly_rows)
    warnings: list[dict] = []
    if not monthly:
        warnings.append({"level": "warning", "message": "Aucun effectif mensuel saisi.", "detail": ""})

    known_months = sorted(monthly)
    for month in months_between_keys(first, last):
        if month not in monthly:
            reference = max((key for key in known_months if key < month), default=None)
            if reference:
                warnings.append({"level": "warning",
                                 "message": "Mois sans effectif saisi : report du dernier mois connu.",
                                 "detail": f"{month} ← {reference}"})
            else:
                warnings.append({"level": "warning",
                                 "message": "Aucun effectif de référence avant ce mois.",
                                 "detail": month})
            continue
        missing = [code for code in CATEGORY_CODES if code not in monthly[month]]
        if missing:
            warnings.append({"level": "info",
                             "message": "Catégories sans effectif pour ce mois (report ou zéro).",
                             "detail": f"{month} · {', '.join(missing)}"})

    for row in monthly_rows or []:
        try:
            normalize_month(row.get("month"))
        except (TypeError, ValueError):
            warnings.append({"level": "error", "message": "Mois invalide.", "detail": str(row.get("month") or "")})
        try:
            normalize_category(row.get("category"))
        except (TypeError, ValueError):
            warnings.append({"level": "error", "message": "Catégorie inconnue.",
                             "detail": str(row.get("category") or "")})
        try:
            normalize_count(row.get("head_count"), "effectif")
        except (TypeError, ValueError):
            warnings.append({"level": "error", "message": "Effectif négatif ou invalide.",
                             "detail": f'{row.get("month") or ""} · {row.get("category") or ""}'})

    for row in birth_rows or []:
        day = parse_date(row.get("date"))
        if day is None:
            warnings.append({"level": "error", "message": "Date de naissance prévue manquante ou invalide.",
                             "detail": str(row.get("date") or "")})
            continue
        try:
            normalize_count(row.get("number_of_births"), "nombre de naissances")
        except (TypeError, ValueError):
            warnings.append({"level": "error", "message": "Nombre de naissances prévues manquant ou invalide.",
                             "detail": day.isoformat()})
        if day < first or day > last:
            warnings.append({"level": "info", "message": "Naissance prévue hors de la période analysée.",
                             "detail": day.isoformat()})
        elif not monthly:
            warnings.append({"level": "warning", "message": "Naissances prévues sans effectif de base.",
                             "detail": day.isoformat()})
    return warnings


# --------------------------------------------------------------------------- import / export
def _normalise_headers(fieldnames) -> dict[str, str]:
    return {name: _key(name) for name in (fieldnames or []) if name is not None}


def _find(headers: dict[str, str], aliases: set[str]) -> str | None:
    return next((name for name, key in headers.items() if key in aliases), None)


def _is_category_header(name: str, key: str) -> bool:
    try:
        normalize_category(name)
        return True
    except ValueError:
        pass
    return any(key.startswith(_key(code) + " ") for code in CATEGORY_CODES)


def _parse_table(fieldnames, rows) -> dict:
    """Analyse un tableau déjà lu (CSV ou Excel) : en-têtes + lignes-dictionnaires."""
    headers = _normalise_headers(fieldnames)
    month_header = _find(headers, _MONTH_HEADERS)
    category_header = _find(headers, _CATEGORY_HEADERS)
    headcount_header = _find(headers, _HEADCOUNT_HEADERS)
    date_header = _find(headers, _DATE_HEADERS)
    birth_header = _find(headers, _BIRTHCOUNT_HEADERS)
    notes_header = _find(headers, _NOTES_HEADERS)
    type_header = _find(headers, _TYPE_HEADERS)
    category_headers = [name for name, key in headers.items()
                        if name not in {month_header, category_header, headcount_header,
                                        date_header, birth_header, notes_header, type_header}
                        and _is_category_header(name, key)]

    long_effectif = bool(month_header and category_header and headcount_header)
    wide_effectif = bool(month_header and category_headers)
    birth_rows = bool(date_header and birth_header)
    if not (long_effectif or wide_effectif or birth_rows):
        raise ValueError(
            "CSV non reconnu. Utilisez le modèle : type, month, category, head_count, "
            "date, number_of_births, notes (ou month + colonnes C1…COW).")

    effectif_rows, births = [], []
    for line, row in enumerate(rows, 2):
        row_type = _key(row.get(type_header)) if type_header else ""
        wants_birth = row_type in _BIRTH_TYPES or (not row_type and birth_rows and not long_effectif)
        wants_effectif = row_type in _EFFECTIF_TYPES or (not row_type and not wants_birth)

        if type_header and row_type and not (wants_birth or wants_effectif):
            raise ValueError(f"Ligne {line} : type inconnu « {row.get(type_header)} ».")

        if wants_birth:
            if not birth_rows:
                raise ValueError(f"Ligne {line} : colonnes date et number_of_births requises.")
            try:
                day = parse_date(row.get(date_header))
            except ValueError:
                day = None
            if day is None:
                raise ValueError(f"Ligne {line} : date invalide « {row.get(date_header)} ».")
            try:
                count = normalize_count(row.get(birth_header), "nombre de naissances")
            except ValueError as exc:
                raise ValueError(f"Ligne {line} : {exc}")
            births.append({"date": day.isoformat(), "number_of_births": count,
                           "notes": row.get(notes_header) or None})

        if wants_effectif:
            if long_effectif:
                try:
                    month = normalize_month(row.get(month_header))
                    category = normalize_category(row.get(category_header))
                except ValueError as exc:
                    raise ValueError(f"Ligne {line} : {exc}")
                try:
                    count = normalize_count(row.get(headcount_header), "effectif")
                except ValueError as exc:
                    raise ValueError(f"Ligne {line} : {exc}")
                effectif_rows.append({"month": month, "category": category,
                                      "head_count": count, "notes": row.get(notes_header) or None})
            elif wide_effectif:
                try:
                    month = normalize_month(row.get(month_header))
                except ValueError as exc:
                    raise ValueError(f"Ligne {line} : {exc}")
                for name in category_headers:
                    raw_count = row.get(name)
                    if raw_count in (None, ""):
                        continue
                    try:
                        count = normalize_count(raw_count, "effectif")
                    except ValueError as exc:
                        raise ValueError(f"Ligne {line} : {exc}")
                    effectif_rows.append({"month": month, "category": normalize_category(name),
                                          "head_count": count,
                                          "notes": row.get(notes_header) or None})
            elif not type_header:
                raise ValueError(f"Ligne {line} : colonnes month, category et head_count requises.")
    return {"effectif": effectif_rows, "births": births}


def _csv_table(path) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            raise ValueError("Le fichier CSV est vide.")
        rows = [{key: (value.strip() if isinstance(value, str) else value)
                 for key, value in raw.items() if key is not None}
                for raw in reader]
        return list(reader.fieldnames), rows


def _excel_table(path) -> tuple[list[str], list[dict]]:
    """Lit la première feuille d'un classeur Excel comme un tableau d'effectif."""
    try:
        import openpyxl
        workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            sheet = workbook.active
            values = [list(row) for row in sheet.iter_rows(values_only=True)]
        finally:
            workbook.close()
    except ImportError:
        from services._xlsx_fallback import read_xlsx_rows
        values = read_xlsx_rows(path)
    values = [row for row in values if any(cell not in (None, "") for cell in row)]
    if not values:
        raise ValueError("Le fichier Excel est vide.")
    headers = [str(cell).strip() if cell is not None else "" for cell in values[0]]
    rows = []
    for raw in values[1:]:
        row = {}
        for index, header in enumerate(headers):
            if not header:
                continue
            value = raw[index] if index < len(raw) else None
            row[header] = value.strip() if isinstance(value, str) else value
        rows.append(row)
    return headers, rows


def parse_effectif_file(path) -> dict:
    """Lit un fichier d'effectif : ``.xlsx``/``.xlsm`` ou CSV.

    Formats acceptés (identiques en Excel et en CSV) :

    * large : ``month, C1, C2, C3, C4, C5, C6, COW`` ;
    * long : ``month, category, head_count`` ;
    * naissances : ``date, number_of_births`` ;
    * combiné : ``type, month, category, head_count, date, number_of_births, notes``.

    Retourne ``{"effectif": [...], "births": [...]}``.
    """
    source = Path(path)
    if source.suffix.lower() in {".xlsx", ".xlsm"}:
        return _parse_table(*_excel_table(source))
    return _parse_table(*_csv_table(source))


def parse_effectif_csv(path) -> dict:
    """Alias historique de :func:`parse_effectif_file` (import CSV/Excel)."""
    return parse_effectif_file(path)


def template_headers(language: str = "fr") -> list[str]:
    """En-têtes du modèle CSV, traduits avec le mécanisme i18n existant."""
    try:
        from backend.core.localization import translated
        return [translated(column, language) for column in TEMPLATE_COLUMNS]
    except Exception:                      # CLI/test sans Qt : repli français
        return list(TEMPLATE_COLUMNS)


# --------------------------------------------------------------------------- suggestions
def expected_calving_suggestions(animals, today=None) -> list[dict]:
    """Dates de vêlage prévues détectées dans les événements de reproduction.

    Ce sont des **suggestions de dates**, pas des naissances : le nombre de
    veaux n'est jamais supposé. L'utilisateur saisit lui-même ``number_of_births``.
    """
    today = parse_date(today) or date.today()
    counts: dict[date, int] = {}
    for animal in animals or []:
        dates = []
        for event in animal.get("repro_events") or []:
            if event.get("event_type") not in {"insemination", "ai"}:
                continue
            if str(event.get("result") or "").lower().startswith("neg"):
                continue
            value = parse_date(event.get("date"))
            if value:
                dates.append(value)
        if not dates:
            continue
        from backend.core.config import GESTATION_DAYS
        calving = max(dates) + timedelta(days=GESTATION_DAYS)
        if calving >= today:
            counts[calving] = counts.get(calving, 0) + 1
    return [{"date": day, "cows": count} for day, count in sorted(counts.items())]
