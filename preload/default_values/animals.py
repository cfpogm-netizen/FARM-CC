"""Animal & livestock domain defaults, presets, templates, units, and rules."""
from __future__ import annotations

from datetime import date, timedelta

HABITAT_TYPES = ("pen", "pond", "coop", "loft", "corral")
HABITAT_SHAPES = ("rectangle", "square", "l_shape", "circle_oval")

PRODUCTION_TYPES_CATALOG = [
    {"key": "milk", "name": "Milk", "name_fr": "Lait", "name_ar": "الحليب", "default_unit": "L", "icon": "milk", "default_method": "per_animal"},
    {"key": "meat", "name": "Meat", "name_fr": "Viande", "name_ar": "اللحم", "default_unit": "kg", "icon": "meat", "default_method": "per_kg_gain"},
    {"key": "live_production", "name": "Live animals (liveweight)", "name_fr": "Animaux vivants (poids vif)", "name_ar": "حيوانات حية (الوزن الحي)", "default_unit": "kg", "icon": "live_production", "default_method": "per_head"},
    {"key": "hides_leather", "name": "Hides / Leather", "name_fr": "Peaux / Cuir", "name_ar": "الجلود", "default_unit": "pièces", "icon": "hides_leather", "default_method": "per_head"},
    {"key": "eggs", "name": "Eggs", "name_fr": "Œufs", "name_ar": "البيض", "default_unit": "unités", "icon": "eggs", "default_method": "per_head"},
    {"key": "organic_waste", "name": "Organic waste", "name_fr": "Fumier / Déchets organiques", "name_ar": "السماد العضوي / المخلفات العضوية", "default_unit": "kg", "icon": "organic_waste", "default_method": "per_head"},
    {"key": "fur", "name": "Fur", "name_fr": "Fourrure / Laine", "name_ar": "الفراء", "default_unit": "kg", "icon": "fur", "default_method": "per_animal"},
    {"key": "honey", "name": "Honey", "name_fr": "Miel", "name_ar": "العسل", "default_unit": "kg", "icon": "honey", "default_method": "per_cycle"},
    {"key": "other", "name": "Other", "name_fr": "Autre", "name_ar": "أخرى", "default_unit": "kg", "icon": "other", "default_method": "manual"},
]
PRODUCTION_ICON_BY_KEY = {p["key"]: p.get("icon") or "other" for p in PRODUCTION_TYPES_CATALOG}
PRODUCTION_TYPE_KEYS = {p["key"] for p in PRODUCTION_TYPES_CATALOG}
PRODUCTION_DISPOSITIONS = ("sold", "stored", "used")

PRODUCTION_CALCULATION_METHODS = [
    {"key": "manual", "label_fr": "Saisie manuelle", "label_ar": "إدخال يدوي"},
    {"key": "total", "label_fr": "Total global", "label_ar": "الإجمالي العام"},
    {"key": "per_head", "label_fr": "Par tête", "label_ar": "لكل رأس"},
    {"key": "per_animal", "label_fr": "Par animal productif", "label_ar": "لكل حيوان منتج"},
    {"key": "per_liter", "label_fr": "Par litre", "label_ar": "لكل لتر"},
    {"key": "per_kg_gain", "label_fr": "Par kg de gain", "label_ar": "لكل كغ نمو"},
    {"key": "per_cycle", "label_fr": "Par cycle / campagne", "label_ar": "لكل دورة"},
    {"key": "fixed", "label_fr": "Valeur fixe", "label_ar": "قيمة ثابتة"},
]
PRODUCTION_CALCULATION_KEYS = {m["key"] for m in PRODUCTION_CALCULATION_METHODS}

