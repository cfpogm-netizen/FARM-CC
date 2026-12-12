# Connexion mobile — Guide d’implémentation

Ce document explique comment fonctionne la connexion entre l’application desktop
(Python + WebView) et l’application téléphone. Il s’adresse à un autre agent qui
devra maintenir ou étendre cette partie.

---

## 1. Vue d’ensemble

Le desktop expose un **pont HTTP mobile** (`MobileBridgeManager`) qui écoute sur le
réseau local, le hotspot Wi-Fi ou une URL publique/tunnel.

Le téléphone :

1. scanne un **QR code** (local ou Internet),
2. appelle `POST /api/mobile/pair` avec le code,
3. reçoit une **clé API**, une **adresse web** et les **endpoints**,
4. utilise ensuite `X-API-Key` (ou l’ancien `Authorization: Bearer`) sur tous les
   endpoints `/api/mobile/*`.

Deux parcours automatiques existent :

- **Local** : le PC est déjà sur le Wi-Fi local → QR avec l’IP LAN. Sinon → démarrage
  du hotspot puis QR avec l’URL du hotspot.
- **Internet** : QR avec l’URL publique/passerelle configurée.

Les réglages manuels (SSID, mot de passe hotspot, port, URL publique, mot de passe
d’accès) restent disponibles dans des volets repliés.

---

## 2. Fichiers concernés

| Fichier | Rôle |
|---|---|
| `backend/core/db.py` | Schéma `mobile_clients` / `mobile_pairing_sessions`, génération et vérification des clés API, CRUD des appareils. |
| `backend/servers/mobile_server.py` | Serveur HTTP mobile, endpoints, authentification, CORS, rate limiting, réponse d’appairage. |
| `backend/api/` | Méthodes exposées au WebView : état connectivité, sauvegarde, QR, start/stop pont, régénération de clé, révocation. |
| `backend/servers/hotspot.py` | Découverte des IP locales, URL hotspot/LAN, validation SSID/URL, contrôle du hotspot Windows. |
| `backend/desktop/host.py` | Démarre `MobileBridgeManager`, expose les hooks `mobile_bridge_status`, `mobile_bridge_sync`, `settings_changed`. |
| `frontend/sections/system/settings.js` | UI Settings → Connectivité (`_connectivityViewSimple`) et handlers JS. |
| `frontend/app.css` | Styles des sections, QR, statuts, tableaux. |
| `frontend/i18n.js` | Traductions FR/AR. |
| `frontend/bridge.js` | Transport JS → Python (`Bridge.call`). |
| `backend/servers/qr_svg.py` | Génération du SVG QR. |
| `asstant/mobile_adapter.py` | Adapte les réponses assistant pour le mobile (supprime la navigation desktop, produit des rapports autonomes). |
| `tests_web/test_mobile_bridge.py` | Tests HTTP pairing/auth/gateway/API key. |

---

## 3. Chaîne d’appel simplifiée

```text
Settings UI (frontend/sections/system/settings.js)
  └─ Bridge.call('mobile_generate_pairing', 300, 'local'|'internet')
       └─ FarmApi.mobile_generate_pairing (api.py)
            ├─ db.create_mobile_pairing_session(connection_type)
            └─ _build_pairing_qr_payload(cfg, code, expires, connection_type)
                 └─ hotspot.discover_network_endpoints(...)
                 └─ qr_svg.make_qr_svg(...)

Phone
  └─ POST /api/mobile/pair { mode, code, device_id, device_name, user_name, connection_type }
       └─ MobileHandler.do_POST (mobile_server.py)
            ├─ db.consume_mobile_pairing_code(code)
            ├─ db.upsert_mobile_client(...)
            │    └─ db.issue_mobile_api_key(device_id)   # renvoie la clé brute
            └─ réponse { api_key, connect_url, gateway_url, endpoints, ... }

Phone (ensuite)
  └─ GET/POST /api/mobile/... avec X-API-Key
       └─ _require_auth()
            ├─ db.verify_mobile_api_key(key, remote_ip)
            └─ db.verify_mobile_token(token)  # fallback
```

---

## 4. Les deux modes de connexion

### 4.1 Local (Wi-Fi / Hotspot)

Détection dans `_connectivityViewSimple` :

- `srv.endpoints.lan` contient les IP locales du PC.
- `srv.endpoints.hotspot` contient `http://192.168.137.1:<port>` si le hotspot est
  actif.
- `hasLocal = lanUrls.length > 0 || hotspotUrl`.

Comportement :

- **PC déjà connecté au Wi-Fi local** : `hasLocal` est vrai, le bouton
  **Créer le QR local** utilise l’IP LAN. Aucun hotspot n’est nécessaire.
