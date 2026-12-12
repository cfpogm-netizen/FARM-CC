"""Tool declarations for the AI Harness (compatible OpenAI, Gemini & Claude)."""
from __future__ import annotations

from typing import Any


def harness_tool_definitions() -> list[dict[str, Any]]:
    """Tool declarations for the AI Harness (compatible OpenAI, Gemini & Claude)."""
    return [
        {
            "type": "function",
            "function": {
                "name": "get_farm_catalog",
                "description": "Liste les datasets de données de la ferme disponibles (catalogue, lecture seule).",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_farm_snapshot",
                "description": "Récapitulatif borné des datasets de la ferme (troupeau, lait, aliments, finances, santé).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "categories": {"type": "array", "items": {"type": "string"},
                                       "description": "Optionnel : limiter à certaines catégories."},
                        "per_dataset_limit": {"type": "integer", "description": "Lignes par dataset (défaut 8)."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_farm_datasets",
                "description": "Consulte des datasets précis de la ferme (tri/filtres plafonnés, lecture seule).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "requests": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "dataset_id": {"type": "string"},
                                    "limit": {"type": "integer"},
                                    "fields": {"type": "array", "items": {"type": "string"}},
                                    "sort": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "field": {"type": "string"},
                                                "dir": {"type": "string", "enum": ["asc", "desc"]},
                                            },
                                            "required": ["field"],
                                        },
                                    },
                                },
                                "required": ["dataset_id"],
                            },
                        },
                    },
                    "required": ["requests"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "office_list",
                "description": "Liste les notes Markdown (.md) de l'espace AI Office (asstant/ai_office/, y compris history_agent).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string",
                                     "description": "Optionnel : daily_briefings, accounting_notes, hardware_guides, analysis, technician_notes ou history_agent."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "office_read",
                "description": "Lit le contenu d'une note Markdown dans AI Office.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif (ex: accounting_notes/marge_mai.md)."},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "office_write",
                "description": "Crée ou met à jour une note Markdown (.md) dans AI Office (bilans, notes comptables, guides pilotes).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Nom ou chemin relatif .md (ex: accounting_notes/bilan.md)."},
                        "category": {"type": "string",
                                     "description": "Catégorie par défaut si aucun dossier précisé (daily_briefings, accounting_notes, hardware_guides, analysis, technician_notes)."},
                        "content": {"type": "string", "description": "Contenu Markdown complet."},
                        "append": {"type": "boolean", "description": "Ajouter à la fin au lieu d'écraser (défaut false)."},
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "hardware_probe",
                "description": "Inspecte en lecture seule les ports série/USB/HID détectés et paquets matériels Python installés.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_list",
                "description": "Liste tous les addons Lego installés dans Addons/ avec statut, permissions et erreurs éventuelles.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_list_templates",
                "description": "Liste les modèles de départ vides dans Addons/_templates/ : widgets animés (animated_widget), panneaux fonctionnels dynamiques (function_panel) et thèmes (dont glass).",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_scaffold",
                "description": "Crée un nouvel addon Lego (désactivé par défaut) dans Addons/<addon_id>/ à partir des modèles vides Addons/_templates/ (widget animé, panneau fonctionnel pour page existante, ou page autonome).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string", "description": "Identifiant snake_case (ex: balance_serial ou weather_widget)."},
                        "name": {"type": "string", "description": "Nom affiché en français."},
                        "name_ar": {"type": "string", "description": "Nom affiché en arabe."},
                        "description": {"type": "string", "description": "Description courte."},
                        "category": {"type": "string", "description": "calculator, driver, widget, panel, report ou tool."},
                        "slot": {"type": "string", "description": "Emplacement UI : nav (page), dashboard (widget), page:<route> (panneau dynamique dans une page existante : page:herd, page:milk, page:fodder, page:forage, page:finance, page:alerts, page:reports, page:settings), species, species_overview, species_tab."},
                        "template": {"type": "string", "enum": ["animated_widget", "function_panel", "page"],
                                     "description": "Modèle de départ : animated_widget (carte animée), function_panel (panneau dynamique dans page existante), ou page (nouvelle page autonome)."},
                        "theme": {"type": "string", "enum": ["glass", "forest", "surface"],
                                  "description": "Thème visuel unifié : glass (verre dépoli, défaut widget), forest (conifère foncé) ou surface (papier clair, défaut panneau)."},
                        "icon": {"type": "string", "description": "Icône SVG de l'app (dashboard, sun, milk, herd, tools, growth, tasks, drop, scale)."},
                        "scopes": {"type": "array", "items": {"type": "string"},
                                   "description": "Permissions : read_farm, read_serial, write_office."},
                    },
                    "required": ["addon_id", "name"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_read_file",
                "description": "Lit un fichier existant dans Addons/<addon_id>/ (ex: frontend/index.js, backend/handler.py, config.cfg) pour inspecter ou corriger un addon.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                        "path": {"type": "string", "description": "Chemin relatif dans l'addon (ex: frontend/index.js)."},
                    },
                    "required": ["addon_id", "path"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_write_file",
                "description": (
                    "Écrit un fichier dans Addons/<addon_id>/. IMPORTANT pour frontend/index.js : code exécuté dans "
                    "new Function('GT','AC','Bridge','I18N', code), NE JAMAIS utiliser import/export, toujours appeler "
                    "GT.addons.register(addon_id, { load, renderDashboard, renderPage }) et composer l'interface à partir "
                    "des blocs neutres GT.preload (panel, table, formFields, calcPanel, chartShell, kpiCard, widgetCard) "
                    "et de GT.addons.renderWidget(...) avec les polices de l'application (--display, --body)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                        "path": {"type": "string", "description": "Chemin relatif dans l'addon (ex: backend/handler.py, frontend/index.js)."},
                        "content": {"type": "string"},
                    },
                    "required": ["addon_id", "path", "content"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "set_build_mode",
                "description": "Active (building=true) ou désactive (building=false) l'écran de verrouillage flouté pendant que l'agent construit ou teste une extension/fonctionnalité. Active-le avant de construire un addon pour empêcher l'utilisateur d'interagir pendant l'écriture et les tests, puis désactive-le une fois terminé.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "building": {"type": "boolean", "description": "true pour afficher l'animation et verrouiller l'application, false pour rendre l'application normale."},
                        "addon_id": {"type": "string", "description": "Identifiant de l'addon en cours de construction (optionnel)."},
                        "summary": {"type": "string", "description": "Étape courte (ex: construction du widget, tests du code)."},
                    },
                    "required": ["building"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_verify",
                "description": "Vérifie la validité du manifeste config.cfg et la syntaxe Python/JSON/JS d'un addon dans Addons/<addon_id>/.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                    },
                    "required": ["addon_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_test",
                "description": "Exécute la suite de tests automatisés isolés sur Addons/<addon_id>/ (backend Python avec SDK/SQLite temporaire + frontend JS exécuté sous Node.js en FR et AR + CSS). Obligatoire avant addon_request_enable.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                    },
                    "required": ["addon_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_request_enable",
                "description": "Demande la confirmation de l'utilisateur pour activer un addon vérifié et testé dans Addons/<addon_id>/.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                        "summary": {"type": "string", "description": "Résumé clair pour l'utilisateur avant activation."},
                    },
                    "required": ["addon_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "agent_edit_history",
                "description": (
                    "Consulte l'historique détaillé des modifications de code effectuées par l'agent "
                    "(stocké dans asstant/ai_office/history_agent/) ainsi que le journal d'exécution du harness. "
                    "À utiliser lorsqu'un développeur demande l'historique des modifications."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string", "description": "Optionnel : filtrer sur un addon précis (ex: weather_widget)."},
                        "include_turns": {"type": "boolean", "description": "Inclure les tours d'exécution du harness (défaut true)."},
                        "limit": {"type": "integer", "description": "Nombre maximal de tours récents (défaut 10)."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "species_apply_template",
                "description": (
                    "Propose d'appliquer un modèle Lego prédéfini (standard, dairy_cattle, sheep_breeding, "
                    "poultry_layers, poultry_meat, aquaculture, apiculture) ou de cloner les réglages d'une "
                    "espèce existante sur une espèce cible (toujours soumis à approbation utilisateur)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "Code de l'espèce cible (ex: goats, chicken)."},
                        "template_key": {"type": "string", "description": "Clé du modèle (standard, dairy_cattle, sheep_breeding, poultry_layers, poultry_meat, aquaculture, apiculture)."},
                        "source_code": {"type": "string", "description": "Optionnel : code d'une espèce existante à cloner au lieu d'un modèle."},
                        "mode": {"type": "string", "enum": ["replace", "merge"], "description": "replace (remplace les réglages) ou merge (fusionne)."},
                        "summary": {"type": "string", "description": "Résumé clair de l'action pour l'approbation."},
                    },
                    "required": ["code"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "species_configure_settings",
                "description": (
                    "Propose une mise à jour validée de la configuration Lego d'une espèce "
                    "(characteristics, modules, general_breeding, alert_thresholds, production, "
                    "feed_rations, health_rules, menu_config). Toujours soumis à approbation."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "Code de l'espèce cible."},
                        "settings_patch": {
                            "type": "object",
                            "description": "Sections à mettre à jour (characteristics, modules, general_breeding, alert_thresholds, production, feed_rations, health_rules, menu_config).",
                        },
                        "summary": {"type": "string", "description": "Résumé clair de la modification pour l'approbation."},
                    },
                    "required": ["code", "settings_patch"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "species_manage_group",
                "description": (
                    "Propose de créer, modifier, supprimer ou réévaluer un groupe d'animaux "
                    "(manuel ou conditionnel par sexe, race, âge, poids, enclos, lot). Toujours soumis à approbation."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["create", "update", "delete", "evaluate"]},
                        "code": {"type": "string", "description": "Code de l'espèce."},
                        "group_id": {"type": "integer", "description": "ID du groupe (requis pour update/delete)."},
                        "name": {"type": "string", "description": "Nom du groupe."},
                        "description": {"type": "string", "description": "Description optionnelle."},
                        "criteria": {"type": "object", "description": "Critères conditionnels : sex, breed, min_age_days, max_age_days, min_weight_kg, max_weight_kg, pen_id, lot, status."},
                        "is_manual": {"type": "boolean", "description": "true pour affectation manuelle, false pour groupe conditionnel."},
                        "apply_assignments": {"type": "boolean", "description": "Pour evaluate : écrire le nom de groupe sur les animaux correspondants."},
                        "summary": {"type": "string", "description": "Résumé clair de l'opération pour l'approbation."},
                    },
                    "required": ["action", "code"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_lab_overview",
                "description": (
                    "Analyse complète des relevés de laboratoire et capteurs du sol (N, P, K, pH, EC, VWC %, "
                    "tension hydrique, température), diagnostic agronomique (besoins, cultures adaptées ou déconseillées) "
                    "et courbes historiques. Lecture seule."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "zone_code": {"type": "string", "description": "Optionnel : filtrer sur une zone/parcelle (ex: PLOT-1)."},
                        "date_from": {"type": "string", "description": "Date début YYYY-MM-DD (optionnel)."},
                        "date_to": {"type": "string", "description": "Date fin YYYY-MM-DD (optionnel)."},
                        "event_tag": {"type": "string", "description": "Tag événement optionnel (baseline, before, after, irrigation, fertilization, amendment)."},
                        "lang": {"type": "string", "enum": ["fr", "ar", "en"]},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_compare_periods",
                "description": (
                    "Compare deux analyses de sol (Avant vs Après une intervention, deux dates ou deux relevés) "
                    "pour tous les paramètres chimiques (N, P, K, pH, EC) et physiques (VWC, tension, température). Lecture seule."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "zone_code": {"type": "string", "description": "Zone ou parcelle (optionnel)."},
                        "before_id": {"type": "integer", "description": "ID du relevé Avant (optionnel)."},
                        "after_id": {"type": "integer", "description": "ID du relevé Après (optionnel)."},
                        "intervention_ref": {"type": "string", "description": "Référence d'intervention (optionnel)."},
                        "before_date": {"type": "string", "description": "Date Avant YYYY-MM-DD (optionnel)."},
                        "after_date": {"type": "string", "description": "Date Après YYYY-MM-DD (optionnel)."},
                        "lang": {"type": "string", "enum": ["fr", "ar", "en"]},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_generate_lab_report",
                "description": (
                    "Génère un rapport complet d'analyse de laboratoire du sol (éléments chimiques N/P/K/pH/EC, "
                    "physiques VWC/tension/température, aptitude culturale et comparaison Avant/Après) et "
                    "l'enregistre en fichier Markdown (.md) dans AI Office (analysis/)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "zone_code": {"type": "string", "description": "Zone ou parcelle (optionnel)."},
                        "before_id": {"type": "integer", "description": "ID du relevé Avant (optionnel)."},
                        "after_id": {"type": "integer", "description": "ID du relevé Après (optionnel)."},
                        "lang": {"type": "string", "enum": ["fr", "ar", "en"]},
                        "save_to_office": {"type": "boolean", "description": "Enregistrer dans AI Office (défaut true)."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_detect_material",
                "description": (
                    "Détecte les capteurs et passerelles sol connectés sur Wi-Fi, LoRa et Câble (USB/RS-485/Modbus), "
                    "avec l'état du pilote (installed/missing) et les métriques supportées."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "protocols": {
                            "type": "array",
                            "items": {"type": "string", "enum": ["wifi", "lora", "cable"]},
                            "description": "Protocoles à scanner (défaut tous : wifi, lora, cable).",
                        },
                        "probes": {"type": "object", "description": "Sondes/hôtes locaux optionnels à vérifier."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "download_driver_package",
                "description": (
                    "Télécharge un paquet ou archive pilote capteur dans le dossier downloads/ avec reprise automatique "
                    "par plage d'octets (HTTP Range: bytes=...), tentatives de reprise et vérification SHA-256."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "URL http(s) du paquet pilote (.zip, .tar.gz, .json, .py...)."},
                        "filename": {"type": "string", "description": "Nom de fichier cible optionnel dans downloads/."},
                        "expected_sha256": {"type": "string", "description": "Empreinte SHA-256 attendue (optionnelle)."},
                        "allow_private": {"type": "boolean", "description": "Autoriser les hôtes locaux/LAN privés (défaut false)."},
                    },
                    "required": ["url"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "install_driver_package",
                "description": (
                    "Valide un paquet téléchargé dans downloads/ (anti Zip-Slip), l'installe dans Addons/<addon_id>/, "
                    "exécute addon_verify + addon_test et met à jour le statut du capteur."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "package_filename": {"type": "string", "description": "Nom du fichier dans downloads/."},
                        "addon_id": {"type": "string", "description": "Identifiant addon cible (optionnel)."},
                        "sensor_id": {"type": "string", "description": "ID du capteur soil_sensors associé (optionnel)."},
                        "protocol": {"type": "string", "enum": ["wifi", "lora", "cable"]},
                        "zone_code": {"type": "string", "description": "Zone par défaut associée (ex: PLOT-1)."},
                    },
                    "required": ["package_filename"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_control_sensor",
                "description": (
                    "Pilote un capteur de sol enregistré depuis le serveur : déclencher une lecture (trigger_read), "
                    "régler l'intervalle (set_interval), calibrer (set_calibration), activer/désactiver, tester la connexion ou supprimer."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sensor_id": {"type": "string", "description": "Identifiant sensor_id ou id numérique du capteur."},
                        "action": {
                            "type": "string",
                            "enum": ["trigger_read", "poll", "set_interval", "set_calibration", "enable", "disable", "test_connection", "delete"],
                        },
                        "params": {"type": "object", "description": "Paramètres selon l'action (sampling_interval_sec, calibration, reading, zone_code)."},
                    },
                    "required": ["sensor_id", "action"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_manage_page_element",
                "description": (
                    "Ajoute, modifie, masque, réordonne ou supprime des éléments visuels persistants sur la page Analyses du sol "
                    "(kpi_card, trend_chart, compare_curve, table, calc_panel)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["add", "upsert", "update", "remove", "toggle", "reorder"]},
                        "element_key": {"type": "string", "description": "Clé unique stable de l'élément (ex: kpi_ec_salinite)."},
                        "element_type": {"type": "string", "enum": ["kpi_card", "trend_chart", "compare_curve", "table", "calc_panel"]},
                        "title": {"type": "string", "description": "Titre affiché sur la page."},
                        "title_ar": {"type": "string", "description": "Titre arabe optionnel."},
                        "subtitle": {"type": "string", "description": "Sous-titre explicatif optionnel."},
                        "sort_order": {"type": "integer", "description": "Ordre d'affichage (10, 20, ...)."},
                        "visible": {"type": "boolean"},
                        "config": {"type": "object", "description": "Configuration (metric_key, metrics, zone_code, formula, area_ha, columns, rows, color)."},
                        "order": {"type": "array", "items": {"type": "string"}, "description": "Liste ordonnée d'element_key pour reorder."},
                    },
                    "required": ["action"],
                    "additionalProperties": False,
                },
            },
        },
    ]
