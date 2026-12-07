(function () {
  function isAr() {
    return typeof I18N !== 'undefined' && I18N.lang === 'ar';
  }

  GT.addons.register('weather_widget', {
    load(ctx) {
      return ctx.call('summary', {});
    },

    renderDashboard(ctx) {
      const d = (ctx && ctx.data) ? ctx.data : {};
      const ar = isAr();
      const tempVal = d.temp_c != null ? String(d.temp_c) : '—';
      const cond = ar ? (d.condition_ar || '') : (d.condition_fr || '');
      const thiLabel = ar ? (d.thi_label_ar || '') : (d.thi_label_fr || '');

      return GT.addons.renderWidget({
        addon: ctx.addon,
        theme: (ctx.addon && ctx.addon.theme) || 'glass',
        icon: 'sun',
        heroValue: tempVal,
        heroUnit: '°C',
        heroNote: cond ? `${d.city || ''} · ${cond}` : (d.city || ''),
        metrics: [
          { label: ar ? 'الرطوبة' : 'Humidité', value: d.humidity != null ? `${d.humidity}%` : '—' },
          { label: ar ? 'الرياح' : 'Vent', value: d.wind_kmh != null ? `${d.wind_kmh}` : '—', unit: 'km/h' },
          { label: ar ? 'مؤشر الراحة THI' : 'Indice THI', value: d.thi != null ? String(d.thi) : '—', unit: thiLabel },
        ],
        footLeft: d.source ? `${ar ? 'المصدر' : 'Source'} : ${d.source}` : '',
      });
    },

    renderPage(host, data, ctx) {
      const d = data || (ctx && ctx.data) || {};
      const ar = isAr();
      const esc = GT.esc;
      const cond = ar ? (d.condition_ar || '—') : (d.condition_fr || '—');
      const thiLabel = ar ? (d.thi_label_ar || '—') : (d.thi_label_fr || '—');

      host.innerHTML = ''
        + GT.head(
          ar ? 'حالة الطقس والمناخ' : 'Météo de la ferme',
          `${esc(d.city || 'Alger')} · ${esc(cond)}`,
        ).s
        + `<section class="panel" style="margin-bottom:14px"><div class="panel-body">`
        + GT.addons.renderWidget({
          addon: ctx.addon,
          theme: (ctx.addon && ctx.addon.theme) || 'glass',
          icon: 'sun',
          heroValue: d.temp_c != null ? String(d.temp_c) : '—',
          heroUnit: '°C',
          heroNote: `${d.city || 'Alger'} · ${cond}`,
          metrics: [
            { label: ar ? 'الرطوبة النسبية' : 'Humidité relative', value: d.humidity != null ? `${d.humidity}%` : '—' },
            { label: ar ? 'سرعة الرياح' : 'Vitesse du vent', value: d.wind_kmh != null ? `${d.wind_kmh}` : '—', unit: 'km/h' },
            { label: ar ? 'مؤشر الراحة THI' : 'Indice THI troupeau', value: d.thi != null ? String(d.thi) : '—', unit: thiLabel },
          ],
          footLeft: d.fetched_at ? `${ar ? 'آخر تحديث' : 'Mis à jour'} : ${d.fetched_at}` : '',
        })
        + `</div></section>`
        + `<section class="panel"><div class="panel-head"><h2>${esc(ar ? 'إعدادات الموقع' : 'Position de la ferme')}</h2>`
        + `<button type="button" class="btn small" data-wx-refresh>${esc(ar ? 'تحديث الآن' : 'Actualiser')}</button></div>`
        + `<div class="panel-body">`
        + `<form data-wx-form class="form-grid">`
        + `<div class="f"><label>${esc(ar ? 'المدينة / المنطقة' : 'Ville / Zone')}</label><input name="city" value="${esc(d.city || 'Alger')}" required></div>`
        + `<div class="f"><label>${esc(ar ? 'خط العرض' : 'Latitude')}</label><input name="lat" type="number" step="0.0001" value="${esc(d.lat != null ? d.lat : 36.7538)}" required></div>`
        + `<div class="f"><label>${esc(ar ? 'خط الطول' : 'Longitude')}</label><input name="lon" type="number" step="0.0001" value="${esc(d.lon != null ? d.lon : 3.0588)}" required></div>`
        + `<div class="f" style="display:flex;align-items:flex-end"><button type="submit" class="btn dark">${esc(ar ? 'حفظ وتحديث' : 'Enregistrer et actualiser')}</button></div>`
        + `</form></div></section>`;

      const btn = host.querySelector('[data-wx-refresh]');
      if (btn) {
        btn.addEventListener('click', async () => {
          btn.disabled = true;
          try {
            const next = await ctx.call('refresh', {});
            GT.addons.register('weather_widget', this);
            this.renderPage(host, next, Object.assign({}, ctx, { data: next }));
          } finally {
            btn.disabled = false;
          }
        });
      }
      const form = host.querySelector('[data-wx-form]');
      if (form) {
        form.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const city = form.elements.city.value.trim();
          const lat = parseFloat(form.elements.lat.value);
          const lon = parseFloat(form.elements.lon.value);
          const next = await ctx.call('set_location', { city, lat, lon });
          GT.toast(ar ? 'تم تحديث الموقع والطقس' : 'Position et météo mises à jour', { type: 'success' });
          this.renderPage(host, next, Object.assign({}, ctx, { data: next }));
        });
      }
    },
  });
})();