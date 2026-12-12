# Historique détaillé des modifications — `action_check`

Journal réservé à l'agent (non affiché dans l'interface utilisateur).

## [2026-12-06T16:15:58Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+16 lignes, 474 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,16 @@
+"""Backend handler for addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+36 lignes, 1457 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,36 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة فارغ جاهز للتخصيص' : 'Modèle widget vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+2 lignes, 175 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,2 @@
+/* Styles spécifiques optionnels — la typographie (--display, --body, --mono)
+   et les thèmes (.gt-wcard.is-theme-glass / forest / surface) viennent de l'application. */
```

## [2026-12-06T16:15:58Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 1457 -> 206 octets (+1 / -36 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,36 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة فارغ جاهز للتخصيص' : 'Modèle widget vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-06T17:13:32Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+16 lignes, 474 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,16 @@
+"""Backend handler for addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+36 lignes, 1457 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,36 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة فارغ جاهز للتخصيص' : 'Modèle widget vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+2 lignes, 175 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,2 @@
+/* Styles spécifiques optionnels — la typographie (--display, --body, --mono)
+   et les thèmes (.gt-wcard.is-theme-glass / forest / surface) viennent de l'application. */
```

## [2026-12-06T17:13:32Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 1457 -> 206 octets (+1 / -36 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,36 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة فارغ جاهز للتخصيص' : 'Modèle widget vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-07T13:04:05Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-07T13:04:05Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-07T13:04:48Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-07T13:04:48Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-07T14:21:44Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-07T14:21:44Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-07T14:21:54Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-07T14:21:54Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-07T14:37:03Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-07T14:37:03Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-07T14:44:55Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-07T14:44:55Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-08T15:38:17Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-08T15:38:18Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-08T15:38:50Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-08T15:38:50Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-08T15:39:27Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-08T15:39:27Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-09T18:34:00Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-09T18:34:00Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-09T18:34:21Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-09T18:34:21Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-09T18:34:39Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-09T18:34:39Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-10T09:30:07Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-10T09:30:08Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-12T14:51:06Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-12T14:51:06Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```

## [2026-12-12T14:53:05Z] `addon_scaffold` — `action_check` (applied)

- **Addon** : `action_check`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Action Check
- **Fichiers créés (5)** : `config.cfg`, `backend/__init__.py`, `backend/handler.py`, `frontend/index.js`, `frontend/style.css`

### Nouveau fichier `Addons/action_check/config.cfg` (+28 lignes, 426 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/config.cfg
@@ -0,0 +1,28 @@
+[addon]
+id = action_check
+name = Action Check
+name_ar = Action Check
+version = 1.0.0
+description = 
+description_ar = 
+category = widget
+enabled = false
+icon = dashboard
+
+[backend]
+entry = backend/handler.py
+
+[frontend]
+slot = dashboard
+route = addon/action_check
+theme = glass
+entry_js = frontend/index.js
+entry_css = frontend/style.css
+
+[data]
+db = data/action_check.db
+assets_dir = assets
+
+[permissions]
+scopes = read_farm
+
```

### Nouveau fichier `Addons/action_check/backend/__init__.py` (+0 lignes, 0 octets)

_Aucun changement de contenu (réécriture identique)._

### Nouveau fichier `Addons/action_check/backend/handler.py` (+17 lignes, 588 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/backend/handler.py
@@ -0,0 +1,17 @@
+"""Backend handler for animated widget addon action_check."""
+from __future__ import annotations
+
+
+def handle(action: str, params: dict, sdk) -> dict:
+    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
+    act = str(action or "summary").strip()
+    if act == "summary":
+        return {
+            "addon_id": "action_check",
+            "value": "—",
+            "unit": "",
+            "note": "",
+            "metrics": [],
+            "permissions": sorted(sdk.permissions),
+        }
+    raise ValueError(f"Action inconnue : {act}")
```

