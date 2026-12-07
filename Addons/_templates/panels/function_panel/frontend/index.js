(function () {
  'use strict';
  if (!window.GT || !GT.addons) return;
  var esc = (window.AppCommon && window.AppCommon.esc) || function (v) { return String(v == null ? '' : v); };

  /* Modèle vide de panneau fonctionnel dynamique pour pages existantes (slot = page:<nom>).
   * S'adapte au conteneur fluide .gt-fn-slots sans chevaucher ni déformer les éléments voisins. */
  GT.addons.register('{addon_id}', {
    load: function (ctx) {
      return ctx.call('summary', {});
    },
    renderPanel: function (slotName, ctx) {
      var d = (ctx && ctx.data) || {};
      var meta = (ctx && ctx.addon) || {};
      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
      var title = (GT.addons && GT.addons.titleOf) ? GT.addons.titleOf(meta) : (meta.name || '{addon_id}');
      var subtitle = (isAr ? (meta.description_ar || meta.description) : meta.description)
        || (isAr ? 'لوحة وظائف ديناميكية جاهزة للتخصيص' : 'Panneau fonctionnel dynamique prêt à personnaliser');
      var bodyHtml = d.bodyHtml || '<div class="gt-fn-panel-slot-body" data-fn-slot="body">'
        + '<p class="muted" style="margin:0">' + esc(d.note || (isAr ? 'أضف عناصر الوظيفة هنا.' : 'Contenu de la fonction à personnaliser.')) + '</p>'
        + '</div>';
      var footHtml = d.footHtml || '<div class="gt-fn-panel-slot-foot" data-fn-slot="foot"><span>'
        + esc((slotName || 'page') + ' · v' + (meta.version || '1.0.0')) + '</span></div>';

      if (GT.preload && typeof GT.preload.functionPanel === 'function') {
        return GT.preload.functionPanel({
          addon: meta,
          id: meta.id || '{addon_id}',
          theme: meta.theme || '{theme}',
          icon: meta.icon || '{icon}',
          title: title,
          subtitle: subtitle,
          badge: d.badge || '',
          actions: d.actionsHtml || '',
          body: GT.raw ? GT.raw(bodyHtml) : bodyHtml,
          foot: GT.raw ? GT.raw(footHtml) : footHtml,
          collapsible: true,
          compact: false,
        });
      }

      return '<section class="gt-fn-panel is-theme-' + esc(meta.theme || '{theme}') + '" data-fn-panel="' + esc(meta.id || '{addon_id}') + '">'
        + '<div class="gt-fn-panel-head"><div class="gt-fn-panel-titles"><h3 class="gt-fn-panel-title">' + esc(title) + '</h3>'
        + '<p class="gt-fn-panel-sub">' + esc(subtitle) + '</p></div></div>'
        + '<div class="gt-fn-panel-body">' + bodyHtml + '</div>'
        + '<div class="gt-fn-panel-foot">' + footHtml + '</div>'
        + '</section>';
    },
    renderSlot: function (slotName, ctx) {
      return this.renderPanel(slotName, ctx);
    },
    renderPage: function (host, data, ctx) {
      var panelOut = this.renderPanel('nav', { data: data || {}, addon: (ctx && ctx.addon) || {} });
      var htmlStr = (panelOut && typeof panelOut.s === 'string') ? panelOut.s : String(panelOut || '');
      host.innerHTML = '<div class="gt-addon-page">' + htmlStr + '</div>';
      this.bind(host, ctx);
    },
    bind: function (wrap) {
      if (GT.addons && typeof GT.addons.animateCard === 'function') {
        GT.addons.animateCard(wrap);
      }
    },
  });
})();