ANIMAL_MODULE_CATALOG = [
    {"key": "genealogy", "label_fr": "Généalogie", "label_ar": "النسب", "icon": "tag", "default": False,
     "description_fr": "Pedigree, parents et consanguinité.", "description_ar": "النسب والآباء والأم."},
    {"key": "groups", "label_fr": "Groupes", "label_ar": "المجموعات", "icon": "pens", "default": False,
     "description_fr": "Partition manuelle ou par conditions définies par l’utilisateur.", "description_ar": "تقسيم يدوي أو بشروط."},
    {"key": "resting_place", "label_fr": "Lieux de repos", "label_ar": "أماكن الراحة", "icon": "pens", "default": False,
     "description_fr": "Étables, parcs, enclos et autres lieux de repos configurables.", "description_ar": "الإسطبلات والحظائر وأماكن الراحة."},
    {"key": "habitats", "label_fr": "Habitats", "label_ar": "الموائل", "icon": "pens", "default": False,
     "description_fr": "Gestion avancée des habitats (formes, capacités).", "description_ar": "إدارة متقدمة للموائل."},
    {"key": "growth", "label_fr": "Croissance", "label_ar": "النمو", "icon": "scale", "default": False,
     "description_fr": "Courbes de poids et objectifs de croissance.", "description_ar": "منحنيات الوزن وأهداف النمو."},
    {"key": "rations", "label_fr": "Rations", "label_ar": "الحصص", "icon": "ration", "default": False,
     "description_fr": "Calculateur de rations et besoins nutritionnels.", "description_ar": "حاسبة الحصص والاحتياجات."},
    {"key": "phase_rules", "label_fr": "Règles par phase", "label_ar": "قواعد المراحل", "icon": "calendar", "default": False,
     "description_fr": "Règles de santé, d’alimentation et de conduite par phase.", "description_ar": "قواعد الصحة والتغذية حسب المرحلة."},
    {"key": "tasks", "label_fr": "Tâches", "label_ar": "المهام", "icon": "tasks", "default": False,
     "description_fr": "Tâches et rappels propres à cet animal.", "description_ar": "المهام والتذكيرات."},
    {"key": "sheep_program", "label_fr": "Programme de reproduction", "label_ar": "برنامج التكاثر", "icon": "calendar", "default": False,
     "description_fr": "Programme de reproduction avancé (cycles, lots).", "description_ar": "برنامج تكاثر متقدم."},
]
ANIMAL_MODULE_KEYS = {m["key"] for m in ANIMAL_MODULE_CATALOG}
ANIMAL_MODULE_DEFAULT = {m["key"]: bool(m["default"]) for m in ANIMAL_MODULE_CATALOG}

