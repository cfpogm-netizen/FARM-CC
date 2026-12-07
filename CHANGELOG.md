# Journal des versions

## Résultats & analyse déplacés vers Coûts de production → Animaux (2026-12-01)

- **Nouvelle section « Animaux »** dans `#/costs` (تكاليف الإنتاج) avec des
  onglets **Général** (عام) et un onglet par espèce activée, en commençant par
  **Vaches** (الأبقار). Le lien profond `#/costs/cows` ouvre directement
  l’onglet Vaches.
- **« Résultats et analyse » quitte `#/fodder`** : l’onglet 4 est supprimé, les
  onglets Rapport et Estimation sont renumérotés 4 et 5. Le rendu complet
  (bilans lait théorique/réel, coûts par tranche, besoins et ruptures,
  matrice par phase, évaluation des veaux, scénarios de vente, trajectoire de
  croissance, consommation mensuelle, recommandations) est conservé à
  l’identique et affiché dans **Coûts de production → Animaux → Vaches**.
- **Une seule barre d’onglets** : « Toute la ferme » (كامل المزرعة), « Général »
  (عام, tous les animaux), un onglet par espèce (الأبقار…), « Cultures »
  (المحاصيل) et « Frais généraux » (مصاريف عامة). Les anciennes deux barres
  (périmètre + Animaux) sont fusionnées ; le clic met à jour `#/costs/<onglet>`
  et l’onglet reste sélectionné après actualisation.
- **Onglet Général** : recettes, dépenses, marge et part des dépenses par
  espèce à partir de `finance_analytics(scope='species')`, plus le coût
  alimentaire enregistré (`costs`/`transactions`) et les besoins fourragers
  théoriques de `fodder_state`. La somme des lignes par espèce est égale au
  total général : aucun coût ni aucune vente n’est compté deux fois. Le coût
  alimentaire théorique reste un modèle et n’est jamais additionné aux
  dépenses.
- **Onglets des autres espèces** : recettes/dépenses/marge du périmètre
  `species:<code>`, effectif actif, besoin journalier par tête, aliments liés
  et coûts d’élevage indicatifs via `species_overview` ; liens vers le stock
  des aliments et les paramètres de l’espèce.
- **Lien de rappel sur `#/fodder`** : une note indique où se trouvent
  désormais les résultats et propose « Ouvrir l’analyse des coûts ».
- **Aucune donnée supprimée** : seuls des onglets et du rendu changent ; les
  tables (`transactions`, `costs`, `milk_center_payments`, `fodder_*`,
  `species_*`) et les RPC (`costs`, `finance_analytics`, `fodder_state`,
  `species_overview`) sont réutilisés sans modification de schéma.
- **Tests** : `node --check` sur `fodder.js`, `finance_tasks.js` et
  `i18n.js` ; contrat frontend vérifiant la suppression de l’onglet Fourrages,
  la barre d’onglets unique `data-cost-tab`, le rendu Vaches et les libellés
  arabes ; suites API/frontend existantes.

## 6e onglet Fourrages : estimateur des besoins du troupeau (2026-12-01)

- **Onglet** `#/fodder` → « Estimation des besoins du troupeau »
  (تقدير احتياجات القطيع من الأعلاف), porté depuis l’outil HTML
  `تقدير احتياجات القطيع من الأعلاف.html`. Il conserve les trois sous-onglets
  de l’outil : Projections, Troupeau et Rations/prix.
- **Calculs portés à l’identique** : 10 stades (c1, c2, c0, y1–y7), simulation
  jour par jour sur une date de début, une durée (1–1095 j) et un pourcentage
  de veaux conservés ; coût total et journalier, quantités par aliment,
  nombre d’unités (kg/unité), répartition mensuelle, répartition du troupeau
  au début et à la fin, et ajout automatique des veaux issus des vêlages
  prévus.
- **Liaison base de données (lecture seule)** : effectifs réels
  `cows`/`heifers`/`calves` (dernier vêlage, date de tarissement, IA →
  vêlage prévu, race, dernier lait `cow_milk`), catalogue `fodder_feeds`
  avec surcouche de stock/prix `warehouse_items` via `fodder_get_state`,
  rations `fodder_rations` (9 phases mappées sur les 10 stades) et paramètres
  `fodder_settings` (`ref_date`, `horizon_days`, `calves_kept_pct`,
  `gestation`, `dry_days`). Repli sur `fodder_cow_groups`/`fodder_calves`
  quand aucun animal individuel n’existe.
- **Surcharges locales** : dates, catégories, effectifs, rations, prix et
  poids d’unité modifiés dans l’estimateur sont conservés dans
  `localStorage` (`gt.fodderEstimate.v1`) avec détection de changement de
  signature de la base et bouton « Synchroniser depuis la base ». Les
  presets « Rations du fichier Excel » et « Ration réelle du 19/11/2026 »
  restent disponibles.
- **Aucune duplication ni corruption** : l’estimateur est strictement en
  lecture ; il n’écrit jamais dans `warehouse_items` ni
  `warehouse_movements`. Le stock affiché est celui de l’entrepôt central.
- **Tests** : `node --check` sur les JS modifiés ; contrat frontend
  (présence de l’onglet, des sous-onglets et des libellés arabes) ; test API
  vérifiant la payload `fodder_state.estimate`, la stabilité de la signature
  et l’absence d’écriture dans l’entrepôt/les rations ; comparaison
  automatique des formules avec l’outil HTML (coût total, coût journalier,
  effectifs début/fin : identiques) ; rendu réel sur une copie en lecture
  seule de la base (26 animaux, 12 aliments, 10 stades) sans modifier le
  fichier d’origine ; suites `test_fodder_engine`,
  `test_warehouse_fodder_integration`, `test_feed_warehouse_migration`,
  `test_farm_expansion`, `test_herd_plan_exposure`, `test_frontend_contract`
  et `test_api` vertes (68 tests).

## Onglets Fourrages en arabe, tâches ramenées dans la section animale et rapport des tâches ferme (2026-12-01)

- **Onglets Fourrages localisés** : `#/fodder` utilise désormais des libellés
  arabes dédiés — الحصص الغذائية (Rations), المخزون والأسعار (Stock et prix),
  الاستهلاك الفعلي (Consommation réelle), النتائج والتحليل (Résultats et
  analyse) et التقرير (Rapport) — sans changer les libellés français.
- **Tâches de retour dans la section animale** : nouvelle entrée « Tâches »
  dans la navigation Vaches (`#/herd/tasks`), avec un onglet par catégorie
  (Vaches, Génisses, Veaux, Troupeau / ferme). La gestion complète (création,
  modification, terminaison, suppression, résumé de la semaine) est disponible
  directement dans cette section. La fiche d’un animal garde sa liste de
  tâches et propose un accès direct à la gestion de sa catégorie.
