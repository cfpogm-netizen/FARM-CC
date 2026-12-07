"""Shared farm domain defaults (icons, warehouse categories, global app settings, excluded tokens)."""
from __future__ import annotations

FORBIDDEN_PORK_TOKENS = {
    "pork", "pig", "pigs", "piglet", "swine", "hog", "hogs", "boar", "sow",
    "porc", "porcs", "cochon", "cochons", "porcelet", "truie", "verrat", "sanglier",
    "خنزير", "خنازير", "لحم الخنزير",
}

WAREHOUSE_CATEGORIES = {"feed", "supplement", "equipment", "harvested_crop", "medicine", "other"}

WAREHOUSE_CATEGORY_CATALOG = [
    {"key": "all", "label_fr": "Toutes", "label_ar": "الكل"},
    {"key": "feed", "label_fr": "Aliments", "label_ar": "الأعلاف"},
    {"key": "supplement", "label_fr": "Suppléments", "label_ar": "المكملات"},
    {"key": "equipment", "label_fr": "Équipement", "label_ar": "المعدات"},
    {"key": "harvested_crop", "label_fr": "Récoltes exportées", "label_ar": "المحاصيل المصدّرة"},
    {"key": "medicine", "label_fr": "Médicaments / Véto", "label_ar": "الأدوية والبيطرة"},
    {"key": "other", "label_fr": "Autre", "label_ar": "أخرى"},
]

ICON_CATALOG = [
    # Animals
    {"id": "cow", "group": "animal", "label": "Vache / Bovin"},
    {"id": "chicken", "group": "animal", "label": "Poulet / Volaille"},
    {"id": "sheep", "group": "animal", "label": "Mouton / Ovin"},
    {"id": "camel", "group": "animal", "label": "Chameau / Camelin"},
    {"id": "turkey", "group": "animal", "label": "Dinde"},
    {"id": "pigeon", "group": "animal", "label": "Pigeon"},
    {"id": "fish", "group": "animal", "label": "Poisson / Aquaculture"},
    {"id": "goat", "group": "animal", "label": "Chèvre / Caprin"},
    {"id": "rabbit", "group": "animal", "label": "Lapin"},
    {"id": "horse", "group": "animal", "label": "Cheval / Équin"},
    {"id": "bee", "group": "animal", "label": "Abeille / Ruche"},
    {"id": "duck", "group": "animal", "label": "Canard"},
    # Crops
    {"id": "alfalfa", "group": "crop", "label": "Luzerne"},
    {"id": "barley", "group": "crop", "label": "Orge"},
    {"id": "corn", "group": "crop", "label": "Maïs"},
    {"id": "oats", "group": "crop", "label": "Avoine"},
    {"id": "sorghum", "group": "crop", "label": "Sorgho"},
    {"id": "clover", "group": "crop", "label": "Trèfle"},
    {"id": "wheat", "group": "crop", "label": "Blé / Céréale"},
    {"id": "sprout", "group": "crop", "label": "Culture fourragère"},
    # Production yields
    {"id": "milk", "group": "production", "label": "Lait"},
    {"id": "meat", "group": "production", "label": "Viande"},
    {"id": "live_production", "group": "production", "label": "Animaux vivants"},
    {"id": "hides_leather", "group": "production", "label": "Peaux / Cuir"},
    {"id": "eggs", "group": "production", "label": "Œufs"},
    {"id": "organic_waste", "group": "production", "label": "Fumier / Déchets organiques"},
    {"id": "fur", "group": "production", "label": "Fourrure / Laine"},
    {"id": "honey", "group": "production", "label": "Miel"},
    {"id": "other", "group": "production", "label": "Autre production"},
    # Management & custom menu sections
    {"id": "hive", "group": "management", "label": "Ruche / Colonies"},
    {"id": "clipboard", "group": "management", "label": "Fiche / Suivi"},
    {"id": "tag", "group": "management", "label": "Étiquette / Identification"},
    {"id": "scale", "group": "management", "label": "Balance / Pesée"},
    {"id": "water_drop", "group": "management", "label": "Eau / Qualité de l’eau"},
    {"id": "calendar", "group": "management", "label": "Calendrier / Échéances"},
    {"id": "star", "group": "management", "label": "Favori / Spécial"},
    {"id": "tasks", "group": "management", "label": "Tâches"},
    {"id": "pens", "group": "management", "label": "Enclos / Habitats"},
    {"id": "health", "group": "management", "label": "Santé"},
    {"id": "ration", "group": "management", "label": "Ration / Aliments"},
    {"id": "settings", "group": "management", "label": "Paramètres"},
    {"id": "paw", "group": "management", "label": "Animal (générique)"},
]

PHASE_SHARE_TOLERANCE_PCT = 2.0

GLOBAL_APP_DEFAULTS = {
    "notif_popup": 1,
    "notif_tray": 1,
    "notif_sound": 1,
    "notif_interval": 60,
    "assistant_enabled": 1,
    "temp_alert_threshold": 39.2,
    "milking_reminder": 1,
    "theme": "light",
    "language": "fr",
    "dev_mode_enabled": 0,
    "dev_mode_pin": "2026",
    "mobile_bridge_enabled": 0,
    "mobile_agent_enabled": 1,
    "mobile_bridge_bind": "lan",
    "mobile_bridge_port": 8766,
    "mobile_access_password_hash": "",
    "mobile_hotspot_ssid": "Troupeau_Ferme",
    "mobile_hotspot_password": "",
    "mobile_public_url": "",
    "farm_id": "",
    "farm_name": "Animals farm",
    "farm_phone": "",
    "farm_phone2": "",
    "farm_email": "",
    "farm_address": "",
    "farm_logo": "",
    "print_paper": "A4",
    "print_landscape": 0,
    "print_margin_mm": 6,
    "print_show_name": 1,
    "print_show_phone": 1,
    "print_show_address": 1,
    "print_show_email": 0,
    "print_show_logo": 1,
    "print_identity_position": "header",
}
