"""Animal & livestock domain defaults, presets, templates, units, and rules."""
from __future__ import annotations

from datetime import date, timedelta

from backend.code_preload import resolve_groups_profile, resolve_list_profile

HABITAT_TYPES = ("pen", "pond", "coop", "loft", "corral")
HABITAT_SHAPES = ("rectangle", "square", "l_shape", "circle_oval")
POULTRY_SPECIES_CODES = ("chicken", "turkey", "pigeons")
POULTRY_HABITAT_TYPES = ("coop", "loft")
LIST_DISPLAY_MODES = ("number", "table", "groups")
LIST_DISPLAY_MODE_ALIASES = {
    "count": "number",
    "list": "table",
    "group": "groups",
    "grouped": "groups",
    "flock": "groups",
}
LIST_ORG_FLAG_KEY = "organization_enabled"
AGGREGATE_HEADCOUNT_ROW = {
    "tag_or_batch": "EFFECTIF",
    "name": "Effectif global",
    "sex": "Mixte",
    "status": "active",
}

POULTRY_PURPOSE_CATALOG = [
    {"key": "broilers", "label_fr": "Chair (viande)", "label_ar": "تسمين / لحم"},
    {"key": "layers", "label_fr": "Pondeuses (œufs)", "label_ar": "دجاج بياض (بيض)"},
    {"key": "breeders", "label_fr": "Reproducteurs", "label_ar": "أمهات التكاثر"},
    {"key": "dual_purpose", "label_fr": "Double fin (œufs & viande)", "label_ar": "ثنائي الغرض (بيض ولحم)"},
]
POULTRY_STAGE_CATALOG = [
    {"key": "chicks", "label_fr": "Poussins / Démarrage", "label_ar": "كتاكيت / انطلاق"},
    {"key": "pullets", "label_fr": "Poulettes / Pré-ponte", "label_ar": "فراخ / قبل الإنتاج"},
    {"key": "grow_out", "label_fr": "Croissance / Engraissement", "label_ar": "نمو / تسمين"},
    {"key": "production", "label_fr": "Production / Finition", "label_ar": "إنتاج / إنهاء"},
]
DEFAULT_SEX_CATALOG = [
    {"key": "Femelle", "label_fr": "Femelle", "label_ar": "أنثى"},
    {"key": "Mâle", "label_fr": "Mâle", "label_ar": "ذكر"},
    {"key": "Mixte", "label_fr": "Mixte", "label_ar": "مختلط"},
]
POULTRY_PURPOSE_CHOICES = tuple(x["key"] for x in POULTRY_PURPOSE_CATALOG) + ("mixed",)
POULTRY_STAGE_CHOICES = tuple(x["key"] for x in POULTRY_STAGE_CATALOG) + ("growers", "layers_finishers")

ANIMAL_GROUP_DIMENSIONS_CATALOG = [
    {"key": "purpose", "label_fr": "Type de production / Objectif", "label_ar": "الغرض الإنتاجي", "editable_options": True},
    {"key": "age_stage", "label_fr": "Âge / Stade de croissance", "label_ar": "العمر / مرحلة النمو", "editable_options": True},
    {"key": "sex", "label_fr": "Sexe", "label_ar": "الجنس", "editable_options": True},
    {"key": "housing", "label_fr": "Habitat / Lieu de repos", "label_ar": "المسكن / مكان الراحة", "editable_options": False},
    {"key": "batch_cycle", "label_fr": "Lot / Cycle de bande", "label_ar": "الدفعة / الدورة", "editable_options": False},
    {"key": "custom", "label_fr": "Critères personnalisés", "label_ar": "معايير مخصصة", "editable_options": True},
]