SPECIES_TEMPLATES = [
    {
        "key": "standard",
        "label_fr": "Standard (vierge — 6 onglets)",
        "label_ar": "قياسي (فارغ — 6 تبويبات)",
        "description_fr": "Structure universelle épurée avec les 6 onglets standard sans modules ni productions imposés.",
        "description_ar": "بنية قياسية موحدة بستة تبويبات دون وحدات أو منتجات مفروضة.",
        "habitat_type": "pen",
        "default_shape": "rectangle",
        "unit_label": "têtes",
        "tracking_mode": "batch",
        "patch": {
            "modules": dict(ANIMAL_MODULE_DEFAULT),
            "production": {"enabled_types": [], "custom_types": []},
            "characteristics": {
                "activity_seasonal": False, "activity_season_months": [],
                "breeding_seasonal": False, "breeding_season_months": [],
                "production_seasonal": False, "production_season_months": [],
                "traits": [], "notes": "",
            },
        },
    },
    {
        "key": "dairy_cattle",
        "label_fr": "Bovins laitiers (programme complet)",
        "label_ar": "أبقار حلوب (برنامج كامل)",
        "description_fr": "Suivi individuel, lieux de repos, groupes, généalogie, croissance, rations et production laitière.",
        "description_ar": "متابعة فردية، أماكن المبيت، المجموعات، الأنساب، النمو، الحصص وإنتاج الحليب.",
        "habitat_type": "pen",
        "default_shape": "rectangle",
        "unit_label": "têtes",
        "tracking_mode": "individual",
        "patch": {
            "modules": {
                "genealogy": True, "groups": True, "resting_place": True,
                "habitats": True, "growth": True, "rations": True,
                "phase_rules": True, "tasks": True, "sheep_program": False,
            },
            "production": {"enabled_types": ["milk", "meat", "hides_leather", "organic_waste"]},
            "general_breeding": {
                "gestation_or_incubation_days": 282,
                "breeding_min_age_days": 450,
                "breeding_interval_days": 380,
                "weaning_or_brooding_days": 90,
                "avg_offspring_or_clutch": 1.0,
                "productive_cycle_days": 305,
            },
        },
    },
    {
        "key": "sheep_breeding",
        "label_fr": "Ovins / Caprins (reproduction & agnelage)",
        "label_ar": "أغنام / ماعز (التكاثر والولادة)",
        "description_fr": "Groupes, généalogie, croissance GMQ, lieux de repos, programme 3 mises-bas en 2 ans et poids vif.",
        "description_ar": "المجموعات، الأنساب، النمو اليومي، أماكن المبيت، برنامج 3 ولادات في سنتين والوزن الحي.",
        "habitat_type": "pen",
        "default_shape": "square",
        "unit_label": "têtes",
        "tracking_mode": "both",
        "patch": {
            "modules": {
                "genealogy": True, "groups": True, "resting_place": True,
                "habitats": True, "growth": True, "rations": True,
                "phase_rules": True, "tasks": True, "sheep_program": True,
            },
            "production": {"enabled_types": ["live_production", "meat", "fur", "milk", "hides_leather", "organic_waste"]},
            "general_breeding": {
                "gestation_or_incubation_days": 150,
                "breeding_min_age_days": 240,
                "breeding_interval_days": 243,
                "weaning_or_brooding_days": 75,
                "avg_offspring_or_clutch": 1.4,
                "productive_cycle_days": 243,
            },
            "characteristics": {
                "breeding_seasonal": True,
                "breeding_season_months": [3, 4, 5, 9, 10, 11],
                "traits": [
                    {"key": "rusticite", "label_fr": "Rusticité", "label_ar": "الصلابة", "value": "Élevée"},
                ],
            },
            "sheep_program": {
                "cycle_days": 243,
                "lots_count": 3,
                "stagger_days": 81,
                "flushing_days": 21,
                "lambing_offset_days": 152,
                "weaning_offset_days": 212,
            },
        },
    },
    {
        "key": "poultry_layers",
        "label_fr": "Volailles pondeuses (œufs)",
        "label_ar": "دواجن بياضة (البيض)",
        "description_fr": "Suivi en lots, poulaillers, ponte d’œufs et tâches sanitaires.",
        "description_ar": "متابعة بالدفعات، العنابر، إنتاج البيض والمهام الصحية.",
        "habitat_type": "coop",
        "default_shape": "rectangle",
        "unit_label": "volaille",
        "tracking_mode": "batch",
        "patch": {
            "modules": {
                "genealogy": False, "groups": True, "resting_place": False,
                "habitats": True, "growth": False, "rations": True,
                "phase_rules": True, "tasks": True, "sheep_program": False,
            },
            "production": {"enabled_types": ["eggs", "organic_waste", "meat"]},
            "general_breeding": {
                "gestation_or_incubation_days": 21,
                "breeding_min_age_days": 140,
                "breeding_interval_days": 365,
                "weaning_or_brooding_days": 28,
                "avg_offspring_or_clutch": 260.0,
                "productive_cycle_days": 365,
            },
            "feed_rations": {
                "daily_ration_per_head_kg": 0.12,
                "feeding_frequency_per_day": 2,
                "protein_target_pct": 18.0,
                "energy_target": 2750.0,
                "dry_matter_pct": 88.0,
                "water_liters_per_day": 0.25,
            },
        },
    },
    {
        "key": "poultry_meat",
        "label_fr": "Volailles de chair (croissance)",
        "label_ar": "دواجن التسمين (النمو)",
        "description_fr": "Suivi par bandes, pesées/croissance GMQ, poulaillers et abattage/vif.",
        "description_ar": "متابعة الدفعات، الأوزان والنمو، العنابر والإنتاج.",
        "habitat_type": "coop",
        "default_shape": "rectangle",
        "unit_label": "volaille",
        "tracking_mode": "batch",
        "patch": {
            "modules": {
                "genealogy": False, "groups": True, "resting_place": False,
                "habitats": True, "growth": True, "rations": True,
                "phase_rules": True, "tasks": True, "sheep_program": False,
            },
            "production": {"enabled_types": ["meat", "live_production", "organic_waste"]},
            "general_breeding": {
                "gestation_or_incubation_days": 21,
                "breeding_min_age_days": 150,
                "breeding_interval_days": 60,
                "weaning_or_brooding_days": 21,
                "avg_offspring_or_clutch": 12.0,
                "productive_cycle_days": 45,
            },
            "feed_rations": {
                "daily_ration_per_head_kg": 0.14,
                "feeding_frequency_per_day": 3,
                "protein_target_pct": 21.0,
                "energy_target": 3000.0,
                "dry_matter_pct": 88.0,
                "water_liters_per_day": 0.3,
            },
        },
    },
    {
        "key": "aquaculture",
        "label_fr": "Aquaculture / Bassins",
        "label_ar": "تربية الأسماك / الأحواض",
        "description_fr": "Bassins circulaires/rectangulaires, seuils pH/oxygène/température et suivi de biomasse.",
        "description_ar": "أحواض دائرية أو مستطيلة، عتبات الحموضة والأكسجين والحرارة ومتابعة الكتلة الحيوية.",
        "habitat_type": "pond",
        "default_shape": "circle_oval",
        "unit_label": "poissons",
        "tracking_mode": "batch",
        "patch": {
            "modules": {
                "genealogy": False, "groups": True, "resting_place": False,
                "habitats": True, "growth": True, "rations": True,
                "phase_rules": True, "tasks": True, "sheep_program": False,
            },
            "production": {"enabled_types": ["meat", "live_production"]},
            "alert_thresholds": {
                "temp_alert_min": 18.0, "temp_alert_max": 28.0,
                "mortality_alert_pct": 3.0, "low_feed_alert_days": 10,
                "withdrawal_alert_days": 7, "stocking_density_alert_pct": 85.0,
                "water_ph_min": 6.5, "water_ph_max": 8.5, "min_dissolved_oxygen": 5.0,
            },
            "feed_rations": {
                "daily_ration_per_head_kg": 0.03,
                "feeding_frequency_per_day": 3,
                "protein_target_pct": 32.0,
                "energy_target": 3200.0,
                "dry_matter_pct": 90.0,
                "water_liters_per_day": 0.0,
            },
        },
    },
    {
        "key": "apiculture",
        "label_fr": "Apiculture (ruches & miel)",
        "label_ar": "تربية النحل (خلايا وعسل)",
        "description_fr": "Ruchers, récolte saisonnière de miel et calendrier d’inspection.",
        "description_ar": "مناحل، جني العسل الموسمي وجدول الفحص.",
        "habitat_type": "pen",
        "default_shape": "square",
        "unit_label": "ruches",
        "tracking_mode": "batch",
        "patch": {
            "modules": {
                "genealogy": False, "groups": False, "resting_place": False,
                "habitats": True, "growth": False, "rations": False,
                "phase_rules": False, "tasks": True, "sheep_program": False,
            },
            "production": {"enabled_types": ["honey"]},
            "characteristics": {
                "activity_seasonal": True,
                "activity_season_months": [3, 4, 5, 6, 7, 8, 9, 10],
                "production_seasonal": True,
                "production_season_months": [5, 6, 7, 8, 9],
                "traits": [
                    {"key": "flore", "label_fr": "Floraison principale", "label_ar": "الإزهار الرئيسي", "value": "Printemps / Été"},
                ],
            },
        },
    },
]
SPECIES_TEMPLATE_KEYS = {t["key"] for t in SPECIES_TEMPLATES}

