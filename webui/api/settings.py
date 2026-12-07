"""SettingsMixin — Paramètres de l'application.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import L, _num, expose, secrets


class SettingsMixin:
    """Paramètres de l'application."""
    # --------------------------------------------------------------- paramètres
    SETTING_LABELS = {
        "default_gestation": "Gestation par défaut (jours)", "gest_H": "Gestation race H (jours)",
        "gest_M": "Gestation race M (jours)", "gest_F": "Gestation race F (jours)",
        "gest_B A": "Gestation race B A (jours)", "dry_before_calving": "Tarissement = vêlage prévu − N jours",
        "dry_alert_days": "Alerte tarissement : N jours avant",
        "calving_alert_before": "Alerte vêlage : N jours avant",
        "calving_alert_after": "Alerte vêlage : N jours après",
        "ia_alert_days": "Alerte insémination : N jours après vêlage",
        "dg_days": "À diagnostiquer : N jours après la dernière IA",
        "weaning_age": "Âge au sevrage (jours)", "weaning_alert_days": "Alerte sevrage : N jours avant",
        "lactation_days": "Durée de lactation (jours)", "kg_per_litre": "kg par litre de lait",
        "milk_price": "Prix de vente du lait (DA/L) — pour la marge",
        "maint_ufl": "Entretien 600 kg : UFL", "maint_pdin": "Entretien 600 kg : PDIN",
        "maint_pdie": "Entretien 600 kg : PDIE", "maint_p": "Entretien 600 kg : P",
        "maint_ca": "Entretien 600 kg : Ca", "litre_ufl": "Besoin / litre 4 % MG : UFL",
        "litre_pdin": "Besoin / litre : PDIN", "litre_pdie": "Besoin / litre : PDIE",
        "litre_p": "Besoin / litre : P", "litre_ca": "Besoin / litre : Ca",
        "notif_interval": "Vérification des alertes toutes les N secondes",
        "ration_cb_min": "Fibre brute minimum (% de la MS)",
        "temp_alert_threshold": "Seuil d'alerte température (°C)",
        "nursrie_max_age_days": "NURSRIE : âge maximum des veaux (jours)",
        "vl14_min_inclusion_dm": "VL14 : inclusion minimale (kg MS)",
        "over_coverage_pct": "Couverture maximale avant alerte (%)",
    }
    SETTING_GROUPS = [
        ("Gestation & reproduction", ["default_gestation", "gest_H", "gest_M", "gest_F", "gest_B A", "dry_before_calving"]),
        ("Seuils d'alerte", ["dry_alert_days", "calving_alert_before", "calving_alert_after", "ia_alert_days",
                             "dg_days", "weaning_age", "weaning_alert_days", "notif_interval", "temp_alert_threshold"]),
        ("Production laitière", ["lactation_days", "kg_per_litre", "milk_price"]),
        ("Rationnement", ["maint_ufl", "maint_pdin", "maint_pdie", "maint_p", "maint_ca",
                          "litre_ufl", "litre_pdin", "litre_pdie", "litre_p", "litre_ca", "ration_cb_min",
                          "nursrie_max_age_days", "vl14_min_inclusion_dm", "over_coverage_pct"]),
    ]
    SETTING_SWITCHES = {
        "notif_popup": "Bandeau de notification en haut de l'application",
        "notif_tray": "Notification Windows (zone de notification)",
        "notif_sound": "Effet sonore à chaque nouvelle alerte",
        "milking_reminder": "Rappels horaires de traite",
        "assistant_enabled": "Activer l’assistant de ferme hors ligne",
        "dry_mandatory_vl14": "Vaches taries (−60 j) : VL14 obligatoire dans la ration",
    }

    FARM_FIELDS = ("farm_name", "farm_phone", "farm_phone2", "farm_email", "farm_address", "farm_logo")
    PRINT_FIELDS = (
        "print_paper", "print_landscape", "print_margin_mm",
        "print_show_name", "print_show_phone", "print_show_address",
        "print_show_email", "print_show_logo", "print_identity_position",
    )
    PRINT_PAPERS = {"A4", "Letter", "Legal", "A5"}
    PRINT_MARGINS = {4, 6, 10, 14}

    def _ensure_farm_id(self, cfg: dict) -> str:
        farm_id = str(cfg.get("farm_id") or "").strip()
        if not farm_id:
            farm_id = "farm_" + secrets.token_hex(4)
            self.db.set_setting("farm_id", farm_id)
            cfg["farm_id"] = farm_id
        return farm_id

    def _farm_view(self, cfg: dict) -> dict:
        return {
            "id": self._ensure_farm_id(cfg),
            "name": str(cfg.get("farm_name") or "Animals farm"),
            "phone": str(cfg.get("farm_phone") or ""),
            "phone2": str(cfg.get("farm_phone2") or ""),
            "email": str(cfg.get("farm_email") or ""),
            "address": str(cfg.get("farm_address") or ""),
            "logo": str(cfg.get("farm_logo") or ""),
        }

    def _print_view(self, cfg: dict) -> dict:
        return {
            "paper": str(cfg.get("print_paper") or "A4"),
            "landscape": bool(int(cfg.get("print_landscape", 0) or 0)),
            "margin_mm": int(float(cfg.get("print_margin_mm") or 6)),
            "show_name": bool(int(cfg.get("print_show_name", 1) or 0)),
            "show_phone": bool(int(cfg.get("print_show_phone", 1) or 0)),
            "show_address": bool(int(cfg.get("print_show_address", 1) or 0)),
            "show_email": bool(int(cfg.get("print_show_email", 0) or 0)),
            "show_logo": bool(int(cfg.get("print_show_logo", 1) or 0)),
            "position": str(cfg.get("print_identity_position") or "header"),
        }

    def _validate_farm(self, farm: dict) -> dict:
        cfg = self._cfg()
        pick = lambda key: farm[key] if key in farm else cfg.get(key)
        name = str(pick("farm_name") or "").strip()[:80]
        if not name:
            raise ValueError("Le nom de la ferme est obligatoire.")
        logo = str(pick("farm_logo") or "").strip()
        if logo and (not logo.startswith("data:image/") or len(logo) > 4_000_000):
            raise ValueError("Logo invalide : image de 2 Mo maximum.")
        return {
            "farm_name": name,
            "farm_phone": str(pick("farm_phone") or "").strip()[:40],
            "farm_phone2": str(pick("farm_phone2") or "").strip()[:40],
            "farm_email": str(pick("farm_email") or "").strip()[:120],
            "farm_address": str(pick("farm_address") or "").strip()[:300],
            "farm_logo": logo,
        }

    def _validate_print(self, cfg: dict) -> dict:
        current = self._cfg()
        pick = lambda key: cfg[key] if key in cfg else current.get(key)
        paper = str(pick("paper") or "A4")
        if paper not in self.PRINT_PAPERS:
            raise ValueError("Format de papier invalide.")
        try:
            margin = int(float(pick("margin_mm") or 6))
        except (TypeError, ValueError):
            raise ValueError("Marge invalide.")
        if margin not in self.PRINT_MARGINS:
            raise ValueError("Marge invalide (4, 6, 10 ou 14 mm).")
        position = str(pick("position") or "header").strip().lower()
        if position not in {"header", "footer"}:
            raise ValueError("Position invalide (en-tête ou pied de page).")
        flag = lambda value: 1 if value in (True, 1, "1", "true", "on") else 0
        return {
            "print_paper": paper,
            "print_landscape": flag(pick("landscape")),
            "print_margin_mm": margin,
            "print_show_name": flag(pick("show_name")),
            "print_show_phone": flag(pick("show_phone")),
            "print_show_address": flag(pick("show_address")),
            "print_show_email": flag(pick("show_email")),
            "print_show_logo": flag(pick("show_logo")),
            "print_identity_position": position,
        }

    @expose
    def settings(self) -> dict:
        cfg = self._cfg()
        groups = [{"title": title,
                   "fields": [{"key": key, "label": self.SETTING_LABELS[key], "value": cfg.get(key)}
                              for key in keys]}
                  for title, keys in self.SETTING_GROUPS]
        return {"language": cfg.get("language", "fr"), "backup_copy_dir": cfg.get("backup_copy_dir", ""),
                "farm": self._farm_view(cfg), "print": self._print_view(cfg),
                "groups": groups,
                "switches": [{"key": key, "label": label, "value": bool(int(cfg.get(key, 1) or 0))}
                             for key, label in self.SETTING_SWITCHES.items()],
                "defaults": {key: L.DEFAULT_SETTINGS[key] for key in self.SETTING_LABELS},
                "default_switches": {key: bool(int(L.DEFAULT_SETTINGS.get(key, 1) or 0)) for key in self.SETTING_SWITCHES}}

    @expose
    def save_settings(self, data: dict) -> dict:
        values = dict((data or {}).get("values") or {})
        cleaned_values: dict[str, str | int] = {}
        for key, value in values.items():
            if key not in self.SETTING_LABELS:
                raise ValueError(f"Paramètre inconnu : {key}")
            num_val = _num(value, self.SETTING_LABELS[key])
            if key == "nursrie_max_age_days":
                if num_val < 1 or abs(num_val - round(num_val)) > 1e-6:
                    raise ValueError("NURSRIE : l'âge maximum doit être un entier positif (>= 1 jour).")
                cleaned_values[key] = int(round(num_val))
            elif key == "vl14_min_inclusion_dm":
                if num_val <= 0:
                    raise ValueError("VL14 : l'inclusion minimale (kg MS) doit être strictement positive.")
                cleaned_values[key] = str(num_val)
            elif key == "over_coverage_pct":
                if num_val < 100:
                    raise ValueError("Couverture maximale avant alerte (%) doit être >= 100 %.")
                cleaned_values[key] = str(num_val)
            else:
                cleaned_values[key] = str(value).replace(",", ".")
        for key, val in cleaned_values.items():
            self.db.set_setting(key, val)
        for key, value in dict((data or {}).get("switches") or {}).items():
            if key not in self.SETTING_SWITCHES:
                raise ValueError(f"Paramètre inconnu : {key}")
            self.db.set_setting(key, 1 if value else 0)
        farm = (data or {}).get("farm")
        if isinstance(farm, dict) and farm:
            for key, value in self._validate_farm(farm).items():
                self.db.set_setting(key, value)
        print_cfg = (data or {}).get("print")
        if isinstance(print_cfg, dict) and print_cfg:
            for key, value in self._validate_print(print_cfg).items():
                self.db.set_setting(key, value)
        if "backup_copy_dir" in (data or {}):
            self.db.set_setting("backup_copy_dir", str(data.get("backup_copy_dir") or "").strip())
        language = (data or {}).get("language")
        if language in ("fr", "ar"):
            self.db.set_setting("language", language)
        self._fodder_invalidate()
        hook = self.hooks.get("settings_changed")
        if hook:
            hook()
        return self.settings()

    @expose
    def reset_settings(self) -> dict:
        farm_id = str(self._cfg().get("farm_id") or "")
        for key in list(self.SETTING_LABELS) + list(self.SETTING_SWITCHES):
            self.db.set_setting(key, L.DEFAULT_SETTINGS[key])
        for key in self.FARM_FIELDS + self.PRINT_FIELDS:
            self.db.set_setting(key, L.DEFAULT_SETTINGS.get(key, ""))
        if farm_id:
            self.db.set_setting("farm_id", farm_id)
        self.db.set_setting("backup_copy_dir", "")
        self._fodder_invalidate()
        hook = self.hooks.get("settings_changed")
        if hook:
            hook()
        return self.settings()

    @expose
    def test_notification(self) -> bool:
        hook = self.hooks.get("notify")
        if hook:
            if self._cfg().get("language", "fr") == "ar":
                hook([{"title": "اختبار — ولادة قريبة: 1234", "severity": "danger",
                       "message": "هذا إشعار تجريبي: الشريط العلوي وإشعار النظام والصوت."}])
            else:
                hook([{"title": "Test — Vêlage proche : 1234", "severity": "danger",
                       "message": "Ceci est une notification de test : bandeau, Windows et son."}])
        return True

