(function () {
  'use strict';
  if (!window.GT || !GT.addons) return;

  /* Modèle vide de widget animé (slots header / body / footer + focus card fluide).
   * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — ne jamais utiliser import/export. */
  GT.addons.register('{addon_id}', {
    load: function (ctx) {
      return ctx.call('summary', {});
    },
    renderDashboard: function (ctx) {
      var d = (ctx && ctx.data) || {};
      var meta = (ctx && ctx.addon) || {};
      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
      var defaultMetrics = [
        { label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' },
        { label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' },
        { label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' },
      ];

      /* Emplacements vides prêts à personnaliser (headerHtml, bodyHtml, footerHtml) */
      var headerHtml = d.headerHtml || '<div class="gt-wcard-slot-head" data-wcard-slot="header"></div>';
      var bodyHtml = d.bodyHtml || '<div class="gt-wcard-slot-body" data-wcard-slot="body"></div>';
      var footerHtml = d.footerHtml || '<div class="gt-wcard-slot-foot" data-wcard-slot="footer"></div>';

      return GT.addons.renderWidget({
        addon: meta,
        theme: meta.theme || '{theme}',
        icon: meta.icon || '{icon}',
        animated: true,
        focusable: true,
        headerHtml: headerHtml,
        heroValue: d.value != null ? d.value : '—',
        heroUnit: d.unit || '',
        heroNote: d.note || (isAr ? 'قالب أداة متحركة فارغ جاهز للتخصيص' : 'Modèle widget animé vide prêt à personnaliser'),
        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
        bodyHtml: bodyHtml,
        footerHtml: footerHtml,
        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || '{theme}'),
      });
    },
    renderPage: function (host, data, ctx) {
      var card = this.renderDashboard({
        data: data || {},
        addon: (ctx && ctx.addon) || {},
      });
      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
      this.bind(host, ctx);
    },
    bind: function (wrap) {
      if (GT.addons && typeof GT.addons.animateCard === 'function') {
        GT.addons.animateCard(wrap);
      }
    },
  });
})();