- **Rapport des tâches ferme** : l’entrée `#/tasks` devient « Rapport des
  tâches » (تقرير المهام). Elle conserve les statistiques globales et ajoute
  une table « Toutes les tâches » couvrant les animaux, le troupeau et les
  tâches worker, avec les liens vers la fiche de chaque animal. Les
  statistiques par catégorie ne listent que les catégories réellement
  présentes sur la ferme (animaux ajoutés ou tâches existantes), et non plus
  tous les types d’animaux configurés. Le drill-down pointe vers la section
  Tâches de l’animal (`#/herd/tasks/<catégorie>`) tout en conservant
  `#/tasks/<catégorie>`.
- **Navigation** : `#/herd/tasks/...` et `#/tasks/cow|heifer|calf|herd`
  surlignent l’entrée Tâches de la section Vaches ; `#/tasks` surligne
  « Rapport des tâches » dans Gestion de la ferme.
- **Correction** : l’onglet « Troupeau / ferme » des tâches ne dépend plus de
  `fmt.iso` (inexistant) ; la fin de semaine est calculée localement, ce qui
  supprime l’erreur « fmt.iso is not a function ». Les tâches de troupeau
  n’affichent plus de lien vers `#/animal/herd/0` (source de l’erreur `herd`).
- **Ajout d’animaux fiabilisé** : le schéma générique de `species_animals`
  utilise les vraies colonnes (`count`, `avg_weight_kg`,
  `birth_or_stock_date`) au lieu de `quantity`/`weight_kg` ; l’ajout, la
  modification, la suppression et le comptage des lots/sujets fonctionnent
  depuis la page Espèce comme depuis le CRUD générique. L’API `tasks` expose
  `animal_counts` (effectifs réels par catégorie/espèce) pour le rapport.
- **Aucune perte de données** : mêmes tables (`care_tasks`,
  `worker_special_tasks`, `species_animals`) et mêmes API ; aucune ligne
  supprimée ou modifiée.
- **Tests** : `node --check` sur tous les JS non-vendor ; `test_frontend_contract`,
  `test_alerts`, `test_roadmap`, `test_farm_expansion` verts ; `test_api`
  21 verts (dont le CRUD générique et l’ajout/suppression d’un lot).

## Section Vaches alignée sur les 6 onglets d’espèce ; alertes et tâches au niveau ferme (2026-12-01)

- **Navigation Vaches (Option B)** : six entrées — Vue d’ensemble
  (`#/herd`), Enclos (`#/pens`), Stock des aliments (`#/fodder`), Santé
  (`#/health`), Production (`#/milk`) et Paramètres de l’animal
  (`#/species/cows/settings`). Les routes historiques (`#/repro`,
  `#/effectif`, `#/genealogy`, `#/growth`, `#/ration`) restent fonctionnelles
  et sont rattachées au bon onglet dans la navigation.
- **Sous-vues conservées** : `#/herd/effectif` et `#/herd/genealogy` délèguent
  aux pages Effectif et Généalogie existantes ; `#/milk/growth` délègue à
  Croissance ; `#/health/tasks` affiche les tâches des vaches.
- **Alertes au niveau ferme** : `#/alerts` propose un onglet « Alertes de la
  ferme » et un onglet par espèce activée, avec notifications, alertes
  scientifiques/Heartbeat, synthèse par espèce et délais d’attente. La liste
  des tâches ouvertes n’est plus dupliquée dans les alertes.
- **Tâches au niveau ferme** : `#/tasks` affiche les statistiques de toutes les
  tâches (animaux, troupeau, tâches worker) avec drill-down vers
  `#/tasks/<catégorie>` ; la gestion (création, modification, suppression,
  terminaison) est inchangée.
- **Nettoyage Fourrages** : les onglets-bannières « Troupeau » et
  « Fournisseurs » sont retirés de `#/fodder`, les onglets restants sont
  renumérotés et un bouton ouvre directement l’optimisation `#/ration`.
- **Paramètres d’espèce** : le titre de la page Paramètres correspond au
  libellé du menu ; le surlignage de `#/species/cows` pointe désormais vers
  `#/species/cows/settings`.
- **Aucune perte de données** : aucune table ni ligne existante n’est supprimée
  ou modifiée ; les écrans réutilisent les mêmes API.
- **Tests** : `node --check` sur les JS modifiés ; `test_frontend_contract`,
  `test_alerts`, `test_roadmap`, `test_farm_expansion`, `test_fodder_engine`
  verts. `test_api::test_generic_records_crud` reste en échec préexistant
  (`species_animals.quantity` absent) ; les tests Qt/SciPy de `test_effectif`
  et `test_ration_planner` provoquent un crash d’environnement déjà présent.

## Cultures fourragères : parcelles et autonomie en matière sèche quittent la page Fourrages (2026-12-01)

- **Nouvelle page « Cultures fourragères » (الزراعات العلفية)** : route
  `#/forage`, rattachée à la section Cultures de la navigation. Elle regroupe
  les parcelles fourragères (`fodder_plots` : surface, culture, semis,
  récolte, rendements brut/MS, pertes, export vers l'entrepôt) et l'analyse
  « Autonomie fourragère en matière sèche (tonnes MS) », calculée sans
  changement par `fodder_engine` à partir des rations des vaches et du stock
  central.
- **Lien Entrepôt conservé** : « Exporter la récolte » / « Ajouter au stock »
  appelle toujours `fodder_export_plot_harvest` — création/réapprovisionnement
  de l'article `warehouse_items` (lot `fodder-plot-<id>`), mouvement
  `plot_harvest` et lien `species_feed_links`. La page affiche aussi les
  boutons vers `#/warehouse` et `#/fodder`.
- **Onglets supprimés** : l'onglet 4 « Surfaces fourragères » de `#/fodder` et
  l'onglet « Parcelles fourragères » de `#/warehouse` sont retirés ; les
  onglets restants sont renumérotés. `#/fodder` ne garde qu'une bannière vers
  `#/forage` et se concentre sur les rations, le stock/prix et la consommation
  des animaux.
- **Aucune perte de données** : déplacement d'interface uniquement — aucune
  ligne de `fodder_plots`, `fodder_feeds`, `fodder_suppliers`,
  `fodder_supply_lines` ni `warehouse_items` n'est supprimée ou modifiée.
- **i18n** : libellés FR→AR de la page, des onglets renumérotés et des
  bannières.
- **Tests** : `node --check` sur les fichiers JS modifiés ; 41 tests verts
  (`test_frontend_contract`, `test_warehouse_fodder_integration`,
  `test_herd_plan_exposure`, `test_fodder_engine`,
  `test_feed_warehouse_migration`).

## Troupeau : la planification des vaches/veaux et les paramètres quittent la page Fourrages (2026-11-30)

- **Nouveau sous-onglet « Planification » de la page Troupeau (القطيع)** :
  route `#/herd/plan` — les groupes de vaches (الأبقار والمجموعات,
  `fodder_cow_groups`), les lots de veaux et génisses (دفعات العجول والعجلات,
  `fodder_calves`), les « Paramètres du troupeau, reproduction et production »
  et les « Paramètres des veaux et de l'engraissement » (إعدادات القطيع
  والتكاثر والإنتاج / إعدادات العجول والتسمين, `fodder_settings`) y sont
  désormais exposés et éditables : mêmes champs, mêmes boutons (ajout,
  modification en ligne, suppression, collage CSV, import ajout/remplacement,
  40 lignes max + affichage complet), sans aucune modification de schéma ni de
  backend — le sous-onglet réutilise les RPC `fodder_state` /
  `fodder_save_settings` / `fodder_save_cow_group` / `fodder_save_calf` /
  `fodder_delete_*` / `fodder_import_*` existants, chacun renvoyant un état
  fourrager frais.
