/* Page Cultures fourragères (#/forage) — parcelles fourragères, récoltes et
 * autonomie en matière sèche. Les récoltes exportées alimentent l'entrepôt
 * central (`warehouse_items`, lot `fodder-plot-<id>`), qui reste la source de
 * stock/prix lue par la planification des fourrages (#/fodder).
 */
(function () {
  'use strict';
  const { html, t, fmt, icon, $, P, call, head, section, fdNum } = PageCommon;

  const feedLabel = (feeds, idx) => {
    const f = (feeds || []).find(x => Number(x.idx) === Number(idx));
    if (!f) return '—';
    return I18N.lang === 'ar' ? (f.name_ar || f.name_fr || f.name || '') : (f.name_fr || f.name || '');
  };

  P.forage = {
    title: () => t('Cultures fourragères'),
    async load() {
      const [forage, fodder] = await Promise.all([
        call('warehouse_forage_overview'),
        call('fodder_state').catch(() => null),
      ]);
      return { forage: forage || {}, fodder };
    },
    view(d) {
      const dir = I18N.lang === 'ar' ? 'rtl' : 'ltr';
      const forage = d.forage || { plots: [], feeds: [] };
      const plots = forage.plots || [];
      const feeds = forage.feeds || [];
      const dm = ((d.fodder && d.fodder.results) || {}).dm_table || [];
      const totalArea = plots.reduce((a, p) => a + Number(p.area_ha || 0), 0);
      const totalFreshT = plots.reduce((a, p) => a + Number(p.net_fresh_kg || 0), 0) / 1000;
      const totalDmT = plots.reduce((a, p) => a + Number(p.net_dm_kg || 0), 0) / 1000;
      const exported = plots.filter(p => p.exported).length;

      return html`
        ${head(t('Cultures fourragères'),
          t('Parcelles, calendrier de récolte et autonomie en matière sèche — chaque récolte exportée alimente l’entrepôt central.'),
          html`<button type="button" class="btn primary" data-forage-act="add-plot">${icon('plus')}${t('Ajouter une parcelle')}</button>`)}

        <dl class="kpi-strip five" dir="${dir}">
          <div><dt>${t('Parcelles fourragères')}</dt><dd>${fmt.int(plots.length)}</dd></div>
          <div><dt>${t('Surface totale')}</dt><dd>${fmt.num(totalArea, 2)}<small>${t('ha')}</small></dd></div>
          <div><dt>${t('Production nette (t)')}</dt><dd>${fmt.num(totalFreshT, 1)}<small>${t('t')}</small></dd></div>
          <div><dt>${t('MS nette (t)')}</dt><dd>${fmt.num(totalDmT, 1)}<small>${t('t MS')}</small></dd></div>
          <div><dt>${t('Récoltes exportées')}</dt><dd>${fmt.int(exported)} / ${fmt.int(plots.length)}</dd></div>
        </dl>

        <div class="fodder-inline-bar" dir="${dir}">
          <span class="muted grow">${t('La gestion des stocks et des prix reste dans l’Entrepôt central : exportez une récolte depuis cette page pour créer ou réapprovisionner son article (lot « fodder-plot-<id> »).')}</span>
          <button type="button" class="btn small" data-go="#/warehouse">${t('Ouvrir l’Entrepôt central')}</button>
          <button type="button" class="btn small ghost" data-go="#/fodder">${t('Besoins et rations des vaches')}</button>
        </div>

        ${section(t('Parcelles fourragères'), html`<div class="table-wrap" dir="${dir}"><table class="t">
          <thead><tr>
            <th>${t('Parcelle')}</th><th>${t('Culture fourragère')}</th><th class="n">${t('Surface (ha)')}</th>
            <th>${t('Semis')}</th><th>${t('Récolte')}</th><th class="n">${t('Rendement brut (t/ha)')}</th><th class="n">${t('Rendement MS (t/ha)')}</th><th class="n">${t('Pertes %')}</th>
            <th class="n">${t('Brut net (t)')}</th><th class="n">${t('MS nette (t)')}</th><th>${t('Entrepôt')}</th><th></th>
          </tr></thead>
          <tbody>
            ${plots.length ? plots.map(p => html`<tr class="static">
              <td><b>${p.label || '—'}</b></td>
              <td>${feedLabel(feeds, p.crop_feed_idx)}</td>
              <td class="n">${fmt.num(p.area_ha, 1)}</td>
              <td>${p.sowing_date ? fmt.date(p.sowing_date) : '—'}</td>
              <td>${p.harvest_date ? fmt.date(p.harvest_date) : '—'}</td>
              <td class="n">${fmt.num(p.yield_fresh_t_ha, 1)}</td>
              <td class="n">${fmt.num(p.yield_dm_t_ha, 1)}</td>
              <td class="n">${fmt.num(p.storage_loss_pct, 0)}</td>
              <td class="n">${fmt.num((p.net_fresh_kg || 0) / 1000, 1)}</td>
              <td class="n">${fmt.num((p.net_dm_kg || 0) / 1000, 1)}</td>
              <td>${p.exported ? html`<span class="pill green">${t('Exportée en stock')}</span>` : html`<span class="pill">${t('Non exportée')}</span>`}</td>
              <td class="n"><div class="row-actions">
                <button type="button" class="btn small ${p.exported ? '' : 'primary'}" data-export-plot="${p.id}">${p.exported ? t('Ajouter au stock') : t('Exporter la récolte')}</button>
                <button type="button" class="btn small" data-edit-plot="${p.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-plot="${p.id}">${t('Supprimer')}</button>
              </div></td>
            </tr>`) : html`<tr class="static"><td colspan="12">${GT.empty(t('Aucune parcelle enregistrée.'), t('Ajoutez une parcelle fourragère pour relier semis, récolte et stock.'))}</td></tr>`}
          </tbody>
        </table></div>`, fmt.int(plots.length))}

        ${section(t('Autonomie fourragère en matière sèche (tonnes MS)'), html`
          <div class="table-wrap" dir="${dir}"><table class="t">
            <thead><tr>
              <th>${t('Fourrage')}</th><th class="n">${t('Besoin brut (t)')}</th><th class="n">${t('MS %')}</th><th class="n">${t('Besoin MS (t)')}</th><th class="n">${t('Stock MS (t)')}</th><th class="n">${t('Autoproduction brute (t)')}</th><th class="n">${t('Autoproduction MS (t)')}</th><th class="n">${t('Solde MS (t)')}</th><th class="n">${t('Couverture %')}</th><th class="n">${t('Hectares supp.')}</th>
            </tr></thead>
            <tbody>
              ${dm.length ? dm.map(x => html`<tr class="static">
                <td><b>${x.name}</b></td>
                <td class="n">${fdNum(x.need_fresh_t, 1)}</td>
                <td class="n">${fdNum(x.dm_pct, 0)}%</td>
                <td class="n">${fdNum(x.need_dm_t, 1)}</td>
                <td class="n">${fdNum(x.stock_dm_t, 1)}</td>
                <td class="n">${fdNum(x.own_fresh_t, 1)}</td>
                <td class="n">${fdNum(x.own_dm_t, 1)}</td>
                <td class="n" style="color:${x.balance_dm_t < 0 ? 'var(--red)' : 'var(--green)'}"><b>${fdNum(x.balance_dm_t, 1)}</b></td>
                <td class="n">${x.coverage_pct == null ? '—' : x.coverage_pct.toFixed(0) + '%'}</td>
                <td class="n">${x.extra_ha == null ? '—' : fdNum(x.extra_ha, 1)}</td>
              </tr>`) : html`<tr class="static"><td colspan="10">${GT.empty(t('Aucune donnée de besoin ou de production à comparer.'), '')}</td></tr>`}
            </tbody>
          </table></div>
          <p class="muted" style="margin:10px 0 0">${t('Le besoin et le stock MS sont calculés par la planification des fourrages à partir des rations des vaches et du stock de l’entrepôt ; l’autoproduction provient des parcelles ci-dessus.')}</p>
        `)}
      `;
    },
    bind(root, d) {
      const forage = d.forage || { plots: [], feeds: [] };
      const plots = forage.plots || [];
      const feeds = forage.feeds || [];

      const openPlotModal = (existing) => {
        const vals = existing
          ? { ...existing, sowing_date: existing.sowing_date || '', harvest_date: existing.harvest_date || '' }
          : { crop_feed_idx: 3, area_ha: 0, sowing_date: '', harvest_date: '', yield_fresh_t_ha: 0, yield_dm_t_ha: 0, storage_loss_pct: 10 };
        GT.form({
          title: existing ? t('Modifier la parcelle fourragère') : t('Nouvelle parcelle fourragère'),
          wide: true,
          values: vals,
          fields: [
            { name: 'label', label: t('Parcelle fourragère'), required: true },
            { name: 'crop_feed_idx', type: 'choice', label: t('Culture fourragère'), choices: feeds.map(f => ({ value: f.idx, label: feedLabel(feeds, f.idx) })) },
            { name: 'area_ha', type: 'number', step: '0.1', label: t('Surface (ha)') },
            { name: 'sowing_date', type: 'date', label: t('Semis') },
            { name: 'harvest_date', type: 'date', label: t('Récolte') },
            { name: 'yield_fresh_t_ha', type: 'number', step: '0.5', label: t('Rendement brut (t/ha)') },
            { name: 'yield_dm_t_ha', type: 'number', step: '0.5', label: t('Rendement MS (t/ha)') },
            { name: 'storage_loss_pct', type: 'number', step: '1', label: t('Pertes %') },
          ],
          onSubmit: v => call('fodder_save_plot', { ...v, id: existing ? existing.id : undefined }),
          done: t('Parcelle enregistrée.'),
        });
      };

      root.addEventListener('click', async (e) => {
        const add = e.target.closest('[data-forage-act="add-plot"]');
        if (add) { openPlotModal(null); return; }
        const ex = e.target.closest('[data-export-plot]');
        if (ex) {
          const p = plots.find(x => String(x.id) === ex.dataset.exportPlot);
          if (!p) return;
          if (p.exported) {
            GT.form({
              title: `${p.label || t('Parcelle fourragère')} — ${t('Ajouter au stock')}`,
              values: { kg: 0 },
              fields: [{ name: 'kg', type: 'number', step: '100', label: t('Quantité ajoutée (kg)'), required: true }],
              onSubmit: v => call('fodder_export_plot_harvest', p.id, Number(v.kg || 0)),
              done: t('Stock mis à jour.'),
            });
          } else {
            try {
              const res = await call('fodder_export_plot_harvest', p.id);
              GT.toast(t('Récolte exportée au stock : {n} kg', { n: fmt.num((res && res.exported_kg) || 0, 0) }));
              GT.refresh();
            } catch (err) { GT.toast(err.message, { error: true }); }
          }
          return;
        }
        const ep = e.target.closest('[data-edit-plot]');
        if (ep) {
          const p = plots.find(x => String(x.id) === ep.dataset.editPlot);
          if (p) openPlotModal(p);
          return;
        }
        const dp = e.target.closest('[data-del-plot]');
        if (dp) {
          if (!await GT.confirm(t('Supprimer cette parcelle ?'), { danger: true })) return;
          try { await call('fodder_delete_plot', +dp.dataset.delPlot); GT.toast(t('Parcelle supprimée.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        }
      });
    },
  };

})();