GENERIC_SCALE_PRESETS = [
    {
        "key": "small_simple",
        "label_fr": "Petit élevage (simple)",
        "label_ar": "تربية صغيرة (بسيطة)",
        "description_fr": "Un seul compteur ou liste simple sans groupes imposés.",
        "description_ar": "عداد بسيط أو قائمة مباشرة دون مجموعات معقدة.",
        "display_mode": "number",
        "grouping_mode": "none",
        "enabled_dimensions": [],
    },
    {
        "key": "medium_batches",
        "label_fr": "Élevage moyen (lots simples)",
        "label_ar": "تربية متوسطة (دفعات بسيطة)",
        "description_fr": "Groupes manuels simples sans règles automatiques.",
        "description_ar": "مجموعات يدوية بسيطة دون شروط تلقائية.",
        "display_mode": "groups",
        "grouping_mode": "unconditional",
        "enabled_dimensions": ["housing", "batch_cycle"],
    },
    {
        "key": "large_structured",
        "label_fr": "Élevage structuré (conditionnel)",
        "label_ar": "تربية مهيكلة (حسب المعايير)",
        "description_fr": "Partition par objectif, stade d’âge, sexe, habitat et cycle.",
        "description_ar": "تقسيم حسب الغرض، المرحلة العمرية، الجنس، المسكن والدورة.",
        "display_mode": "groups",
        "grouping_mode": "conditional",
        "enabled_dimensions": ["purpose", "age_stage", "sex", "housing", "batch_cycle"],
    },
]

POULTRY_SCALE_PRESETS = [
    {
        "key": "small_simple",
        "label_fr": "Basse-cour familiale (nombre)",
        "label_ar": "تربية منزلية (بالعدد)",
        "description_fr": "Suivi rapide par effectif global uniquement.",
        "description_ar": "متابعة سريعة للعدد الإجمالي فقط.",
        "display_mode": "number",
        "grouping_mode": "none",
        "enabled_dimensions": [],
    },
    {
        "key": "medium_batches",
        "label_fr": "Poulailler multi-bandes (simple)",
        "label_ar": "عنبر بدفعات بسيطة",
        "description_fr": "Bandes et poulaillers en groupes simples manuels.",
        "description_ar": "مجموعات بسيطة للدفعات والعنابر.",
        "display_mode": "groups",
        "grouping_mode": "unconditional",
        "enabled_dimensions": ["housing", "batch_cycle"],
    },
    {
        "key": "large_structured",
        "label_fr": "Élevage avicole structuré (conditionnel)",
        "label_ar": "تربية دواجن مهيكلة (بالمعايير)",
        "description_fr": "Séparation automatique par vocation, stade d’âge, sexe, poulailler et bande.",
        "description_ar": "تقسيم تلقائي حسب الغرض، العمر، الجنس، العنبر والدفعة.",
        "display_mode": "groups",
        "grouping_mode": "conditional",
        "enabled_dimensions": ["purpose", "age_stage", "sex", "housing", "batch_cycle"],
    },
]

DEFAULT_LIST_PROFILE_NEUTRAL = {
    "default_display_mode": "table",
    "use_tag_icon": True,
    "batch_unit": False,
    "show_organization_option": False,
    "suppress_individual_growth": False,
    "default_sex": "",
    "habitat_title": "Enclos",
    "habitat_singular": "Enclos",
    "add_habitat_label": "Enclos",
    "organization_toggle": {
        "label_fr": "Organisation avancée par lots (facultatif)",
        "description_fr": "Active le suivi structuré par lot/bande, objectif, stade et habitat.",
    },
    "divisions": {
        "purpose": [],
        "stage": [],
        "sex": DEFAULT_SEX_CATALOG,
    },
    "labels": {
        "list_title": "{name} — liste des sujets et lots",
        "org_list_title": "{name} — lots structurés",
        "groups_list_title": "{name} — groupes et lots",
        "overview_list_title": "Aperçu des sujets & lots récents",
        "org_overview_list_title": "Aperçu des lots / bandes récents",
        "tag_column": "Boucle / Lot",
        "org_tag_column": "Lot / Bande",
        "tag_field": "N° boucle / code lot",
        "name_field": "Nom / Désignation",
        "breed_column": "Race",
        "breed_field": "Race / Souche",
        "date_column": "Âge",
        "org_date_column": "Mise en place",
        "date_field": "Naissance / Entrée",
        "add_item": "Ajouter un sujet / lot",
        "org_add_item": "Nouveau lot / bande",
        "head_add_item": "Sujet / Lot",
        "empty_title": "Aucun sujet ou lot enregistré",
        "empty_text": "Ajustez les filtres ou ajoutez un sujet / lot.",
        "org_empty_title": "Aucun lot ou bande enregistré",
        "org_empty_text": "Ajustez les filtres ou ajoutez un lot / bande.",
        "purpose_column": "Type / Objectif",
        "stage_column": "Stade / Âge",
        "batch_cycle_column": "Lot / Cycle",
        "purpose_filter_all": "Tous types",
        "stage_filter_all": "Tous stades",
        "purpose_field": "Type de production / Objectif",
        "stage_field": "Âge / Stade",
        "batch_cycle_field": "Code bande / Cycle",
        "org_toast": "Option d’organisation enregistrée.",
    },
}

