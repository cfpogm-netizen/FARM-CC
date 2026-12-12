/* Shell unifié Gestion financière (#/finance, #/finance/*, #/costs, #/financial-management). */
(function () {
  'use strict';
  const {
    html, raw, esc, t, fmt, $, icon, P,
    head, section, panel, moreBtn, recordForm, exportRecords, importCsv, COST_LABEL,
  } = PageCommon;
  const fm = () => globalThis.FarmSections.Farm.FinancialManagement;
  const fmApi = () => fm().api;

  function specLabel(item, fallback) {
    if (!item) return t(fallback || '');
    return I18N.lang === 'ar'
      ? (item.label_ar || item.label_fr || t(fallback || ''))
      : (item.label_fr || item.label_ar || t(fallback || ''));
  }

  function catLabel(k, row) {
    if (row && row.category === 'custom' && row.custom_category) return row.custom_category;
    const subMap = {
      solar: 'Énergie solaire',
      fuel: 'Carburant / Pétrole',
      petroleum: 'Carburant / Pétrole',
      electricity: 'Électricité',
      water: 'Eau',
      seeds: 'Semences',
      fertilizer: 'Engrais',
      phytosanitary: 'Phytosanitaire',
      irrigation: 'Irrigation',
      harvest: 'Récolte',
      wages: 'Salaires / Main-d’œuvre',
      maintenance: 'Maintenance',
      equipment: 'Équipement',
      overhead: 'Frais généraux',
    };
    if (row && row.subcategory && subMap[row.subcategory]) return t(subMap[row.subcategory]);
    const map = Object.assign({
      milk_sale: 'Vente de lait',
      animal_sale: 'Vente animal',
      crop_sale: 'Vente culture',
      feed: 'Alimentation',
      vet: 'Vétérinaire',
      insemination: 'Insémination',
      labor: 'Main-d’œuvre',
      energy: 'Énergie / Eau',
      bedding: 'Litière',
      seeds: 'Semences',
      inputs: 'Intrants agricoles',
      maintenance: 'Maintenance & équipement',
      custom: 'Coût personnalisé',
      supplement: 'Supplément',
      medicine: 'Médicament / Véto',
      other: 'Autre',
    }, COST_LABEL || {});
    return map[k] || k;
  }

  function natureBadge(txType) {
    return txType === 'income'
      ? html`<span class="badge-soft ok">${t('Recette')}</span>`
      : html`<span class="badge-soft warn">${t('Dépense')}</span>`;
  }

  function paymentBadge(c) {
    if (c.is_overdue) return html`<span class="fm-status is-overdue">${t('En retard')}</span>`;
    const map = {
      paid: ['is-paid', 'Payé'],
      pending: ['is-pending', 'En attente'],
      unpaid: ['is-unpaid', 'Non payé'],
      partial: ['is-pending', 'Partiel'],
    };
    const [cls, lbl] = map[c.payment_status || 'paid'] || ['is-paid', 'Payé'];
    return html`<span class="fm-status ${cls}">${t(lbl)}</span>`;
  }

  function rowScopeLabel(row, d) {
    const spList = ((d.catalog && d.catalog.animal_types) || fmApi().enabledSpecies());
    const crList = ((d.catalog && d.catalog.crop_types) || fmApi().enabledCrops());
    const sc = row.scope || 'species';
    if (row.animal_type_code) {
      const sp = spList.find(s => s.code === row.animal_type_code);
      return sp ? fmApi().speciesLabel(sp) : t(row.animal_type_code);
    }
    if (row.crop_type_code) {
      const cr = crList.find(c => c.code === row.crop_type_code);
      return cr ? fmApi().speciesLabel(cr) : row.crop_type_code;
    }
    return t(sc === 'crop' ? 'Cultures' : sc === 'overhead' ? 'Frais généraux' : 'Animaux');
  }

  function animalCellLabel(x) {
    if (x.animal_type === 'herd' || x.animal_number === 'Troupeau' || x.animal_number === 'القطيع') {
      return t('Troupeau');
    }
    return x.animal_number || '—';
  }

  function renderMainTabs(d, mainTab) {
    const api = fmApi();
    const tabs = (d.uiSpec && d.uiSpec.main_tabs) || api.DEFAULT_UI_SPEC.main_tabs;
    const isSubpage = ['cows', 'livestock', 'crops', 'operations', 'energy'].includes(mainTab);
    return html`
      <div class="tabs" role="tablist" style="margin-bottom:10px">
        ${tabs.map(tb => {
          const active = mainTab === tb.id || (tb.id === 'overview' && isSubpage);
          return html`<button type="button" role="tab" aria-selected="${active ? 'true' : 'false'}" data-fm-tab="${tb.id}">${specLabel(tb, tb.id)}</button>`;
        })}
      </div>`;
  }

  function renderSubnav(d, mainTab) {
    const subpages = (d.uiSpec && d.uiSpec.subpages) || fmApi().DEFAULT_UI_SPEC.subpages;
    if (mainTab === 'production') return '';
    return html`<nav class="fm-subnav" aria-label="${t('Sous-pages financières')}">
      ${subpages.map(sp => {
        const active = mainTab === sp.id;
        return html`<button type="button" class="fm-subnav-btn${active ? ' is-active' : ''}" data-go="${sp.route}" aria-current="${active ? 'page' : 'false'}">${specLabel(sp, sp.id)}</button>`;
      })}
    </nav>`;
  }

  function renderFilterBar(d, mainTab) {
    const api = fmApi();
    const presets = (d.uiSpec && d.uiSpec.period_presets) || api.DEFAULT_UI_SPEC.period_presets;
    const preset = d.periodPreset || 'all';
    const sc = d.scope || 'all';
    const catSp = (d.catalog && d.catalog.animal_types) || api.enabledSpecies();
    const catCr = (d.catalog && d.catalog.crop_types) || api.enabledCrops();
    const spLabel = api.speciesLabel;
    const showScopeSelect = mainTab !== 'production' && mainTab !== 'cows';
    const hasCustomFilter = Boolean(d.dateFrom || d.dateTo || preset !== 'all' || (showScopeSelect && sc !== 'all'));

    return html`<div class="dash-filter-bar">
      <div class="fld-inline">
        <label for="fin-period">${t('Période')}</label>
        <select id="fin-period" class="field-in">
          ${presets.map(p => html`<option value="${p.id}" ${preset === String(p.id) ? raw('selected') : ''}>${specLabel(p, p.id)}</option>`)}
          ${preset === 'custom' ? html`<option value="custom" selected>${t('Période personnalisée')}</option>` : ''}
        </select>
      </div>
      ${showScopeSelect ? html`<div class="fld-inline">
        <label for="fin-scope">${t('Périmètre')}</label>
        <select id="fin-scope" class="field-in">
          <option value="all" ${sc === 'all' ? raw('selected') : ''}>${t('Toute la ferme')}</option>
          <option value="species" ${sc === 'species' ? raw('selected') : ''}>${t('Tous les animaux')}</option>
          <option value="crop" ${sc === 'crop' ? raw('selected') : ''}>${t('Toutes les cultures')}</option>
          <option value="overhead" ${sc === 'overhead' ? raw('selected') : ''}>${t('Frais généraux')}</option>
          ${catSp.filter(s => s && Number(s.enabled) !== 0).map(s => html`<option value="species:${s.code}" ${sc === ('species:' + s.code) ? raw('selected') : ''}>${spLabel(s)}</option>`)}
          ${catCr.filter(cr => cr && Number(cr.enabled) !== 0).map(cr => html`<option value="crop:${cr.code}" ${sc === ('crop:' + cr.code) ? raw('selected') : ''}>${spLabel(cr)}</option>`)}
        </select>
      </div>` : ''}
      <div class="fld-inline"><label for="fin-from">${t('Du')}</label><input id="fin-from" type="date" class="field-in" value="${d.dateFrom || ''}"></div>
      <div class="fld-inline"><label for="fin-to">${t('Au')}</label><input id="fin-to" type="date" class="field-in" value="${d.dateTo || ''}"></div>
      <button type="button" class="btn small" data-fin-apply>${t('Appliquer')}</button>
      ${hasCustomFilter ? html`<button type="button" class="btn small ghost" data-fin-reset>${t('Réinitialiser')}</button>` : ''}
    </div>`;
  }

  function renderOverview(d) {
    const an = d.analytics || null;
    const t0 = d.totals || {};
    const cash = d.cash_summary || (an && an.cash_summary) || {};
    const rev = Number(an ? an.revenue : (t0.revenue || 0));
    const exp = Number(an ? an.expenses : (t0.expenses != null ? t0.expenses : (t0.cost || 0)));
    const margin = Number(an ? an.profit : (t0.profit != null ? t0.profit : (t0.margin || (rev - exp))));
    const marginPct = Number(an ? an.margin_pct : (t0.margin_pct != null ? t0.margin_pct : (rev > 0 ? (margin / rev * 100) : 0)));

    const dom = (an && an.domain_summary) || d.domain_summary || {};
    const domLv = dom.livestock || { expenses: 0, revenue: 0, share_pct: 0, count: 0 };
    const domCr = dom.crops_seeds || { expenses: 0, revenue: 0, share_pct: 0, count: 0 };
    const domOp = dom.operations || { expenses: 0, revenue: 0, share_pct: 0, count: 0 };
    const domEn = dom.energy || { expenses: 0, revenue: 0, share_pct: 0, count: 0 };
    const domCu = dom.custom || { expenses: 0, revenue: 0, share_pct: 0, count: 0 };

    const en = (an && an.energy_summary) || d.energy_summary || {};
    const cs = (an && an.crops_summary) || d.crops_summary || {};
    const op = (an && an.operations_summary) || d.operations_summary || {};
    const cw = (an && an.cows_summary) || d.cows_summary || {};
    const pay = (an && an.payables_summary) || d.payables_summary || {};
    const trend = (an && an.trend_points) || d.trend_points || [];
    const margins = d.margins || [];

    const dueTotal = Number(pay.due_total || cash.payables_due || 0);
    const unpaidCount = Number(pay.unpaid_count || 0);
    const overdueCount = Number(pay.overdue_count || cash.overdue_count || 0);

    // 1. Courbe Recettes / Dépenses / Net
    const xLabels = trend.length <= 7
      ? trend.map((p, i) => ({ x: i, label: p.label }))
      : trend.filter((_, i) => i === 0 || i === trend.length - 1 || i % Math.ceil(trend.length / 5) === 0).map(p => ({ x: trend.indexOf(p), label: p.label }));

    const trendChartHtml = trend.length ? html`
      ${raw(Charts.line({
        series: [
          { label: t('Recettes'), color: '#2F6F4E', points: trend.map((p, i) => ({ x: i, y: Number(p.revenue || 0), tip: `${p.label} · ${t('Recettes')}: ${fmt.int(p.revenue)} ${t('DA')}` })) },
          { label: t('Dépenses'), color: '#c45143', points: trend.map((p, i) => ({ x: i, y: Number(p.expenses || 0), tip: `${p.label} · ${t('Dépenses')}: ${fmt.int(p.expenses)} ${t('DA')}` })) },
          { label: t('Solde net'), color: '#2c74a7', points: trend.map((p, i) => ({ x: i, y: Number(p.profit || 0), tip: `${p.label} · ${t('Solde net')}: ${fmt.int(p.profit)} ${t('DA')}` })) },
        ],
        xLabels,
        smooth: true,
        markers: trend.length <= 12,
        yFmt: v => fmt.int(v),
        height: 230,
        label: t('Évolution Recettes, Dépenses & Résultat net'),
      }))}
      <div class="fm-chart-legend">
        <span><i style="background:#2F6F4E"></i>${t('Recettes')}</span>
        <span><i style="background:#c45143"></i>${t('Dépenses')}</span>
        <span><i style="background:#2c74a7"></i>${t('Solde net')}</span>
      </div>
    ` : GT.empty(t('Aucune courbe disponible'), t('Ajoutez des recettes ou des coûts pour visualiser les tendances.'));

    // 2. Répartition des coûts par domaine (cliquable vers les sous-pages)
    const domSegs = [
      { label: t('Élevage'), value: domLv.expenses || 0, color: '#2F6F4E', displayValue: fmt.int(domLv.expenses || 0) + ' ' + t('DA'), route: '#/finance/livestock' },
      { label: t('Cultures & Semences'), value: domCr.expenses || 0, color: '#4c9a3a', displayValue: fmt.int(domCr.expenses || 0) + ' ' + t('DA'), route: '#/finance/crops' },
      { label: t('Main-d’œuvre & Ferme'), value: domOp.expenses || 0, color: '#2c74a7', displayValue: fmt.int(domOp.expenses || 0) + ' ' + t('DA'), route: '#/finance/operations' },
      { label: t('Énergie (Solaire & Carburant)'), value: domEn.expenses || 0, color: '#d98a1e', displayValue: fmt.int(domEn.expenses || 0) + ' ' + t('DA'), route: '#/finance/energy' },
      { label: t('Coûts personnalisés'), value: domCu.expenses || 0, color: '#7c3aed', displayValue: fmt.int(domCu.expenses || 0) + ' ' + t('DA'), route: '#/finance/custom' },
    ];

    // 3. Courbe Énergie : Solaire vs Carburant
    const enMonths = en.monthly || [];
    const energyChartHtml = enMonths.length ? html`
      ${raw(Charts.line({
        series: [
          { label: t('Énergie solaire'), color: '#d98a1e', points: enMonths.map((m, i) => ({ x: i, y: Number(m.solar || 0), tip: `${m.month} · ${t('Énergie solaire')}: ${fmt.int(m.solar)} ${t('DA')}` })) },
          { label: t('Carburant / Pétrole'), color: '#c45143', points: enMonths.map((m, i) => ({ x: i, y: Number(m.fuel || 0), tip: `${m.month} · ${t('Carburant / Pétrole')}: ${fmt.int(m.fuel)} ${t('DA')}` })) },
        ],
        xLabels: enMonths.map((m, i) => ({ x: i, label: m.month })),
        smooth: true,
        markers: true,
        yFmt: v => fmt.int(v),
        height: 205,
        label: t('Énergie : Solaire vs Carburant'),
      }))}
      <div class="fm-chart-legend">
        <span><i style="background:#d98a1e"></i>${t('Énergie solaire')} · ${fmt.int(en.solar || 0)} ${t('DA')}</span>
        <span><i style="background:#c45143"></i>${t('Carburant / Pétrole')} · ${fmt.int(en.fuel || 0)} ${t('DA')}</span>
      </div>
    ` : GT.empty(t('Aucune courbe énergétique'), t('Ajoutez un coût solaire ou carburant pour suivre votre transition énergétique.'));

    const milkRate = Math.max(0, Math.min(100, Number(cash.milk_payment_rate_pct || 0)));

    return html`
      <div id="finance-intervention-slot"></div>

      <dl class="kpi-strip four fm-kpi-hero">
        <div>
          <dt>${t('Recettes totales')}</dt>
          <dd class="num">${fmt.int(rev)}<small>${t('DA')} · ${cash.payments_count || 0} ${t('collectes')}</small></dd>
        </div>
        <div>
          <dt>${t('Dépenses totales')}</dt>
          <dd class="num">${fmt.int(exp)}<small>${t('DA')} · ${(cash.tx_expense_count || 0) + (cash.costs_count || 0)} ${t('postes')}</small></dd>
        </div>
        <div>
          <dt>${t('Résultat net')}</dt>
          <dd class="num" style="color:${margin < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(margin)}<small>${t('DA')} · ${fmt.num(marginPct, 1)}%</small></dd>
        </div>
        <div class="fm-kpi-link" data-go="#/finance/ledger">
          <dt>${t('Échéances & Impayés')}</dt>
          <dd class="num" style="color:${overdueCount > 0 ? 'var(--red)' : dueTotal > 0 ? 'var(--orange)' : 'inherit'}">
            ${fmt.int(dueTotal)}<small>${t('DA')} · ${unpaidCount} ${t('à régler')}${overdueCount > 0 ? ` · ${overdueCount} ${t('en retard')}` : ''}</small>
          </dd>
        </div>
      </dl>

      <div class="fm-domain-grid">
        <article class="fm-domain-card">
          <div class="fm-domain-head">
            <span class="fm-domain-title">${t('Vaches & Élevage')}</span>
            <span class="fm-domain-share num">${fmt.num(domLv.share_pct || 0, 1)}%</span>
          </div>
          <div class="fm-domain-val num">${fmt.int(domLv.expenses || 0)} <small>${t('DA')}</small></div>
          <p class="fm-domain-meta">${t('Recettes')} ${fmt.int(domLv.revenue || 0)} ${t('DA')} · ${t('Lait encaissé')} ${fmt.int(cw.milk_paid || cash.milk_paid || 0)} ${t('DA')}</p>
          <div class="fm-domain-foot">
            <button type="button" class="btn small ghost" data-go="#/finance/cows">${t('Vaches & Lait')} →</button>
            <button type="button" class="btn small ghost" data-go="#/finance/livestock">${t('Voir les détails')} →</button>
          </div>
        </article>

        <article class="fm-domain-card">
          <div class="fm-domain-head">
            <span class="fm-domain-title">${t('Cultures & Semences')}</span>
            <span class="fm-domain-share num">${fmt.num(domCr.share_pct || 0, 1)}%</span>
          </div>
          <div class="fm-domain-val num">${fmt.int(domCr.expenses || 0)} <small>${t('DA')}</small></div>
          <p class="fm-domain-meta">${t('Semences')} ${fmt.int(cs.seeds_cost || 0)} ${t('DA')} · ${t('Intrants')} ${fmt.int(cs.inputs_cost || 0)} ${t('DA')}</p>
          <div class="fm-domain-foot">
            <button type="button" class="btn small ghost" data-go="#/finance/crops">${t('Voir les détails')} →</button>
          </div>
        </article>

        <article class="fm-domain-card">
          <div class="fm-domain-head">
            <span class="fm-domain-title">${t('Main-d’œuvre & Opérations')}</span>
            <span class="fm-domain-share num">${fmt.num(domOp.share_pct || 0, 1)}%</span>
          </div>
          <div class="fm-domain-val num">${fmt.int(domOp.expenses || 0)} <small>${t('DA')}</small></div>
          <p class="fm-domain-meta">${t('Main-d’œuvre')} ${fmt.int(op.labor_cost || 0)} ${t('DA')} · ${t('Maintenance')} ${fmt.int(op.maintenance_cost || 0)} ${t('DA')}</p>
          <div class="fm-domain-foot">
            <button type="button" class="btn small ghost" data-go="#/finance/operations">${t('Voir les détails')} →</button>
          </div>
        </article>

        <article class="fm-domain-card">
          <div class="fm-domain-head">
            <span class="fm-domain-title">${t('Énergie (Solaire & Carburant)')}</span>
            <span class="fm-domain-share num">${fmt.num(domEn.share_pct || 0, 1)}%</span>
          </div>
          <div class="fm-domain-val num">${fmt.int(domEn.expenses || 0)} <small>${t('DA')}</small></div>
          <p class="fm-domain-meta">${t('Solaire')} ${fmt.int(en.solar || 0)} ${t('DA')} · ${t('Carburant')} ${fmt.int(en.fuel || 0)} ${t('DA')}</p>
          <div class="fm-domain-foot">
            <button type="button" class="btn small ghost" data-go="#/finance/energy">${t('Voir les détails')} →</button>
          </div>
        </article>
      </div>

      <div class="fm-charts-grid">
        ${panel(t('Courbe financière : Recettes vs Dépenses'), trendChartHtml, {
          aside: trend.length ? `${trend.length} ${t('points')}` : '',
          foot: html`<button type="button" class="btn small ghost" data-go="#/finance/ledger">${t('Ouvrir le journal complet')} →</button>`,
        })}

        ${panel(t('Répartition des dépenses par domaine'), raw(Charts.donut({
          segments: domSegs,
          centerValue: fmt.int(exp),
          centerLabel: t('DA'),
          label: t('Répartition des dépenses par domaine'),
        })), {
          foot: html`<button type="button" class="btn small ghost" data-go="#/costs/all">${t('Analyser par catégorie')} →</button>`,
        })}

        ${panel(t('Énergie mensuelle : Solaire vs Carburant'), energyChartHtml, {
          aside: `${fmt.int(en.total || 0)} ${t('DA')}`,
          foot: html`<button type="button" class="btn small ghost" data-go="#/finance/energy">${t('Voir les détails')} →</button>`,
        })}

        ${panel(t('Trésorerie Lait, Coûts personnalisés & Échéances'), html`
          <div class="fm-cash-summary">
            <div class="fm-cash-row">
              <div>
                <b>${t('Encaissements lait')}</b>
                <span class="muted">${fmt.num(cash.milk_liters || 0)} L · ${t('Estimé')} ${fmt.int(cash.milk_estimated || 0)} ${t('DA')}</span>
              </div>
              <strong class="num" style="color:var(--green)">${fmt.int(cash.milk_paid || 0)} ${t('DA')}</strong>
            </div>
            <div class="fm-progress" aria-hidden="true"><i style="width:${milkRate}%"></i></div>
            <div class="fm-cash-meta muted num">
              <span>${t('Taux d’encaissement')}: ${fmt.num(milkRate, 1)}%</span>
              <span>${t('Reste dû (lait)')}: ${fmt.int(cash.milk_unpaid || 0)} ${t('DA')}</span>
            </div>

            <div class="fm-cash-split">
              <div>
                <span class="muted">${t('Coûts personnalisés')}</span>
                <strong class="num">${fmt.int(domCu.expenses || 0)} ${t('DA')}</strong>
                <small class="muted">${domCu.count || 0} ${t('lignes')}</small>
              </div>
              <div>
                <span class="muted">${t('Coûts récurrents / mois')}</span>
                <strong class="num">${fmt.int(pay.recurring_monthly_total || 0)} ${t('DA')}</strong>
                <small class="muted">${pay.recurring_count || 0} ${t('actifs')}</small>
              </div>
              <div>
                <span class="muted">${t('Factures à payer')}</span>
                <strong class="num" style="color:${overdueCount > 0 ? 'var(--red)' : 'inherit'}">${fmt.int(dueTotal)} ${t('DA')}</strong>
                <small class="muted">${unpaidCount} ${t('en attente')}</small>
              </div>
            </div>
          </div>
        `, {
          foot: html`<div class="row-actions">
            <button type="button" class="btn small ghost" data-go="#/finance/cows">${t('Vaches & Lait')} →</button>
            <button type="button" class="btn small ghost" data-go="#/finance/ledger">${t('Coûts & Échéances')} →</button>
          </div>`,
        })}
      </div>

      ${margins.length ? section(t('Aperçu marge par vache'), html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Vache')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Recette')}</th><th class="n">${t('Coût')}</th><th class="n">${t('Marge')}</th>
        </tr></thead><tbody>
          ${margins.slice().sort((a, b) => b.margin - a.margin).slice(0, 5).map(m => html`<tr class="static">
            <td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td>
            <td class="n num">${fmt.num(m.liters)}</td>
            <td class="n num">${fmt.int(m.revenue)}</td>
            <td class="n num">${fmt.int(m.cost)}</td>
            <td class="n num" style="color:${m.margin < 0 ? 'var(--red)' : 'var(--green)'};font-weight:700">${fmt.int(m.margin)}</td>
          </tr>`)}
        </tbody></table></div>
        <div class="toolbar">
          <button type="button" class="btn small ghost" data-go="#/finance/cows">${t('Voir les détails')} (${margins.length}) →</button>
          ${margins.length > 5 ? moreBtn('fin-margins', margins.length, 5) : ''}
        </div>
      `) : ''}
    `;
  }

  function renderLedger(d) {
    const txFilter = d.txTypeFilter || 'all';
    const costFilter = d.costStatusFilter || 'all';
    const query = (d.searchQuery || '').trim().toLowerCase();
    const allTx = d.transactions || [];
    const allCosts = d.cost_rows || [];
    const payments = d.payments || [];
    const cash = d.cash_summary || {};
    const pay = d.payables_summary || {};

    const matchQuery = txt => !query || String(txt || '').toLowerCase().includes(query);

    const filteredTx = allTx.filter(x => {
      if (txFilter !== 'all' && (x.tx_type || 'expense') !== txFilter) return false;
      if (costFilter === 'unpaid' || costFilter === 'overdue' || costFilter === 'recurring' || costFilter === 'custom') return false;
      return matchQuery(`${x.description || ''} ${x.category || ''} ${x.animal_number || ''}`);
    });

    const filteredCosts = allCosts.filter(c => {
      if (txFilter !== 'all' && (c.tx_type || 'expense') !== txFilter) return false;
      if (costFilter === 'unpaid' && !c.is_unpaid) return false;
      if (costFilter === 'overdue' && !c.is_overdue) return false;
      if (costFilter === 'paid' && (c.payment_status || 'paid') !== 'paid') return false;
      if (costFilter === 'recurring' && !Number(c.is_recurring)) return false;
      if (costFilter === 'custom' && c.category !== 'custom' && !c.custom_category) return false;
      return matchQuery(`${c.title || ''} ${c.custom_category || ''} ${c.subcategory || ''} ${c.category || ''} ${c.notes || ''}`);
    });

    const customTotal = allCosts
      .filter(c => c.category === 'custom' || c.custom_category)
      .reduce((s, c) => s + Number(c.amount || 0), 0);

    return html`
      <dl class="kpi-strip four">
        <div><dt>${t('Échéances à payer')}</dt><dd class="num" style="color:${(pay.due_total || 0) > 0 ? 'var(--orange)' : 'inherit'}">${fmt.int(pay.due_total || 0)}<small>${t('DA')} · ${pay.unpaid_count || 0} ${t('en attente')}</small></dd></div>
        <div><dt>${t('En retard')}</dt><dd class="num" style="color:${(pay.overdue_count || 0) > 0 ? 'var(--red)' : 'inherit'}">${fmt.int(pay.overdue_total || 0)}<small>${t('DA')} · ${pay.overdue_count || 0}</small></dd></div>
        <div><dt>${t('Coûts récurrents / mois')}</dt><dd class="num">${fmt.int(pay.recurring_monthly_total || 0)}<small>${t('DA')} · ${pay.recurring_count || 0} ${t('actifs')}</small></dd></div>
        <div><dt>${t('Coûts personnalisés')}</dt><dd class="num">${fmt.int(customTotal)}<small>${t('DA')} · ${t('Lait encaissé')} ${fmt.int(cash.milk_paid || 0)}</small></dd></div>
      </dl>

      <div class="fm-ledger-bar">
        <div class="tabs" role="tablist">
          <button type="button" role="tab" aria-selected="${txFilter === 'all' ? 'true' : 'false'}" data-tx-filter="all">${t('Toutes')} (${allTx.length + allCosts.length})</button>
          <button type="button" role="tab" aria-selected="${txFilter === 'expense' ? 'true' : 'false'}" data-tx-filter="expense">${t('Dépenses')}</button>
          <button type="button" role="tab" aria-selected="${txFilter === 'income' ? 'true' : 'false'}" data-tx-filter="income">${t('Recettes')}</button>
        </div>
        <div class="fm-status-filters" role="group" aria-label="${t('Filtres coûts & échéances')}">
          ${[
            ['all', 'Tous les coûts'],
            ['unpaid', 'À payer'],
            ['overdue', 'En retard'],
            ['recurring', 'Récurrents'],
            ['custom', 'Personnalisés'],
            ['paid', 'Payés'],
          ].map(([fk, fl]) => html`<button type="button" class="btn small ${costFilter === fk ? 'primary' : 'ghost'}" data-cost-status-filter="${fk}">${t(fl)}</button>`)}
        </div>
        <input id="fm-ledger-search" type="search" class="field-in fm-search-in" value="${d.searchQuery || ''}" placeholder="${t('Rechercher libellé, catégorie, notes…')}">
      </div>

      ${section(t('Coûts de production, personnalisés & échéances'), filteredCosts.length ? html`
        <div class="table-wrap" id="cost-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Libellé / Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Paiement')}</th><th>${t('Échéance')}</th><th class="n">${t('Montant (DA)')}</th><th></th>
        </tr></thead><tbody>
          ${filteredCosts.slice(0, 100).map(c => html`<tr class="static">
            <td>${fmt.date(c.date)}</td>
            <td>${natureBadge(c.tx_type)}</td>
            <td>
              <b>${c.title || t(catLabel(c.category, c))}</b>
              <div class="muted" style="font-size:12px">
                ${t(catLabel(c.category, c))}${Number(c.is_recurring) ? ` · ${t('Récurrent')} (${t(c.recurrence_interval || 'monthly')})` : ''}${c.notes ? ` · ${c.notes}` : ''}
              </div>
            </td>
            <td>${rowScopeLabel(c, d)}</td>
            <td>${paymentBadge(c)}</td>
            <td class="num">${c.due_date ? fmt.date(c.due_date) : '—'}</td>
            <td class="n num" style="color:${c.tx_type === 'income' ? 'var(--green)' : 'inherit'};font-weight:700">${fmt.int(c.amount)}</td>
            <td class="n"><div class="row-actions">
              ${c.is_unpaid ? html`<button type="button" class="btn small" data-mark-paid="${c.id}">${t('Marquer payé')}</button>` : ''}
              <button type="button" class="btn small" data-edit-cost="${c.id}">${t('Modifier')}</button>
              <button type="button" class="btn small ghost" data-del-cost="${c.id}">${t('Supprimer')}</button>
            </div></td>
          </tr>`)}
        </tbody></table></div>
      ` : GT.empty(t('Aucun coût enregistré'), t('Ajoutez un coût standard ou personnalisé ou importez un CSV.')), `${filteredCosts.length}`)}

      ${section(t('Transactions'), filteredTx.length ? html`
        <div class="table-wrap" id="tx-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th>${t('Nature')}</th><th>${t('Catégorie')}</th><th>${t('Périmètre')}</th><th>${t('Animal')}</th><th>${t('Description')}</th><th class="n">${t('Montant (DA)')}</th><th></th>
        </tr></thead><tbody>
          ${filteredTx.slice(0, 80).map(x => html`<tr class="static">
            <td>${fmt.date(x.day)}</td>
            <td>${natureBadge(x.tx_type)}</td>
            <td>${t(catLabel(x.category, x))}</td>
            <td>${rowScopeLabel(x, d)}</td>
            <td>${animalCellLabel(x)}</td>
            <td>${x.description || '—'}</td>
            <td class="n num" style="color:${x.tx_type === 'income' ? 'var(--green)' : 'inherit'};font-weight:700">${x.tx_type === 'income' ? '+' : ''}${fmt.int(x.amount)}</td>
            <td class="n"><div class="row-actions"><button type="button" class="btn small" data-edit-tx="${x.id}">${t('Modifier')}</button><button type="button" class="btn small ghost" data-del-tx="${x.id}">${t('Supprimer')}</button></div></td>
          </tr>`)}
        </tbody></table></div>
      ` : GT.empty(t('Aucune opération'), t('Ajoutez une dépense ou une recette.')), `${filteredTx.length}`)}

      ${section(t('Paiements du lait'), payments.length ? html`
        <div class="table-wrap" id="pay-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Prix/L (DA)')}</th><th class="n">${t('Estimé (DA)')}</th><th class="n">${t('Reçu (DA)')}</th><th class="n">${t('Reste dû (DA)')}</th><th>${t('Référence')}</th><th></th>
        </tr></thead><tbody>
          ${payments.slice(0, 60).map(p => html`<tr class="static">
            <td>${fmt.date(p.day)}</td>
            <td class="n num">${fmt.num(p.liters)}</td>
            <td class="n num">${fmt.num(p.price_per_liter, 2)}</td>
            <td class="n num">${fmt.int(p.estimated != null ? p.estimated : (Number(p.liters || 0) * Number(p.price_per_liter || 0)))}</td>
            <td class="n num" style="color:var(--green);font-weight:700">${fmt.int(p.amount_paid)}</td>
            <td class="n num" style="color:${(p.unpaid || 0) > 0 ? 'var(--red)' : 'inherit'}">${fmt.int(p.unpaid || 0)}</td>
            <td>${p.details || '—'}</td>
            <td class="n"><div class="row-actions"><button type="button" class="btn small" data-edit-pay="${p.id}">${t('Modifier')}</button><button type="button" class="btn small ghost" data-del-pay="${p.id}">${t('Supprimer')}</button></div></td>
          </tr>`)}
        </tbody></table></div>
      ` : GT.empty(t('Aucun paiement'), t('Saisissez les livraisons et paiements du centre laitier.')), `${payments.length}`)}
    `;
  }

  fm().shell = {
    view(d, forcedMainTab) {
      const mainTab = forcedMainTab || d.mainTab || fm().state.mainTab || 'overview';
      let body = null;
      if (mainTab === 'production') {
        body = P.costs._productionBody(d);
      } else if (mainTab === 'ledger') {
        body = renderLedger(d);
      } else if (fm().subpages) {
        body = fm().subpages.render(mainTab, d);
      }
      if (!body) body = renderOverview(d);

      return html`${head(
        t('Gestion financière'),
        t('Tableau de bord financier, sous-pages par domaine, énergie solaire/carburant et coûts personnalisés.'),
        html`
          <button type="button" class="btn primary" data-open-cost-drawer>${icon('plus')}${t('Ajouter un coût')}</button>
          <button type="button" class="btn" data-add-tx>${t('Nouvelle opération')}</button>
          <button type="button" class="btn" data-add-pay>${t('Paiement du lait')}</button>
          <button type="button" class="btn" data-export>${t('Exporter')}</button>
          <button type="button" class="btn" data-import-costs>${t('Importer des coûts')}</button>
          <button type="button" class="btn" data-print>${t('Imprimer')}</button>`
      )}
      ${renderMainTabs(d, mainTab)}
      ${renderSubnav(d, mainTab)}
      ${renderFilterBar(d, mainTab)}
      ${body}`;
    },

    bind(root, d, forcedMainTab) {
      const api = fmApi();
      const st = fm().state;
      const mainTab = forcedMainTab || d.mainTab || st.mainTab || 'overview';

      root.addEventListener('click', async e => {
        const drawerBtn = e.target.closest('[data-open-cost-drawer]');
        if (drawerBtn && fm().drawer) {
          fm().drawer.open(d, {
            presetDomain: drawerBtn.dataset.presetDomain || '',
            presetScope: drawerBtn.dataset.presetScope || '',
            presetSpecies: drawerBtn.dataset.presetSpecies || '',
            presetCrop: drawerBtn.dataset.presetCrop || '',
            presetCategory: drawerBtn.dataset.presetCategory || '',
            presetSubcategory: drawerBtn.dataset.presetSubcategory || '',
          });
          return;
        }
        const fmTabBtn = e.target.closest('[data-fm-tab]');
        if (fmTabBtn) {
          const nextTab = fmTabBtn.dataset.fmTab;
          st.mainTab = nextTab;
          let target = '#/finance';
          if (nextTab === 'production') target = '#/costs/' + (st.prodTab || 'all');
          else if (nextTab === 'ledger') target = '#/finance/ledger';
          if ((location.hash || '') === target) GT.refresh();
          else location.hash = target;
          return;
        }
        const costTabBtn = e.target.closest('[data-cost-tab]');
        if (costTabBtn) {
          const code = costTabBtn.dataset.costTab;
          st.mainTab = 'production';
          st.prodTab = code;
          P.costs._tab = code;
          const target = '#/costs/' + code;
          if ((location.hash || '') === target) GT.refresh();
          else location.hash = target;
          return;
        }
        const txFilterBtn = e.target.closest('[data-tx-filter]');
        if (txFilterBtn) {
          st.txTypeFilter = txFilterBtn.dataset.txFilter || 'all';
          GT.refresh();
          return;
        }
        const stFilterBtn = e.target.closest('[data-cost-status-filter]');
        if (stFilterBtn) {
          st.costStatusFilter = stFilterBtn.dataset.costStatusFilter || 'all';
          GT.refresh();
          return;
        }
        const more = e.target.closest('[data-more]');
        if (more && more.dataset.more === 'fin-margins') {
          const sorted = (d.margins || []).slice().sort((a, b) => b.margin - a.margin);
          GT.openListModal(
            t('Liste complète — {t}', { t: t('Marge par vache') }),
            `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Vache'))}</th><th class="n">${esc(t('Litres'))}</th><th class="n">${esc(t('Recette'))}</th><th class="n">${esc(t('Coût'))}</th><th class="n">${esc(t('Marge'))}</th></tr></thead><tbody>${sorted.map(m => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${m.id}">${m.number}</a></td><td class="n">${fmt.num(m.liters)}</td><td class="n">${fmt.int(m.revenue)}</td><td class="n">${fmt.int(m.cost)}</td><td class="n" style="color:${m.margin < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(m.margin)}</td></tr>`.s).join('')}</tbody></table></div>`,
            true
          );
        }
      });

      const periodSel = $('#fin-period', root);
      const fromIn = $('#fin-from', root);
      const toIn = $('#fin-to', root);
      const scopeSel = $('#fin-scope', root);
      const searchIn = $('#fm-ledger-search', root);

      if (periodSel) periodSel.onchange = () => {
        const val = periodSel.value || 'all';
        st.periodPreset = val;
        if (val !== 'custom') {
          st.dateFrom = '';
          st.dateTo = '';
          if (fromIn) fromIn.value = '';
          if (toIn) toIn.value = '';
          GT.refresh();
        }
      };
      const markCustom = () => {
        if (periodSel) periodSel.value = 'custom';
        st.periodPreset = 'custom';
      };
      if (fromIn) fromIn.onchange = markCustom;
      if (toIn) toIn.onchange = markCustom;

      if (searchIn) searchIn.oninput = () => {
        st.searchQuery = searchIn.value || '';
        clearTimeout(searchIn._deb);
        searchIn._deb = setTimeout(() => GT.refresh(), 220);
      };

      const finApply = $('[data-fin-apply]', root);
      if (finApply) finApply.onclick = () => {
        if (scopeSel) st.scope = scopeSel.value || 'all';
        st.dateFrom = (fromIn && fromIn.value) || '';
        st.dateTo = (toIn && toIn.value) || '';
        st.periodPreset = (st.dateFrom || st.dateTo) ? 'custom' : ((periodSel && periodSel.value) || 'all');
        GT.refresh();
      };

      const finReset = $('[data-fin-reset]', root);
      if (finReset) finReset.onclick = () => {
        st.scope = 'all';
        st.periodPreset = 'all';
        st.dateFrom = '';
        st.dateTo = '';
        st.txTypeFilter = 'all';
        st.costStatusFilter = 'all';
        st.searchQuery = '';
        GT.refresh();
      };

      const addTxBtn = $('[data-add-tx]', root);
      if (addTxBtn) addTxBtn.onclick = () => recordForm(d.txSpec, null, { noun: t('opération') });
      const addPayBtn = $('[data-add-pay]', root);
      if (addPayBtn) addPayBtn.onclick = () => recordForm(d.paySpec, null, { noun: t('paiement du lait') });
      const expBtn = $('[data-export]', root);
      if (expBtn) expBtn.onclick = e => exportRecords('costs', e.currentTarget);
      const impBtn = $('[data-import-costs]', root);
      if (impBtn) impBtn.onclick = e => importCsv('costs', e.currentTarget);
      const printBtn = $('[data-print]', root);
      if (printBtn) printBtn.onclick = () => GT.printTable(
        t('Gestion financière'),
        t('Situation actuelle'),
        [t('Date'), t('Nature'), t('Catégorie'), t('Animal'), t('Montant (DA)')],
        (d.transactions || []).slice(0, 80).map(x => [
          fmt.date(x.day),
          t(x.tx_type === 'income' ? 'Recette' : 'Dépense'),
          t(catLabel(x.category, x)),
          animalCellLabel(x),
          fmt.int(x.amount),
        ]),
        true
      );

      const txById = id => (d.transactions || []).find(x => String(x.id) === id);
      const payById = id => (d.payments || []).find(x => String(x.id) === id);
      const costById = id => (d.cost_rows || []).find(x => String(x.id) === id);

      const txWrap = $('#tx-table', root);
      if (txWrap) txWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-tx]');
        if (edit) { const row = txById(edit.dataset.editTx); if (row) recordForm(d.txSpec, row); return; }
        const del = e.target.closest('[data-del-tx]');
        if (del) {
          if (!await GT.confirm(t('Supprimer cette opération ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await api.deleteTransaction(del.dataset.delTx); GT.toast(t('Opération supprimée.'), { undo: true }); GT.refresh(); }
          catch (er) { GT.toast(er.message, { error: true }); }
        }
      });

      const costWrap = $('#cost-table', root);
      if (costWrap) costWrap.addEventListener('click', async e => {
        const markPaid = e.target.closest('[data-mark-paid]');
        if (markPaid) {
          await GT.withSaving(markPaid, async () => {
            await api.markCostPaid(markPaid.dataset.markPaid, 'paid');
            GT.toast(t('Coût marqué comme payé.'), { undo: true });
            GT.refresh();
          });
          return;
        }
        const edit = e.target.closest('[data-edit-cost]');
        if (edit) {
          const row = costById(edit.dataset.editCost);
          if (row && fm().drawer) fm().drawer.open(d, { row });
          else if (row && d.costSpec) recordForm(d.costSpec, row);
          return;
        }
        const del = e.target.closest('[data-del-cost]');
        if (del) {
          if (!await GT.confirm(t('Supprimer ce coût ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await api.deleteCostRecord(del.dataset.delCost); GT.toast(t('Coût supprimé.'), { undo: true }); GT.refresh(); }
          catch (er) { GT.toast(er.message, { error: true }); }
        }
      });

      const payWrap = $('#pay-table', root);
      if (payWrap) payWrap.addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-pay]');
        if (edit) { const row = payById(edit.dataset.editPay); if (row) recordForm(d.paySpec, row); return; }
        const del = e.target.closest('[data-del-pay]');
        if (del) {
          if (!await GT.confirm(t('Supprimer ce paiement ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await api.deleteMilkPayment(del.dataset.delPay); GT.toast(t('Paiement supprimé.'), { undo: true }); GT.refresh(); }
          catch (er) { GT.toast(er.message, { error: true }); }
        }
      });

      if (mainTab === 'overview') {
        const rev = (d.analytics && d.analytics.revenue) || (d.totals && d.totals.revenue) || 0;
        if (rev > 0) {
          api.evaluateFeedIntervention({
            transactions: d.transactions || [],
            serviceTotals: d.service_totals,
            revenue: rev,
            slot: $('#finance-intervention-slot', root),
          });
        }
      } else if (mainTab === 'production') {
        api.evaluateFeedIntervention({
          transactionsByCategory: d.transactions_by_category,
          serviceTotals: d.service_totals,
          revenue: d.revenue,
          slot: $('#costs-intervention-slot', root),
        });
      }
    },
  };

  P.finance = {
    title: () => t('Gestion financière'),
    _scope: 'all',
    _dateFrom: '',
    _dateTo: '',
    load(tab, subTab) {
      const allowed = ['overview', 'cows', 'livestock', 'crops', 'operations', 'energy', 'production', 'ledger', 'custom'];
      const nextMain = allowed.includes(tab) ? tab : 'overview';
      const opts = { mainTab: nextMain };
      if (nextMain === 'production' && subTab) opts.prodTab = subTab;
      if (nextMain === 'ledger' && !subTab && fm().state.costStatusFilter === 'custom') {
        opts.costStatusFilter = 'all';
      }
      return fmApi().loadUnifiedFinance(opts);
    },
    view(d) {
      return fm().shell.view(d);
    },
    bind(root, d) {
      return fm().shell.bind(root, d);
    },
  };

  P['financial-management'] = P.finance;
  P.financial_management = P.finance;
})();
