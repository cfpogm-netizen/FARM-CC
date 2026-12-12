# Gestion de Troupeau Laitier
# assitant is Potion-128M
## Lancer

    .\.venv\Scripts\python.exe app.py      # PowerShell
    run.bat                                 # ou double-clic sur run.bat

`app.py` se relance automatiquement avec le Python du venv du projet (`.venv`)
si la commande `python` pointe vers un interpréteur global incompatible (par
exemple un Python sans roues binaires pour PyQt6/scipy), qui faisait planter
l'application au démarrage sans message d'erreur.

## Installation

    py -3.12 -m venv .venv        # Python 3.11 à 3.14 (PyQt6 fournit des roues abi3)
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

Le moteur WebView utilise **PyQt6** + **PyQt6-WebEngine** (et non plus PyQt5 /
PyQtWebEngine, qui n'ont pas de roues binaires pour Python 3.14).

Si un ancien environnement contenait PyQt5, repartez d'un venv propre (ou
désinstallez `PyQt5 PyQt5-Qt5 PyQt5-sip PyQt5-Frameless-Window PyQtWebEngine
PyQtWebEngine-Qt5`) : les paquets `*-Frameless-Window` partagent le même module
`qframelesswindow`.

Remplacez TOUS les anciens fichiers .py par ceux de ce dossier (ils fonctionnent ensemble).
Votre base est stockée dans le dossier de l'application (`Data/troupeau.db`), et toute
base existante (`~/.gestion_troupeau/troupeau.db`) y est reprise automatiquement : les nouvelles tables
(lait par vache, notifications) sont créées automatiquement au premier lancement.
Un journal d'événements est également créé et rempli automatiquement avec les dates de reproduction,
de tarissement et de naissance déjà enregistrées. Les colonnes historiques restent synchronisées
avec ce journal afin de préserver les écrans et calculs existants pendant la migration.
La page « Santé » permet de consigner maladies, traitements, visites vétérinaires, vaccinations,
mammites et comptages de cellules somatiques, de suivre les délais de retrait du lait et de planifier
les campagnes sanitaires.

Les pages « Reproduction avancée », « Production laitière », « Tâches », « Coûts et rentabilité »,
« Croissance » et « Historique » ajoutent les événements reproductifs et les veaux liés aux vêlages,
les relevés individuels / imports CSV et la qualité du lait, les rappels, les paiements laitiers, les
coûts, les poids, les photos des vaches et l'annulation des dernières modifications.
Les marges individuelles sont indicatives : elles ne sont calculées qu'à partir des relevés individuels,
des prix saisis et des coûts affectés à un animal. Le classement de réforme est un repère, pas une
recommandation vétérinaire.

La page « Effectif » permet de saisir un comptage mensuel par catégorie (C1–C6, COW)
et des naissances prévues avec un nombre explicite. Le moteur jour par jour ne lit que
ces deux sources, reporte le dernier mois connu quand un mois manque, fait vieillir les
cohortes C1 → C2 → C3 → C4 → C5 et calcule les phases de lactation à partir des dates
réelles. Import Excel/CSV (modèle AR/FR téléchargeable), export Excel, pré-remplissage
explicite depuis les animaux. Aucun effectif (« 35 vaches », « 19 génisses ») n'est
supposé, et les rapports utilisent l'effectif manuel en priorité. Voir
`docs/EFFECTIF_MAPPING.md` pour le mapping schéma et les notes de migration.

Une sauvegarde quotidienne est créée automatiquement dans `backups` à côté de la base; un second
dossier (par exemple une clé USB) peut être choisi dans Paramètres. Les poids d'un même animal le
même jour sont remplacés plutôt que dupliqués. Les exports hebdomadaires utilisent l'aperçu
d'impression, où « Enregistrer en PDF » est disponible.

L'interface est disponible en français et en arabe (RTL) dans Paramètres. La page « À propos »
présente un guide d'utilisation. Au démarrage, un écran animé indique le chargement de l'application.
L'application s'ouvre sur l'interface web moderne (QtWebEngine), qui reprend toutes les
pages et fonctions de l'ancienne interface PyQt5. Si le moteur WebView est absent ou refuse de
démarrer, un écran d'erreur « La vue Web est absente de cette machine. » s'affiche avec un bouton
« Quitter l'application » : il n'y a plus d'interface de secours.
L'authentification avec rôles, les alertes Telegram/SMS/WhatsApp et une interface mobile/QR ne sont
pas inclus dans cette version; ils nécessitent une politique de comptes et/ou des services externes.

## v2.0 (branche feature/farm-v2)

Le moteur complet décrit dans todo.md (phases 0–9) est livré : schéma unifié (animaux,
parcs, pesées, événements de reproduction, coûts, rapports), catégories C1–C6/COW avec
sous-états, alertes persistées, croissance et généalogie, KPI de reproduction, nutrition
INRA avec optimisation LP, coûts de production et rapports comparés (PDF/Excel, arabe RTL).
Trois nouvelles pages : « Parcs & catégories », « Fiche animal » et « Alertes » ; la page
« Effectif » (comptage manuel) porte le total à 21 pages. Voir docs/MANUEL.md (usage).
Répétition de migration : scripts/migration_rehearsal.py.

Fichiers : app.py (démarrage + écran de chargement/erreur) → backend/ (hôte Qt + API Python)
↔ frontend/ (HTML/CSS/JS, rangé par domaine : pilotage, animals, crops, farm,
extensions, system) → backend/core/ (métier, base,
import Excel). Voir `docs/MODULE_MAP.md`.
L'ancienne interface PyQt5 est conservée, inutilisée, dans `legacy_classic/`.

Création d'un .exe (Windows) :
    pip install pyinstaller
    pyinstaller --noconfirm --clean packaging/app.spec