# First-start animal presets (Cows enabled=1 as removable first-start default)
PRESET_ANIMAL_TYPES = [
    {
        "code": "cows",
        "name": "Cows",
        "name_fr": "Vaches",
        "name_ar": "الأبقار",
        "icon": "cow",
        "is_preset": 1,
        "enabled": 1,
        "habitat_type": "pen",
        "default_shape": "rectangle",
        "unit_label": "têtes",
        "tracking_mode": "individual",
        "sort_order": 1,
    },
    {
        "code": "chicken",
        "name": "Chicken",
        "name_fr": "Poulets",
        "name_ar": "الدجاج",
        "icon": "chicken",
        "is_preset": 1,
        "enabled": 0,
        "habitat_type": "coop",
        "default_shape": "rectangle",
        "unit_label": "volaille",
        "tracking_mode": "batch",
        "sort_order": 2,
    },
    {
        "code": "sheep",
        "name": "Sheep",
        "name_fr": "Moutons",
        "name_ar": "الأغنام",
        "icon": "sheep",
        "is_preset": 1,
        "enabled": 0,
        "habitat_type": "pen",
        "default_shape": "square",
        "unit_label": "têtes",
        "tracking_mode": "both",
        "sort_order": 3,
    },
    {
        "code": "camels",
        "name": "Camels",
        "name_fr": "Chameaux",
        "name_ar": "الإبل",
        "icon": "camel",
        "is_preset": 1,
        "enabled": 0,
        "habitat_type": "corral",
        "default_shape": "l_shape",
        "unit_label": "têtes",
        "tracking_mode": "both",
        "sort_order": 4,
    },
    {
        "code": "turkey",
        "name": "Turkey",
        "name_fr": "Dindes",
        "name_ar": "الديك الرومي",
        "icon": "turkey",
        "is_preset": 1,
        "enabled": 0,
        "habitat_type": "coop",
        "default_shape": "rectangle",
        "unit_label": "volaille",
        "tracking_mode": "batch",
        "sort_order": 5,
    },
    {
        "code": "pigeons",
        "name": "Pigeons",
        "name_fr": "Pigeons",
        "name_ar": "الحمام",
        "icon": "pigeon",
        "is_preset": 1,
        "enabled": 0,
        "habitat_type": "loft",
        "default_shape": "square",
        "unit_label": "couples",
        "tracking_mode": "batch",
        "sort_order": 6,
    },
    {
        "code": "fish",
        "name": "Fish",
        "name_fr": "Poissons",
        "name_ar": "الأسماك",
        "icon": "fish",
        "is_preset": 1,
        "enabled": 0,
        "habitat_type": "pond",
        "default_shape": "circle_oval",
        "unit_label": "poissons",
        "tracking_mode": "batch",
        "sort_order": 7,
    },
]

