# Manuel utilisateur — Gestion de Troupeau Laitier v2.0

Application de gestion de ferme laitière (PyQt, base SQLite locale dans
`Data/troupeau.db` à côté de l'application). Interface en français et en arabe (RTL).

## Démarrer

```
py -3.12 -m venv .venv        # Python 3.11 à 3.14 (PyQt6)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Sous Windows, `run.bat` fait la même chose (double-clic possible).
`app.py` détecte un interpréteur global incompatible et se relance tout seul avec
le Python du venv du projet ; utilisez donc toujours le Python du `.venv`.
Le moteur WebView s'appuie sur PyQt6 + PyQt6-WebEngine (compatible Python 3.14).

L'interface s'affiche dans une fenêtre sans cadre Qt : la barre de titre (marque, annulation,
sauvegarde, paramètres, recherche, alertes, avatar, boutons réduire/agrandir/fermer) est dessinée par
l'application et se comporte comme une barre de titre Windows (déplacement, double-clic, snap,
redimensionnement). Le thème clair/sombre et la langue FR/AR sont accessibles dans cette barre et dans
**Paramètres**.

Si le moteur WebView (QtWebEngine) n'est pas installé, l'application affiche
« La vue Web est absente de cette machine. » avec un bouton « Quitter l'application » :
réinstallez les dépendances (`pip install -r requirements.txt`).

Votre base existante est conservée : les tables nouvelles sont créées
automatiquement au premier lancement (vérification : `scripts/migration_rehearsal.py`).
Une sauvegarde quotidienne est écrite dans `Data/backups` ; un second
dossier (clé USB) est selectable dans **Paramètres**.

## Navigation (21 pages)

| Groupe | Pages |
| --- | --- |
| Vue d'ensemble | Tableau de bord, Tâches, Alertes |
| Animaux | Vaches & reproduction, Génisses, Veaux, Effectif, Fiche animal |
| Suivi | Production laitière, Croissance, Santé |
| Reproduction | Reproduction avancée, Généalogie |
| Élevage | Parcs & catégories |
| Alimentation | Rationnement |
| Argent | Coûts de production, Rapports et comparaison |
| Système | Historique |

La barre du haut regroupe : **Ajouter**, **Importer depuis Excel**, **Annuler la
dernière modification**, **À propos**, **Préférences** et **Sauvegarder la base**
(les cinq derniers en icônes avec infobulle au survol). « À propos » et
« Paramètres » ne figurent donc plus dans la barre latérale.

## Flux principaux

### Vêlage →veau → parc → pesée
1. **Vaches & reproduction** : enregistrez le vêlage (dialogue Reproduction).
   La fiche du veau est créée automatiquement (numéro, naissance, mère,
   semence du dernier IA) avec sa pesée de naissance.
2. **Parcs & catégories** : le veau est classé C1 ; le tableau « Composition du
   troupeau par catégorie » indique le parc conseillé pour chaque catégorie.
   Sélectionnez le parc, choisissez l'animal dans « Animal à déplacer », puis
   **Déplacer ici**. Un parc complet ou fermé bloque le déplacement ; une
   catégorie inadaptée passe avec un avertissement.
3. **Croissance** (ou **Fiche animal**) : saisissez les pesées. Le GMQ par
   catégorie est calculé (première/dernière pesée de chaque bande,
   interpolation aux frontières) et comparé aux cibles ; un alerte « GMQ bas »
   est créée si la croissance passe sous la cible de la catégorie.

### Reproduction
**Reproduction avancée** : chaleur, insémination, diagnostic, vêlage, avortement
(un seul dialogue, avec contrôles métier : âge/poids, délai de 28 j entre IA et
diagnostic, vêlage sans gestation = avertissement). Les KPI (taux de conception,
IA par conception, intervalles) et les alertes (retour chaleur 18–24 j,
diagnostic à 30–35 j, 3 IA sans gestation, vêlage/tarissement à échéance) sont
recalculés à chaque consultation et persistés dans **Alertes**.

### Alertes
La page **Alertes** liste les alertes persistées, filtrables par gravité, statut
et type, avec le parc de l'animal concerné. Actions : **Terminée**, **Ignorer**,
**Réouvrir**. La cloche de la barre de titre affiche le nombre d'alertes non lues.

### Effectif (comptage manuel et projections)
**Effectif** remplace tout comptage supposé par des chiffres saisis :

1. Choisissez le mois (format `AAAA-MM`) puis **Ajouter un effectif** pour
   chaque catégorie (C1…C6, COW). Un mois sans saisie reprend automatiquement
   le dernier mois connu — l'écran de contrôle le signale.
2. **Naissances prévues** : ajoutez une date et un **nombre de naissances**
   explicite (jamais « un veau par vêlage »). Les dates de vêlage détectées
   dans la reproduction restent des suggestions : le nombre de veaux est
   toujours saisi par vous.
3. Le graphique et les cartes calculent jour par jour : effectif de base +
   naissances du jour, puis vieillissement des cohortes C1 → C2 → C3 → C4 → C5
   (mêmes seuils d'âge que la classification des animaux). Un comptage mensuel
   est un instantané de début de mois : quand vous saisissez un mois plus récent,
   les naissances antérieures sont considérées comme déjà comprises dans ce
   comptage (pas de double comptage). Le tableau des phases de lactation (pic,
   décroissance, tarissement, pré-vêlage) est calculé à partir des dates de
   vêlage et d'insémination réelles.
4. **Importer un fichier Excel ou CSV** accepte les formats large
   (`month, C1…COW`), long (`month, category, head_count`), naissances
   (`date, number_of_births`) et combiné (modèle). **Télécharger le modèle**
   produit le même fichier en français ou en arabe, en Excel ou CSV.
   **Exporter Excel** écrit l'effectif mensuel et les naissances prévues ;
   **Pré-remplir depuis les animaux** est une action explicite (confirmation
   demandée) qui reprend les animaux réellement enregistrés pour le mois choisi.

Les rapports utilisent l'effectif manuel dès qu'il existe (source
« effectif ») et retombent sinon sur les animaux enregistrés, ce qui préserve
les rapports existants.

### Alimentation et coûts
**Rationnement** : besoins du lot (état physiologique, production, gestation),
équilibre ration vs besoins, optimisation LP (UFL/PDI/Ca/P/Mg, capacité
d'ingestion), coût par vache/jour, export en PDF. Les cibles de croissance des
veaux/génisses (C1–C6) utilisent la même moteur avec besoins de croissance.
**Coûts de production** : saisie + import CSV, coûts alimentaires calculés depuis
les rations (têtes × jours), part de l'alimentation, coût/litre, marge (prix du
lait dans Paramètres), coût de remplacement des génisses.

### Rapports
**Rapports et comparaison** : rapport mensuel / semestriel / annuel (8 sections),
période précédente affichée en regard (meilleur/pire selon l'indicateur),
export PDF (police arabe gérée) et Excel, archivage ré-ouvrable.

## Paramètres utiles

- **Langue** : Français / Arabe (le contenu passe en RTL ; la navigation reste
  à gauche). Les exports PDF/Excel, les en-têtes et les noms de feuilles suivent
  la langue choisie ; les chiffres restent en 0-9 dans les deux langues.
- **Prix du lait** (DA/L) : requis pour les marges et le coût/litre.
- **Jours sans IA après vêlage** (60–80) : règle d'alerte configurable.
- **Sauvegarde** : dossier de sauvegarde secondaire, base sauvegardée à la volée.

## Dépannage

- **La commande se ferme toute seule / aucun message** : la commande `python`
  pointait vers un interpréteur incompatible. `app.py` relance maintenant
  automatiquement le venv `.venv`. Sinon lancez `run.bat` ou
  `.\.venv\Scripts\python.exe app.py`.
- **Écran de chargement long** : le comptage de pesées/événements à froid est
  normal (< 1 s pour 5 000 pesées, voir CHANGELOG). Le premier démarrage peut
  aussi être ralenti quelques secondes par l'antivirus qui analyse le venv.
- **Export PDF arabe illisible** : une police arabe (Amiri/Noto/Tahoma) doit
  être présente sur la machine ; sinon le PDF est généré avec la police
  disponible et le façonnage bidi s'applique.
- **Retour en arrière** : **Historique** → « Annuler la dernière modification »
  (journal d'audit), ou restaurez une base de `backups/`.

Pour créer le .exe (Windows) : voir README.md.