- **Page Fourrages recentrée sur le alimentaire** : l'ancien onglet 1
  « Troupeau, veaux et paramètres » devient une bannière de redirection vers
  `#/herd/plan` (même motif que les bannières parcelles/fournisseurs de la
  consolidation 3.0) ; les 8 onglets conservent leur numérotation et le
  reste de la page est inchangé.
- **Aucune perte de données** : seules les interfaces ont bougé — les tables
  `fodder_cow_groups`, `fodder_calves` et `fodder_settings` et toutes leurs
  lignes sont intactes, accessibles depuis les deux pages, et la lecture
  (`fodder_state`) n'écrit dans aucune table.
- **i18n** : libellés FR→AR du nouveau sous-onglet (« التخطيط », « فتح
  تخطيط القطيع », bannière de redirection).
- **Tests** : nouveau `tests/test_herd_plan_exposure.py` (8 tests) —
  exhaustivité du payload de planification, cycles CRUD vaches/veaux
  (lignes, identifiants et clés de paramètres non touchés préservés),
  imports ajout/remplacement, pureté du chemin de lecture ; 35 tests verts
  sur les quatre suites fourrages/entrepôt.

## Entrepôt : parcelles fourragères et fournisseurs gérés depuis l'entrepôt central (2026-11-30)

- **Stock et prix des aliments dans l'entrepôt** : le moteur de planification
  lit désormais le stock réel et le coût unitaire depuis `warehouse_items`
  (lots `fodder-migration-<idx>`) via un sur-couches dans `fodder_get_state` ;
  les `stock_units` legacy (zéroés à la migration) ne sont plus la source de
  vérité. Le prix du catalogue ne remplit le coût d'entrepôt que s'il est
  encore inconnu (0) — un prix d'entrepôt explicite fait toujours foi.
- **Parcelles fourragères (المساحات العلفية)** : nouvel onglet « Parcelles
  fourragères » dans Entrepôt & Stocks — liste des parcelles avec rendements,
  tonnes nettes brutes/MS et statut d'export ; « Exporter la récolte » crée
  un article d'entrepôt (lot `fodder-plot-<id>`), un mouvement
  `plot_harvest` et le lien d'espèce. L'opération est idempotente :
  ré-exporter sans quantité est un no-op, une quantité explicite
  réapprovisionne le même article. La page Fourrages ne garde que l'analyse
  d'autonomie en matière sèche ; l'onglet 4 renvoie vers l'entrepôt.
- **Fournisseurs et échéances (الموردون ومواعيد الاستحقاق)** : nouvel onglet
  « Fournisseurs & échéances » — fournisseurs, lignes d'approvisionnement,
  soldes et échéance calculée (livraison + délai du fournisseur) avec statut
  Réglé / En retard / Échéance / À venir. « Livrer au stock »
  (`record_supplier_delivery`) crédite l'article du fourrage concerné
  (mouvement `supplier_delivery`) et met à jour la ligne ; « Payer » enregistre
  le règlement. L'onglet 5 de la page Fourrages renvoie vers l'entrepôt.
- **Corrections de schéma** : clés de colonnes corrigées dans `webui/schema.py`
  (`unit_cost`, `gross_harvested_kg`/`exported_to_storage`, `log_type`/`cost`)
  pour que l'éditeur générique de relevés écrive de vraies colonnes.
- **i18n** : libellés FR→AR des nouveaux onglets, boutons et statuts
  (« المساحات العلفية », « الموردون ومواعيد الاستحقاق »…).
- **Rapport** : état après migration documenté dans `INVENTORY_REPORT.md`
  (tables/sources de vérité, recommandations garder vs. déplacer).
- **Tests** : `tests/test_warehouse_fodder_integration.py` (8 tests) couvre
  l'overlay stock/prix, l'export de parcelle idempotent, la livraison
  fournisseur et la vue `warehouse_forage_overview` ; 37 tests verts sur les
  suites fourrages/entrepôt.

## Assistant : désambiguïsation contextuelle et anti-mélange de sujets (2026-11-27)

- **Plancher did_you_mean** : `confidence.did_you_mean_min` (0.42 par défaut)
  + contrôle de recouvrement lexical (tokens/stems/trigrammes) avant toute
  suggestion. Les requêtes sans recouvrement tombent proprement en fallback.
- **Clarification des formats** : « المخطط », « chart », « rapport »,
  « مريض », « alerte »… renvoient une clarification localisée avec
  `quick_actions` (lait/croissance/coûts, rapports, santé, alertes).
- **Corpus enrichi** : variantes AR/FR/EN pour graphiques, rapports, vaches
  malades et alertes ; `assistant.bin` reconstruit (chiffrement vérifié).
- **Tests** : `tests/test_farm_assistant.py` couvre le transcript AR, les
  clarifications multilingues et l’absence de suggestions vétérinaires non
  pertinentes.

## Mobile : appairage automatique après scan QR (2026-11-26)

- Le scan d’un QR contenant le code à 6 chiffres déclenche l’appairage
  automatiquement ; le champ code reste masqué.
- En cas d’échec, l’app affiche « Réessayer la connexion » et
  « Saisir le code manuellement » au lieu de réafficher le champ code.
- Le mode Internet reste conservé après appairage (`internet` au lieu de
  `lan` pour une passerelle privée).
- Le serveur renvoie la passerelle automatique détectée lors de l’appairage
  Internet, même si elle n’a pas été enregistrée manuellement.
- CORS : l’origine `file://` (WebView Android) est autorisée pour les appels
  du pont mobile.
- Bundle Android reconstruit (`phone/android/.../bundle.js`).

## Mobile : URL Internet automatique depuis la passerelle du modem (2026-11-26)

- L’app serveur détecte automatiquement la passerelle par défaut du modem
  (`ipconfig` / `ip route`) et propose `http://<passerelle>:<port>`.
- Le QR « Internet » peut être créé sans saisir d’URL : la passerelle détectée
  est utilisée comme URL Internet, sauf si une URL publique/passerelle est déjà
  configurée.
- L’écran Connectivité affiche l’adresse détectée et ne demande plus
  « Renseignez l’URL Internet » lorsque le modem est joignable.
- Tests : `tests_web/test_mobile_bridge.py` couvre la détection automatique et
  la génération du QR Internet.