DEFAULT_PRODUCTION_BY_SPECIES = {
    "cows": ["milk", "meat", "hides_leather", "organic_waste"],
    "chicken": ["eggs", "meat", "organic_waste"],
    "sheep": ["live_production", "meat", "fur", "milk", "hides_leather", "organic_waste"],
    "camels": ["milk", "meat", "fur", "hides_leather", "organic_waste"],
    "turkey": ["meat", "eggs", "organic_waste"],
    "pigeons": ["meat", "eggs", "organic_waste"],
    "fish": ["meat", "organic_waste"],
    "bee": ["honey"],
}

DEFAULT_BIOLOGY_FALLBACK = {
    "gestation_days": 120,
    "breeding_min_age_days": 180,
    "breeding_interval_days": 180,
    "weaning_days": 45,
    "avg_offspring": 2.0,
    "cycle_days": 180,
}

DEFAULT_BIOLOGY_BY_SPECIES = {
    "cows": {"gestation_days": 282, "breeding_min_age_days": 450, "breeding_interval_days": 380, "weaning_days": 90, "avg_offspring": 1.0, "cycle_days": 305},
    "chicken": {"gestation_days": 21, "breeding_min_age_days": 140, "breeding_interval_days": 365, "weaning_days": 28, "avg_offspring": 260.0, "cycle_days": 365},
    "sheep": {"gestation_days": 150, "breeding_min_age_days": 240, "breeding_interval_days": 240, "weaning_days": 75, "avg_offspring": 1.4, "cycle_days": 210},
    "camels": {"gestation_days": 390, "breeding_min_age_days": 1095, "breeding_interval_days": 730, "weaning_days": 180, "avg_offspring": 1.0, "cycle_days": 365},
    "turkey": {"gestation_days": 28, "breeding_min_age_days": 210, "breeding_interval_days": 365, "weaning_days": 35, "avg_offspring": 90.0, "cycle_days": 240},
    "pigeons": {"gestation_days": 18, "breeding_min_age_days": 150, "breeding_interval_days": 45, "weaning_days": 28, "avg_offspring": 12.0, "cycle_days": 45},
    "fish": {"gestation_days": 5, "breeding_min_age_days": 180, "breeding_interval_days": 90, "weaning_days": 30, "avg_offspring": 500.0, "cycle_days": 180},
}

