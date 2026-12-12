# Audit et mapping — Effectif manuel & bascule AR/FR

Document de la phase 0 du `todo.md` : ce qui existe déjà, ce qui est nouveau, et
comment les données existantes sont migrées. Aucune donnée n'est supprimée.

## 1. Tables existantes (schéma `backend/core/db.py`)

| Domaine | Table(s) | Colonnes utiles |
|---|---|---|
| Animaux consolidés | `animals` | `id`, `number`, `birth_date`, `sex`, `status`, `current_category_code`, `current_pen_id`, `dam_id`, `sire_id` |
| Anciens troupeaux | `cows`, `heifers`, `calves` | `number`, `birth`, `last_calving`, `prev_calving`, `ia1…ia7`, `iaf`, `dry_date`, `sex`, `mother` |
| Catégories | `categories` | `code` (C1–C6), `name_ar`, `start_rule`, `end_rule`, `type` |
| Reproduction | `repro_events` | `animal_id`, `event_type` (`calving`, `insemination`, `pregnancy_check`, `dry_off`…), `date`, `result` |
| Événements historiques | `events` | `animal_type`, `animal_id`, `event_type`, `event_date`, `details`, `calf_sex`, `calf_weight` |
| Historique catégories | `category_history` | `animal_id`, `from_code`, `to_code`, `date` |
| Paramètres | `settings` | `key`, `value` (dont `language`, `lactation_days`, `dry_before_calving`, `weaning_age`) |
| Aliments | `feeds` | `name`, `ms`, `ufl`, `pdin`, `price`, `qty` |
| Parcs | `pens`, `pen_movements` | capacité, occupation, déplacements |
| Production / coûts | `milk_records`, `milk`, `costs`, `transactions` | dates, quantités, montants |
| Rapports | `reports` | `type`, `period_start`, `period_end`, `payload_json` |
| Traductions | `backend/core/localization.py` (`AR`, `translated`, `apply_language`) | dictionnaire français → arabe, RTL, reformatage des widgets |

## 2. Mapping « concept nécessaire → existant / NOUVEAU »

| Concept nécessaire | Existant ou NOUVEAU | Décision |
|---|---|---|
| Identité d'un animal | `animals` (et anciens `cows`/`heifers`/`calves`) | **Réutilisé**. Aucune colonne animal ajoutée. |
| Catégorie / phase (C1–C6, COW) | `categories`, `animals.current_category_code`, `services.core.get_category` | **Réutilisé**. Les codes C1–C6/COW servent de clé à l'effectif. |
| Date de naissance | `animals.birth_date`, `heifers.birth`, `calves.birth` | **Réutilisé**. |
| Dernier vêlage | `animals` + `repro_events` (`calving`), `cows.last_calving` | **Réutilisé**. |
| Tarissement | `repro_events` (`dry_off`), `cows.dry_date`, calcul `services.core.drying_off_date` | **Réutilisé**. |
| Vêlage prévu | Insémination fécondante + `GESTATION_DAYS` / `cfg["default_gestation"]` | **Réutilisé**, jamais stocké en double. |
| Nombre de veaux / naissances | `events.calf_sex`, `events.calf_weight`, `calves`, `animals` | **Réutilisé** pour les naissances réelles. Le nombre de naissances **prévues** n'existe pas. |
| Effectif mensuel par catégorie | — | **NOUVEAU** : `effectif_monthly(month, category, head_count, notes)`. Aucune table existante ne stocke un effectif saisi à la main. |
| Naissances prévues par date | — | **NOUVEAU** : `expected_births(date, number_of_births, notes)`. Le nombre est explicite : pas d'hypothèse « un veau par vêlage ». |
| Langue choisie | `settings.language` | **Réutilisé**. |
| Bascule AR/FR immédiate | `localization.apply_language`, `App.set_language`, combo des Paramètres | **Réutilisé**. |
| RTL | `apply_language` (Qt `RightToLeft`) | **Réutilisé**. La barre de titre reste LTR. |
| Noms de catégories AR/FR | `categories.name_ar` | **Étendu** : colonne `categories.name_fr` (remplie, sans perte). |
| Noms d'aliments AR/FR | `feeds.name` | **Étendu** : colonnes facultatives `feeds.name_fr`, `feeds.name_ar` (rétro-remplies). |
| Libellés PDF/Excel | `services.report_export.py` | **Étendu** : libellés et sens de feuille traduits selon `language`. |
| Modèle d'import | `services.report_export` / imports CSV existants | **Nouveau modèle** CSV ou Excel pour l'effectif, en-têtes FR ou AR. |

