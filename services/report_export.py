"""Export des rapports : PDF (ReportLab, texte arabe RTL) et Excel (openpyxl).

L'arabe est façonné avec ``arabic_reshaper`` + ``bidi`` (UAX#9) avant l'écriture
ReportLab, avec une police système couvrant les glyphes arabes (Amiri/Noto Naskh/
Tahoma/Segoe UI) détectée automatiquement ; à défaut, Helvetica (latin uniquement).
"""
from __future__ import annotations

import io
from pathlib import Path

#: Libellés des sections en français (PDF/Excel).
SECTION_LABELS = {
    "herd": "Structure du troupeau",
    "production": "Production",
    "feeding": "Alimentation",
    "growth": "Croissance (GMQ par catégorie)",
    "reproduction": "Reproduction",
    "costs": "Coûts et marge",
    "pens": "Occupation des parcs",
    "alerts": "Alertes ouvertes",
}

#: Colonnes du tableau de comparaison.
COMPARE_HEADERS = ("Indicateur", "Valeur", "Période précédente", "Écart", "%", "Tendance")

_COMPARISON_CELLS = ("value", "previous", "difference", "pct_change")


def _tr(text: str, language: str = "fr") -> str:
    """Libellé d'export traduit avec le dictionnaire de l'application."""
    if not language or language == "fr":
        return text
    try:
        from backend.core.localization import translated
        return translated(text, language)
    except Exception:                      # export utilisé hors application Qt
        return text

#: Candidats de polices contenant les glyphes arabes, par ordre de préférence.
_ARABIC_FONT_CANDIDATES = (
    "resources/fonts/Amiri-Regular.ttf",
    "resources/fonts/NotoNaskhArabic-Regular.ttf",
    "C:/Windows/Fonts/Amiri-Regular.ttf",
    "C:/Windows/Fonts/NotoNaskhArabic-Regular.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",   # arabe correct mais moins joli
)


def find_arabic_font() -> str | None:
    """Premier TTF disponible couvrant l'arabe, ou None."""
    for candidate in _ARABIC_FONT_CANDIDATES:
        path = Path(candidate)
        if path.is_file():
            return str(path)
    return None


def _has_arabic(text) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in str(text or ""))


def _prepare_text(text):
    """Texte prêt pour ReportLab : façonné (formes liées + ordre visuel) s'il contient
    de l'arabe ; sinon inchangé."""
    value = str(text if text is not None else "")
    if not _has_arabic(value):
        return value
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(value))


def _format_value(value, language: str = "fr"):
    if value is None:
        return "—"
    if isinstance(value, dict):
        return "; ".join(f"{k} : {v}" for k, v in sorted(value.items()))
    if isinstance(value, float):
        try:
            from backend.core.localization import format_decimal
            return format_decimal(value, language)
        except Exception:                  # export hors application Qt
            return f"{value:,.2f}".replace(",", " ")
    return str(value)


