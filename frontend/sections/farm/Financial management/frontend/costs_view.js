/* Onglet Coûts de production & espèces (#/costs) — Financial management/frontend.
 * Intégré dans le shell unifié Gestion financière : les éléments non financiers
 * (Effectif, Besoins alimentaires, analyse fourragère) restent dans #/fodder et
 * #/species/<code>/nutrition.
 */
(function () {
  'use strict';
  const { html, t, fmt, P, section, COST_LABEL } = PageCommon;
  const fm = () => globalThis.FarmSections.Farm.FinancialManagement;
  const fmApi = () => fm().api;

  function catLabel(k) {
    const map = Object.assign({
      milk_sale: 'Vente de lait',
      meat_sale: 'Vente de viande',
      animal_sale: 'Vente d’animaux vivants',
      live_animal_sale: 'Vente d’animaux vivants',
      fertilizer_sale: 'Vente d’engrais organique',
      crop_sale: 'Vente culture',
      feed: 'Alimentation',
      vet: 'Vétérinaire',
      insemination: 'Insémination',
      labor: 'Main-d’œuvre',
      energy: 'Énergie / Eau',
      bedding: 'Litière',
      supplement: 'Supplément',
      medicine: 'Médicament / Véto',
      equipment: 'Équipement',
      other: 'Autre',
    }, COST_LABEL || {});
    return map[k] || k;
  }

  function natureBadge(txType) {
    return txType === 'income'
      ? html`<span class="badge-soft ok">${t('Recette')}</span>`
      : html`<span class="badge-soft warn">${t('Dépense')}</span>`;
  }

  function scopeText(row) {
    const sc = row.scope || 'species';
    if (row.animal_type_code) return P.costs._speciesName(row.animal_type_code);
    if (row.crop_type_code) {
      const cr = fmApi().enabledCrops().find(c => c.code === row.crop_type_code);
      return cr ? fmApi().speciesLabel(cr) : row.crop_type_code;
    }
    return t(sc === 'crop' ? 'Cultures' : sc === 'overhead' ? 'Frais généraux' : 'Animaux');
  }

  P.costs = {
    title: () => t('Gestion financière'),
    _tab: 'all',
    async load(tab) {
      const data = await fmApi().loadUnifiedFinance({
        mainTab: 'production',
        prodTab: tab || 'all',
      });
      P.costs._tab = data.selectedTab || 'all';
      return data;
    },
    _bucket(d, code) {
      const list = (d.animalAnalytics && d.animalAnalytics.by_bucket) || d.by_bucket || [];
      return list.find(b => b.scope === 'species' && b.code === code)
        || { code: code, scope: 'species', revenue: 0, expenses: 0, profit: 0, margin_pct: 0 };
    },
    _speciesName(code) {
      const sp = fmApi().enabledSpecies().find(s => s.code === code);
      return sp ? fmApi().speciesLabel(sp) : t(code);
    },
    _generalView(d) {
      const an = d.animalAnalytics || {};
      const buckets = (an.by_bucket || []).filter(b => b.scope === 'species');
      const tx = (an.transactions_by_category) || d.transactions_by_category || {};
      const srv = ((an.service_totals && an.service_totals.by_category)
        || (d.service_totals && d.service_totals.by_category) || {});
      const feedExpense = Object.entries(tx).reduce(
        (sum, [k, v]) => /aliment|feed/i.test(k) ? sum + Number(v || 0) : sum, 0
      ) + Number(srv.feed || 0);
      const totalExp = Number(an.expenses || 0);
      const codes = [];
      buckets.forEach(b => { if (!codes.includes(b.code)) codes.push(b.code); });
      fmApi().enabledSpecies().forEach(sp => { if (!codes.includes(sp.code)) codes.push(sp.code); });
      const rows = codes.map(code => ({ code, b: P.costs._bucket(d, code) }));
      return html`
        <dl class="kpi-strip four">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(an.revenue || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(totalExp)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${(an.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(an.profit || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Coût alimentaire enregistré')}</dt><dd>${fmt.int(feedExpense)}<small>${t('DA')}</small></dd></div>
        </dl>
        ${section(t('Recettes, dépenses et marge par espèce'), rows.length ? html`
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Espèce')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Marge %')}</th><th class="n">${t('Part des dépenses')}</th><th></th>
          </tr></thead><tbody>
            ${rows.map(r => html`<tr class="static">
              <td><b>${P.costs._speciesName(r.code)}</b></td>
              <td class="n">${fmt.int(r.b.revenue)}</td>
              <td class="n">${fmt.int(r.b.expenses)}</td>
              <td class="n" style="color:${r.b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(r.b.profit)}</td>
              <td class="n">${fmt.num(r.b.margin_pct || 0, 1)}%</td>
              <td class="n">${totalExp > 0 ? (r.b.expenses / totalExp * 100).toFixed(1) + '%' : '0%'}</td>
              <td class="n"><button type="button" class="btn small ghost" data-cost-tab="${r.code}">${t('Détail')}</button></td>
            </tr>`)}
          </tbody></table></div>
        ` : GT.empty(t('Aucune donnée animale'), t('Enregistrez une opération ou un coût pour voir la répartition par espèce.')))}
        <p class="note">${t('La somme des lignes par espèce correspond exactement au total général : aucun coût ni aucune vente n’est compté deux fois.')}</p>
      `;
    },
    _cowsView(d) {
      const b = P.costs._bucket(d, 'cows');
      const cowTx = (d.transactions || []).filter(x => {
        const sc = x.scope || 'species';
        return sc === 'species' && (!x.animal_type_code || x.animal_type_code === 'cows');
      });
      const cowCostRows = (d.cost_rows || []).filter(x => {
        const sc = x.scope || 'species';
        return sc === 'species' && (!x.animal_type_code || x.animal_type_code === 'cows');
      });
      const cowEntries = [
        ...cowTx.map(x => ({ date: x.day, tx_type: x.tx_type, category: x.category, desc: x.description, amount: x.amount })),
        ...cowCostRows.map(c => ({ date: c.date, tx_type: c.tx_type, category: c.category, desc: c.title || c.notes, amount: c.amount })),
      ].sort((a, z) => String(z.date || '').localeCompare(String(a.date || '')));
      const margins = d.margins || [];
      const ms = d.cow_margins_summary || (d.cows_summary && d.cows_summary.margins_summary) || {};
      const hasAlloc = Number(ms.total_allocated_herd_cost || 0) > 0;
      return html`
        <dl class="kpi-strip four">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(b.revenue)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(b.expenses)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge %')}</dt><dd>${fmt.num(b.margin_pct || 0, 1)}<small>%</small></dd></div>
        </dl>
        ${margins.length ? section(t('Marge par vache'), html`
          ${hasAlloc ? html`<p class="note" style="margin-top:0">${t('Coûts directs')} : <b>${fmt.int(ms.total_direct_cost || 0)} ${t('DA')}</b> · ${t('Coûts troupeau alloués')} : <b>${fmt.int(ms.total_allocated_herd_cost || 0)} ${t('DA')}</b> (${fmt.int(ms.allocated_cost_per_cow || 0)} ${t('DA')}/${t('vache')})</p>` : ''}
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Vache')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Recette')}</th>${hasAlloc ? html`<th class="n">${t('Coût direct')}</th><th class="n">${t('Troupeau')}</th>` : ''}<th class="n">${t('Coût')}</th><th class="n">${t('Marge')}</th>
          </tr></thead><tbody>
            ${margins.slice().sort((a, z) => z.margin - a.margin).slice(0, 12).map(m => html`<tr class="static">
              <td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td>
              <td class="n">${fmt.num(m.liters)}</td>
              <td class="n">${fmt.int(m.revenue)}</td>
              ${hasAlloc ? html`<td class="n">${fmt.int(m.direct_cost || 0)}</td><td class="n">${fmt.int(m.allocated_cost || 0)}</td>` : ''}
              <td class="n">${fmt.int(m.cost)}</td>
              <td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(m.margin)}</td>
            </tr>`)}
          </tbody></table></div>
          ${margins.length > 12 ? html`<div class="toolbar"><button type="button" class="btn small ghost" data-more="fin-margins">${t('Voir tout')} (${margins.length})</button></div>` : ''}
        `) : ''}
        ${cowEntries.length ? section(t('Dernières opérations'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th></tr></thead><tbody>
          ${cowEntries.slice(0, 20).map(x => html`<tr class="static"><td>${fmt.date(x.date)}</td><td>${natureBadge(x.tx_type)}</td><td>${t(catLabel(x.category))}</td><td>${x.desc || '—'}</td><td class="n">${fmt.int(x.amount)}</td></tr>`)}
        </tbody></table></div>`) : GT.empty(t('Aucune opération'), t('Ajoutez une dépense ou une recette.'))}
        <div class="toolbar">
          <button type="button" class="btn small" data-go="#/fodder">${t('Ouvrir la planification des fourrages')}</button>
        </div>
      `;
    },
    _speciesView(d, code) {
      const b = P.costs._bucket(d, code);
      const sp = d.species || null;
      const k = (sp && sp.kpis) || {};
      const spTx = (d.transactions || []).filter(x => (x.scope || 'species') === 'species' && x.animal_type_code === code);
      return html`
        <dl class="kpi-strip four">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(b.revenue)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(b.expenses)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge %')}</dt><dd>${fmt.num(b.margin_pct || 0, 1)}<small>%</small></dd></div>
        </dl>
        ${sp ? section(t('Détails d’élevage (indicatif, non additionné)'), html`
          <dl class="kpi-strip three">
            <div><dt>${t('Coût alimentaire enregistré')}</dt><dd>${fmt.int(k.feed_cost || 0)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Coût sanitaire enregistré')}</dt><dd>${fmt.int(k.health_cost || 0)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Production enregistrée')}</dt><dd>${fmt.int(k.total_revenue || 0)}<small>${t('DA')}</small></dd></div>
          </dl>
          <p class="note">${t('Ces montants proviennent du journal d’élevage de l’espèce. Ils sont indicatifs et ne sont pas additionnés aux recettes et dépenses financières ci-dessus.')}</p>
        `) : GT.empty(t('Aucune donnée pour cette espèce.'), t('Enregistrez des sujets ou des opérations pour cette espèce.'))}
        ${spTx.length ? section(t('Dernières opérations'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th></tr></thead><tbody>
          ${spTx.slice(0, 20).map(x => html`<tr class="static"><td>${fmt.date(x.day)}</td><td>${natureBadge(x.tx_type)}</td><td>${t(catLabel(x.category))}</td><td>${x.description || '—'}</td><td class="n">${fmt.int(x.amount)}</td></tr>`)}
        </tbody></table></div>`) : ''}
        <div class="toolbar">
          <button type="button" class="btn small" data-go="#/species/${code}/nutrition">${t('Ouvrir le stock des aliments')}</button>
        </div>
      `;
    },
    _allView(d) {
      const cats = {};
      Object.entries(d.transactions_by_category || {}).forEach(([k, v]) => {
        const lbl = catLabel(k);
        if (v) cats[lbl] = (cats[lbl] || 0) + Number(v || 0);
      });
      const service = (d.service_totals && d.service_totals.by_category) || {};
      Object.keys(service).forEach(k => {
        const v = Number(service[k] || 0);
        if (v) {
          const lbl = catLabel(k);
          cats[lbl] = (cats[lbl] || 0) + v;
        }
      });
      const list = Object.entries(cats).sort((a, b) => b[1] - a[1]);
      const mx = Math.max(1, ...list.map(x => x[1]));
      const an = d.analytics || null;
      const rev = an ? an.revenue : Number(d.revenue || 0);
      const exp = an ? an.expenses : Number(d.expenses || 0);
      const bal = an ? an.profit : (rev - exp);
      const mpct = an ? an.margin_pct : (rev > 0 ? (bal / rev * 100) : 0);
      return html`
        <dl class="kpi-strip four">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(rev)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(exp)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Solde')}</dt><dd style="color:${bal < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(bal)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge %')}</dt><dd>${fmt.num(mpct, 1)}<small>%</small></dd></div>
        </dl>
        ${section(t('Par catégorie (dépenses)'), list.length ? html`${list.map(([k, v]) => html`<div class="cost-row"><span>${t(k)}</span><div class="bar"><i style="width:${Math.round(v / mx * 100)}%"></i></div><span class="num" style="text-align:end">${fmt.int(v)} ${t('DA')}</span></div>`)}` : GT.empty(t('Aucune dépense saisie'), t('Les dépenses de la période sélectionnée apparaîtront ici.')))}
        ${d.transactions && d.transactions.length ? section(t('Dernières opérations'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th></tr></thead><tbody>${d.transactions.slice(0, 20).map(x => html`<tr class="static"><td>${fmt.date(x.day)}</td><td>${natureBadge(x.tx_type)}</td><td>${t(catLabel(x.category))}</td><td>${scopeText(x)}</td><td>${x.description || '—'}</td><td class="n">${fmt.int(x.amount)}</td></tr>`)}</tbody></table></div>`) : ''}`;
    },
    _scopeView(d, kind) {
      const an = d.analytics || {};
      const buckets = (an.by_bucket || []).filter(b => b.scope === kind);
      const cropTypes = (GT.meta && GT.meta.crop_types) || [];
      const label = code => {
        if (kind === 'overhead') return t('Frais généraux');
        const cr = cropTypes.find(c => c.code === code);
        return cr ? fmApi().speciesLabel(cr) : t(code);
      };
      const scopedTx = (d.transactions || []).filter(x => (x.scope || 'species') === kind);
      return html`
        <dl class="kpi-strip four">
          <div><dt>${t('Recettes')}</dt><dd>${fmt.int(an.revenue || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Dépenses')}</dt><dd>${fmt.int(an.expenses || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge')}</dt><dd style="color:${(an.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(an.profit || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Marge %')}</dt><dd>${fmt.num(an.margin_pct || 0, 1)}<small>%</small></dd></div>
        </dl>
        ${section(t('Détail par périmètre'), buckets.length ? html`
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Périmètre')}</th><th class="n">${t('Recettes')}</th><th class="n">${t('Dépenses')}</th><th class="n">${t('Marge')}</th><th class="n">${t('Marge %')}</th>
          </tr></thead><tbody>
            ${buckets.map(b => html`<tr class="static">
              <td><b>${label(b.code)}</b></td>
              <td class="n">${fmt.int(b.revenue)}</td>
              <td class="n">${fmt.int(b.expenses)}</td>
              <td class="n" style="color:${b.profit < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(b.profit)}</td>
              <td class="n">${fmt.num(b.margin_pct || 0, 1)}%</td>
            </tr>`)}
          </tbody></table></div>
        ` : GT.empty(t('Aucune donnée'), t('Aucune opération pour ce périmètre.')))}
        ${scopedTx.length ? section(t('Dernières opérations'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th></tr></thead><tbody>
          ${scopedTx.slice(0, 20).map(x => html`<tr class="static"><td>${fmt.date(x.day)}</td><td>${natureBadge(x.tx_type)}</td><td>${t(catLabel(x.category))}</td><td>${x.description || '—'}</td><td class="n">${fmt.int(x.amount)}</td></tr>`)}
        </tbody></table></div>`) : ''}
        <p class="note">${t('Les montants proviennent du périmètre sélectionné ; ils sont déjà inclus dans « Toute la ferme ».')}</p>
      `;
    },
    _productionBody(d) {
      const api = fmApi();
      const tab = d.selectedTab || P.costs._tab || 'all';
      const specTabs = (d.uiSpec && d.uiSpec.tabs) || api.DEFAULT_UI_SPEC.tabs;
      const lblOf = (id, fallback) => {
        const hit = specTabs.find(x => x.id === id);
        if (!hit) return t(fallback);
        return I18N.lang === 'ar' ? (hit.label_ar || hit.label_fr) : (hit.label_fr || hit.label_ar);
      };
      const tabs = [
        ['all', lblOf('all', 'Toute la ferme')],
        ['general', lblOf('general', 'Général')],
        ...api.enabledSpecies().map(s => [s.code, api.speciesLabel(s)]),
        ['crop', lblOf('crop', 'Cultures')],
        ['overhead', lblOf('overhead', 'Frais généraux')],
      ];
      let body;
      if (tab === 'all') body = P.costs._allView(d);
      else if (tab === 'general') body = P.costs._generalView(d);
      else if (tab === 'cows') body = P.costs._cowsView(d);
      else if (tab === 'crop' || tab === 'overhead') body = P.costs._scopeView(d, tab);
      else body = P.costs._speciesView(d, tab);
      return html`
        <div id="costs-intervention-slot"></div>
        <div class="tabs fm-prod-tabs" role="tablist">
          ${tabs.map(([code, lbl]) => html`<button type="button" role="tab" aria-selected="${tab === code ? 'true' : 'false'}" data-cost-tab="${code}">${lbl}</button>`)}
        </div>
        ${body}`;
    },
    view(d) {
      return fm().shell.view(d, 'production');
    },
    bind(root, d) {
      return fm().shell.bind(root, d, 'production');
    },
  };
})();