### Règle de calcul retenue

`effectif_monthly` et `expected_births` sont les **seules** sources du moteur
jour par jour (`services.effectif.daily_series`) :

- un comptage mensuel est un **instantané du début de mois** ; quand un mois
  postérieur est saisi, les naissances antérieures à ce mois sont considérées
  comme déjà comprises dans le comptage (évite le double comptage) ;
- un mois sans saisie reprend le dernier mois connu (report explicité dans les
  avertissements) ;
- les cohortes nées après le mois de base vieillissent C1 → C2 → C3 → C4 → C5
  avec les seuils de `services.core.get_category` ;
- une naissance sans `number_of_births` explicite est ignorée, jamais supposée
  à 1.

## 3. Recherche des valeurs par défaut / hypothèses cachées

Recherche effectuée dans tout le code (`35`, `19`, `head_count`, `effectif`,
`calving`, `one calf`, `un veau`, `simulation`, `projection`) :

- **Aucun « 35 vaches / 19 génisses » codé en dur** n'a été trouvé. Les seuls
  nombres par défaut sont des paramètres zootechniques dans `logic.DEFAULT_SETTINGS`
  (`default_gestation=282`, `dry_before_calving=60`, `weaning_age=90`,
  `lactation_days=305`). Ils sont conservés : ce sont des durées, pas des effectifs.
- `logic.herd_stats` et `services.reports._herd_section` comptent les animaux
  **réellement enregistrés** (`cows`/`heifers`/`calves` ou `animals`). Aucun
  effectif supposé.
- Aucune distribution automatique de dates de vêlage n'a été trouvée.
- L'expression « un veau par vêlage » n'existe pas comme compteur. En revanche,
  `db.record_calving` crée **une** fiche veau par vêlage saisi : c'est un acte de
  saisie, pas une projection. Le moteur d'effectif n'utilise jamais cette
  hypothèse : `expected_births.number_of_births` est obligatoire et explicite.
- `services.report_export.py` ne traduisait pas ses en-têtes ; c'est corrigé en
  phase 2.5.

## 4. Chaînes de caractères et i18n

- Toutes les pages passent leurs libellés français par `localization.translated`
  (ou par `apply_language` qui lit le texte source). L'arabe est centralisé dans
  le dictionnaire `AR`.
- Les nouveaux libellés de la page Effectif, des avertissements du moteur et des
  exports PDF/Excel sont ajoutés à `AR`. Aucun nouveau texte visible n'est écrit
  directement en arabe dans les pages.
- Les messages dynamiques (numéros de ligne, mois, catégories) utilisent un
  message source fixe + un détail non traduit (date, code), afin de rester
  traduisibles sans concaténation fragile.
- Les chiffres restent latins (0-9) dans les deux langues :
  `localization.translated` normalise les chiffres arabes des traductions
  existantes. `localization.format_decimal` écrit la virgule décimale en
  français et le point en arabe (milliers séparés par une espace).
- Le contrôle automatisé `tests/test_effectif.py` vérifie que les nouvelles clés
  existent, diffèrent du français et que l'arabe n'affiche pas de chiffres
  arabes.

## 5. Migration

La migration est idempotente et sans perte :

1. `CREATE TABLE IF NOT EXISTS effectif_monthly(...)` et `expected_births(...)`.
2. Index `idx_effectif_monthly_month`, `idx_expected_births_date`.
3. `ALTER TABLE categories ADD COLUMN name_fr TEXT` si absente, puis remplissage
   des lignes vides uniquement.
4. `ALTER TABLE feeds ADD COLUMN name_fr TEXT` / `name_ar TEXT` si absentes, puis
   `name_fr = name` pour les lignes sans nom français. `name` n'est jamais modifié.
5. Aucune ligne existante n'est supprimée ou remplacée.
6. Le pré-remplissage de l'effectif depuis les animaux est **une action explicite
   de l'utilisateur** (bouton), jamais automatique au démarrage.

Pour ajouter une nouvelle langue : ajouter un dictionnaire de traduction dans
`backend/core/localization.py`, exposer la langue dans le combo des Paramètres, puis passer
son code à `App.set_language`. Aucune page n'a besoin d'être modifiée.