### Nouveau fichier `Addons/action_check/frontend/index.js` (+56 lignes, 2398 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/index.js
@@ -0,0 +1,56 @@
+(function () {
+  'use strict';
+  if (!window.GT || !GT.addons) return;
+
+  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
+   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
+  GT.addons.register('action_check', {
+    load: function (ctx) {
+      return ctx.call('summary', {});
+    },
+    renderDashboard: function (ctx) {
+      var d = (ctx && ctx.data) || {};
+      var meta = (ctx && ctx.addon) || {};
+      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
+      var defaultMetrics = [
+        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
+        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
+        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
+      ];
+
+      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
+      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
+      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
+      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
+
+      return GT.addons.renderWidget({
+        addon: meta,
+        theme: meta.theme || 'glass',
+        icon: meta.icon || 'dashboard',
+        animated: true,
+        focusable: true,
+        headerHtml: headerHtml,
+        heroValue: d.value != null ? d.value : '—',
+        heroUnit: d.unit || '',
+        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
+        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
+        bodyHtml: bodyHtml,
+        footerHtml: footerHtml,
+        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
+      });
+    },
+    renderPage: function (host, data, ctx) {
+      var card = this.renderDashboard({
+        data: data || {},
+        addon: (ctx && ctx.addon) || {},
+      });
+      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
+      this.bind(host, ctx);
+    },
+    bind: function (wrap) {
+      if (GT.addons && typeof GT.addons.animateCard === 'function') {
+        GT.addons.animateCard(wrap);
+      }
+    },
+  });
+})();
```

### Nouveau fichier `Addons/action_check/frontend/style.css` (+17 lignes, 567 octets)

```diff
--- /dev/null
+++ b/Addons/action_check/frontend/style.css
@@ -0,0 +1,17 @@
+/* Modèle CSS vide de widget animé (compatible Chromium 83 & prefers-reduced-motion).
+   Les thèmes (.gt-wcard.is-theme-glass / forest / surface) et les animations de focus
+   proviennent de l'application ; ajoutez ici vos styles spécifiques éventuels. */
+.gt-wcard-slot-head:empty,
+.gt-wcard-slot-body:empty,
+.gt-wcard-slot-foot:empty {
+  display: none;
+}
+
+@media (prefers-reduced-motion: reduce) {
+  .gt-wcard.is-animated,
+  .gt-wcard.is-animated::before {
+    animation: none !important;
+    transition: none !important;
+    transform: none !important;
+  }
+}
```

## [2026-12-12T14:53:05Z] `addon_write_file` — `action_check` (applied)

- **Addon** : `action_check`
- **Fichier** : `Addons/action_check/frontend/index.js`
- **Contexte agent** : provider=`—` · session=`default` · turn=`—`
- **Résumé** : Modification de Addons/action_check/frontend/index.js
- **Volume** : 2398 -> 206 octets (+1 / -56 lignes)
- **Vérification** : OK

```diff
--- a/Addons/action_check/frontend/index.js
+++ b/Addons/action_check/frontend/index.js
@@ -1,56 +1 @@
-(function () {
-  'use strict';
-  if (!window.GT || !GT.addons) return;
-
-  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
-   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
-  GT.addons.register('action_check', {
-    load: function (ctx) {
-      return ctx.call('summary', {});
-    },
-    renderDashboard: function (ctx) {
-      var d = (ctx && ctx.data) || {};
-      var meta = (ctx && ctx.addon) || {};
-      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
-      var defaultMetrics = [
-        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
-        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
-        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
-      ];
-
-      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
-      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
-      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
-      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';
-
-      return GT.addons.renderWidget({
-        addon: meta,
-        theme: meta.theme || 'glass',
-        icon: meta.icon || 'dashboard',
-        animated: true,
-        focusable: true,
-        headerHtml: headerHtml,
-        heroValue: d.value != null ? d.value : '—',
-        heroUnit: d.unit || '',
-        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
-        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
-        bodyHtml: bodyHtml,
-        footerHtml: footerHtml,
-        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
-      });
-    },
-    renderPage: function (host, data, ctx) {
-      var card = this.renderDashboard({
-        data: data || {},
-        addon: (ctx && ctx.addon) || {},
-      });
-      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
-      this.bind(host, ctx);
-    },
-    bind: function (wrap) {
-      if (GT.addons && typeof GT.addons.animateCard === 'function') {
-        GT.addons.animateCard(wrap);
-      }
-    },
-  });
-})();
+(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();
```
