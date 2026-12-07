"""Localized labels for feeds, nutrients, kinds and cost categories."""
from __future__ import annotations

from typing import Any, Callable

from ._common import _lbl

_EN_FEED_NAMES = {
    "Ensilage Méteil": "Whole-crop silage",
    "Luzerne enrubannée": "Wrapped alfalfa",
    "Paille": "Straw",
    "Ensilage maïs": "Maize silage",
    "Aliment VL 22%": "Dairy feed 22%",
    "Drêche": "Brewers grains",
    "Maïs floconné": "Flaked maize",
    "Soja": "Soybean",
    "Mélasse": "Molasses",
    "Additifs": "Additives",
    "Luzerne foin": "Alfalfa hay",
    "Son de blé": "Wheat bran",
    "Aliment VL 18%": "Dairy feed 18%",
    "Aliment VL 16%": "Dairy feed 16%",
    "Aliment VL 14%": "Dairy feed 14%",
    "Autres": "Other",
    "Lait": "Milk",
    "CMV Vaches": "Cow mineral supplement",
    "Bicarbonate de sodium": "Sodium bicarbonate",
    "Carbonate de calcium": "Calcium carbonate",
    "Phosphate monocalcique": "Monocalcium phosphate",
    "Capteur de mycotoxines": "Mycotoxin binder",
    "CMV Veaux": "Calf mineral supplement",
}


_EN_UNITS = {
    "قنطار": "quintal",
    "بولة": "bale",
    "حزمة": "bale",
    "كغ": "kg",
    "لتر": "L",
    "طن": "t",
    "وحدة": "unit",
    "وحدات": "units",
}


def _feed_label(feed: dict[str, Any], lang: str) -> str:
    """Localized feed name (the app stores Arabic and French labels)."""
    name_fr = str(feed.get("name_fr") or feed.get("name") or "")
    if lang == "ar":
        return str(feed.get("name_ar") or feed.get("name") or name_fr or "—")
    if lang == "fr":
        return name_fr or str(feed.get("name_ar") or "—")
    return str(feed.get("name_en") or _EN_FEED_NAMES.get(name_fr) or name_fr
               or feed.get("name_ar") or "—")


def _nutrient_label(code: Any, lang: str) -> str:
    labels = {
        "ufl": ("Energy (UFL)", "Énergie (UFL)", "الطاقة (UFL)"),
        "pdin": ("PDIN protein", "Protéines PDIN", "بروتين PDIN"),
        "pdie": ("PDIE protein", "Protéines PDIE", "بروتين PDIE"),
        "p": ("Phosphorus", "Phosphore", "الفوسفور"),
        "ca": ("Calcium", "Calcium", "الكالسيوم"),
        "cb": ("Crude fibre", "Cellulose brute", "الألياف الخام"),
        "ms": ("Dry matter", "Matière sèche", "المادة الجافة"),
    }
    en, fr, ar = labels.get(str(code or "").lower(), (str(code or "—").upper(),) * 3)
    return _lbl(en, fr, ar, lang)


def _kind_label(kind: Any, lang: str) -> str:
    labels = {
        "cow": ("Cow", "Vache", "بقرة"),
        "heifer": ("Heifer", "Génisse", "عجلة"),
        "calf": ("Calf", "Veaux", "عجل"),
    }
    en, fr, ar = labels.get(str(kind or "").lower(), (str(kind or "—"),) * 3)
    return _lbl(en, fr, ar, lang)


def _cost_category_label(value: Any, lang: str) -> str:
    labels = {
        "feed": ("Animal feed", "Alimentation", "الأعلاف"),
        "vet": ("Veterinary", "Vétérinaire", "البيطري"),
        "labor": ("Labour", "Main-d’œuvre", "اليد العاملة"),
        "energy": ("Energy", "Énergie", "الطاقة"),
        "bedding": ("Bedding", "Litière", "الفراش"),
        "other": ("Other", "Autre", "أخرى"),
    }
    key = str(value or "other").lower()
    if key in labels:
        return _lbl(*labels[key], lang)
    return str(value or "—")