## Correctif : dépendance `reportlab` restaurée (2026-11-26)

- `requirements.txt` déclare à nouveau `reportlab==5.1.2`, requis par
  `services/report_export.py` pour l’export PDF des rapports.
- Corrige `ModuleNotFoundError: No module named 'reportlab'` dans
  `tests_web/test_farm_settings.py::test_export_pdf_uses_farm_identity`.

## Mobile : nom d’utilisateur enregistré à l’appairage (2026-11-26)

- **Appairage mobile** : `POST /api/mobile/pair` lit désormais `user_name`
  (envoyé par l’app téléphone) et le conserve dans `mobile_clients.user_name`.
- **Schéma** : nouvelle colonne `user_name` (TEXT) avec migration automatique
  des bases existantes.
- **API** : `user_name` est renvoyé par `/api/mobile/pair`, `/api/mobile/status`
  et inclus dans la liste des téléphones appairés.
- **Interface web** : les deux tableaux « Téléphones appairés » affichent une
  colonne « Utilisateur ».
- **Tests** : `tests_web/test_mobile_bridge.py` vérifie la conservation du nom
  pour les modes code et mot de passe, ainsi que dans `status` et la liste.

## Assistant : mémoire contextuelle 5 tours et réponses oui/non (2026-11-26)

- **Mémoire de travail** : conservation des 5 derniers échanges (10 messages) par
  session, avec collections actives (`sick_cows`, `cows_list`, `events`,
  `withdrawals`, `open_tasks`) et dernier rapport structuré.
- **Suivis génériques** : « ما رقمها », « ما هو تقرير آخر واحدة », « what is its
  number? », « montre le rapport de la dernière » et « how many of them are
  sick? » se résolvent depuis le contexte au lieu de retomber sur
  `did_you_mean`.
- **Oui / non** : `نعم` / `لا`, `oui` / `non`, `yes` / `no` (et variantes)
  reçoivent une réponse `affirmative` / `negative` au lieu du fallback.
- **Comptage général** : « كم بقرة في المزرعة », « how many cows are in the
  farm? », « combien de vaches au total ? » renvoient un effectif direct
  (`calc_herd_summary`) sans passer par les suggestions.
- **Routage exact** : les formulations présentes dans le corpus de training
  gagnent un score exact (ex. « تقرير البقر » → rapport imprimable) et le corpus
  disque complet enrichit les suggestions en mode développement.
- **Tests** : `tests/test_farm_assistant.py` couvre le transcript AR fourni,
  les suivis FR/EN et la fenêtre de 5 tours.

## Migration Qt 6 / PyQt6 (2026-11-26)

- **Python 3.14 supporté** : remplacement de `PyQt5` + `PyQtWebEngine` par
  `PyQt6` + `PyQt6-WebEngine`, qui publient des roues binaires `abi3`
  compatibles Python 3.14 sous Windows. Corrige
  `ImportError: cannot import name 'QtWebEngineWidgets' from 'PyQt5'`.
- **Imports** : `QWebEnginePage` / `QWebEngineSettings` viennent désormais de
  `PyQt6.QtWebEngineCore` ; `QWebEngineView` reste dans
  `PyQt6.QtWebEngineWidgets`.
- **API Qt 6** : énumérations explicites (`Qt.AlignmentFlag`, `Qt.WindowType`,
  `QWebEngineSettings.WebAttribute`, `QPageLayout.Orientation`, …),
  `exec_()` → `exec()`, `QTextDocument.print_()` → `print()`,
  `QPrinter.setOrientation()` → `setPageOrientation()`, suppression des
  attributs HiDPI obsolètes (`AA_EnableHighDpiScaling`, `AA_UseHighDpiPixmaps`).
- **Fenêtre sans cadre** : `PyQt5-Frameless-Window` → `PyQt6-Frameless-Window`.
- **Build** : `app.spec`, `build_exe.bat` et `verifier_client.bat` pointent vers
  les chemins `PyQt6\Qt6\...` du bundle PyInstaller.

## Ferme : identité, logo, coordonnées et paramètres d’impression (2026-11-26)

- **Nouvel onglet « Ferme & identité »** : nom de la ferme (défaut `Cows farm`),
  téléphones, e-mail, adresse et logo (PNG/JPG, 2 Mo max).
- **`farm_id` stable** : identifiant unique généré une fois et conservé à la
  réinitialisation. Renvoyé par `meta`, `settings`, la connectivité mobile,
  `/health`, `/status`, `/pair` et le QR d’appairage.
- **Multi-farmes** : l’app téléphone peut distinguer les assistants par
  `farm_id` (repli `farm_name`) et afficher le nom reçu.
- **Nouvel onglet « Impression & rapports »** : format, orientation, marges,
  position de l’identité (en-tête/pied de page) et champs affichés
  (nom, téléphones, adresse, e-mail, logo).
- **Impression/PDF** : `GT.printDoc` et l’export PDF des rapports utilisent
  l’identité et les réglages d’impression.
- **Tests** : `tests_web/test_farm_settings.py` + assertions mobile.

## Assistant : routage context-first, IDs alphanumériques et tableau santé (2026-11-26)

- **Contexte avant classifieur** : les demandes de suivi
  (`ماهي ارقام البقرات`, `اسماء البقرات المريضة`, `الحيوانات المعنية`,
  `اعطيني تقرير الحالات الحرجة`, etc.) sont interceptées avant `did_you_mean`.
- **IDs préservés** : `V104` n’est plus tronqué en `104` ; `lookup_cow` accepte
  aussi un numéro nu (`104`) et retrouve la ligne `V104`.
- **Tableau structuré** : `cow_health_report` renvoie maintenant `tables` +
  `print_doc` (colonnes ID / état / traitement) et `active_cows`.
- **Tests** : `tests/test_farm_assistant.py` couvre le scénario AR complet et la
  résolution `104 → V104`.

## Assistant : contexte de conversation et questions de suivi (2026-11-26)

- **Mémoire de session** : conservation des 20 derniers tours (10 échanges) et du
  dernier rapport structuré (`sick_rows`, `tables`, `card`, entités, groupe).
- **Questions de suivi AR/FR/EN** : « donne-moi les numéros », « كم عددهم »,
  « ما هو علاجها », « affiche-les dans un tableau », etc. sont résolues depuis le
  contexte au lieu de retomber sur les suggestions génériques.
- **Tableaux structurés** : les listes d’entités (vaches malades, etc.) sont
  renvoyées dans `data.tables` + `print_doc` (colonnes ID/État/Traitement/Date).
- **Pas d’écho du prompt** : la réponse ne répète plus la question de l’utilisateur.
- **Santé** : `cow_health_report` expose maintenant `sick_rows` (avec date) pour
  permettre le suivi.
- **Tests** : `tests/test_farm_assistant.py` couvre le cas AR
  « من هي الابقار المريضة ؟ » → « اعطيني ارقام الابقار المريضة ».

