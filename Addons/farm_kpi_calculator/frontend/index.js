(function () {
  'use strict';
  if (!window.GT || !GT.addons) return;
  var AR = {
    'Calculateur Marge & IOFC': 'حاسبة هامش الحليب والأعلاف',
    'Module Lego connecté en lecture seule aux données de votre troupeau (stocké dans Addons/farm_kpi_calculator/data/).': 'وحدة إضافية متصلة للقراءة فقط ببيانات القطيع (محفوظة في Addons/farm_kpi_calculator/data/).',
    'Vaches en lactation': 'الأبقار الحلوب',
    'Litres / vache / jour': 'لتر / بقرة / يوم',
    'Prix du lait (DA / L)': 'سعر الحليب (دج / ل)',
    'Coût alim. / vache / jour (DA)': 'تكلفة العلف / بقرة / يوم (دج)',
    'Recalculer & enregistrer': 'إعادة الحساب والحفظ',
    'Revenu lait / jour': 'إيراد الحليب / يوم',
    'Coût alimentaire / jour': 'تكلفة العلف / يوم',
    'Marge IOFC / jour': 'هامش IOFC / يوم',
    'Marge IOFC / 30 jours': 'هامش IOFC / 30 يوماً',
    'Part alimentaire': 'حصة التغذية',
    'Historique des simulations (DB isolée)': 'سجل المحاكاة (قاعدة معزولة)',
    'Effacer': 'مسح',
    'Ouvrir le calculateur': 'فتح الحاسبة',
  };
  function tr(s) {
    return (typeof I18N !== 'undefined' && I18N.lang === 'ar' && AR[s]) ? AR[s] : GT.t(s);
  }
  function fmtN(v, d) {
    return (GT.fmt && GT.fmt.num) ? GT.fmt.num(v, d == null ? 1 : d) : String(v == null ? '—' : v);
  }

  GT.addons.register('farm_kpi_calculator', {
    load: function (ctx) {
      return ctx.call('summary', {});
    },
    render: function (ctx) {
      var html = GT.html, esc = GT.esc, raw = GT.raw;
      var d = ctx.data || {};
      var est = d.estimate || {};
      var base = d.baseline || {};
      var hist = d.history || [];
      var shareOk = Number(est.feed_share_pct || 0) <= Number((d.presets && d.presets.healthy_feed_share_pct) || 55);
      return html`
        <div class="panel" style="margin-bottom:16px">
          <div class="panel-head">
            <h2>${tr('Calculateur Marge & IOFC')}</h2>
            <span class="pill green">${esc(String(base.cows_count || 0))} ${esc(GT.t('Vaches'))}</span>
          </div>
          <div class="panel-body">
            <p class="muted" style="margin-top:0">${tr('Module Lego connecté en lecture seule aux données de votre troupeau (stocké dans Addons/farm_kpi_calculator/data/).')}</p>
            <div class="gt-kpi-addon-grid">
              <div class="gt-kpi-addon-card"><span>${tr('Revenu lait / jour')}</span><strong>${fmtN(est.daily_revenue_da, 0)} DA</strong></div>
              <div class="gt-kpi-addon-card"><span>${tr('Coût alimentaire / jour')}</span><strong>${fmtN(est.daily_feed_cost_da, 0)} DA</strong></div>
              <div class="gt-kpi-addon-card"><span>${tr('Marge IOFC / jour')}</span><strong style="color:${Number(est.daily_iofc_da) >= 0 ? 'var(--green)' : 'var(--red)'}">${fmtN(est.daily_iofc_da, 0)} DA</strong></div>
              <div class="gt-kpi-addon-card"><span>${tr('Marge IOFC / 30 jours')}</span><strong>${fmtN(est.monthly_iofc_da, 0)} DA</strong></div>
            </div>
            <form id="iofc-addon-form" class="settings-grid">
              <div class="fld"><label for="iofc-lact">${tr('Vaches en lactation')}</label><input id="iofc-lact" type="number" min="0" value="${esc(String(est.lactating_cows || 0))}"></div>
              <div class="fld"><label for="iofc-avg">${tr('Litres / vache / jour')}</label><input id="iofc-avg" type="number" step="0.1" min="0" value="${esc(String(est.avg_liters_day || 0))}"></div>
              <div class="fld"><label for="iofc-price">${tr('Prix du lait (DA / L)')}</label><input id="iofc-price" type="number" step="0.5" min="0" value="${esc(String(est.milk_price_da || 0))}"></div>
              <div class="fld"><label for="iofc-feed">${tr('Coût alim. / vache / jour (DA)')}</label><input id="iofc-feed" type="number" step="5" min="0" value="${esc(String(est.feed_cost_cow_day || 0))}"></div>
              <div class="form-foot" style="grid-column:1/-1">
                <button type="submit" class="btn primary">${tr('Recalculer & enregistrer')}</button>
                <span class="pill ${shareOk ? 'green' : 'warn'}">${tr('Part alimentaire')}: ${fmtN(est.feed_share_pct, 1)} %</span>
              </div>
            </form>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head">
            <h2>${tr('Historique des simulations (DB isolée)')}</h2>
            ${hist.length ? html`<button type="button" class="btn small ghost" data-iofc-clear>${tr('Effacer')}</button>` : ''}
          </div>
          <div class="panel-body">
            ${hist.length ? html`
              <div class="table-wrap"><table class="t">
                <thead><tr><th>Date</th><th class="n">${tr('Vaches en lactation')}</th><th class="n">L/v/j</th><th class="n">DA/L</th><th class="n">${tr('Marge IOFC / jour')}</th><th class="n">%</th></tr></thead>
                <tbody>${hist.map(function (r) {
                  return html`<tr class="static">
                    <td>${esc(String(r.created_at || '').slice(0, 16).replace('T', ' '))}</td>
                    <td class="n">${fmtN(r.lactating_cows, 0)}</td>
                    <td class="n">${fmtN(r.avg_liters_day, 1)}</td>
                    <td class="n">${fmtN(r.milk_price_da, 1)}</td>
                    <td class="n"><b>${fmtN(r.daily_iofc_da, 0)} DA</b></td>
                    <td class="n">${fmtN(r.feed_share_pct, 1)} %</td>
                  </tr>`;
                })}</tbody>
              </table></div>` : html`<div class="empty-state">${raw(esc(GT.t('Aucun enregistrement.')))}</div>`}
          </div>
        </div>`;
    },
    bind: function (root, ctx) {
      var form = root.querySelector('#iofc-addon-form');
      if (form) {
        form.onsubmit = async function (ev) {
          ev.preventDefault();
          try {
            var payload = {
              lactating_cows: Number((root.querySelector('#iofc-lact') || {}).value || 0),
              avg_liters_day: Number((root.querySelector('#iofc-avg') || {}).value || 0),
              milk_price_da: Number((root.querySelector('#iofc-price') || {}).value || 0),
              feed_cost_cow_day: Number((root.querySelector('#iofc-feed') || {}).value || 0),
            };
            await ctx.call('simulate', payload);
            GT.toast(GT.t('Enregistré.'));
            GT.rerender();
          } catch (er) {
            GT.error((er && er.message) || GT.t('Erreur lors de l’opération'));
          }
        };
      }
      var clr = root.querySelector('[data-iofc-clear]');
      if (clr) {
        clr.onclick = async function () {
          try {
            await ctx.call('clear_history', {});
            GT.toast(GT.t('Effacé.'));
            GT.rerender();
          } catch (er) {
            GT.error((er && er.message) || GT.t('Erreur lors de l’opération'));
          }
        };
      }
    },
    renderDashboard: function (ctx) {
      var html = GT.html, esc = GT.esc;
      var d = ctx.data || {};
      var est = d.estimate || {};
      return html`
        <div class="panel" style="margin-bottom:14px">
          <div class="panel-head">
            <h2>${tr('Calculateur Marge & IOFC')}</h2>
            <span class="pill blue">Addon</span>
          </div>
          <div class="panel-body">
            <div class="gt-kpi-addon-dash">
              <span>${tr('Marge IOFC / jour')}: <b style="color:${Number(est.daily_iofc_da) >= 0 ? 'var(--green)' : 'var(--red)'}">${fmtN(est.daily_iofc_da, 0)} DA</b></span>
              <span>${tr('Part alimentaire')}: <b>${fmtN(est.feed_share_pct, 1)} %</b></span>
              <button type="button" class="btn small" data-go="#/addon/farm_kpi_calculator">${tr('Ouvrir le calculateur')}</button>
            </div>
          </div>
        </div>`;
    },
  });
})();