- **Pas de réseau local** : le bouton **Démarrer le hotspot** apparaît. Après
  démarrage, **Créer le QR local** utilise l’URL hotspot.
- **Mode d’écoute `localhost`** : le pont n’est pas joignable depuis le téléphone.
  L’UI affiche un avertissement et renvoie une erreur claire côté serveur.

### 4.2 Internet

- `gateway_url = mobile_gateway_url || mobile_public_url || auto_gateway_url`.
- `auto_gateway_url` est détecté automatiquement depuis la passerelle par défaut
  du modem (`ipconfig` / `ip route`) sous la forme `http://<passerelle>:<port>`.
- **Créer le QR Internet** :
  - sauvegarde l’URL saisie (ou l’URL détectée automatiquement),
  - démarre le pont si nécessaire,
  - génère un QR avec l’URL Internet et le code.
- Si aucune URL n’est configurée et qu’aucune passerelle n’est détectée, le
  bouton devient **Enregistrer l’URL et créer le QR**.

### 4.3 Manuel (fallback)

- Hotspot : SSID + mot de passe + boutons démarrer/arrêter.
- Serveur : port, mode d’écoute, mot de passe d’accès.
- Appairage : code PIN à 6 chiffres ou mot de passe manuel.
- L’appairage manuel par mot de passe utilise `mobile_access_password_hash`
  (scrypt) et reste disponible.

### 4.4 Identité de la ferme et multi-farmes

Chaque installation possède une identité stable :

- `farm_id` : identifiant unique généré une fois (`farm_<8 hex>`), conservé dans
  les settings. Il ne change pas lors d’une réinitialisation des paramètres.
- `farm_name` : nom affiché, par défaut **Cows farm**.
- Coordonnées : téléphone, téléphone 2, e-mail, adresse, logo (data URL).

L’identité est exposée par :

- `FarmApi.meta()` → `farm_id`, `farm`, `print`
- `FarmApi.settings()` → `farm`, `print`
- `mobile_connectivity_state()` → `farm_id`, `farm_name`
- `GET /api/mobile/health` → `farm_id`, `farm_name`
- `GET /api/mobile/status` → `farm_id`, `farm_name`
- `POST /api/mobile/pair` → `farm_id`, `farm_name`
- Le QR d’appairage contient aussi `farm_id`.

**Règle pour l’app téléphone (multi-farmes)** : utiliser `farm_id` comme clé
principale pour séparer les assistants/conversations. Si `farm_id` est absent
(ancienne version), utiliser `farm_name` comme repli. Le téléphone doit afficher
le `farm_name` reçu (`Cows farm`, `Happy Farm`, etc.) pour que l’utilisateur
distingue les fermes.

---

## 5. Schéma de données

### `mobile_clients`

| Colonne | Type | Rôle |
|---|---|---|
| `id` | INTEGER PK | Identifiant interne. |
| `device_id` | TEXT UNIQUE | Identifiant stable du téléphone. |
| `device_name` | TEXT | Nom affiché. |
| `user_name` | TEXT | Nom de l’utilisateur saisi dans l’app mobile. |
| `platform` | TEXT | `android` / `ios` / `web`. |
| `token_hash` | TEXT | Hash SHA-256 du Bearer token (legacy). |
| `pairing_mode` | TEXT | `hotspot` / `lan` / `manual` / `internet`. |
| `last_ip` | TEXT | Dernière IP vue. |
| `last_seen_at` | TEXT | Dernière activité. |
| `created_at` | TEXT | Date de création (alias `paired_at`). |
| `revoked` | INTEGER | 0/1 (legacy, gardé synchronisé). |
| `api_key_hash` | TEXT | Hash SHA-256 de la clé API. |
| `api_key_prefix` | TEXT | Préfixe d’affichage (jamais la clé). |
| `key_generated_at` | TEXT | Date de génération de la clé. |
| `status` | TEXT | `active` / `revoked`. |

Index : `idx_mobile_clients_token`, `idx_mobile_clients_api_key`.

### `mobile_pairing_sessions`

| Colonne | Type | Rôle |
|---|---|---|
| `id` | INTEGER PK | Identifiant. |
| `code` | TEXT | Code PIN 6 chiffres. |
| `expires_at` | TEXT | Expiration (5 min par défaut). |
| `consumed` | INTEGER | 0/1, usage unique. |
| `created_at` | TEXT | Création. |
| `connection_type` | TEXT | `both` / `local` / `internet`. |

### Settings (table `settings`)