## Connectivité mobile : QR automatiques local/Internet, API key et liste des appareils (2026-11-26)

- **Deux sections simples** dans Paramètres → Connectivité :
  1. **Connexion locale (Wi-Fi / Hotspot)** — bouton « Créer le QR local ». Si le PC est
     déjà sur le Wi-Fi local, aucun hotspot n’est nécessaire ; sinon un bouton permet de
     démarrer le hotspot. Les réglages manuels restent disponibles dans un volet replié.
  2. **Connexion Internet** — bouton « Créer le QR Internet » (ou « Enregistrer l’URL et
     créer le QR » si aucune URL n’est configurée).
- **Clé API par appareil** : chaque appairage réussi génère une clé forte
  (`gt_live_…`), stockée uniquement sous forme de hash SHA-256 côté desktop. La réponse
  d’appairage renvoie la clé brute une seule fois, ainsi que `connect_url` /
  `web_address`, `gateway_url` et les `endpoints`.
- **Authentification** : le pont accepte `X-API-Key` (et garde `Authorization: Bearer`
  pour compatibilité). Clé révoquée → `403 api_key_revoked`.
- **Serveur compagnon** : boutons « Démarrer le serveur » / « Arrêter le serveur »,
  statut en direct et champ « URL passerelle Internet ».
- **Liste des téléphones** : bouton « Actualiser la liste », compteur d’appareils et
  colonne « Clé API » (préfixe masqué, jamais le hash).
- **Tests** : `tests_web/test_mobile_bridge.py` couvre la passerelle, le démarrage/arrêt,
  l’appairage Internet, l’authentification par clé API et la révocation.

## Assistant : suggestions contextuelles et historique des conversations (2026-11-26)

- **Suggestions non statiques** : les puces de suggestion ne s'affichent plus que sur
  une conversation vide (nouvelle conversation) et disparaissent dès que l'utilisateur
  envoie son premier message.
- **Historique des conversations** : nouveau panneau accessible depuis l'en-tête de
  l'assistant. L'utilisateur peut créer, renommer, supprimer et épingler ses
  conversations. Les conversations épinglées remontent en tête de liste, les autres
  sont triées par dernière activité.
- **Persistance locale** : titres, messages, épinglage et conversation active sont
  conservés dans `localStorage` (`gt_asst_conversations_v1`), avec titrage automatique
  à partir du premier message et plafonnement de l'historique.

## Assistant hors ligne : architecture modulaire, `assistant.bin` chiffré & repositionnement (2026-11-25)

- **Arbre de connaissances modulaire** : le dossier `dataset/` (config + `tools/` +
  `training.json` / `responds/` / `reports/` par langue, FR+AR actifs, EN en veille) est
  désormais compilé puis **chiffré (Fernet+zlib)** dans `asstant/assistant.bin`
  (payload `dataset.enc`, format `JEVBIN01`). Le bundle est le seul artefact de
  connaissance à l'exécution — aucun JSON texte n'est expédié.
- **Réorganisation** : `dataset/` et les JSON legacy (`bot_knowledge.json`,
  `manual_catalog.json`) ont été regroupés sous **`asstant/dataset/`** pour tenir le
  projet propre (tout ce qui concerne l'assistant vit dans `asstant/`). Chemins
  corrigés : `asstant/farm_bot.py` (defaults + `validate_dataset_tree`),
  `scripts/build_jev_router.py`, `scripts/migrate_dataset.py`.
- **Nouveaux handlers** : `calculate_profit` (fenêtres aujourd'hui / hier / semaine /
  mois, FR+AR) et les rapports multi-blocs `cow_health_report` / `daily_profit_report`
  (blocs conditionnels `status_good/warning/critical` + lignes répétées + alertes).
- **Validation & tests** : `validate_knowledge()` vérifie maintenant aussi l'arbre
  `asstant/dataset/` (`validate_dataset_tree`) ; `tests/test_farm_assistant.py`
  couvre le déchiffrement + intégrité SHA-256, le zéro-JSON, le routing FR/AR,
  les calculs de `calculate_profit` et les blocs conditionnels.
  Suite : `39 passed, 86 subtests passed`.

## Bouton « إعادة حساب الخلطة » et filtre stock sur la page Rationnement (2026-11-23)

- **Nouveau bouton « اعادت حساب الخلطة »** (Recalculer le mélange) sur la page
  « الحصص الغذائية » : recharge la page, ce qui déclenche côté serveur la
  resynchronisation du stock depuis « جرد المخزون الحالي » (`fodder_feeds`)
  puis le recalcul du mélange optimal.
- **Tableau « الأعلاف المتاحة »** : les aliments affichés proviennent
  exclusivement de l'inventaire fourrager où le stock (unités) est strictement
  positif (`fodder_feeds.stock_units > 0`). Les aliments sans stock restent
  masqués (option « Afficher aussi les aliments sans stock (0) » disponible).
- **Tests** : suite complète `158 passed, 61 subtests passed`.

## Parcs = groupes, poids des vaches et affectation automatique (2026-11-23)

- **Un parc par groupe** : chaque groupe de rationnement possède un parc qui
  porte son nom (`pens.group_id`, `pens.name` = nom du groupe). La page
  « Parcs » affiche désormais les groupes et leurs vaches (un parc = un groupe),
  et non plus des parcs/catégories indépendants. Les parcs existants sont
  rattachés à un groupe par nom ; les groupes sans parc en reçoivent un
  automatiquement (`G1`, `G2`, …). `sync_group_pens()` est idempotent.
- **Poids des vaches** : nouveau champ « Poids (kg) » dans la fiche vache
  (création et modification). La valeur est enregistrée dans la table
  `weights` (typiquement au jour de la saisie) et la dernière pesée est
  affichée dans la liste du troupeau, la fiche et l'export PDF de la fiche.
- **Affectation automatique par période** : chaque vache est affectée au
  groupe dont la période (calculée depuis les seuils configurables
  `inra_requirements.phase_rules` / paramètres) couvre son nombre de jours
  depuis le dernier vêlage. Le tarissement (phase 4) est prioritaire dès que
  la date de tarissement est atteinte ou que le vêlage est prévu dans la
  fenêtre configurée. Une vache hors de toute période (ou sans date de
  vêlage) n'est pas déplacée et apparaît sous « Vaches sans groupe ».
- **Cohérence** : l'affectation se fait à l'ouverture de la page Troupeau,
  après création/modification d'une vache ou d'un groupe, et via
  `assign_cows_to_groups()`. La suppression d'un groupe est bloquée tant que
  des vaches ou un parc occupé y sont rattachés.
- **Tests** : `tests/test_group_pens_and_weights.py` (parc par groupe,
  idempotence, affectation par jours en lait, tarissement, poids, déplacement
  manuel, suppression).

## Période (phase) des groupes de rationnement (2026-11-23)

- **Nouveau champ « Période (phase de lactation) »** dans le formulaire de
  création et de modification d'un groupe de vaches : phase 1 (début de
  lactation), phase 2 (milieu), phase 3 (fin) ou phase 4 (tarissement).