DEFAULT_GROUPS_PROFILE_NEUTRAL = {
    "default_groups_config": {
        "grouping_mode": "none",
        "enabled_dimensions": [],
        "custom_dimensions": [],
        "dimension_options": {
            "purpose": [],
            "age_stage": [],
            "sex": DEFAULT_SEX_CATALOG,
        },
        "scale_preset": "",
    },
    "dimension_catalog": ANIMAL_GROUP_DIMENSIONS_CATALOG,
    "scale_presets": GENERIC_SCALE_PRESETS,
    "labels": {
        "section_title": "Organisation en groupes (facultatif)",
        "none_label": "Aucun groupement (liste ou nombre simple)",
        "unconditional_label": "Groupes simples (manuels / non conditionnels)",
        "conditional_label": "Groupes conditionnels (selon critères)",
    },
}

_POULTRY_BASE_PROFILE = {
    "default_display_mode": "number",
    "batch_unit": True,
    "show_organization_option": True,
    "suppress_individual_growth": True,
    "default_sex": "Mixte",
    "organization_toggle": {
        "label_fr": "Organisation avicole avancée (facultatif)",
        "description_fr": "Active le suivi facultatif par lot/bande, type de production (chair, pondeuses, reproducteurs), stade d’âge et poulailler.",
    },
    "divisions": {
        "purpose": POULTRY_PURPOSE_CATALOG,
        "stage": POULTRY_STAGE_CATALOG,
        "sex": DEFAULT_SEX_CATALOG,
    },
    "labels": {
        "org_list_title": "{name} — lots et bandes avicoles",
        "groups_list_title": "{name} — bandes et groupes avicoles",
        "tag_column": "Lot / Bande",
        "tag_field": "Code du lot / bande",
        "name_field": "Nom du lot / bande",
        "breed_column": "Souche / Race",
        "breed_field": "Souche / Race",
        "date_field": "Date de mise en place",
        "org_toast": "Option d’organisation avicole enregistrée.",
    },
}

_POULTRY_GROUPS_PROFILE = {
    "default_groups_config": {
        "grouping_mode": "none",
        "enabled_dimensions": ["purpose", "age_stage", "housing", "batch_cycle"],
        "custom_dimensions": [],
        "dimension_options": {
            "purpose": POULTRY_PURPOSE_CATALOG,
            "age_stage": POULTRY_STAGE_CATALOG,
            "sex": DEFAULT_SEX_CATALOG,
        },
        "scale_preset": "small_simple",
    },
    "dimension_catalog": ANIMAL_GROUP_DIMENSIONS_CATALOG,
    "scale_presets": POULTRY_SCALE_PRESETS,
}

DEFAULT_GROUPS_PROFILES_BY_HABITAT = {
    "coop": _POULTRY_GROUPS_PROFILE,
    "loft": _POULTRY_GROUPS_PROFILE,
}

DEFAULT_GROUPS_PROFILES_BY_SPECIES = {
    "chicken": _POULTRY_GROUPS_PROFILE,
    "turkey": _POULTRY_GROUPS_PROFILE,
    "pigeons": _POULTRY_GROUPS_PROFILE,
}

