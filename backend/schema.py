"""Schémas de formulaires pour l'interface web (aucun import Qt).

Ce module ne contient AUCUNE règle métier nouvelle : il décrit seulement les
colonnes éditables de chaque table, les libellés (identiques à l'interface
classique), les listes de choix et la conversion des saisies. Toutes les
écritures passent ensuite par ``DB.insert`` / ``DB.update`` / ``DB.delete``
(audit, annulation et synchronisation des événements historiques).

Utilisé par ``backend.api`` pour exposer un CRUD générique et sûr : ni le nom des
tables, ni les colonnes, ni le SQL ne viennent du JavaScript.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any

from backend.core import logic as L

# --------------------------------------------------------------------- choix
RACES = list(getattr(L, "RACES", ["H", "M", "F", "B A", "Autre"]))

COST_CATEGORIES = {
    "feed": "Alimentation", "vet": "Vétérinaire", "labor": "Main-d'œuvre",
    "energy": "Énergie", "bedding": "Litière", "seeds": "Semences",
    "inputs": "Intrants agricoles", "maintenance": "Maintenance & équipement",
    "milk_sale": "Vente de lait", "meat_sale": "Vente de viande",
    "animal_sale": "Vente d'animaux vivants", "fertilizer_sale": "Vente d'engrais organique",
    "crop_sale": "Vente de culture", "custom": "Coût personnalisé", "other": "Autre",
}
PAYMENT_STATUS_CHOICES = {
    "paid": "Payé",
    "pending": "En attente",
    "unpaid": "Non payé",
    "partial": "Partiel",
}
RECURRENCE_INTERVAL_CHOICES = {
    "monthly": "Mensuel",
    "quarterly": "Trimestriel",
    "annual": "Annuel",
    "weekly": "Hebdomadaire",
}
TRANSACTION_CATEGORIES = [
    "Aliment", "Vétérinaire", "Insémination", "Main-d'œuvre",
    "Vente de lait", "Viande & Animaux vivants", "Engrais organique", "Vente de culture", "Autre",
]
ANIMAL_KINDS = {"cow": "Vache", "heifer": "Génisse", "calf": "Veau", "herd": "Troupeau"}
TASK_DONE = {0: "À faire", 1: "Terminée"}

PEN_STATUSES = {"available": "Disponible", "maintenance": "Maintenance", "closed": "Fermé"}
PEN_CATEGORIES = {
    "": "—", "C1": "Veaux (0–3 mois) — NURSRIE", "C2": "Génisses 1 (3–6 mois)",
    "C3": "Génisses 2 (6–9 mois)", "C4": "Génisses (9–12 mois)",
    "C5": "Génisses ≥ 12 mois", "C6": "Génisses gestantes", "COW": "Vaches laitières",
}
FEED_CATEGORY_CHOICES = {
    "": "—", "concentrate": "Concentré", "hay": "Foin", "forage": "Fourrage / reste",
}
#: Période (phase de lactation) d'un groupe de rationnement. Les valeurs sont
#: celles déjà utilisées par ``services.nutrition`` (aucun nouvel état) ; les
#: bornes en jours affichées à côté viennent des règles de phase configurables.
PHYSIO_STATES = {
    "early_lactation": "Phase 1 — début de lactation",
    "mid_lactation": "Phase 2 — milieu de lactation",
    "late_lactation": "Phase 3 — fin de lactation",
    "dry_period": "Phase 4 — tarissement",
}
ALERT_SEVERITIES = {"info": "Information", "warning": "Avertissement", "critical": "Critique"}
ALERT_STATUSES = {"open": "Ouverte", "done": "Terminée", "dismissed": "Ignorée"}

SEX_CHOICES = {"": "—", "Femelle": "Femelle", "Mâle": "Mâle"}
TX_TYPE_CHOICES = {"expense": "Dépense", "income": "Recette"}
SCOPE_CHOICES = {"species": "Espèce animale", "crop": "Culture végétale", "overhead": "Frais généraux"}
HABITAT_TYPE_CHOICES = {"pen": "Enclos", "coop": "Poulailler", "loft": "Pigeonnier", "corral": "Parc / Corral", "pond": "Bassin (Poissons)"}
HABITAT_SHAPE_CHOICES = {"rectangle": "Rectangle", "square": "Carré", "l_shape": "Forme en L", "circle_oval": "Cercle / Ovale"}
WAREHOUSE_CATEGORY_CHOICES = {
    "harvested_crop": "Récolte / Culture",
    "feed": "Aliment",
    "supplement": "Supplément",
    "medicine": "Médicament / Véto",
    "equipment": "Équipement",
    "other": "Autre",
}


# ------------------------------------------------------------------- fabriques
def _f(key: str, label: str, kind: str = "text", **extra) -> dict:
    field = {"key": key, "label": label, "type": kind}
    field.update({k: v for k, v in extra.items() if v is not None})
    return field


def _choices(mapping_or_list) -> list[dict]:
    if isinstance(mapping_or_list, dict):
        return [{"value": str(value), "label": str(label)} for value, label in mapping_or_list.items()]
    out = []
    for item in mapping_or_list:
        if isinstance(item, (tuple, list)) and len(item) == 2:
            value, label = item
        else:
            value = label = item
        out.append({"value": str(value), "label": str(label)})
    return out


def _animal(label="Animal", kinds=None, required=True) -> dict:
    return _f("animal", label, "animal", required=required,
              kinds=kinds or ["cow", "heifer", "calf"])


# --------------------------------------------------------------------- specs
SPECS: dict[str, dict] = {
    "costs": {
        "table": "costs", "noun": "coût", "order": "date DESC, id DESC",
        "intro": "Dépenses et coûts de production : alimentation, vétérinaire, main-d'œuvre, énergie, litière.",
        "fields": [
            _f("title", "Libellé / Titre"),
            _f("date", "Date", "date", required=True, default="today"),
            _f("category", "Catégorie", "choice", required=True, choices=_choices(COST_CATEGORIES), default="other"),
            _f("subcategory", "Sous-catégorie (solaire, carburant, semences…)"),
            _f("custom_category", "Catégorie personnalisée"),
            _f("amount", "Montant (DA)", "float", required=True, min=0),
            _f("tx_type", "Nature", "choice", choices=_choices(TX_TYPE_CHOICES), default="expense"),
            _f("scope", "Périmètre", "choice", choices=_choices(SCOPE_CHOICES), default="species"),
            _f("animal_type_code", "Espèce (code)", default="cows"),
            _f("crop_type_code", "Culture (code)"),
            _f("animal_group_code", "Groupe / catégorie / parc"),
            _f("payment_status", "Statut de paiement", "choice", choices=_choices(PAYMENT_STATUS_CHOICES), default="paid"),
            _f("amount_paid", "Montant payé (DA)", "float", min=0),
            _f("due_date", "Échéance", "date"),
            _f("is_recurring", "Coût mensuel / récurrent", "bool", default=0),
            _f("recurrence_interval", "Fréquence", "choice", choices=_choices(RECURRENCE_INTERVAL_CHOICES), default="monthly"),
            _f("notes", "Notes", "textarea"),
        ],
        "columns": [
            {"key": "date", "label": "Date", "type": "date"},
            {"key": "title", "label": "Libellé"},
            {"key": "category_label", "label": "Catégorie"},
            {"key": "scope", "label": "Périmètre"},
            {"key": "amount", "label": "Montant (DA)", "type": "num"},
            {"key": "payment_status_label", "label": "Paiement"},
            {"key": "due_date", "label": "Échéance", "type": "date"},
            {"key": "notes", "label": "Notes"},
        ],
    },
    "feeds": {
        "table": "feeds", "noun": "aliment", "order": "name",
        "intro": "Valeurs analytiques des aliments disponibles et quantités distribuées.",
        "fields": [
            _f("name", "Aliment", required=True),
            _f("category", "Catégorie de rationnement", "choice",
               choices=_choices(FEED_CATEGORY_CHOICES), default=""),
            _f("ms", "% MS", "float", min=0, max=100),
            _f("uel", "UEL", "float"), _f("ufl", "UFL", "float"),
            _f("pdin", "PDIN", "float"), _f("pdie", "PDIE", "float"),
            _f("p", "P", "float"), _f("ca", "Ca", "float"), _f("cb", "CB", "float"),
            _f("price", "Prix / kg brut", "float", min=0),
            _f("qty", "Quantité brute (kg)", "float", min=0),
            _f("max_qty", "Quantité max / vache / jour (kg brut)", "float", min=0),
            _f("analysis_date", "Analyse du", "date"),
        ],
        "columns": [
            {"key": "name", "label": "Aliment"},
            {"key": "ms", "label": "% MS", "type": "num"},
            {"key": "ufl", "label": "UFL", "type": "num"},
            {"key": "pdin", "label": "PDIN", "type": "num"},
            {"key": "pdie", "label": "PDIE", "type": "num"},
            {"key": "price", "label": "Prix / kg", "type": "num"},
            {"key": "qty", "label": "Quantité (kg)", "type": "num"},
            {"key": "max_qty", "label": "Max / j (kg)", "type": "num"},
            {"key": "ms_kg", "label": "kg MS", "type": "num"},
            {"key": "cost", "label": "Coût", "type": "num"},
        ],
    },
    "cow_groups": {
        "table": "cow_groups", "noun": "groupe", "order": "name",
        "intro": "Groupes de vaches utilisés pour le calcul des besoins et des rations.",
        "fields": [
            _f("name", "Nom", required=True),
            _f("physio_state", "Période (phase de lactation)", "choice", required=True,
               choices=_choices(PHYSIO_STATES), default="early_lactation",
               hint="La période fixe les contraintes de rationnement du groupe."),
            _f("weight", "Poids (kg)", "float", min=250, max=900),
            _f("milk_target", "Lait visé (L/j)", "float", min=0, max=80),
            _f("intake_min", "Ingestion min (kg MS/j)", "float", min=5, max=35),
            _f("intake_max", "Ingestion max (kg MS/j)", "float", min=5, max=35),
            _f("phase_override", "Règle de phase (facultatif)", "int", min=1, max=99,
               hint="Vide = automatique d'après la période. Permet d'appliquer une règle de phase personnalisée (5 et plus) définie dans Paramètres → Règles de ration par phase."),
        ],
        "columns": [
            {"key": "name", "label": "Nom"},
            {"key": "physio_state_label", "label": "Période"},
            {"key": "phase_days", "label": "Jours (période)"},
            {"key": "weight", "label": "Poids (kg)", "type": "num"},
            {"key": "milk_target", "label": "Lait visé (L/j)", "type": "num"},
            {"key": "intake_range", "label": "Ingestion (kg MS/j)"},
        ],
    },
    "health_campaigns": {
        "table": "health_campaigns", "noun": "campagne", "order": "campaign_date DESC, id DESC",
        "intro": "Calendrier des campagnes sanitaires : vaccination officielle, dépistage, autre.",
        "fields": [
            _f("title", "Nom de la campagne", required=True),
            _f("campaign_type", "Type", "choice", required=True, default="Vaccination officielle",
               choices=[{"value": "Vaccination officielle", "label": "Vaccination officielle"},
                        {"value": "Dépistage", "label": "Dépistage"},
                        {"value": "Autre", "label": "Autre"}]),
            _f("campaign_date", "Date", "date", required=True, default="today"),
            _f("details", "Détails", "textarea"),
        ],
        "columns": [
            {"key": "campaign_date", "label": "Date", "type": "date"},
            {"key": "campaign_type", "label": "Type"},
            {"key": "title", "label": "Campagne"},
            {"key": "details", "label": "Détails"},
        ],
    },
    "pens": {
        "table": "pens", "noun": "parc", "order": "code",
        "intro": "Parcs, enclos et bassins : capacité, forme, dimensions et occupation.",
        "fields": [
            _f("code", "Code", required=True),
            _f("name", "Nom"),
            _f("category_code", "Catégorie", "choice", choices=_choices(PEN_CATEGORIES)),
            _f("capacity", "Capacité", "int", min=0),
            _f("status", "Statut", "choice", choices=_choices(PEN_STATUSES), default="available"),
            _f("shape", "Forme", "choice", choices=_choices(HABITAT_SHAPE_CHOICES), default="rectangle"),
            _f("habitat_type", "Type d'habitat", "choice", choices=_choices(HABITAT_TYPE_CHOICES), default="pen"),
            _f("length_m", "Longueur (m)", "float", min=0),
            _f("width_m", "Largeur (m)", "float", min=0),
            _f("notes", "Notes", "textarea"),
        ],
        "columns": [
            {"key": "code", "label": "Code"},
            {"key": "name", "label": "Nom"},
            {"key": "category_code", "label": "Catégorie"},
            {"key": "shape", "label": "Forme"},
            {"key": "capacity", "label": "Capacité", "type": "num"},
            {"key": "occupied", "label": "Effectif", "type": "num"},
            {"key": "occupancy", "label": "Occupation"},
            {"key": "status_label", "label": "Statut"},
        ],
    },
    "alerts": {
        "table": "alerts", "noun": "alerte", "order": "status, severity, due_date, id",
        "intro": "Alertes persistées, filtrables par gravité, statut et type.",
        "fields": [
            _f("type", "Type", required=True),
            _f("severity", "Gravité", "choice", choices=_choices(ALERT_SEVERITIES), default="info"),
            _f("status", "Statut", "choice", choices=_choices(ALERT_STATUSES), default="open"),
            _f("due_date", "Échéance", "date"),
            _f("animal_id", "Animal (fiche unifiée)", "int", min=0),
            _f("message_ar", "Message", "textarea", required=True),
        ],
        "columns": [
            {"key": "type", "label": "Type"},
            {"key": "severity_label", "label": "Gravité"},
            {"key": "status_label", "label": "Statut"},
            {"key": "due_date", "label": "Échéance", "type": "date"},
            {"key": "animal_number", "label": "Animal"},
            {"key": "pen_code", "label": "Parc"},
            {"key": "message_ar", "label": "Message"},
            {"key": "created_at", "label": "Créée le"},
        ],
    },
    "weights": {
        "table": "weights", "noun": "pesée", "order": "day DESC, id DESC",
        "intro": "Pesées individuelles. Le GMQ et la courbe de croissance en découlent.",
        "fields": [
            _animal("Animal", ["cow", "heifer", "calf"]),
            _f("day", "Date", "date", required=True, default="today"),
            _f("weight", "Poids (kg)", "float", required=True, min=1, max=1500),
            _f("details", "Détails", "textarea"),
        ],
        "columns": [
            {"key": "day", "label": "Date", "type": "date"},
            {"key": "animal_number", "label": "Animal"},
            {"key": "animal_kind", "label": "Type"},
            {"key": "weight", "label": "Poids (kg)", "type": "num"},
            {"key": "details", "label": "Détails"},
        ],
    },
    "care_tasks": {
        "table": "care_tasks", "noun": "tâche", "order": "due_date, id",
        "intro": "Rappels de soins et échéances proches.",
        "fields": [
            _animal("Animal", ["cow", "heifer", "calf", "herd", "*"]),
            _f("title", "Tâche", required=True, placeholder="Parage, contrôle, traitement…"),
            _f("due_date", "Échéance", "date", required=True, default="today"),
            _f("details", "Détails", "textarea"),
            _f("completed", "Terminée", "bool", default=0),
        ],
        "columns": [
            {"key": "due_date", "label": "Échéance", "type": "date"},
            {"key": "animal_number", "label": "Animal"},
            {"key": "title", "label": "Tâche"},
            {"key": "details", "label": "Détails"},
            {"key": "done_label", "label": "Statut"},
        ],
    },
    "effectif_monthly": {
        "table": "effectif_monthly", "noun": "effectif", "order": "month DESC, category",
        "intro": "Effectif mensuel par catégorie (instantané du début de mois).",
        "fields": [
            _f("month", "Mois (AAAA-MM)", "month", required=True),
            _f("category", "Catégorie", "choice", required=True, choices=_choices({k: v for k, v in PEN_CATEGORIES.items() if k})),
            _f("head_count", "Effectif", "int", required=True, min=0),
            _f("notes", "Observations", "textarea"),
        ],
        "columns": [
            {"key": "month", "label": "Mois"},
            {"key": "category_label", "label": "Catégorie"},
            {"key": "head_count", "label": "Effectif", "type": "num"},
            {"key": "notes", "label": "Observations"},
        ],
    },
    "expected_births": {
        "table": "expected_births", "noun": "naissance prévue", "order": "date",
        "intro": "Naissances prévues, utilisées par le calcul jour par jour de l'effectif.",
        "fields": [
            _f("date", "Date", "date", required=True, default="today"),
            _f("number_of_births", "Nombre de naissances", "int", required=True, min=0),
            _f("notes", "Observations", "textarea"),
        ],
        "columns": [
            {"key": "date", "label": "Date", "type": "date"},
            {"key": "number_of_births", "label": "Nombre de naissances", "type": "num"},
            {"key": "notes", "label": "Observations"},
        ],
    },
    "milk": {
        "table": "milk", "noun": "jour de traite", "order": "day DESC",
        "intro": "Saisie journalière de la production laitière du troupeau.",
        "fields": [
            _f("day", "Date", "date", required=True, default="today"),
            _f("lactating", "Nb vaches à la traite", "float", min=0),
            _f("delivered", "Lait livré (L)", "float", min=0),
            _f("calves_count", "Nb de veaux", "float", min=0),
            _f("calves_milk", "Lait aux veaux (L)", "float", min=0),
            _f("self_milk", "Autoconsommé (L)", "float", min=0),
        ],
        "columns": [
            {"key": "day", "label": "Date", "type": "date"},
            {"key": "lactating", "label": "Vaches à la traite", "type": "num"},
            {"key": "delivered", "label": "Lait livré (L)", "type": "num"},
            {"key": "calves_count", "label": "Veaux", "type": "num"},
            {"key": "calves_milk", "label": "Lait aux veaux (L)", "type": "num"},
            {"key": "self_milk", "label": "Autoconsommé (L)", "type": "num"},
            {"key": "per_animal", "label": "L / vache / jour", "type": "num"},
            {"key": "worker", "label": "Worker", "type": "text"},
            {"key": "barn", "label": "Barn", "type": "text"},
        ],
    },
    "milk_center_payments": {
        "table": "milk_center_payments", "noun": "paiement laitier", "order": "day DESC",
        "intro": "Livraisons et paiements du centre laitier.",
        "fields": [
            _f("day", "Date", "date", required=True, default="today"),
            _f("liters", "Litres livrés", "float", required=True, min=0),
            _f("price_per_liter", "Prix / litre (DA)", "float", required=True, min=0),
            _f("amount_paid", "Montant reçu (DA)", "float", min=0, default=0),
            _f("details", "Centre laitier / référence"),
        ],
        "columns": [
            {"key": "day", "label": "Date", "type": "date"},
            {"key": "liters", "label": "Litres", "type": "num"},
            {"key": "price_per_liter", "label": "Prix/L (DA)", "type": "num"},
            {"key": "estimated", "label": "Estimé (DA)", "type": "num"},
            {"key": "amount_paid", "label": "Reçu (DA)", "type": "num"},
            {"key": "details", "label": "Référence"},
        ],
    },
    "transactions": {
        "table": "transactions", "noun": "opération", "order": "day DESC, id DESC",
        "intro": "Dépenses et recettes affectées au troupeau, à une espèce, à une culture ou aux frais généraux.",
        "fields": [
            _f("day", "Date", "date", required=True, default="today"),
            _f("category", "Catégorie", "choice", required=True, choices=_choices(TRANSACTION_CATEGORIES)),
            _f("amount", "Montant (DA)", "float", required=True),
            _f("tx_type", "Nature", "choice", choices=_choices(TX_TYPE_CHOICES), default="expense"),
            _f("scope", "Périmètre", "choice", choices=_choices(SCOPE_CHOICES), default="species"),
            _f("animal_type_code", "Espèce (code)", default="cows"),
            _f("crop_type_code", "Culture (code)"),
            _animal("Affectation", ["herd", "cow", "heifer", "calf"], required=False),
            _f("description", "Description", "textarea"),
        ],
        "columns": [
            {"key": "day", "label": "Date", "type": "date"},
            {"key": "category", "label": "Catégorie"},
            {"key": "tx_type", "label": "Nature"},
            {"key": "scope", "label": "Périmètre"},
            {"key": "animal_number", "label": "Animal"},
            {"key": "amount", "label": "Montant (DA)", "type": "num"},
            {"key": "description", "label": "Description"},
        ],
    },
    "animal_types": {
        "table": "animal_types", "noun": "espèce animale", "order": "sort_order, id",
        "intro": "Catalogue des espèces animales actives sur la ferme.",
        "fields": [
            _f("code", "Code", required=True),
            _f("name_fr", "Nom (FR)", required=True),
            _f("name_ar", "Nom (AR)"),
            _f("icon", "Icône", default="paw"),
            _f("habitat_type", "Habitat", "choice", choices=_choices(HABITAT_TYPE_CHOICES), default="pen"),
            _f("default_shape", "Forme par défaut", "choice", choices=_choices(HABITAT_SHAPE_CHOICES), default="rectangle"),
            _f("enabled", "Activé", "bool", default=1),
        ],
        "columns": [
            {"key": "code", "label": "Code"},
            {"key": "name_fr", "label": "Nom (FR)"},
            {"key": "name_ar", "label": "Nom (AR)"},
            {"key": "habitat_type", "label": "Habitat"},
            {"key": "enabled", "label": "Activé"},
        ],
    },
    "species_animals": {
        "table": "species_animals", "noun": "lot / sujet", "order": "animal_type_code, id DESC",
        "intro": "Sujets et lots suivis par espèce animale.",
        "fields": [
            _f("animal_type_code", "Espèce", required=True),
            _f("tag_or_batch", "N° boucle / lot", required=True),
            _f("name", "Nom"),
            _f("breed", "Race"),
            _f("sex", "Sexe"),
            _f("birth_or_stock_date", "Date de naissance / entrée", "date"),
            _f("count", "Effectif", "int", min=1, default=1),
            _f("avg_weight_kg", "Poids moyen (kg)", "float", min=0),
            _f("status", "Statut", default="active"),
            _f("group_name", "Groupe (module Groupes)"),
            _f("dam_id", "ID mère (généalogie)", "int", min=0),
            _f("sire_id", "ID père (généalogie)", "int", min=0),
            _f("notes", "Notes", "textarea"),
        ],
        "columns": [
            {"key": "animal_type_code", "label": "Espèce"},
            {"key": "tag_or_batch", "label": "Boucle / Lot"},
            {"key": "name", "label": "Nom"},
            {"key": "count", "label": "Effectif", "type": "num"},
            {"key": "status", "label": "Statut"},
        ],
    },
    "species_nutrition_logs": {
        "table": "species_nutrition_logs", "noun": "distribution alimentaire", "order": "log_date DESC, id DESC",
        "intro": "Journal des distributions alimentaires par espèce.",
        "fields": [
            _f("animal_type_code", "Espèce", required=True),
            _f("log_date", "Date", "date", required=True, default="today"),
            _f("feed_name", "Aliment", required=True),
            _f("quantity_kg", "Quantité (kg)", "float", min=0),
            _f("cost_da", "Coût (DA)", "float", min=0),
        ],
        "columns": [
            {"key": "log_date", "label": "Date", "type": "date"},
            {"key": "animal_type_code", "label": "Espèce"},
            {"key": "feed_name", "label": "Aliment"},
            {"key": "quantity_kg", "label": "Quantité (kg)", "type": "num"},
            {"key": "cost_da", "label": "Coût (DA)", "type": "num"},
        ],
    },
    "species_health_logs": {
        "table": "species_health_logs", "noun": "intervention sanitaire", "order": "log_date DESC, id DESC",
        "intro": "Soins, traitements, vaccins et paramètres sanitaires par espèce.",
        "fields": [
            _f("animal_type_code", "Espèce", required=True),
            _f("log_date", "Date", "date", required=True, default="today"),
            _f("event_type", "Type", required=True),
            _f("treatment", "Traitement"),
            _f("withdrawal_until", "Délai d'attente", "date"),
            _f("cost_da", "Coût (DA)", "float", min=0),
        ],
        "columns": [
            {"key": "log_date", "label": "Date", "type": "date"},
            {"key": "animal_type_code", "label": "Espèce"},
            {"key": "event_type", "label": "Type"},
            {"key": "treatment", "label": "Traitement"},
            {"key": "cost_da", "label": "Coût (DA)", "type": "num"},
        ],
    },
    "species_production_logs": {
        "table": "species_production_logs", "noun": "relevé de production", "order": "log_date DESC, id DESC",
        "intro": "Production (œufs, lait, laine, biomasse, récoltes animales).",
        "fields": [
            _f("animal_type_code", "Espèce", required=True),
            _f("log_date", "Date", "date", required=True, default="today"),
            _f("product_type", "Produit", required=True),
            _f("quantity", "Quantité", "float", min=0),
            _f("unit", "Unité", default="kg"),
            _f("revenue_da", "Recette (DA)", "float", min=0),
        ],
        "columns": [
            {"key": "log_date", "label": "Date", "type": "date"},
            {"key": "animal_type_code", "label": "Espèce"},
            {"key": "product_type", "label": "Produit"},
            {"key": "quantity", "label": "Quantité", "type": "num"},
            {"key": "unit", "label": "Unité"},
            {"key": "revenue_da", "label": "Recette (DA)", "type": "num"},
        ],
    },
    "species_custom_logs": {
        "table": "species_custom_logs", "noun": "fiche de suivi", "order": "log_date DESC, id DESC",
        "intro": "Fiches de suivi des sections personnalisées créées dans Paramètres de l’animal.",
        "fields": [
            _f("animal_type_code", "Espèce (code)", required=True),
            _f("section_key", "Section (clé)", required=True),
            _f("log_date", "Date", "date", required=True, default="today"),
            _f("title", "Libellé"),
            _f("value_num", "Valeur", "float", min=0),
            _f("unit", "Unité"),
            _f("status", "Statut"),
            _f("cost", "Coût (DA)", "float", min=0),
            _f("revenue", "Recette (DA)", "float", min=0),
            _f("notes", "Notes", "textarea"),
        ],
        "columns": [
            {"key": "log_date", "label": "Date", "type": "date"},
            {"key": "animal_type_code", "label": "Espèce"},
            {"key": "section_key", "label": "Section"},
            {"key": "title", "label": "Libellé"},
            {"key": "value_num", "label": "Valeur", "type": "num"},
            {"key": "unit", "label": "Unité"},
            {"key": "status", "label": "Statut"},
            {"key": "cost", "label": "Coût (DA)", "type": "num"},
            {"key": "revenue", "label": "Recette (DA)", "type": "num"},
            {"key": "notes", "label": "Notes"},
        ],
    },
    "crop_types": {
        "table": "crop_types", "noun": "type de culture", "order": "sort_order, id",
        "intro": "Catalogue des cultures végétales de la ferme.",
        "fields": [
            _f("code", "Code", required=True),
            _f("name_fr", "Nom (FR)", required=True),
            _f("name_ar", "Nom (AR)"),
            _f("icon", "Icône", default="sprout"),
            _f("default_unit", "Unité", default="kg"),
            _f("enabled", "Activé", "bool", default=1),
        ],
        "columns": [
            {"key": "code", "label": "Code"},
            {"key": "name_fr", "label": "Nom (FR)"},
            {"key": "name_ar", "label": "Nom (AR)"},
            {"key": "enabled", "label": "Activé"},
        ],
    },
    "crop_cultivations": {
        "table": "crop_cultivations", "noun": "parcelle cultivée", "order": "planting_date DESC, id DESC",
        "intro": "Parcelles, dates de semis, stades et récoltes attendues.",
        "fields": [
            _f("crop_type_code", "Culture", required=True),
            _f("field_name", "Parcelle", required=True),
            _f("area_ha", "Surface (ha)", "float", min=0),
            _f("planting_date", "Date de semis", "date", required=True, default="today"),
            _f("expected_harvest_date", "Récolte prévue", "date"),
            _f("growth_stage", "Stade"),
            _f("status", "Statut", default="active"),
        ],
        "columns": [
            {"key": "crop_type_code", "label": "Culture"},
            {"key": "field_name", "label": "Parcelle"},
            {"key": "area_ha", "label": "Surface (ha)", "type": "num"},
            {"key": "growth_stage", "label": "Stade"},
            {"key": "expected_harvest_date", "label": "Récolte prévue", "type": "date"},
        ],
    },
    "crop_care_logs": {
        "table": "crop_care_logs", "noun": "intervention culturale", "order": "log_date DESC, id DESC",
        "intro": "Irrigation, fertilisation et traitements sur parcelles.",
        "fields": [
            _f("cultivation_id", "Parcelle ID", "int", required=True),
            _f("log_date", "Date", "date", required=True, default="today"),
            _f("log_type", "Type", required=True),
            _f("product_used", "Produit"),
            _f("cost", "Coût (DA)", "float", min=0),
        ],
        "columns": [
            {"key": "log_date", "label": "Date", "type": "date"},
            {"key": "log_type", "label": "Type"},
            {"key": "product_used", "label": "Produit"},
            {"key": "cost", "label": "Coût (DA)", "type": "num"},
        ],
    },
    "crop_harvests": {
        "table": "crop_harvests", "noun": "récolte", "order": "harvest_date DESC, id DESC",
        "intro": "Récoltes enregistrées et exports vers l'entrepôt.",
        "fields": [
            _f("crop_type_code", "Culture", required=True),
            _f("harvest_date", "Date", "date", required=True, default="today"),
            _f("gross_harvested_kg", "Rendement brut (kg)", "float", min=0),
            _f("net_yield_kg", "Rendement net (kg)", "float", min=0),
            _f("exported_to_storage", "Exporté en stock", "bool", default=0),
        ],
        "columns": [
            {"key": "harvest_date", "label": "Date", "type": "date"},
            {"key": "crop_type_code", "label": "Culture"},
            {"key": "gross_harvested_kg", "label": "Brut (kg)", "type": "num"},
            {"key": "net_yield_kg", "label": "Net (kg)", "type": "num"},
            {"key": "exported_to_storage", "label": "En stock"},
        ],
    },
    "warehouse_items": {
        "table": "warehouse_items", "noun": "article de stock", "order": "name, id",
        "intro": "Entrepôt central : récoltes exportées, aliments, médicaments et équipements.",
        "fields": [
            _f("name", "Article", required=True),
            _f("category", "Catégorie", "choice", choices=_choices(WAREHOUSE_CATEGORY_CHOICES), default="other"),
            _f("quantity", "Quantité", "float", min=0, default=0),
            _f("unit", "Unité", default="kg"),
            _f("min_stock_threshold", "Seuil alerte", "float", min=0, default=0),
            _f("unit_cost", "Coût unitaire (DA)", "float", min=0, default=0),
            _f("location", "Emplacement"),
        ],
        "columns": [
            {"key": "name", "label": "Article"},
            {"key": "category", "label": "Catégorie"},
            {"key": "quantity", "label": "Quantité", "type": "num"},
            {"key": "unit", "label": "Unité"},
            {"key": "min_stock_threshold", "label": "Seuil min", "type": "num"},
            {"key": "unit_cost", "label": "Coût (DA)", "type": "num"},
            {"key": "location", "label": "Emplacement"},
        ],
    },
    "warehouse_movements": {
        "table": "warehouse_movements", "noun": "mouvement de stock", "order": "movement_date DESC, id DESC",
        "intro": "Historique des entrées, sorties et ajustements de l'entrepôt.",
        "fields": [
            _f("item_id", "Article ID", "int", required=True),
            _f("movement_date", "Date", "date", required=True, default="today"),
            _f("movement_type", "Type", required=True),
            _f("quantity_delta", "Variation", "float", required=True),
            _f("reason", "Motif"),
        ],
        "columns": [
            {"key": "movement_date", "label": "Date", "type": "date"},
            {"key": "movement_type", "label": "Type"},
            {"key": "quantity_delta", "label": "Variation", "type": "num"},
            {"key": "balance_after", "label": "Solde", "type": "num"},
            {"key": "reason", "label": "Motif"},
        ],
    },
    "farm_personnel": {
        "table": "farm_personnel", "noun": "membre du personnel", "order": "full_name, id",
        "intro": "Annuaire du personnel, rôles, salaires et affectations.",
        "fields": [
            _f("full_name", "Nom complet", required=True),
            _f("role", "Poste"),
            _f("phone", "Téléphone"),
            _f("assigned_scope", "Affectation"),
            _f("salary_da", "Salaire (DA)", "float", min=0),
            _f("status", "Statut", default="active"),
        ],
        "columns": [
            {"key": "full_name", "label": "Nom complet"},
            {"key": "role", "label": "Poste"},
            {"key": "phone", "label": "Téléphone"},
            {"key": "assigned_scope", "label": "Affectation"},
            {"key": "salary_da", "label": "Salaire (DA)", "type": "num"},
            {"key": "status", "label": "Statut"},
        ],
    },
}

#: Tables accessibles depuis le web (liste blanche stricte).
TABLES = tuple(SPECS)


# ------------------------------------------------------------------ validation
def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _fnum(value: Any, label: str) -> float | None:
    if _blank(value):
        return None
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"{label} : « {value} » n'est pas un nombre.") from None
    if not math.isfinite(number):
        raise ValueError(f"{label} : nombre invalide.")
    return number


def _fint(value: Any, label: str) -> int | None:
    number = _fnum(value, label)
    if number is None:
        return None
    if number != int(number):
        raise ValueError(f"{label} : nombre entier attendu.")
    return int(number)


def _fdate(value: Any, label: str) -> str | None:
    if _blank(value):
        return None
    parsed = L.parse_date(value)
    if parsed is None:
        raise ValueError(f"{label} : date invalide.")
    return parsed.isoformat()


def _fmonth(value: Any, label: str) -> str | None:
    if _blank(value):
        return None
    text = str(value).strip()
    try:
        parts = text.replace("/", "-").split("-")
        year, month = int(parts[0]), int(parts[1])
        if not (1 <= month <= 12 and 1900 <= year <= 2200):
            raise ValueError
        return f"{year:04d}-{month:02d}"
    except (IndexError, ValueError):
        raise ValueError(f"{label} : mois attendu au format AAAA-MM.") from None


def spec(table: str) -> dict:
    if table not in SPECS:
        raise ValueError(f"Table non autorisée : {table}")
    return SPECS[table]


def _field_map(table: str) -> dict:
    return {field["key"]: field for field in spec(table)["fields"]}


def _choice_values(field: dict) -> set[str]:
    return {str(choice["value"]) for choice in field.get("choices") or []}


def coerce(table: str, data: dict) -> dict:
    """Convertit et valide les valeurs reçues du formulaire."""
    spec_ = spec(table)
    fields = _field_map(table)
    if not isinstance(data, dict):
        raise ValueError("Données illisibles.")
    animal_field = fields.get("animal")
    out: dict[str, Any] = {}
    for key, raw in data.items():
        if key in ("id", "table"):
            continue
        if animal_field and key in ("animal_type", "animal_id"):
            continue                                  # traité avec le champ « animal »
        if key not in fields:
            raise ValueError(f"Champ inconnu pour {spec_['noun']} : {key}")
        field, kind = fields[key], fields[key]["type"]
        if _blank(raw):
            if field.get("required"):
                raise ValueError(f"{field['label']} : champ obligatoire.")
            out[key] = None
            continue
        if kind in ("float",):
            out[key] = _fnum(raw, field["label"])
        elif kind == "int":
            out[key] = _fint(raw, field["label"])
        elif kind == "bool":
            out[key] = 1 if str(raw).lower() in ("1", "true", "on", "oui", "yes") else 0
        elif kind == "date":
            out[key] = _fdate(raw, field["label"])
        elif kind == "month":
            out[key] = _fmonth(raw, field["label"])
        elif kind == "choice":
            value = str(raw)
            if value not in _choice_values(field):
                raise ValueError(f"{field['label']} : valeur non autorisée.")
            out[key] = value
        else:
            out[key] = str(raw).strip()
    # champ animal virtuel -> colonnes réelles
    if animal_field:
        kind = str(data.get("animal_type") or "").strip()
        allowed = animal_field.get("kinds") or ["cow", "heifer", "calf"]
        if kind and kind not in allowed and "*" not in allowed:
            raise ValueError("Type d'animal non autorisé.")
        animal_id = data.get("animal_id")
        if kind == "herd":
            out["animal_type"], out["animal_id"] = "herd", 0
        elif kind:
            if _blank(animal_id):
                if animal_field.get("required"):
                    raise ValueError("Animal : sélectionnez un animal.")
                out["animal_type"], out["animal_id"] = None, None
            else:
                out["animal_type"] = kind
                out["animal_id"] = _fint(animal_id, "Animal")
        elif animal_field.get("required"):
            raise ValueError("Animal : sélectionnez un animal.")
    out = _post_coerce(table, out)
    return out


def _post_coerce(table: str, data: dict) -> dict:
    if table == "costs":
        if data.get("amount") is not None and data["amount"] < 0:
            raise ValueError("Le montant ne peut pas être négatif.")
        if data.get("amount_paid") is not None and data["amount_paid"] < 0:
            raise ValueError("Le montant payé ne peut pas être négatif.")
    elif table == "feeds":
        if data.get("qty") is not None and data["qty"] < 0:
            raise ValueError("La quantité ne peut pas être négative.")
        if data.get("max_qty") is not None and data["max_qty"] < 0:
            raise ValueError("La quantité maximale ne peut pas être négative.")
        if data.get("max_qty") is not None and data.get("qty") is not None and data["qty"] > data["max_qty"]:
            raise ValueError("La quantité saisie dépasse le plafond maximal autorisé.")
        if data.get("ms") is not None and not 0 <= data["ms"] <= 100:
            raise ValueError("% MS : valeur attendue entre 0 et 100.")
    elif table == "cow_groups":
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Le nom du groupe est obligatoire.")
        data["name"] = name
        weight = data.get("weight")
        if weight is not None and not 250 <= weight <= 900:
            raise ValueError("Le poids doit être compris entre 250 et 900 kg.")
        target = data.get("milk_target")
        if target is not None and not 0 <= target <= 80:
            raise ValueError("Le lait visé doit être entre 0 et 80 L/j.")
        low, high = data.get("intake_min"), data.get("intake_max")
        if low is not None or high is not None:
            low = 0 if low is None else low
            high = 0 if high is None else high
            if not (5 <= low < high <= 35):
                raise ValueError("L'ingestion doit être entre 5 et 35 kg MS/j, avec min < max.")
    elif table == "pens":
        code = (data.get("code") or "").strip()
        if not code:
            raise ValueError("Le code du parc est obligatoire.")
        data["code"] = code
        if data.get("capacity") is not None and data["capacity"] < 0:
            raise ValueError("La capacité ne peut pas être négative.")
    elif table == "alerts":
        if not (data.get("message_ar") or "").strip():
            raise ValueError("Le message de l'alerte est obligatoire.")
        data.setdefault("status", "open")
        data.setdefault("severity", "info")
    elif table == "weights":
        weight = data.get("weight")
        if weight is None or not 1 <= weight <= 1500:
            raise ValueError("Poids : valeur attendue entre 1 et 1500 kg.")
    elif table == "care_tasks":
        if not (data.get("title") or "").strip():
            raise ValueError("Donnez un titre à la tâche.")
        data.setdefault("completed", 0)
    elif table == "effectif_monthly":
        if data.get("head_count") is not None and data["head_count"] < 0:
            raise ValueError("L'effectif ne peut pas être négatif.")
    elif table == "expected_births":
        if data.get("number_of_births") is not None and data["number_of_births"] < 0:
            raise ValueError("Le nombre de naissances ne peut pas être négatif.")
    elif table == "milk_center_payments":
        for key, label in (("liters", "Litres"), ("price_per_liter", "Prix par litre"), ("amount_paid", "Montant reçu")):
            if data.get(key) is not None and data[key] < 0:
                raise ValueError(f"{label} : valeur négative interdite.")
    elif table == "transactions":
        if data.get("amount") is None:
            raise ValueError("Montant : champ obligatoire.")
    return data


def defaults(table: str) -> dict:
    values = {}
    for field in spec(table)["fields"]:
        value = field.get("default")
        if value == "today":
            value = date.today().isoformat()
        if value is not None:
            values[field["key"]] = value
    return values


def label(table: str, key: str, value: Any) -> Any:
    """Traduit une valeur technique en libellé lisible (statuts, sexes…)."""
    if value is None:
        return ""
    field = _field_map(table).get(key)
    if field and field["type"] == "choice":
        for choice in field.get("choices") or []:
            if str(choice["value"]) == str(value):
                return choice["label"]
    return value