- **Stockage** : la colonne `cow_groups.physio_state` existait déjà dans les
  calculs (`services.nutrition`) mais n'était pas enregistrée ; migration
  minimale et automatique, avec reprise des groupes existants d'après leur nom
  et leur objectif laitier (modifiable ensuite).
- **Affichage** : la période et sa plage en jours (calculée depuis les seuils
  configurables `inra_requirements.phase_rules`) apparaissent dans la liste des
  groupes et sur la page Rationnement.
- **Tests** : `tests/test_cow_group_timeframe.py` (colonne, migration,
  formulaire, bornes de la période).

## Assistant hors ligne : outils de calcul (2026-11-22)

- **Nouveaux outils de l'assistant** : la conversation peut maintenant appeler
  les moteurs de calcul de l'application au lieu de recopier les formules :
  meilleure ration/lot d'un groupe (optimiseur LP existant), besoins
  nutritionnels du groupe, prévision et pénuries de stock d'aliments,
  indicateurs de reproduction (conception, IA par conception, gestation,
  vêlages, intervalle entre vêlages), GMQ/croissance, coûts et marge, résumé du
  troupeau et production laitière.
- **Groupes stricts** : une demande explicite (`G4`, `T1`, `B12`, « groupe 4 »)
  ne retombe jamais sur un autre groupe si le code/nom n'existe pas ; la
  réponse liste les groupes disponibles. Les suggestions de l'assistant
  utilisent un groupe réel de la base (jamais `G1` codé en dur).
- **Multilingue** : intentions, exemples et réponses EN/FR/AR dans
  `bot_knowledge.json` ; les noms d'aliments suivent la langue de l'utilisateur
  (`name_fr` / `name_ar`). Les groupes sont résolus par code (`G1`), par nom ou
  par description (« haute production », « vaches taries », « 30 L »).
- **Repli robuste** : si le moteur d'optimisation SciPy est indisponible,
  l'assistant renvoie une explication et les besoins restent calculés ; les
  groupes inconnus sont signalés avec la liste des groupes disponibles.
- **Tests** : `tests/test_farm_assistant.py` couvre la validation du knowledge
  base, la classification multilingue, l'extraction des entités et les huit
  calculateurs sur une base temporaire.

## Interface classique retirée (2026-11-18)

- **Une seule interface** : l'application démarre toujours sur le frontend web
  (QtWebEngine). Le repli automatique vers PyQt5 et les commutateurs
  `--frontend=qt|web|auto`, `GT_FRONTEND` et le paramètre « frontend » ont été
  supprimés ; `webui/launcher.py` ne conserve que la détection, la sonde
  sous-processus, la sentinelle et le lancement.
- **Écran d'erreur** : si QtWebEngine est absent, si la sonde échoue, si le
  moteur plante ou si le pont JS ne répond pas, l'écran de chargement affiche
  « La vue Web est absente de cette machine. » avec un bouton
  « Quitter l'application » (plus aucune bascule vers l'ancienne interface).
- **Nettoyage** : `chrome.py`, `pages.py`, `theme.py`, `widgets.py`, `charts.py`
  et `notifier.py` sont archivés dans `legacy_classic/` (ainsi que les tests
  classiques associés) ; `print_html` a été extrait dans `webui/printing.py` et
  `localization.py` reste partagé (import QFluentWidgets rendu facultatif).
  Dépendances retirées : `PyQt-Fluent-Widgets`, `customtkinter`, `darkdetect`,
  `colorthief`, `matplotlib`, `opencv-python`, `pandas`, `pyarrow`.
- **Tests** : `tests_web/e2e_startup.py` couvre désormais 7 scénarios
  (démarrage web, WebView forcé, import impossible, sonde en échec, plantage
  natif, pont muet, sentinelle) ; `pytest tests_web` reste à 13 tests.

## Barre de titre native Windows (2026-11-18)

- **Fenêtre sans cadre Qt** (`webui/window.py`, `AppWindow` basé sur
  `qframelesswindow.FramelessWindow`) : la barre de titre Qt est masquée et
  remplacée par une barre dessinée dans le WebView (52 px, fond papier et
  variante sombre), alignée sur l'identité visuelle de l'interface.
- **Comportement natif** : `WM_NCHITTEST` renvoie `HTCAPTION` sur toute la
  bande de titre, sauf sur les zones interactives déclarées par le JavaScript
  (`[data-hit]` : boutons, recherche et son menu, cloche, avatar, boutons de
  fenêtre). Déplacement, double-clic agrandir/restaurer, Aero Snap, menu
  système, Alt+F4, redimensionnement par les bords et animation DWM restent
  gérés par Windows (aucune simulation en JavaScript).