DEFAULT_LIST_PROFILES_BY_HABITAT = {
    "pond": {
        "habitat_title": "Bassins",
        "habitat_singular": "Bassin",
        "add_habitat_label": "Bassin",
    },
    "coop": {
        **_POULTRY_BASE_PROFILE,
        "habitat_title": "Poulaillers",
        "habitat_singular": "Poulailler",
        "add_habitat_label": "Poulailler",
    },
    "loft": {
        **_POULTRY_BASE_PROFILE,
        "habitat_title": "Colombiers",
        "habitat_singular": "Colombier",
        "add_habitat_label": "Colombier",
    },
    "corral": {
        "habitat_title": "Enclos",
        "habitat_singular": "Enclos",
        "add_habitat_label": "Enclos",
    },
}

DEFAULT_LIST_PROFILES_BY_SPECIES = {
    "chicken": {
        **_POULTRY_BASE_PROFILE,
        "habitat_title": "Poulaillers",
        "habitat_singular": "Poulailler",
        "add_habitat_label": "Poulailler",
    },
    "turkey": {
        **_POULTRY_BASE_PROFILE,
        "habitat_title": "Poulaillers",
        "habitat_singular": "Poulailler",
        "add_habitat_label": "Poulailler",
    },
    "pigeons": {
        **_POULTRY_BASE_PROFILE,
        "habitat_title": "Colombiers",
        "habitat_singular": "Colombier",
        "add_habitat_label": "Colombier",
    },
    "fish": {
        "habitat_title": "Bassins",
        "habitat_singular": "Bassin",
        "add_habitat_label": "Bassin",
    },
    "sheep": {
        "use_tag_icon": True,
        "labels": {
            "tag_column": "Numéro",
            "list_title": "{name} — liste des sujets",
        },
    },
}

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
    {"key": "groups", "label_fr": "Groupes & lieux de repos", "label_ar": "المجموعات وأماكن الراحة", "icon": "pens", "default": False,
     "description_fr": "Groupes manuels ou conditionnels, habitats, étables, parcs et lieux de repos.",
     "description_ar": "مجموعات يدوية أو شرطية والموائل والإسطبلات والحظائر وأماكن الراحة."},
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
_LEGACY_MODULE_KEYS = {"habitats"}
ANIMAL_MODULE_KEYS = {m["key"] for m in ANIMAL_MODULE_CATALOG} | _LEGACY_MODULE_KEYS
ANIMAL_MODULE_DEFAULT = {k: False for k in ANIMAL_MODULE_KEYS}
for _m in ANIMAL_MODULE_CATALOG:
    ANIMAL_MODULE_DEFAULT[_m["key"]] = bool(_m["default"])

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
                "genealogy": True, "groups": True,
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
                "genealogy": True, "groups": True,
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
            "list_config": {"display_mode": "number", "organization_enabled": False},
            "groups_config": {
                "grouping_mode": "none",
                "enabled_dimensions": ["purpose", "age_stage", "housing", "batch_cycle"],
                "dimension_options": {
                    "purpose": POULTRY_PURPOSE_CATALOG,
                    "age_stage": POULTRY_STAGE_CATALOG,
                    "sex": DEFAULT_SEX_CATALOG,
                },
                "scale_preset": "small_simple",
            },
            "modules": {
                "genealogy": False, "groups": True,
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
            "list_config": {"display_mode": "number", "organization_enabled": False},
            "groups_config": {
                "grouping_mode": "none",
                "enabled_dimensions": ["purpose", "age_stage", "housing", "batch_cycle"],
                "dimension_options": {
                    "purpose": POULTRY_PURPOSE_CATALOG,
                    "age_stage": POULTRY_STAGE_CATALOG,
                    "sex": DEFAULT_SEX_CATALOG,
                },
                "scale_preset": "small_simple",
            },
            "modules": {
                "genealogy": False, "groups": True,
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
                "genealogy": False, "groups": True,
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
                "genealogy": False, "groups": False,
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


def get_animal_groups_profile(
    code: str,
    animal_type: dict | None = None,
    groups_config: dict | None = None,
    list_config: dict | None = None,
) -> dict:
    """Resolve group dimensions, scale presets, and editable options for an animal type."""
    profile = resolve_groups_profile(
        code,
        animal_type,
        groups_config,
        profiles_by_code=DEFAULT_GROUPS_PROFILES_BY_SPECIES,
        profiles_by_habitat=DEFAULT_GROUPS_PROFILES_BY_HABITAT,
        default_profile=DEFAULT_GROUPS_PROFILE_NEUTRAL,
    )
    lc = dict(list_config or {})
    profile["display_mode"] = str(lc.get("display_mode") or "table")
    return profile


def get_animal_list_profile(
    code: str,
    animal_type: dict | None = None,
    list_config: dict | None = None,
    groups_config: dict | None = None,
) -> dict:
    """Resolve species/habitat UI metadata and optional division catalogs from default_values."""
    return resolve_list_profile(
        code,
        animal_type,
        list_config,
        profiles_by_code=DEFAULT_LIST_PROFILES_BY_SPECIES,
        profiles_by_habitat=DEFAULT_LIST_PROFILES_BY_HABITAT,
        default_profile=DEFAULT_LIST_PROFILE_NEUTRAL,
        org_flag_key=LIST_ORG_FLAG_KEY,
        groups_config=groups_config,
    )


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
        "insemination_max_attempts": INSEMINATION_MAX_ATTEMPTS,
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

    groups_profile = get_animal_groups_profile(c, at)
    default_gc = dict(groups_profile.get("default_groups_config") or {})
    list_profile = get_animal_list_profile(c, at, groups_config=default_gc)
    return {
        "code": c,
        "biology": dict(bio),
        "enabled_production_types": enabled_prod,
        "alert_thresholds": alert_thresholds,
        "feed_rations": feed_rations,
        "health_stages": health_stages,
        "menu_overrides": menu_overrides,
        "list_config": {
            "display_mode": list_profile["default_display_mode"],
            LIST_ORG_FLAG_KEY: False,
        },
        "list_meta": list_profile,
        "groups_config": default_gc,
        "groups_meta": groups_profile,
        "cycle_program": default_sheep_program() if c == "sheep" else {},
    }


INSEMINATION_MAX_ATTEMPTS = 4

STRAW_TYPE_CATALOG = (
    {"key": "standard", "label_fr": "Standard", "label_ar": "عادية"},
    {"key": "sexed", "label_fr": "Sélectionnée par sexe", "label_ar": "محددة الجنس"},
)
STRAW_TYPE_KEYS = ("standard", "sexed")

FEMALE_SEX_VALUES = ("femelle", "f", "female", "أنثى", "انثى", "brebis", "chamelle", "chèvre", "jument", "vache", "génisse")
MALE_SEX_VALUES = ("mâle", "male", "m", "ذكر", "bélier", "belier", "bouc", "étalon", "etalon", "taureau")

INSEMINATION_ALERT_MESSAGES = {
    "title_fr": "ALERTE 4+ INSÉMINATIONS",
    "title_ar": "تنبيه: 4+ تلقيحات دون حمل",
    "body_fr": "Cette femelle n’est pas gestante après {n} inséminations. Elle doit être examinée par le vétérinaire ou la paillette (semence) doit être changée.",
    "body_ar": "لم يحدث حمل لهذه الأنثى بعد {n} تلقيحات. يجب عرض الحيوان على الطبيب البيطري أو تغيير القشة.",
}


def is_female_sex(value: str | None) -> bool:
    """Return True when the supplied sex label denotes a female animal."""
    s = str(value or "").strip().lower()
    if not s:
        return False
    return s in FEMALE_SEX_VALUES


def is_male_sex(value: str | None) -> bool:
    """Return True when the supplied sex label explicitly denotes a male animal."""
    s = str(value or "").strip().lower()
    if not s:
        return False
    return s in MALE_SEX_VALUES

