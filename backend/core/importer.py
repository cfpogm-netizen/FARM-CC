"""Import des données depuis l'ancien classeur Excel (APPLICATION.xlsx).

Lecture en mode « read_only » : le classeur d'origine contient des références d'images cassées
qui font échouer openpyxl en mode normal.
"""
from __future__ import annotations

from datetime import date, datetime

from openpyxl import load_workbook

from backend.core.db import DB

MONTH_SHEETS = ["janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Aout",
                "Septembre", "Octobre", "Novembre", "Décembre"]


def _clean(v):
    """Valeur brute -> valeur stockable (les formules et les vides sont ignorés)."""
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        return None if (v == "" or v.startswith("=")) else v
    return v


def _date(v):
    v = _clean(v)
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return None


def _num(v):
    v = _clean(v)
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ".")) if v is not None else None
    except ValueError:
        return None


def _txt(v):
    v = _clean(v)
    if v is None:
        return None
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def _sheet_rows(wb, name, min_row, max_row):
    if name not in wb.sheetnames:
        return []
    ws = wb[name]
    ws.reset_dimensions()
    return list(ws.iter_rows(min_row=min_row, max_row=max_row, values_only=True))


def _at(row, i):
    return row[i] if i < len(row) else None


def import_workbook(path: str, db: DB, replace: bool = True) -> dict:
    wb = load_workbook(path, read_only=True, data_only=False)
    report = {}
    if replace:
        for t in ("cows", "heifers", "calves", "milk", "feeds"):
            db.clear(t)

    # --- Vaches : feuille Repro (B=n°, J=vêlage préc., M=dernier vêlage, O=n° lactation, P=race,
    #     U=1re chaleur, W,Y,Z,AA,AB,AC,AD = IA 1..7, AE=IA fécondante, AL=tarissement, AM=observations)
    n = 0
    for r in _sheet_rows(wb, "Repro", 9, 174):
        number = _txt(_at(r, 1))
        if not number:
            continue
        lact = _num(_at(r, 14))
        notes = _clean(_at(r, 38))
        db.insert("cows", {
            "number": number, "race": _txt(_at(r, 15)), "lactation_no": int(lact) if lact is not None else None,
            "prev_calving": _date(_at(r, 9)), "last_calving": _date(_at(r, 12)), "heat1": _date(_at(r, 20)),
            "ia1": _date(_at(r, 22)), "ia2": _date(_at(r, 24)), "ia3": _date(_at(r, 25)), "ia4": _date(_at(r, 26)),
            "ia5": _date(_at(r, 27)), "ia6": _date(_at(r, 28)), "ia7": _date(_at(r, 29)),
            "iaf": _date(_at(r, 30)), "dry_date": _date(_at(r, 37)),
            "notes": str(notes) if isinstance(notes, str) else None,
        })
        n += 1
    report["Vaches"] = n

    # --- Génisses : B=n°, C..G = IA1..5, H = IA fécondante
    n = 0
    for r in _sheet_rows(wb, "Génisses", 8, 65):
        number = _txt(_at(r, 1))
        if not number:
            continue
        db.insert("heifers", {"number": number, "ia1": _date(_at(r, 2)), "ia2": _date(_at(r, 3)), "ia3": _date(_at(r, 4)),
                              "ia4": _date(_at(r, 5)), "ia5": _date(_at(r, 6)), "iaf": _date(_at(r, 7))})
        n += 1
    report["Génisses"] = n

    # --- Veaux : B=n°, C=sexe, D=n° mère, E=naissance
    n = 0
    for r in _sheet_rows(wb, "Veaux", 4, 170):
        number = _txt(_at(r, 1))
        if not number:
            continue
        sex = (_txt(_at(r, 2)) or "").lower()
        db.insert("calves", {"number": number, "sex": "Femelle" if sex.startswith("f") else "Mâle" if sex.startswith("m") else None,
                             "mother": _txt(_at(r, 3)), "birth": _date(_at(r, 4))})
        n += 1
    report["Veaux"] = n

    # --- Lait : 12 feuilles mensuelles, A=date, B=VL en lactation, C=lait livré, D=nb veaux, E=lait veaux, F=autoconsommé
    n = 0
    for sheet in MONTH_SHEETS:
        for r in _sheet_rows(wb, sheet, 4, 40):
            day, delivered = _date(_at(r, 0)), _num(_at(r, 2))
            if not day or delivered is None:
                continue
            try:
                db.insert("milk", {"day": day, "lactating": _num(_at(r, 1)), "delivered": delivered,
                                   "calves_count": _num(_at(r, 3)), "calves_milk": _num(_at(r, 4)), "self_milk": _num(_at(r, 5))})
                n += 1
            except Exception:  # date déjà présente
                pass
    report["Lait (jours)"] = n

    # --- Ration : A=nom, B=%MS, C=UEL, D=UFL, E=PDIN, F=PDIE, G=P, H=Ca, I=CB, K=quantité brute, X=prix unitaire
    n = 0
    for r in _sheet_rows(wb, "ration Décembre 2019", 8, 31):
        name = _txt(_at(r, 0))
        if not name:
            continue
        db.insert("feeds", {"name": name, "ms": _num(_at(r, 1)), "uel": _num(_at(r, 2)), "ufl": _num(_at(r, 3)),
                            "pdin": _num(_at(r, 4)), "pdie": _num(_at(r, 5)), "p": _num(_at(r, 6)), "ca": _num(_at(r, 7)),
                            "cb": _num(_at(r, 8)), "price": _num(_at(r, 23)), "qty": _num(_at(r, 10)) or 0})
        n += 1
    report["Aliments"] = n
    wb.close()
    return report
