"""FinancialManagementMixin — Points d'entrée RPC unifiés pour la gestion financière."""
from __future__ import annotations

from backend import schema
from backend.api._core import expose
from backend.sections.farm.financial_management.frontend.ui_spec import get_financial_ui_spec

from .analytics import (
    compute_finance_ledger,
    compute_production_costs,
    compute_scoped_analytics,
)


class FinancialManagementMixin:
    """Façade RPC unifiée pour ``#/finance``, ``#/costs`` et ``#/financial-management``."""

    @expose
    def financial_ui_spec(self) -> dict:
        return get_financial_ui_spec()

    @expose
    def finance(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        scope_filter: str = "all",
        species_code: str = "",
        crop_code: str = "",
        days: int | None = None,
    ) -> dict:
        is_ar = self._cfg().get("language", "fr") == "ar"
        data = compute_finance_ledger(
            self.db,
            is_ar=is_ar,
            date_from=date_from,
            date_to=date_to,
            scope_filter=scope_filter,
            species_code=species_code,
            crop_code=crop_code,
            days=days,
            today=self.today,
        )
        data["ui_spec"] = get_financial_ui_spec()
        return data

    @expose
    def costs(
        self,
        days: int | None = 90,
        date_from: str | None = None,
        date_to: str | None = None,
        scope_filter: str = "all",
        species_code: str = "",
        crop_code: str = "",
    ) -> dict:
        data = compute_production_costs(
            self.db,
            self.today,
            days=days,
            date_from=date_from,
            date_to=date_to,
            scope_filter=scope_filter,
            species_code=species_code,
            crop_code=crop_code,
        )
        data["ui_spec"] = get_financial_ui_spec()
        return data

    @expose
    def finance_analytics(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        scope_filter: str = "all",
        species_code: str = "",
        crop_code: str = "",
        days: int | None = None,
    ) -> dict:
        return compute_scoped_analytics(
            self.db,
            date_from=date_from,
            date_to=date_to,
            scope_filter=scope_filter,
            species_code=species_code,
            crop_code=crop_code,
            days=days,
            today=self.today,
        )

    @expose
    def save_custom_cost(self, data: dict) -> int:
        """Crée ou met à jour un coût standard ou personnalisé dans ``costs``."""
        payload = dict(data or {})
        raw_id = payload.pop("id", None)
        row_id = int(raw_id) if raw_id not in (None, "", 0, "0") else None

        amount_raw = payload.get("amount")
        try:
            amount = float(amount_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("Le montant est invalide.") from exc
        if amount < 0:
            raise ValueError("Le montant doit être positif ou nul.")

        cat = str(payload.get("category") or "other").strip().lower() or "other"
        if cat not in schema.COST_CATEGORIES:
            cat = "custom"
            payload.setdefault("custom_category", str(payload.get("category") or ""))
        subcat = str(payload.get("subcategory") or "").strip()
        custom_cat = str(payload.get("custom_category") or "").strip()
        title = str(payload.get("title") or "").strip()
        if cat == "custom" and not custom_cat:
            if title:
                custom_cat = title
            else:
                raise ValueError("La catégorie personnalisée est requise.")

        scope = str(payload.get("scope") or "species").strip().lower()
        if scope not in ("species", "crop", "overhead"):
            scope = "species"
        a_code = str(payload.get("animal_type_code") or "cows").strip() if scope == "species" else None
        c_code = str(payload.get("crop_type_code") or "").strip() or None if scope == "crop" else None

        p_status = str(payload.get("payment_status") or "paid").strip().lower()
        if p_status not in schema.PAYMENT_STATUS_CHOICES:
            p_status = "paid"

        raw_paid = payload.get("amount_paid")
        paid_amt: float | None = None
        if p_status == "paid":
            paid_amt = round(amount, 2)
        elif p_status in ("unpaid", "pending"):
            paid_amt = 0.0
        else:  # partial
            if raw_paid not in (None, ""):
                try:
                    parsed_paid = float(raw_paid)
                except (TypeError, ValueError) as exc:
                    raise ValueError("Le montant payé est invalide.") from exc
                if parsed_paid < 0:
                    raise ValueError("Le montant payé ne peut pas être négatif.")
                if amount > 0 and parsed_paid >= amount:
                    p_status = "paid"
                    paid_amt = round(amount, 2)
                else:
                    paid_amt = round(min(amount, parsed_paid), 2)

        rec_int = str(payload.get("recurrence_interval") or "monthly").strip().lower()
        if rec_int not in schema.RECURRENCE_INTERVAL_CHOICES:
            rec_int = "monthly"

        is_rec = 1 if payload.get("is_recurring") in (1, "1", True, "true", "on") else 0
        day_str = str(payload.get("date") or self.today.isoformat()).strip()[:10]
        due_str = str(payload.get("due_date") or "").strip()[:10] or None

        clean = {
            "date": day_str,
            "title": title or custom_cat or schema.COST_CATEGORIES.get(cat, cat),
            "category": cat,
            "subcategory": subcat or None,
            "custom_category": custom_cat or None,
            "amount": round(amount, 2),
            "tx_type": "income" if str(payload.get("tx_type") or "expense").strip().lower() == "income" else "expense",
            "scope": scope,
            "animal_type_code": a_code,
            "crop_type_code": c_code,
            "animal_group_code": str(payload.get("animal_group_code") or "").strip() or None,
            "payment_status": p_status,
            "amount_paid": paid_amt,
            "due_date": due_str,
            "is_recurring": is_rec,
            "recurrence_interval": rec_int,
            "notes": str(payload.get("notes") or "").strip() or None,
        }

        if row_id is None:
            return int(self.db.insert("costs", clean))
        if not self.db.con.execute("SELECT 1 FROM costs WHERE id=?", (row_id,)).fetchone():
            raise ValueError("Coût introuvable.")
        self.db.update("costs", row_id, clean)
        return row_id

    @expose
    def delete_custom_cost(self, row_id: int) -> bool:
        """Supprime un coût de ``costs``."""
        rid = int(row_id)
        if not self.db.con.execute("SELECT 1 FROM costs WHERE id=?", (rid,)).fetchone():
            raise ValueError("Coût introuvable.")
        self.db.delete("costs", rid)
        return True

    @expose
    def mark_cost_paid(
        self,
        row_id: int,
        payment_status: str = "paid",
        amount_paid: float | None = None,
    ) -> bool:
        """Met à jour le statut de paiement (et montant payé) d'un coût."""
        rid = int(row_id)
        status = str(payment_status or "paid").strip().lower()
        if status not in schema.PAYMENT_STATUS_CHOICES:
            raise ValueError("Statut de paiement invalide.")
        row = self.db.con.execute("SELECT id, amount FROM costs WHERE id=?", (rid,)).fetchone()
        if not row:
            raise ValueError("Coût introuvable.")
        amt = max(0.0, float(row["amount"] or 0.0))
        patch: dict[str, object] = {"payment_status": status}
        if status == "paid":
            patch["amount_paid"] = round(amt, 2)
        elif status in ("unpaid", "pending"):
            patch["amount_paid"] = 0.0
        elif amount_paid not in (None, ""):
            parsed_paid = max(0.0, float(amount_paid))
            if amt > 0 and parsed_paid >= amt:
                patch["payment_status"] = "paid"
                patch["amount_paid"] = round(amt, 2)
            else:
                patch["amount_paid"] = round(min(amt, parsed_paid), 2)
        self.db.update("costs", rid, patch)
        return True
