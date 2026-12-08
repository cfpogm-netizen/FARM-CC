"""ReportsMixin — Rapports, fichiers / impression, à propos.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import (
    API_VERSION, L, Path,
    _ar_text, base64, expose,
    reports_service, schema, tempfile,
    timedelta
)


class ReportsMixin:
    """Rapports, fichiers / impression, à propos."""
    # ------------------------------------------------------------------ rapports
    REPORT_TYPE_NAMES = {"monthly": "Mensuel", "semi_annual": "Semestriel", "annual": "Annuel"}

    @expose
    def reports(self, period: str = "monthly", reference: str | None = None) -> dict:
        ref = L.parse_date(reference) if reference else self.today
        if ref is None:
            raise ValueError("Date de référence invalide.")
        report = reports_service.herd_report(self.db, period, ref)
        comparison = reports_service.compare(report, report.get("previous"))
        trend = []
        days = report["period"]["days"]
        for index in range(3, -1, -1):
            sub_ref = report["period"]["end"] - timedelta(days=days * index)
            sub = reports_service.herd_report(self.db, period, sub_ref)
            trend.append({"label": sub["period"]["end"].strftime("%m/%Y"),
                          "value": (sub.get("sections") or {}).get("production", {}).get("milk_total")})
        return {"report": report, "comparison": comparison, "trend": trend,
                "period": period, "reference": ref.isoformat(),
                "period_name": self.REPORT_TYPE_NAMES.get(period, period),
                "types": [{"value": key, "label": label} for key, label in self.REPORT_TYPE_NAMES.items()],
                "saved": self.db.list_reports()}

    @expose
    def save_report(self, period: str = "monthly", reference: str | None = None) -> int:
        ref = L.parse_date(reference) if reference else self.today
        if ref is None:
            raise ValueError("Date de référence invalide.")
        report = reports_service.herd_report(self.db, period, ref)
        return self.db.save_report(report)

    @expose
    def open_report(self, report_id: int) -> dict:
        payload = self.db.load_report(int(report_id))["payload"]
        return {"report": payload,
                "comparison": reports_service.compare(payload, payload.get("previous"))
                if payload.get("previous") else [],
                "saved": self.db.list_reports()}

    @expose
    def export_report(self, period: str, reference: str | None, fmt: str = "pdf") -> dict:
        from services import report_export
        ref = L.parse_date(reference) if reference else self.today
        if ref is None:
            raise ValueError("Date de référence invalide.")
        report = reports_service.herd_report(self.db, period, ref)
        comparison = reports_service.compare(report, report.get("previous"))
        suffix = "pdf" if str(fmt).lower() == "pdf" else "xlsx"
        name = f"rapport_{report['period']['type']}_{report['period']['start']}.{suffix}"
        folder = Path(tempfile.mkdtemp(prefix="gt_report_"))
        target = folder / name
        cfg = self._cfg()
        if suffix == "pdf":
            report_export.export_pdf(
                report, comparison, str(target), language=cfg.get("language", "fr"),
                farm=self._farm_view(cfg), print_cfg=self._print_view(cfg),
            )
            mime = "application/pdf"
        else:
            report_export.export_excel(report, comparison, str(target), language=cfg.get("language", "fr"))
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return {"name": name, "mime": mime, "data": base64.b64encode(target.read_bytes()).decode("ascii")}

    # ------------------------------------------------------------ fichiers / impression
    @expose
    def print_html(self, html_text: str, landscape: bool = False) -> bool:
        hook = self.hooks.get("print_html")
        if not hook:
            raise ValueError("L'impression est disponible dans l'application de bureau.")
        hook(str(html_text or ""), bool(landscape))
        return True

    @expose
    def save_file(self, name: str, data_b64: str) -> str:
        hook = self.hooks.get("save_file")
        if not hook:
            raise ValueError("L'enregistrement de fichiers est disponible dans l'application de bureau.")
        return str(hook(str(name or "export"), str(data_b64 or "")))

    @staticmethod
    def _export_cell(row: dict, column: dict, lang: str):
        value = row.get(column["key"])
        if value is None:
            return None
        key = column["key"]
        if lang == "ar" and isinstance(value, str) and (key.endswith("_label") or key in ("animal_kind", "campaign_type", "category")):
            return _ar_text(value, lang)
        return value

    @expose
    def export_csv(self, table: str) -> dict:
        import csv
        import io
        spec = schema.spec(table)
        lang = str(self._cfg().get("language") or "fr")
        rows = [self._enrich_record(table, row) for row in self.db.rows(table, spec.get("order", "id"))]
        columns = spec["columns"]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow([_ar_text(column["label"], lang) for column in columns])
        for row in rows:
            writer.writerow([("" if (v := self._export_cell(row, column, lang)) is None else v)
                             for column in columns])
        name = f"{table}_{self.today.isoformat()}.csv"
        return {"name": name, "mime": "text/csv",
                "data": base64.b64encode(buffer.getvalue().encode("utf-8-sig")).decode("ascii")}

    @expose
    def export_xlsx(self, table: str) -> dict:
        """Export Excel d'une table secondaire, comme les boutons « Exporter Excel » classiques."""
        import io

        spec = schema.spec(table)
        lang = str(self._cfg().get("language") or "fr")
        rows = [self._enrich_record(table, row) for row in self.db.rows(table, spec.get("order", "id"))]
        columns = spec["columns"]
        title_src = self.AUDIT_TABLE_LABELS_AR.get(table, self._table_label(table)) if lang == "ar" else self._table_label(table)
        sheet_title = (title_src or ("البيانات" if lang == "ar" else "Données"))[:31]
        headers = [_ar_text(column["label"], lang) for column in columns]
        buffer = io.BytesIO()
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill

            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.title = sheet_title
            sheet.sheet_view.rightToLeft = lang == "ar"
            sheet.append(headers)
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="2F6F4E")
            for row in rows:
                sheet.append([self._export_cell(row, column, lang) for column in columns])
            for index, column in enumerate(columns, 1):
                width = max([len(str(headers[index - 1]))] + [len(str(self._export_cell(row, column, lang) or "")) for row in rows])
                sheet.column_dimensions[openpyxl.utils.get_column_letter(index)].width = min(48, max(10, width + 2))
            sheet.freeze_panes = "A2"
            workbook.save(buffer)
        except ImportError:
            from services._xlsx_fallback import write_xlsx
            data_rows = [headers] + [
                [self._export_cell(row, column, lang) for column in columns] for row in rows
            ]
            write_xlsx(buffer, [{"title": sheet_title, "rows": data_rows, "rtl": lang == "ar"}])
        name = f"{table}_{self.today.isoformat()}.xlsx"
        return {"name": name,
                "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "data": base64.b64encode(buffer.getvalue()).decode("ascii")}

    # -------------------------------------------------------------------- à propos
    @expose
    def about(self) -> dict:
        db_path = Path(self.db.path)
        app_root = Path(__file__).resolve().parent.parent.parent
        try:
            display_db_path = db_path.resolve().relative_to(app_root.resolve()).as_posix()
        except ValueError:
            display_db_path = str(db_path)
        return {
            "version": "2.0", "api_version": API_VERSION, "frontend": self.frontend,
            "today": self.today.isoformat(), "db_path": display_db_path,
            "sections": [
                ("Animals farm", [
                    "Version 2.0",
                    "created by Imad SAADAOUI 2026",
                    "Interface web (QtWebEngine) : gestion multi-espèces, cultures, entrepôt, finances et sauvegardes.",
                ]),
                ("Tableau de bord", [
                    "Consultez les effectifs, la production, les alertes et les indicateurs de reproduction.",
                    "Cliquez sur une étiquette animale pour ouvrir sa fiche complète.",
                ]),
                ("Troupeau", [
                    "Ajoutez, modifiez ou supprimez les vaches, génisses et veaux.",
                    "Chaque fiche rassemble l'état, le lait, les pesées, la santé, les tâches et la descendance.",
                ]),
                ("Suivi", [
                    "Enregistrez les inséminations, chaleurs, diagnostics, vêlages et soins.",
                    "Les alertes et les tâches sont calculées avec les seuils de vos paramètres.",
                ]),
                ("Gestion", [
                    "Rations, effectif mensuel, parcs, généalogie, coûts et rapports utilisent les services métier partagés (logic.py, services/).",
                    "Les exports PDF, Excel et CSV sont produits par les mêmes fonctions.",
                ]),
                ("Sauvegardes", [
                    "Une copie quotidienne est conservée dans le dossier backups de la base.",
                    "La sauvegarde manuelle est accessible depuis la barre latérale.",
                ]),
            ],
        }