- **Organisation fonctionnelle** (reprise de l'interface classique) : marque,
  annulation, sauvegarde, paramètres, recherche globale, alertes, avatar et
  boutons de fenêtre dans la barre de titre ; navigation et actions de page
  inchangées. Le thème (soleil/lune) et la langue (FR/ع) sont désormais des
  boutons de la barre de titre ; les commandes correspondantes de la barre
  latérale ont été retirées (elles restent dans Paramètres).
- **Synchronisation** : les boutons de fenêtre appellent les slots Qt
  (`window_minimize`, `window_toggle_max`, `window_close`) et reçoivent l'état
  réel via `stateChanged` (glyphe agrandir/restaurer). Les zones cliquables sont
  recalculées au redimensionnement et à l'ouverture/fermeture du menu de
  recherche, avec prise en charge du DPI (`lParam` physique / `devicePixelRatio`).
- **Restaurer sans dérive** : `SW_RESTORE` et la position normale Windows
  (`rcNormalPosition`) restituent la géométrie exacte après agrandissement, y
  compris à un DPI fractionnaire (125 / 150 / 200 %), là où le recalcul Qt
  ajoutait quelques pixels.
- **Vérifications** : `WM_NCHITTEST` (bande, boutons, menu de recherche, bords
  redimensionnables), double-clic natif, géométrie maximisée/restaurée,
  captures clair/sombre/arabe/étroit, `pytest tests_web` (13 tests) et les
  fumées 38 routes, formulaires et impressions.

## Parité complète de l'interface web (2026-11-18)

- **Toutes les pages classiques ont un équivalent web fonctionnel** : pilotage,
  troupeau, fiche animal, reproduction, lait, santé, alertes, tâches, coûts
  (rentabilité et production), rationnement, effectif, croissance, parcs,
  généalogie, rapports, journal d'audit, paramètres, à propos. L'interface
  PyQt5 a ensuite été retirée (voir « Interface classique retirée » ci-dessus).
- **CRUD générique** (`webui/schema.py`, `webui/api.py`) pour les tables
  secondaires : aliments, groupes de vaches, parcs, alertes, campagnes
  sanitaires, pesées, soins, effectif mensuel, naissances prévues, lait,
  paiements du lait, transactions et coûts. Validation, valeurs par défaut,
  listes de choix et enrichissement (libellés, numéros d'animaux) restent côté
  Python ; le JS ne fait qu'afficher et transmettre la saisie.
- **Imports / exports / impression** : CSV et Excel par table, imports des
  relevés de lait, analyses d'aliments, coûts et effectif, impression des
  fiches animal, résumés hebdomadaires, rapports et tableaux, enregistrement
  de fichiers et choix de dossier via le pont Qt.
- **Paramètres complets** : mêmes seuils et interrupteurs que l'interface
  classique, notifications de test, langue FR/AR, dossier de copie, sauvegarde
  immédiate, valeurs par défaut.
- **Thème sombre** : bascule clair/sombre dans la barre latérale et les
  paramètres, conservée sur l'appareil (`localStorage`, application avant
  peinture). Jetons de couleur dédiés pour les tableaux, dialogues, étiquettes,
  champs et graphiques.
- **Navigation groupée** (Pilotage, Troupeau, Suivi, Gestion, Données,
  Système) avec recherche par numéro, badge d'alertes, annulation et
  sauvegarde. Toutes les pages sont accessibles sans ouvrir PyQt5.
- **Compatibilité QtWebEngine 5.15 (Chromium 83)** : espacements flexibles sans
  `gap`, pas d'`aspect-ratio`, `:is()` ni `:has()` ; correctifs de focus des
  dialogues et des rangées d'étiquettes.
- **Interface arabe complète** : libellés statiques et dynamiques (formulaires,
  tableaux, paramètres, rapports, impressions, types d'alertes et valeurs de
  listes) traduits, avec mise en page RTL sur toutes les pages.
- **Tests** : `pytest tests_web` (13 tests) et vérifications Qt des 38 routes,
  des formulaires, des impressions et de la persistance du thème.

## Effectif manuel & bascule AR/FR (2026-11-17)

- **Nouvelle page « Effectif »** : comptage mensuel saisi par catégorie
  (C1–C6, COW), naissances prévues avec **nombre explicite**, calcul jour par
  jour, graphique d'évolution, écran de contrôle (mois manquants, report du
  dernier mois, catégories incomplètes, dates ou nombres invalides) et tableau
  des phases de lactation des vaches enregistrées.
- **Schéma** : deux tables ajoutées — `effectif_monthly(month, category,
  head_count, notes)` (unique par mois/catégorie) et `expected_births(date,
  number_of_births, notes)` (unique par date). Migration idempotente
  (`CREATE TABLE IF NOT EXISTS`), aucune donnée existante supprimée. Ajout
  facultatif de `categories.name_fr`, `feeds.name_fr` et `feeds.name_ar`, puis
  rétro-remplissage des valeurs vides seulement. Détail : `docs/EFFECTIF_MAPPING.md`.
- **Moteur** (`services/effectif.py`, sans Qt) : l'effectif de base vient
  uniquement de `effectif_monthly` (report du dernier mois connu), les
  naissances uniquement de `expected_births`. Les cohortes vieillissent
  C1 → C2 → C3 → C4 → C5 avec les mêmes seuils que `services.core.get_category`.
  Aucun effectif par défaut, aucune date de vêlage répartie automatiquement,
  aucune hypothèse « un veau par vêlage ».
- **Import / export** : import Excel (`.xlsx`/`.xlsm`) ou CSV aux formats large,
  long, naissances ou combiné ; modèle téléchargeable en français ou arabe, CSV
  ou Excel ; export Excel de l'effectif et des naissances ; pré-remplissage
  depuis les animaux sur confirmation explicite.
- **Rapports** : la section « Structure du troupeau » utilise l'effectif manuel
  dès qu'il existe (`source: "effectif"`) et retombe sinon sur les animaux
  enregistrés (`source: "animals"`), donc les rapports existants restent
  valables. Les coûts et l'alimentation par tête suivent le même effectif.
- **Exports PDF/Excel** : libellés, en-têtes, noms de feuilles et sens de
  lecture (RTL en arabe) suivent la langue choisie ; le français reste la
  valeur par défaut.
- **i18n** : nouvelles clés françaises/arabes pour la page, ses avertissements
  et les exports ; les chiffres affichés en arabe restent en 0-9 (normalisation
  centralisée dans `localization.translated`).
- **Tests** : nouvelle suite `tests/test_effectif.py` (schéma/migration, CRUD,
  moteur, cohortes, validation, import/modèle Excel & CSV, lactation, rapports,
  exports, page Qt et RTL). Suite complète : **106 → 124 tests**, tous en vert.

## Correctif — démarrage (2026-11-17)

- **La commande se fermait sans afficher l'application** : la commande `python`
  pointait vers le Python global 3.15.0b1, incompatible avec les roues
  binaires installées (plantage natif `0xC0000005` pendant l'import de
  `qfluentwidgets`/`scipy`, après ~5 s). `app.py` détecte maintenant un
  interpréteur différent du venv du projet et se relance avec
  `.venv\Scripts\python.exe` (Python 3.12).
- Ajout de `run.bat` pour lancer l'application avec le bon interpréteur
  (PowerShell : `.\run.bat`, ou double-clic).
- Démarrage plus rapide : les imports lourds (`pages`, `charts`, matplotlib)
  sont chargés juste après l'affichage de l'écran de démarrage, qui apparaît
  environ 1 s plus tôt. La fenêtre principale s'ouvre ensuite en ~3,5 s.
- Documentation README/MANUEL mise à jour (installation avec Python 3.12).

## Correctif — interface (2026-11-17)

- **Généalogie** : le texte de l'arbre (`QTreeWidget`, widget Qt brut) restait noir
  en thème sombre, donc illisible sur le fond sombre. Il suit maintenant la
  couleur du thème (`#e8eaed` en sombre, `#2b2f36` en clair) et se met à jour
  immédiatement lors du basculement clair/sombre.
- **Barre du haut** : « Importer depuis Excel », « Annuler la dernière
  modification » et « À propos » y sont déplacés en icônes avec infobulles.
  « Paramètres » et « Sauvegarder la base » ne sont plus dans la barre latérale
  (ils existaient déjà dans la barre du haut). La barre latérale ne garde que
  les 18 pages de travail.

## v2.0 — branche `feature/farm-v2` (2026-11-16)

Réécriture en 9 phases : schéma unifié, moteur de catégories/parcs, alertes
persistées, croissance et généalogie, reproduction, nutrition INRA, coûts,
rapports comparés, nouvelles pages et tests de charge. Suite de tests :
**57 → 106 tests** (tous en vert).

### Phase 0 — Préparation
- Branche `feature/farm-v2`, sauvegarde de la base de production.
- `config.py` : GESTATION_DAYS = 283, DEFAULT_BW = 650, MAX_AI_ATTEMPTS = 3,
  PREGNANCY_CHECK_DAYS = 35, HEAT_RETURN_WINDOW = (18, 24),
  DRYING_OFF_DAYS_BEFORE_CALVING = 60.