BASE_MENU_ITEMS = [
    {"key": "overview", "tab": "dashboard", "tab_order": 10, "label_fr": "Tableau de bord", "label_ar": "لوحة القيادة", "icon": "paw", "visible": True, "order": 10, "locked": True},
    {"key": "habitats", "tab": "list", "tab_order": 20, "label_fr": "Liste", "label_ar": "القائمة", "icon": "tag", "visible": True, "order": 20},
    {"key": "nutrition", "tab": "food", "tab_order": 40, "label_fr": "Alimentation", "label_ar": "التغذية", "icon": "ration", "visible": True, "order": 30},
    {"key": "health", "tab": "health", "tab_order": 30, "label_fr": "Santé", "label_ar": "الصحة", "icon": "health", "visible": True, "order": 40},
    {"key": "tasks", "tab": "incomes_consumption", "tab_order": 50, "label_fr": "Revenus et consommation", "label_ar": "الإيرادات والاستهلاك", "icon": "finance", "visible": True, "order": 50},
    {"key": "settings", "tab": "settings", "tab_order": 900, "label_fr": "Paramètres", "label_ar": "الإعدادات", "icon": "settings", "visible": True, "order": 900, "locked": True},
]
BASE_MENU_KEYS = {item["key"] for item in BASE_MENU_ITEMS} | {"sheep_program"}

COW_SETTINGS_DEFAULTS = {
    "gest_H": 282, "gest_M": 288, "gest_F": 290, "gest_B A": 289,
    "default_gestation": 282,
    "dry_before_calving": 60,
    "dry_alert_days": 15,
    "calving_alert_before": 21,
    "calving_alert_after": 10,
    "ia_alert_days": 50,
    "dg_days": 44,
    "weaning_age": 90,
    "weaning_alert_days": 15,
    "lactation_days": 305,
    "kg_per_litre": 1.03,
    "milk_price": 0.0,
    "maint_ufl": 5.2, "maint_pdin": 375, "maint_pdie": 375, "maint_p": 30, "maint_ca": 40,
    "litre_ufl": 0.44, "litre_pdin": 48, "litre_pdie": 48, "litre_p": 1.7, "litre_ca": 3.5,
    "ration_group": 0,
    "ration_cb_min": 17,
    "dry_mandatory_vl14": 1,
    "vl14_min_inclusion_dm": 0.05,
    "over_coverage_pct": 105.0,
    "nursrie_max_age_days": 90,
    "phase1_max_days": 90,
    "phase2_max_days": 225,
    "phase3_max_days": 300,
    "ufl_dm_tolerance": 0.05,
}
RACES = ["H", "M", "F", "B A"]
IA_KEYS = [f"ia{i}" for i in range(1, 8)]

SHEEP_LOTS = {
    "dry": "Brebis taries",
    "nurs": "Brebis allaitantes",
    "flush": "Brebis à lutter (flushing)",
    "ram": "Béliers",
    "lamb": "Agneaux",
    "elamb": "Agnelles",
}

SHEEP_LAMB_MILESTONES = [
    (0, "Colostrum dans les 6 h + désinfection du cordon"),
    (30, "Vaccin entérotoxémie (dose 1)"),
    (60, "Rappel entérotoxémie + sevrage + antiparasitaire"),
    (90, "Vaccin clavelée et peste des petits ruminants (PPR)"),
]

SHEEP_CYCLE_TASKS = [
    (-21, "Antiparasitaire, vitamines et minéraux (flushing)"),
    (0, "Début de lutte : introduire les béliers (1 pour 25 brebis) après examen"),
    (124, "Rappel entérotoxémie (1 mois avant l'agnelage)"),
    (138, "Parage des onglons et contrôle de la mamelle"),
    (212, "Sevrage, tarissement, contrôle des dents et de la mamelle"),
]

SHEEP_LOTS_AR = {
    "dry": "نعجات جافة",
    "nurs": "نعجات مرضعة",
    "flush": "نعجات للتنشيط (flushing)",
    "ram": "كباش",
    "lamb": "حملان",
    "elamb": "نكواج",
}

SHEEP_LAMB_MILESTONES_AR = {
    0: "الكولستروم خلال 6 ساعات + تعقيم الحبل السري",
    30: "لقاح التسمم المعوي (الجرعة 1)",
    60: "تذكير التسمم المعوي + الفطام + مضاد الطفيليات",
    90: "لقاح الكلويبرا والطاعون (PPR)",
}

SHEEP_CYCLE_TASKS_AR = {
    -21: "مضاد الطفيليات والفيتامينات والمعادن (تنشيط)",
    0: "بدء التلقيح : إدخال الكباش (1 لكل 25 نعجة) بعد الفحص",
    124: "تذكير التسمم المعوي (شهر قبل الولادة)",
    138: "تقليم الحوافر وفحص الضرع",
    212: "الفطام والتجفيف وفحص الأسنان والضرع",
}


