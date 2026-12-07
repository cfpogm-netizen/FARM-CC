"""Period parsing and period-comparison handler."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

def _loc(lang: str, ar: str, fr: str, en: str) -> str:
    return ar if lang == "ar" else fr if lang == "fr" else en


def _norm_digits(text: str) -> str:
    return (text or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))


_AR_MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6,
              "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10,
              "نوفمبر": 11, "ديسمبر": 12}


_FR_MONTHS = {"janvier": 1, "fevrier": 2, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
              "juillet": 7, "aout": 8, "août": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12, "décembre": 12}


_EN_MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
              "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}


def _extract_periods(text: str, today: date, lang: str) -> tuple[tuple[date, date], tuple[date, date]] | None:
    """Return ((start_a, end_a), (start_b, end_b)) or None if no two periods found."""
    t = _norm_digits(str(text or "")).lower()
    today_iso = today.isoformat()

    def day_expr(s: str) -> date | None:
        if ("البارحة" in s or "الامس" in s or "أمس" in s or "yesterday" in s or "hier" in s
                or "اليوم السابق" in s or "يوم السابق" in s):
            return today - timedelta(days=1)
        if "اليوم" in s or "today" in s or "aujourd" in s or "بليوم" in s:
            return today
        m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", s)
        if m:
            try:
                return date.fromisoformat(m.group(1))
            except ValueError:
                return None
        return None

    def month_expr(s: str) -> tuple[date, date] | None:
        if "الشهر الماضي" in s or "الشهر السابق" in s or "last month" in s:
            y, m = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
        elif "هذا الشهر" in s or "الشهر الحالي" in s or "this month" in s:
            y, m = today.year, today.month
        else:
            names = _AR_MONTHS if lang == "ar" else _FR_MONTHS if lang == "fr" else _EN_MONTHS
            for name, mm in names.items():
                if name in s:
                    y = today.year
                    if mm > today.month:
                        y -= 1
                    m = mm
                    break
            else:
                return None
        start = date(y, m, 1)
        end = date(y + (m == 12), (m % 12) + 1, 1) - timedelta(days=1)
        return (start, end)

    # Scan the text for day/month expressions in order (handles glued Arabic
    # forms like "اليوم بالبارحة" and "اليوم بليوم السابق").
    day_re = re.compile(r"بليوم|البارحة|الامس|أمس|today|yesterday|aujourd|hier|اليوم|\d{4}-\d{2}-\d{2}")
    month_names = _AR_MONTHS if lang == "ar" else _FR_MONTHS if lang == "fr" else _EN_MONTHS
    month_re = re.compile(
        r"الشهر الماضي|الشهر السابق|هذا الشهر|الشهر الحالي|last month|this month|"
        + "|".join(re.escape(n) for n in month_names)
    )
    found: list[tuple[date, date]] = []
    pos = 0
    while True:
        dm, mm = day_re.search(t, pos), month_re.search(t, pos)
        if not dm and not mm:
            break
        if dm and (not mm or dm.start() <= mm.start()):
            # window past the keyword so trailing "السابق" is visible to day_expr
            d = day_expr(t[dm.start():dm.end() + 12])
            pos = dm.end()
        else:
            mo = month_expr(mm.group(0))
            pos = mm.end()
            if mo:
                found.append(mo)
            continue
        if d:
            found.append((d, d))
    if len(found) >= 2:
        return (found[0], found[1])
    return None


def compare_periods(payload: dict[str, Any], meta: dict[str, Any], context: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Compare milk, events, and alerts between two days or two months."""
    env = context or {}
    db = env.get("db")
    today = env.get("today") or date.today()
    lang = str(env.get("lang") or "fr")
    message = str((payload or {}).get("message") or (context or {}).get("message") or "")
    periods = _extract_periods(message, today, lang)
    if periods is None:
        return (_loc(lang, "لم أتمكن من تحديد الفترتين للمقارنة. جرّب: «مقارنة اليوم بالبارحة» أو «هذا الشهر مقارنة بالشهر الماضي».",
                    "Je n'ai pas pu identifier les deux périodes. Essayez : « comparer aujourd'hui à hier » ou « ce mois-ci vs le mois dernier ».",
                    "I couldn't identify the two periods. Try: \"compare today with yesterday\" or \"this month vs last month\"."), {})
    (a_start, a_end), (b_start, b_end) = periods

    def milk_sum(start: date, end: date) -> float:
        row = db.con.execute(
            "SELECT COALESCE(SUM(liters), 0) FROM cow_milk WHERE day BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        ).fetchone()
        return round(float(row[0] or 0), 1)

    def events_count(start: date, end: date) -> int:
        row = db.con.execute(
            "SELECT COUNT(*) FROM events WHERE event_date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        ).fetchone()
        return int(row[0] or 0)

    alerts = len(db.active_withdrawals(today)) if hasattr(db, "active_withdrawals") else 0
    m_a, m_b = milk_sum(a_start, a_end), milk_sum(b_start, b_end)
    e_a, e_b = events_count(a_start, a_end), events_count(b_start, b_end)

    def fmt(d: date) -> str:
        return d.isoformat()

    def change(a: float, b: float) -> str:
        if b == 0:
            return "—" if a == 0 else "+∞"
        pct = (a - b) / b * 100.0
        return f"{pct:+.0f}%"

    la, lb = _loc(lang, "الفترة الأولى", "Période 1", "Period 1"), _loc(lang, "الفترة الثانية", "Période 2", "Period 2")
    reply = _loc(
        lang,
        f"مقارنة {fmt(a_start)} → {fmt(a_end)} مع {fmt(b_start)} → {fmt(b_end)}: الحليب {m_a} مقابل {m_b} لتر، الأحداث {e_a} مقابل {e_b}.",
        f"Comparaison {fmt(a_start)} → {fmt(a_end)} vs {fmt(b_start)} → {fmt(b_end)} : lait {m_a} vs {m_b} L, événements {e_a} vs {e_b}.",
        f"Comparing {fmt(a_start)} → {fmt(a_end)} vs {fmt(b_start)} → {fmt(b_end)}: milk {m_a} vs {m_b} L, events {e_a} vs {e_b}.",
    )
    card = {
        "badge": _loc(lang, "مقارنة", "Comparaison", "Comparison"),
        "title": _loc(lang, "مقارنة الفترات", "Comparaison des périodes", "Period comparison"),
        "subtitle": f"{fmt(a_start)} → {fmt(a_end)}  ·  {fmt(b_start)} → {fmt(b_end)}",
        "summary": reply,
        "fields": [
            {"label": _loc(lang, "الحليب (لتر)", "Lait (L)", "Milk (L)"), "value": f"{m_a} / {m_b}"},
            {"label": _loc(lang, "الأحداث", "Événements", "Events"), "value": f"{e_a} / {e_b}"},
            {"label": _loc(lang, "التنبيهات", "Alertes", "Alerts"), "value": str(alerts)},
        ],
    }
    table = {
        "title": _loc(lang, "المقارنة", "Comparaison", "Comparison"),
        "columns": [_loc(lang, "المؤشر", "Indicateur", "Metric"), la, lb, _loc(lang, "التغير", "Changement", "Change")],
        "rows": [
            [_loc(lang, "الحليب (لتر)", "Lait (L)", "Milk (L)"), m_a, m_b, change(m_a, m_b)],
            [_loc(lang, "الأحداث", "Événements", "Events"), e_a, e_b, change(e_a, e_b)],
            [_loc(lang, "التنبيهات", "Alertes", "Alerts"), alerts, alerts, "—"],
        ],
    }
    return reply, {"card": card, "tables": [table], "lang": lang}