- pytest + `tests/` + fixtures ; règle de dates : tout en `date`, jamais de chaîne.
- Couche `services/` pure (calculs testables, pas d'UI).

### Phase 1 — Schéma et migrations
- `animals` : dam_id, sire_id / semence, birth_date, sex, status,
  current_category_code, current_pen_id ; tables `categories`, `pens`,
  `pen_movements`, `weights`, `repro_events`, `feeds`, `inra_requirements`,
  `rations`/`ration_items`, `milk_records`, `costs`, `reports`.
- Backfill de `current_category_code` ; index (animal_id, date) sur
  `weights` et `repro_events`.

### Phase 2 — Moteur de catégories et parcs
- `services.core.get_category` (C1–C6, COW) et sous-états C5-A/C5-B/C6-A/C6-B
  dérivés des événements (C5-A = avant 1re IA, C6-B = 2–3 dernières semaines) ;
  `refresh_categories` avec journal `category_history` ; `suggest_pen`,
  `move_animal` (complet/indisponible = bloquant, catégorie inadaptée =
  avertissement), vue d'occupation.

### Phase 3 — Moteur d'alertes partagé
- Table `alerts` (type, animal, message, gravité, échéance, statut) avec
  index de dédoublonnage ; registre de vérifications + horodateur (au
  démarrage et quotidien) ; badge cloche + liste filtrable ; interface de
  canaux optionnels (e-mail/Telegram/SMS) prête à brancher.

### Phase 4 — Croissance et généalogie
- Saisie des pesées (validation âge/date), `gmq`, `gmq_per_category`
  (interpolation aux frontières 90/180/270/365 j), `gmq_between_weighings`,
  cibles de croissance éditables, alerte « GMQ bas », courbes
  (poids/âge + frontières + référence, GMQ par catégorie, moyenne de groupe).
- `db.record_calving` crée automatiquement la fiche veau (mère, semence,
  C1, pesée de naissance) ; `create_calf`, `get_pedigree` (3 générations),
  `get_offspring` ; page Généalogie (arbre + descendants avec GMQ).

### Phase 5 — Reproduction
- Dialogue unique pour chaleur / IA / diagnostic / vêlage / avortement avec
  contrôles métier (`validate_repro_event`) : éligibilité âge/poids des
  génisses, diagnostic avant 28 j, vêlage sans gestation (avertissement).
- Calculs : date de vêlage attendue, tarissement, intervalles IA (18–24 j),
  vêlage→1re IA, vêlage→conception, intervalle entre vêlages ; IA « fertile »
  → C5 → C6 + date de vêlage.
- KPI avec filtres de période ; alertes (retour chaleur 18–24 j, diagnostic
  30–35 j, 3 IA sans gestation = critique, vêlage/tarissement à échéance,
  jours sans IA configurable, génisse prête mais non inséminée) persistées
  et annoncées par la cloche.

### Phase 6 — Nutrition INRA
- `services.nutrition` : besoins par état physiologique (présets début/plein/
  fin de lactation + tarissement, BW 650 kg par défaut), capacité
  d'ingestion, couverture ration, optimisation LP (UFL/PDI/Ca/P/Mg + fibres,
  facteur limitant signalé), rations veaux/génisses C1–C6 avec besoins de
  croissance, alertes (analyse périmée, capacité dépassée, déséquilibre
  protéines) ; tables INRA en base (éditables, pas de nombres codés).
- RationPage : import CSV des analyses d'aliments, colonne « Analyse du »,
  dialogue du lot : lait max (énergie/protéine/ingestion), coût vache/jour,
  enregistrement de ration, coût du lot (têtes × jours), coût alimentaire.

### Phase 7 — Coûts de production
- Saisie + import CSV (catégories validées ligne par ligne), coûts
  alimentaires calculés depuis les rations (séparés des coûts manuels),
  affectation par groupe/catégorie/parc, KPI (coût/vache/j, part
  alimentation, coût/litre, marge via prix du lait), coût de remplacement
  des génisses (coûts avant 1er vêlage).

### Phase 8 — Rapports et comparaison
- `herd_report` (8 sections) + période précédente ; bornes calendaires
  mensuel/semestriel/annuel ; `compare` avec sens meilleur/pire par
  indicateur ; barres comparées + tendance ; export PDF (ReportLab, police
  arabe auto-détectée, façonnage reshaper + bidi) et Excel ; archivage
  ré-ouvrable.

### Phase 9 — UI, tests, release
- **3 nouvelles pages** (20 pages au total) :
  - **Parcs & catégories** : CRUD des parcs, effectif/capacité (état
    « plein »), carte de composition du troupeau par catégorie avec parc
    conseillé, déplacement manuel avec les validations de `db.move_animal`
    (suppression d'un parc occupé impossible).
  - **Fiche animal** : identité/situation (catégorie + sous-état, parc),
    courbe de poids avec frontières et cible, GMQ par catégorie vs cibles
    (« OK » / « Sous cible »), généalogie 3 générations, chronologie des
    événements de reproduction.
  - **Alertes** : alertes persistées filtrables par gravité/statut/type,
    colonne parc de l'animal, actions Terminée / Ignorer / Réouvrir.
- Traductions : labels arabe regroupés dans `localization.py` (fichier unique,
  dictionnaire `AR` + `NAV`) ; contenu en RTL, navigation et chrome en LTR
  (vérifié par test offscreen).
- Tests des flux : `tests/test_integration_flow.py` (vêlage → veau →
  catégorie → parc → pesée → GMQ), `tests/test_phase9_pages.py` (3 pages
  offscreen + couverture AR + RTL), `tests/test_phase9_performance.py`.
- **Charge** (5 000 pesées + 2 050 événements, SQLite local) :
  `herd_report` mensuel **0,14 s**, `repro_animals` + `repro_alerts`
  **0,10 s**, `refresh_categories` du troupeau **0,01 s**,
  `gmq_per_category` (1 animal) **< 0,01 s** — bornes de test : 10–60 s.
- **Répétition de migration** (`scripts/migration_rehearsal.py`) sur copie de
  la base de production : 18 animaux / 87 vaches / 131 événements /
  24 aliments, zéro ligne modifiée par les migrations, backup vérifié.
- Sauvegarde pré-release : `~/.gestion_troupeau/backups/
  troupeau_2026-11-16_pre_v2.0.db` ; tag local `v2.0` (aucun remote
  configuré — le tag est local jusqu'à publication).

### Changements d'API notables
- `db.repro_animals()` (animaux + `repro_events` + `has_calved`).
- `services.core.weight_curve_data`, `services.repro.repro_alerts`,
  `services.costs.feed_cost_entries/cost_kpis/scale_ration_to_pen`,
  `services.reports.herd_report/compare`, `services.report_export`.
- `requirements.txt` : reportlab, arabic-reshaper, python-bidi.