| Clé | Rôle |
|---|---|
| `mobile_bridge_enabled` | Active/désactive le pont. |
| `mobile_bridge_bind` | `lan` ou `localhost`. |
| `mobile_bridge_port` | Port (1024–65535). |
| `mobile_public_url` | URL publique / tunnel. |
| `mobile_gateway_url` | URL passerelle Internet (repli sur `mobile_public_url`). |
| `mobile_hotspot_ssid` | SSID du hotspot. |
| `mobile_hotspot_password` | Mot de passe hotspot. |
| `mobile_access_password_hash` | Hash scrypt du mot de passe manuel. |
| `farm_id` | Identifiant stable de la ferme (`farm_<hex>`). |
| `farm_name` | Nom affiché (défaut `Cows farm`). |
| `farm_phone` / `farm_phone2` | Téléphones de la ferme. |
| `farm_email` | E-mail de la ferme. |
| `farm_address` | Adresse de la ferme. |
| `farm_logo` | Logo (data URL image, 2 Mo max). |
| `print_paper` | A4 / Letter / Legal / A5. |
| `print_landscape` | 0 = portrait, 1 = paysage. |
| `print_margin_mm` | 4 / 6 / 10 / 14. |
| `print_show_name` / `print_show_phone` / `print_show_address` / `print_show_email` / `print_show_logo` | Champs affichés sur les impressions. |
| `print_identity_position` | `header` ou `footer`. |

---

## 6. Clé API

### Génération

- `db.issue_mobile_api_key(device_id)` :
  - `raw_key = "gt_live_" + secrets.token_urlsafe(32)` (~256 bits),
  - `api_key_prefix = raw_key[:18]`,
  - `api_key_hash = sha256(raw_key)`,
  - met à jour `api_key_hash`, `api_key_prefix`, `key_generated_at`, `status='active'`,
  - **renvoie la clé brute une seule fois**.
- Appelée automatiquement par `upsert_mobile_client()` à chaque appairage réussi.
- Une régénération remplace l’ancienne clé : l’ancienne devient invalide.

### Vérification

- `db.verify_mobile_api_key(raw_key, remote_ip)` :
  - hash candidat,
  - lookup par `api_key_hash`,
  - `hmac.compare_digest(...)`,
  - `status == 'revoked'` ou `revoked == 1` → `"revoked"`,
  - sinon met à jour `last_seen_at` et renvoie `"valid"` + infos client.

### Révocation

- `db.revoke_mobile_client(client_id)` → `revoked=1`, `status='revoked'`.
- `db.revoke_mobile_client_by_token(token)` → idem.
- `db.revoke_mobile_client_by_api_key(key)` → idem.
- `DELETE` via `mobile_revoke_client(id, delete=True)` supprime la ligne.

### Authentification HTTP

`MobileHandler._require_auth()` :

1. `X-API-Key` présent → `verify_mobile_api_key`.
   - absent/invalide → `401 invalid_api_key`
   - révoqué → `403 api_key_revoked`
2. Sinon `Authorization: Bearer` → `verify_mobile_token` (compat).
3. Sinon `401 missing_token`.

CORS : `Access-Control-Allow-Headers: Authorization, Content-Type, X-API-Key`.

---

## 7. Endpoints HTTP

| Méthode | Chemin | Auth | Description |
|---|---|---|---|
| GET | `/api/mobile/health` | Public | État du pont, app, version, farm, pairing actif. |
| POST | `/api/mobile/pair` | Public, rate-limit | Appairage code ou mot de passe. Renvoie clé API + adresses. |
| GET | `/api/mobile/status` | Key/Bearer | Infos client + farm. |
| GET | `/api/mobile/assistant/suggestions` | Key/Bearer | Suggestions de l’assistant. |
| GET | `/api/mobile/alerts` | Key/Bearer | Alertes synchronisées. |
| POST | `/api/mobile/assistant/ask` | Key/Bearer | Chat assistant. |
| POST | `/api/mobile/assistant/report` | Key/Bearer | Rapport autonome (tables/CSS). |
| POST | `/api/mobile/unpair` | Key/Bearer | Révoque la clé ou le token utilisé. |

### Corps de `/api/mobile/pair`

```json
{
  "mode": "code",
  "code": "123456",
  "device_id": "phone-1",
  "device_name": "Samsung A54",
  "user_name": "Jean Dupont",
  "platform": "android",
  "connection_type": "local"
}
```

`mode` : `code` ou `password`.
`connection_type` : `hotspot`, `lan`, `manual`, `internet`.

### Réponse de `/api/mobile/pair`

