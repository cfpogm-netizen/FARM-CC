(function () {
  'use strict';
  if (!window.GT || !GT.addons) return;
  GT.addons.register('widget_template_1', {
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
      return GT.addons.renderWidget({
        addon: meta,
        theme: meta.theme || 'glass',
        icon: meta.icon || 'dashboard',
        heroValue: d.value != null ? d.value : '—',
        heroUnit: d.unit || '',
        heroNote: d.note || (isAr ? 'قالب أداة فارغ جاهز للتخصيص' : 'Modèle widget vide prêt à personnaliser'),
        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || 'glass'),
      });
    },
    renderPage: function (host, data, ctx) {
      var card = this.renderDashboard({
        data: data || {},
        addon: (ctx && ctx.addon) || {},
      });
      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
    },
  });
})();