def default_sheep_program(today: date | None = None) -> dict:
    """Default sheep reproduction program (3 lambings in 2 years, staggered 81d)."""
    ref = today or date.today()
    first = ref.replace(day=1)
    next_month = first.replace(day=28) + timedelta(days=4)
    return {
        "cycle_days": 243,
        "lots_count": 3,
        "stagger_days": 81,
        "mating_start": next_month.replace(day=1).isoformat(),
        "flushing_days": 21,
        "lambing_offset_days": 152,
        "weaning_offset_days": 212,
        "ewe_count": 0,
        "kpis": {"exp": 0, "lam": 0, "born": 0, "wean": 0, "interval_days": 243},
        "refs": {
            "fertility_pct": 90,
            "prolificacy_pct": 150,
            "viability_pct": 92,
            "weaned_per_ewe_year": 1.5,
            "interval_days": 243,
        },
        "done_tasks": {},
    }


def get_animal_default_profile(code: str, animal_type: dict | None = None) -> dict:
    """Return animal-specific preset defaults for a given species code."""
    c = str(code or "").strip()
    at = animal_type or {}
    is_pond = c == "fish" or (at.get("habitat_type") == "pond")
    bio = DEFAULT_BIOLOGY_BY_SPECIES.get(c, DEFAULT_BIOLOGY_FALLBACK)
    enabled_prod = list(DEFAULT_PRODUCTION_BY_SPECIES.get(c, []))

    alert_thresholds = {
        "temp_alert_min": 18.0 if is_pond else 37.5,
        "temp_alert_max": 30.0 if is_pond else 39.5,
        "mortality_alert_pct": 3.0 if c in ("chicken", "turkey", "pigeons", "fish") else 2.0,
        "low_feed_alert_days": 10,
        "withdrawal_alert_days": 7,
        "stocking_density_alert_pct": 90.0,
        "water_ph_min": 6.5 if is_pond else None,
        "water_ph_max": 8.5 if is_pond else None,
        "min_dissolved_oxygen": 5.0 if is_pond else None,
    }

    feed_rations = {
        "daily_ration_per_head_kg": (
            0.12 if c in ("chicken", "pigeons")
            else (0.35 if c == "turkey" else (1.8 if c == "sheep" else 18.0))
        ),
        "feeding_frequency_per_day": 2,
        "protein_target_pct": 32.0 if is_pond else (18.0 if c in ("chicken", "turkey", "pigeons") else 15.0),
        "energy_target": 2800.0 if c in ("chicken", "turkey") else 0.85,
        "dry_matter_pct": 88.0 if c in ("chicken", "turkey", "pigeons", "fish") else 60.0,
        "water_liters_per_day": 0.0 if is_pond else (0.3 if c in ("chicken", "pigeons") else 6.0),
        "notes": "",
    }

    health_stages = [
        {
            "stage": "Phase 1 — Démarrage / Alevinage" if is_pond else "Phase 1 — Démarrage / Jeunes",
            "age_range_days": "0–30 j",
            "vaccine_or_protocol": "Contrôle quarantaine, vitamines & qualité eau" if is_pond else "Vaccination démarrage & anti-stress",
            "isolation_days": 14,
            "withdrawal_days": 7,
            "notes": "",
        },
        {
            "stage": "Phase 2 — Croissance",
            "age_range_days": "31–90 j",
            "vaccine_or_protocol": "Suivi croissance & prophylaxie antiparasitaire",
            "isolation_days": 10,
            "withdrawal_days": 10,
            "notes": "",
        },
        {
            "stage": "Phase 3 — Production / Adultes",
            "age_range_days": "91+ j",
            "vaccine_or_protocol": "Rappels vaccinaux & contrôle sanitaire périodique",
            "isolation_days": 14,
            "withdrawal_days": 14,
            "notes": "",
        },
    ]

    menu_overrides = {}
    if is_pond:
        menu_overrides["habitats"] = {
            "label_fr": "Bassins",
            "label_ar": "الأحواض",
            "icon": "pond",
        }

    return {
        "code": c,
        "biology": dict(bio),
        "enabled_production_types": enabled_prod,
        "alert_thresholds": alert_thresholds,
        "feed_rations": feed_rations,
        "health_stages": health_stages,
        "menu_overrides": menu_overrides,
        "cycle_program": default_sheep_program() if c == "sheep" else {},
    }