```json
{
  "ok": true,
  "data": {
    "client_id": 1,
    "device_id": "phone-1",
    "device_name": "Samsung A54",
    "user_name": "Jean Dupont",
    "platform": "android",
    "pairing_mode": "local",
    "token": "…",
    "api_key": "gt_live_…",
    "api_key_prefix": "gt_live_…",
    "key_generated_at": "2026-11-26T10:00:00+00:00",
    "status": "active",
    "farm_name": "Ferme Example",
    "farm_id": "farm_a1b2c3d4",
    "gateway_url": "https://ferme.example.com",
    "connect_url": "http://192.168.1.20:8766",
    "web_address": "http://192.168.1.20:8766",
    "language": "fr",
    "today": "2026-11-26",
    "endpoints": {
      "hotspot": "http://192.168.137.1:8766",
      "lan": ["http://192.168.1.20:8766"],
      "localhost": "http://127.0.0.1:8766",
      "public": "https://ferme.example.com",
      "all": ["http://192.168.137.1:8766", "http://192.168.1.20:8766", "https://ferme.example.com"]
    }
  }
}
```

`connect_url` / `web_address` dépend du `connection_type` :

- `internet` → `gateway_url`
- `local` → hotspot ou première IP LAN
- `both` → hotspot/LAN, sinon gateway

Le téléphone peut toujours utiliser `gateway_url` pour repasser en Internet, et
`endpoints` pour retrouver le local.

---

## 8. QR code

`_build_pairing_qr_payload()` construit :

```json
{
  "v": 1,
  "app": "gestion_troupeau",
  "farm": "Ferme Example",
  "farm_id": "farm_a1b2c3d4",
  "urls": ["http://192.168.1.20:8766"],
  "connection_type": "local",
  "gateway_url": "https://ferme.example.com",
  "ssid": "Troupeau_Ferme",
  "code": "123456",
  "expires_at": "2026-11-26T10:05:00+00:00",
  "wifi_pass": "…"
}
```

- `urls` est filtré selon `connection_type` :
  - `local` → hotspot + LAN,
  - `internet` → gateway/public,
  - `both` → tout.
- `wifi_pass` n’est inclus que si un mot de passe hotspot est configuré.
- Le QR est un SVG généré par `qr_svg.make_qr_svg`.
- **La clé API n’est jamais dans le QR** : elle est renvoyée par `/pair`.

---

## 9. UI Settings → Connectivité

`_connectivityViewSimple(conn)` dans `frontend/sections/system/settings.js` :

1. **Connexion locale (Wi-Fi / Hotspot)**
   - statut `PC connecté au Wi-Fi local` / `Hotspot actif` / `Aucune connexion locale`,
   - bouton **Créer le QR local**,
   - bouton **Démarrer/Arrêter le hotspot** si nécessaire,
   - QR local actif,
   - volet **Réglages manuels (local)** (SSID, mot de passe).
2. **Connexion Internet**
   - statut `URL Internet configurée` / `manquante`,
   - bouton **Créer le QR Internet** ou **Enregistrer l’URL et créer le QR**,
   - champ URL publique/passerelle,
   - QR Internet actif,
   - volet **Réglages manuels (Internet)**.
3. **Serveur & accès manuel**
   - statut du pont, boutons **Démarrer le serveur** / **Arrêter le serveur**,
   - activation, port, mode d’écoute, mot de passe d’accès.
4. **Téléphones appairés**
   - compteur, bouton **Actualiser la liste**,
   - tableau : appareil, mode, clé API (préfixe), IP, dernière activité, statut,
     révoquer/supprimer.

Handlers principaux :

- `data-local-qr` → `mobile_bridge_action('start')` + `mobile_generate_pairing(300,'local')`.
- `data-internet-qr` / `data-save-gateway` → `saveConnectivity()` +
  `mobile_bridge_action('start')` + `mobile_generate_pairing(300,'internet')`.
- `data-bridge-act` → `mobile_bridge_action(start|stop|status)`.
- `data-conn-refresh` → `mobile_connectivity_state()`.
- `data-hs-act` → `mobile_hotspot_action(...)`.
- `data-conn-save` → `mobile_save_connectivity(payload)`.
- `data-revoke-client` / `data-del-client` → `mobile_revoke_client(...)`.

---

## 10. Adaptateur mobile

`asstant/mobile_adapter.py` :

- `adapt_assistant_response()` ne s’applique que si `client_type == "mobile"`.
- Supprime `navigate` / `navigate_to`.
- Convertit les quick actions `nav` / `qr` en `report` / `ask`.
- `build_mobile_full_report()` produit des cartes, graphiques, tableaux et
  `print_doc.body_html` autonomes.