def export_pdf(report, comparison_rows=None, out_path=None, figure=None, language="fr",
               farm=None, print_cfg=None) -> Path:
    """Rapport ``report`` (``services.reports``) + tableau de comparaison vers un PDF.

    ``figure`` : matplotlib Figure facultative à intégrer (barres de comparaison,
    tendance). ``out_path`` : chemin de destination (défaut : ``rapport_{type}.pdf``
    dans le répertoire courant).
    """
    from reportlab.lib.pagesizes import A4, A5, LEGAL, LETTER
    from reportlab.lib.pagesizes import landscape as rl_landscape
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib.styles import ParagraphStyle

    period = report.get("period") or {}
    period_type = str(period.get("type") or "monthly")
    label = _tr({"monthly": "mensuel", "semi_annual": "semestriel", "annual": "annuel"}.get(
        period_type, period_type), language)
    out = Path(out_path) if out_path else Path(f"rapport_{period.get('type', 'mensuel')}.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)

    font_name = "Helvetica"
    font_path = find_arabic_font()
    if font_path:
        try:
            pdfmetrics.registerFont(TTFont("ReportFont", font_path))
            font_name = "ReportFont"
        except Exception:
            font_name = "Helvetica"

    body = ParagraphStyle("body", fontName=font_name, fontSize=9, leading=12, spaceAfter=3)
    head = ParagraphStyle("head", fontName=font_name, fontSize=14, leading=18, spaceAfter=4)
    sub = ParagraphStyle("sub", fontName=font_name, fontSize=11, leading=14, spaceAfter=8)

    title = f"{_tr('Rapport', language)} {label}"
    farm = farm or {}
    print_cfg = print_cfg or {}
    def _flag(value, default):
        if value is None:
            return default
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "on", "yes")
        return bool(value)

    show = lambda key, default: _flag(print_cfg.get(key), default)
    farm_name = str(farm.get("name") or _tr("Animals farm", language))
    contact_parts = []
    if show("show_phone", True):
        contact_parts.extend([str(farm.get("phone") or ""), str(farm.get("phone2") or "")])
    if show("show_email", False):
        contact_parts.append(str(farm.get("email") or ""))
    if show("show_address", True):
        contact_parts.append(str(farm.get("address") or ""))
    contact = " · ".join(part for part in contact_parts if part)
    papers = {"A4": A4, "Letter": LETTER, "Legal": LEGAL, "A5": A5}
    page_size = papers.get(str(print_cfg.get("paper") or "A4"), A4)
    if _flag(print_cfg.get("landscape"), False):
        page_size = rl_landscape(page_size)
    try:
        margin = float(print_cfg.get("margin_mm") or 6) / 10.0 * cm
    except (TypeError, ValueError):
        margin = 0.6 * cm
    position = "footer" if str(print_cfg.get("position") or "header") == "footer" else "header"
    avail_width = page_size[0] - 2 * margin

    logo_flowable = None
    logo_data = str(farm.get("logo") or "")
    if show("show_logo", True) and logo_data.startswith("data:image/"):
        try:
            import base64
            from reportlab.platypus import Image
            payload = logo_data.split(",", 1)[1]
            logo_flowable = Image(io.BytesIO(base64.b64decode(payload)))
            ratio = logo_flowable.imageHeight / max(1, logo_flowable.imageWidth)
            logo_flowable.drawWidth = 2.4 * cm
            logo_flowable.drawHeight = 2.4 * cm * ratio
            if logo_flowable.drawHeight > 2.0 * cm:
                logo_flowable.drawHeight = 2.0 * cm
                logo_flowable.drawWidth = 2.0 * cm / ratio
        except Exception:
            logo_flowable = None

    story = []
    if position == "header":
        if logo_flowable is not None:
            story.append(logo_flowable)
        if show("show_name", True):
            story.append(Paragraph(_prepare_text(farm_name), head))
        if contact:
            story.append(Paragraph(_prepare_text(contact), body))
    story.append(Paragraph(_prepare_text(
        f"{title} — {_tr('du', language)} {period.get('start')} "
        f"{_tr('au', language)} {period.get('end')} "
        f"({period.get('days')} {_tr('jours', language)})"), sub))

    def _draw_footer(canvas, _doc):
        parts = []
        if show("show_name", True):
            parts.append(farm_name)
        if contact:
            parts.append(contact)
        if not parts:
            return
        canvas.saveState()
        canvas.setFont(font_name, 7.5)
        canvas.setFillColorRGB(0.32, 0.39, 0.35)
        canvas.drawString(margin, 0.65 * cm, _prepare_text(" · ".join(parts))[:220])
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(out), pagesize=page_size, leftMargin=margin, rightMargin=margin,
        topMargin=max(margin, 0.9 * cm), bottomMargin=max(margin, 1.1 * cm),
        title=_prepare_text(title),
    )
    for name, values in (report.get("sections") or {}).items():
        story.append(Paragraph(_prepare_text(_tr(SECTION_LABELS.get(name, name), language)), sub))
        rows = [[_prepare_text(str(k)), _prepare_text(_format_value(v, language))]
                for k, v in (values or {}).items()]
        if rows:
            table = Table(rows, colWidths=[avail_width * 0.34, avail_width * 0.66])
            table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, "#999999"),
                ("BACKGROUND", (0, 0), (0, -1), "#f2f2f2"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]))
            story.append(table)
        story.append(Spacer(1, 8))

    if comparison_rows:
        story.append(Paragraph(_prepare_text(_tr("Comparaison avec la période précédente", language)), sub))
        table_rows = [[_prepare_text(_tr(h, language)) for h in COMPARE_HEADERS]]
        for row in comparison_rows:
            better = _tr({True: "meilleure", False: "pire"}.get(row.get("better"), "—"), language)
            pct = row.get("pct_change")
            if pct is None:
                pct_text = "—"
            else:
                pct_text = f"{pct:+.1f}"
                if language == "fr":
                    pct_text = pct_text.replace(".", ",")
                pct_text = f"{pct_text} %"
            cells = [
                _prepare_text(row.get("key", "")),
                _prepare_text(_format_value(row.get("value"), language)),
                _prepare_text(_format_value(row.get("previous"), language)),
                _prepare_text(_format_value(row.get("difference"), language)),
                _prepare_text(pct_text),
                _prepare_text(better),
            ]
            table_rows.append(cells)
        table = Table(table_rows, colWidths=[
            avail_width * 0.23, avail_width * 0.16, avail_width * 0.19,
            avail_width * 0.13, avail_width * 0.11, avail_width * 0.18,
        ])
        table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), "#3a3a3a"),
            ("TEXTCOLOR", (0, 0), (-1, 0), "white"),
            ("GRID", (0, 0), (-1, -1), 0.4, "#999999"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(table)

    if figure is not None:
        from reportlab.platypus import Image
        buffer = io.BytesIO()
        figure.savefig(buffer, format="png", dpi=150, bbox_inches="tight")
        buffer.seek(0)
        story.append(Spacer(1, 10))
        fig_width = avail_width * 0.95
        story.append(Image(buffer, width=fig_width, height=fig_width * 0.5))

    if position == "footer":
        doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    else:
        doc.build(story)
    return out


def _cell_value(value):
    """Valeur prête pour une cellule Excel : les dict/listes deviennent du JSON lisible."""
    if isinstance(value, (dict, list)):
        import json
        return json.dumps(value, ensure_ascii=False)
    return value


def export_excel(report, comparison_rows=None, out_path=None, language="fr") -> Path:
    """Même contenu au format Excel (openpyxl) : feuille « Rapport » (sections, clés/valeurs)
    et feuille « Comparaison ». L'arabe est écrit tel quel : Excel le façonne lui-même."""
    period = report.get("period") or {}
    period_key = str(period.get("type") or "monthly")
    period_label = _tr({"monthly": "mensuel", "semi_annual": "semestriel",
                        "annual": "annuel"}.get(period_key, period_key), language)
    out = Path(out_path) if out_path else Path(f"rapport_{period.get('type', 'mensuel')}.xlsx")
    out.parent.mkdir(parents=True, exist_ok=True)

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        from services._xlsx_fallback import write_xlsx
        report_rows = [
            [f"{_tr('Animals farm', language)} — {_tr('Rapport', language).lower()} {period_label}"],
            [f"{_tr('Période', language)} : {period.get('start')} → {period.get('end')} ({period.get('days')} {_tr('jours', language)})", ""],
        ]
        for name, values in (report.get("sections") or {}).items():
            report_rows.append([])
            report_rows.append([_tr(SECTION_LABELS.get(name, name), language)])
            for key, value in (values or {}).items():
                report_rows.append([key, _cell_value(value)])
        sheets = [{"title": _tr("Rapport", language), "rows": report_rows, "rtl": language == "ar"}]
        if comparison_rows:
            comp_rows = [[_tr(h, language) for h in COMPARE_HEADERS]]
            for row in comparison_rows:
                better = _tr({True: "meilleure", False: "pire"}.get(row.get("better"), "—"), language)
                comp_rows.append([
                    row.get("key", ""), _cell_value(row.get("value")), _cell_value(row.get("previous")),
                    _cell_value(row.get("difference")), row.get("pct_change"), better,
                ])
            sheets.append({"title": _tr("Comparaison", language), "rows": comp_rows, "rtl": language == "ar"})
        write_xlsx(out, sheets)
        return out

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = _tr("Rapport", language)
    sheet.sheet_view.rightToLeft = language == "ar"
    bold = Font(bold=True)
    fill = PatternFill("solid", fgColor="3a3a3a")
    sheet.append([f"{_tr('Animals farm', language)} — "
                  f"{_tr('Rapport', language).lower()} {period_label}"])
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.append([f"{_tr('Période', language)} : {period.get('start')} → {period.get('end')} "
                  f"({period.get('days')} {_tr('jours', language)})", ""])
    for name, values in (report.get("sections") or {}).items():
        sheet.append([])
        sheet.append([_tr(SECTION_LABELS.get(name, name), language)])
        sheet[f"A{sheet.max_row}"].font = bold
        for key, value in (values or {}).items():
            sheet.append([key, _cell_value(value)])
    sheet.column_dimensions["A"].width = 38
    sheet.column_dimensions["B"].width = 50

    if comparison_rows:
        compare_sheet = workbook.create_sheet(_tr("Comparaison", language))
        compare_sheet.sheet_view.rightToLeft = language == "ar"
        compare_sheet.append([_tr(h, language) for h in COMPARE_HEADERS])
        for cell in compare_sheet[1]:
            cell.fill = fill
            cell.font = Font(bold=True, color="FFFFFF")
        for row in comparison_rows:
            better = _tr({True: "meilleure", False: "pire"}.get(row.get("better"), "—"), language)
            compare_sheet.append([
                row.get("key", ""), _cell_value(row.get("value")), _cell_value(row.get("previous")),
                _cell_value(row.get("difference")), row.get("pct_change"), better,
            ])
        for column, width in zip("ABCDEF", (34, 14, 20, 12, 10, 12)):
            compare_sheet.column_dimensions[column].width = width

    workbook.save(str(out))
    return out