- Aucun bouton de navigation desktop (`Open [X] Page`) ne doit apparaître.

---

## 11. Sécurité

- La clé API brute n’est **jamais** stockée en clair ni journalisée.
- Seuls `api_key_hash` (SHA-256) et `api_key_prefix` sont stockés.
- Vérification en temps constant via `hmac.compare_digest`.
- `/api/mobile/pair` est protégé par un rate limiter (5 échecs / 5 min / IP).
- CORS strict : seules les origines localhost/Capacitor et l’URL publique sont
  autorisées.
- `X-API-Key` est ajouté aux en-têtes CORS autorisés.
- Sur LAN/hotspot, le trafic est en HTTP : recommander HTTPS/tunnel pour Internet.
- Les logs ne doivent pas contenir `Authorization`, `X-API-Key`, `api_key` ou
  `token`.

---

## 12. Cas limites

| Cas | Comportement |
|---|---|
| Pas de réseau local et pas de hotspot | Erreur `Aucune connexion locale…` ; bouton hotspot proposé. |
| Mode `localhost` | QR local impossible ; avertissement UI + erreur serveur. |
| QR Internet sans URL | Erreur `Aucune URL Internet configurée…`. |
| Clé révoquée | `403 api_key_revoked`. |
| Clé inconnue | `401 invalid_api_key`. |
| Aucune clé ni token | `401 missing_token`. |
| Ré-appairage du même `device_id` | La ligne est réactivée, nouvelle clé émise. |
| Suppression d’un appareil | Ligne supprimée, clé/token invalides. |
| Ancien téléphone avec Bearer | Encore accepté (compat). |
| Port déjà utilisé | `mobile_bridge_action('start')` renvoie `last_error` dans l’état. |
| Hotspot indisponible | `hotspot.supported == false`, message dans l’UI. |
| Session QR expirée | `401 invalid_or_expired_code`. |

---

## 13. Tests

```bash
python -m pytest tests_web/test_mobile_bridge.py -q \
  -k "pairing or bearer or gateway or connection_type or api_key"
```

Les tests couvrent :

- appairage code + mot de passe,
- rate limiting,
- auth Bearer et `X-API-Key`,
- révocation,
- gateway URL,
- start/stop du pont,
- appairage Internet,
- adaptation mobile sans navigation.

Remarque : le fichier complet peut rencontrer une violation d’accès Windows non liée
à la connexion dans le test assistant/numpy. Les tests ciblés ci-dessus passent.

---

## 14. Guide pour un autre agent — où changer quoi

| Besoin | Fichier / fonction |
|---|---|
| Ajouter une colonne DB | `backend/core/db.py` → `_ensure_column(...)` dans `__init__`. |
| Modifier la génération de clé | `backend/core/db.py` → `issue_mobile_api_key()`. |
| Modifier la vérification | `backend/core/db.py` → `verify_mobile_api_key()`. |
| Ajouter un endpoint HTTP | `backend/servers/mobile_server.py` → `do_GET` / `do_POST` + `_require_auth()`. |
| Modifier la réponse d’appairage | `backend/servers/mobile_server.py` → `_complete_pairing()`. |
| Modifier les URL locales | `backend/servers/hotspot.py` → `discover_network_endpoints()`. |
| Modifier le QR | `backend/api/` → `_build_pairing_qr_payload()`. |
| Ajouter un réglage | `backend/api/` → `mobile_connectivity_state()` / `mobile_save_connectivity()` + `frontend/sections/system/settings.js`. |
| Modifier l’UI | `frontend/sections/system/settings.js` → `_connectivityViewSimple()` + handlers. |
| Ajouter un libellé | `frontend/i18n.js` (FR = clé, AR = traduction). |
| Modifier le style | `frontend/app.css` → bloc `Phase 6: Connectivité Mobile`. |
| Adapter une réponse assistant | `asstant/mobile_adapter.py`. |

### Invariants à respecter

- Ne jamais renvoyer `api_key_hash` / `token_hash` au frontend.
- Ne jamais logger la clé brute.
- Garder `token` et `status` synchronisés avec `revoked`.
- Une seule session de pairing active à la fois.
- `connection_type` ∈ `both|local|internet`.
- `pairing_mode` ∈ `hotspot|lan|manual|internet`.
- `gateway_url` = `mobile_gateway_url` sinon `mobile_public_url` sinon
  `auto_gateway_url` (passerelle du modem détectée automatiquement).
- Le QR contient le code, jamais la clé API.
- Les endpoints `/api/mobile/*` (sauf `health` et `pair`) passent par `_require_auth`.