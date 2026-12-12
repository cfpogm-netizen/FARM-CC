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
      compost: 'Compost / Engrais organique',
      organic_fertilizer: 'Engrais organique / Fumier',
      organic_waste: 'Fumier / Déchets organiques',
      phytosanitary: 'Phytosanitaire',
      irrigation: 'Irrigation',
      harvest: 'Récolte',
      milk: 'Vente de lait',
      meat: 'Vente de viande',
      live_production: 'Animaux vivants',
      crop_sale: 'Vente culture',
      wages: 'Salaires / Main-d’œuvre',
      maintenance: 'Maintenance',
      equipment: 'Équipement',
      overhead: 'Frais généraux',
    };
    if (row && row.subcategory && subMap[row.subcategory]) return t(subMap[row.subcategory]);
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
    if (c.is_overdue) {
      const rem = c.remaining_amount != null ? Number(c.remaining_amount) : Number(c.amount || 0);
      const hint = (c.payment_status === 'partial' && Number(c.paid_amount || 0) > 0)
        ? ` · ${t('Reste')} ${fmt.int(rem)} ${t('DA')}`
        : '';
      return html`<span class="fm-status is-overdue">${t('En retard')}${hint}</span>`;
    }
    const map = {
      paid: ['is-paid', 'Payé'],
      pending: ['is-pending', 'En attente'],
      unpaid: ['is-unpaid', 'Non payé'],
      partial: ['is-pending', 'Partiel'],
    };
    const [cls, lbl] = map[c.payment_status || 'paid'] || ['is-paid', 'Payé'];
    const partialInfo = (c.payment_status === 'partial' && Number(c.paid_amount || 0) > 0)
      ? ` (${fmt.int(c.paid_amount)} / ${fmt.int(c.amount)})`
      : '';
    return html`<span class="fm-status ${cls}">${t(lbl)}${partialInfo}</span>`;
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

  const MENU_ICONS = {
    overview: 'dashboard',
    production: 'costs',
    ledger: 'clipboard',
    cows: 'cow',
    livestock: 'herd',
    crops: 'sprout',
    operations: 'personnel',
    energy: 'sun',
    custom: 'tag',
  };

  function buildUnifiedMenu(d, mainTab) {
    const api = fmApi();
    const uiSpec = (d && d.uiSpec) || api.DEFAULT_UI_SPEC;
    const mainTabs = (uiSpec.main_tabs && uiSpec.main_tabs.length) ? uiSpec.main_tabs : api.DEFAULT_UI_SPEC.main_tabs;
    const subpages = (uiSpec.subpages && uiSpec.subpages.length) ? uiSpec.subpages : api.DEFAULT_UI_SPEC.subpages;
    const isCustom = mainTab === 'ledger' && (
      (d && d.costStatusFilter === 'custom') ||
      (fm().state && fm().state.costStatusFilter === 'custom')
    );

    const items = [];
    for (const tb of mainTabs) {
      if (!tb || !tb.id) continue;
      let active = false;
      if (tb.id === 'overview') active = mainTab === 'overview';
      else if (tb.id === 'production') active = mainTab === 'production';
      else if (tb.id === 'ledger') active = mainTab === 'ledger' && !isCustom;
      else active = mainTab === tb.id;

      const ovSub = tb.id === 'overview' ? subpages.find(sp => sp && sp.id === 'overview') : null;
      items.push({
        id: tb.id,
        kind: 'tab',
        tabId: tb.id,
        route: tb.route || '#/finance',
        icon: MENU_ICONS[tb.id] || 'costs',
        label: specLabel(tb, tb.id),
        title: ovSub ? specLabel(ovSub, tb.id) : specLabel(tb, tb.id),
        active,
      });
    }

    for (const sp of subpages) {
      if (!sp || !sp.id || sp.id === 'overview') continue;
      if (sp.id === 'ledger') {
        items.push({
          id: 'custom',
          kind: 'domain',
          route: '#/finance/custom',
          icon: MENU_ICONS.custom,
          label: specLabel(sp, 'Coûts personnalisés & Échéances'),
          title: specLabel(sp, 'Coûts personnalisés & Échéances'),
          active: mainTab === 'ledger' && isCustom,
        });
        continue;
      }
      items.push({
        id: sp.id,
        kind: 'domain',
        route: sp.route || `#/finance/${sp.id}`,
        icon: MENU_ICONS[sp.id] || 'costs',
        label: specLabel(sp, sp.id),
        title: specLabel(sp, sp.id),
        active: mainTab === sp.id,
      });
    }

    return items;
  }

  function renderUnifiedMenu(d, mainTab) {
    const items = buildUnifiedMenu(d, mainTab);
    const renderItem = it => it.kind === 'tab'
      ? html`<button type="button" role="tab" class="fm-menu-item is-mode${it.active ? ' is-active' : ''}" aria-selected="${it.active ? 'true' : 'false'}" data-fm-tab="${it.tabId}" title="${it.title}">
          <span class="fm-menu-ic" aria-hidden="true">${icon(it.icon)}</span><span>${it.label}</span>
        </button>`
      : html`<button type="button" class="fm-menu-item is-domain${it.active ? ' is-active' : ''}" data-go="${it.route}" aria-current="${it.active ? 'page' : 'false'}" title="${it.title}">
          <span class="fm-menu-ic" aria-hidden="true">${icon(it.icon)}</span><span>${it.label}</span>
        </button>`;

    return html`<nav class="fm-unified-menu" role="tablist" aria-label="${t('Navigation financière')}">
      ${items.map(renderItem)}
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

    const revSum = (an && an.revenue_summary) || d.revenue_summary || {};
    const fStatus = (an && an.financial_status) || d.financial_status || null;
    const isAr = I18N.lang === 'ar';

    const dueTotal = Number(pay.due_total || cash.payables_due || 0);
    const unpaidCount = Number(pay.unpaid_count || 0);
    const overdueCount = Number(pay.overdue_count || cash.overdue_count || 0);
    const cashIn = Number(cash.total_cash_in || 0);
    const cashOut = Number(cash.total_cash_out != null ? cash.total_cash_out : exp);
    const cashNet = Number(cash.cash_net != null ? cash.cash_net : (cashIn - cashOut));
    const hiddenDueCount = Number(pay.hidden_due_count || 0);
    const hiddenRecCount = Number(pay.hidden_recurring_count || 0);
    const hasOutOfPeriod = Boolean(pay.period_filtered) && (hiddenDueCount > 0 || hiddenRecCount > 0);

    // Flux de recettes canoniques (Lait, Viande & Animaux vivants, Engrais organique, Cultures & Autres)
    const defaultStreams = [
      { key: 'milk', label_fr: 'Lait', label_ar: 'الحليب', color: '#2c74a7', amount: 0, share_pct: 0, count: 0 },
      { key: 'meat_live_animals', label_fr: 'Viande & Animaux vivants', label_ar: 'اللحوم والحيوانات الحية', color: '#2F6F4E', amount: 0, share_pct: 0, count: 0 },
      { key: 'organic_fertilizer', label_fr: 'Engrais organique', label_ar: 'السماد العضوي', color: '#4c9a3a', amount: 0, share_pct: 0, count: 0 },
      { key: 'crops_other', label_fr: 'Cultures & Autres revenus', label_ar: 'المحاصيل وإيرادات أخرى', color: '#d98a1e', amount: 0, share_pct: 0, count: 0 },
    ];
    const revDist = (revSum.distribution && revSum.distribution.length)
      ? revSum.distribution
      : defaultStreams;
    const revSub = revSum.sub_breakdown || {};
    const revExcluded = revSum.excluded_indicative || {};

    // Statut de performance financière de la ferme (succeeding / at_risk / failing)
    const stKey = (fStatus && fStatus.status)
      || (margin < 0 ? 'failing' : ((rev <= 0 && exp <= 0) || margin === 0 || marginPct < 10 || cashNet < 0 ? 'at_risk' : 'succeeding'));
    const stBadge = fStatus
      ? (isAr ? fStatus.badge_ar : fStatus.badge_fr)
      : t(stKey === 'succeeding' ? 'Rentable' : stKey === 'failing' ? 'En déficit' : 'À surveiller');
    const stLabel = fStatus
      ? (isAr ? fStatus.label_ar : fStatus.label_fr)
      : t(stKey === 'succeeding' ? 'Exploitation rentable / En réussite' : stKey === 'failing' ? 'En déficit / En perte' : 'À surveiller / Proche du seuil d’équilibre');
    const stSummary = fStatus
      ? (isAr ? fStatus.summary_ar : fStatus.summary_fr)
      : '';
    const topRevDrv = fStatus && fStatus.top_revenue_driver;
    const topCostDrv = fStatus && fStatus.top_cost_driver;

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

    // 2b. Répartition des recettes par flux
    const revSegs = revDist.map(s => ({
      label: isAr ? (s.label_ar || s.label_fr) : (s.label_fr || s.label_ar),
      value: Number(s.amount || 0),
      color: s.color || '#2F6F4E',
      displayValue: `${fmt.int(s.amount || 0)} ${t('DA')} (${fmt.num(s.share_pct || 0, 1)}%)`,
    }));

    const streamHint = key => {
      if (key === 'milk') {
        const mc = Number(revSub.milk_center || 0);
        const md = Number(revSub.milk_direct || 0);
        if (mc > 0 && md > 0) return `${t('Centre laitier')} ${fmt.int(mc)} · ${t('Ventes directes')} ${fmt.int(md)} ${t('DA')}`;
        return t('Centre laitier & ventes directes de lait');
      }
      if (key === 'meat_live_animals') {
        const mt = Number(revSub.meat || 0);
        const lv = Number(revSub.live_animals || 0);
        if (mt > 0 || lv > 0) return `${t('Viande')} ${fmt.int(mt)} · ${t('Animaux vivants')} ${fmt.int(lv)} ${t('DA')}`;
        return t('Viande, veaux, agneaux & sujets vivants');
      }
      if (key === 'organic_fertilizer') {
        return t('Fumier, compost & déchets organiques vendus');
      }
      const cr = Number(revSub.crops || 0);
      const ot = Number(revSub.other_income || 0);
      if (cr > 0 || ot > 0) return `${t('Cultures')} ${fmt.int(cr)} · ${t('Autres')} ${fmt.int(ot)} ${t('DA')}`;
      return t('Ventes de cultures & autres recettes');
    };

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

      <section class="fm-status-banner is-${stKey}" data-fm-status="${stKey}" aria-label="${t('Statut financier de la ferme')}">
        <div class="fm-status-main">
          <div class="fm-status-top">
            <span class="fm-status-pill is-${stKey}">${stBadge}</span>
            <h2 class="fm-status-title">${stLabel}</h2>
          </div>
          <p class="fm-status-summary">${stSummary || t('Synthèse de la rentabilité, des flux de recettes et des postes de coûts sur la période.')}</p>
        </div>
        <div class="fm-status-drivers">
          <div class="fm-driver-chip">
            <span class="muted">${t('Principal levier de recettes')}</span>
            <b>${topRevDrv ? `${isAr ? topRevDrv.label_ar : topRevDrv.label_fr} · ${fmt.int(topRevDrv.amount)} ${t('DA')} (${fmt.num(topRevDrv.share_pct, 1)}%)` : t('Aucune recette')}</b>
          </div>
          <div class="fm-driver-chip">
            <span class="muted">${t('Principal poste de coût')}</span>
            <b>${topCostDrv ? `${isAr ? topCostDrv.label_ar : topCostDrv.label_fr} · ${fmt.int(topCostDrv.amount)} ${t('DA')} (${fmt.num(topCostDrv.share_pct, 1)}%)` : t('Aucune dépense')}</b>
          </div>
        </div>
      </section>

      <dl class="kpi-strip six fm-kpi-hero">
        <div>
          <dt>${t('Recettes totales')}</dt>
          <dd class="num">${fmt.int(rev)}<small>${t('DA')} · ${t('Encaissé')} ${fmt.int(cashIn)} ${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Dépenses totales')}</dt>
          <dd class="num">${fmt.int(exp)}<small>${t('DA')} · ${t('Décaissé')} ${fmt.int(cashOut)} ${t('DA')}</small></dd>
        </div>
        <div>
          <dt>${t('Résultat net (engagé)')}</dt>
          <dd class="num" style="color:${margin < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(margin)}<small>${t('DA')} · ${t('Recettes − Dépenses')}</small></dd>
        </div>
        <div>
          <dt>${t('Marge bénéficiaire (%)')}</dt>
          <dd class="num" style="color:${margin < 0 ? 'var(--red)' : marginPct < 10 ? 'var(--orange)' : 'var(--green)'}">${fmt.num(marginPct, 1)}<small>% · ${t('Résultat / Recettes')}</small></dd>
        </div>
        <div>
          <dt>${t('Trésorerie nette')}</dt>
          <dd class="num" style="color:${cashNet < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(cashNet)}<small>${t('DA')} · ${t('Encaissé − Décaissé')}</small></dd>
        </div>
        <div class="fm-kpi-link" data-go="#/finance/ledger">
          <dt>${t('Échéances & Impayés')}</dt>
          <dd class="num" style="color:${overdueCount > 0 ? 'var(--red)' : dueTotal > 0 ? 'var(--orange)' : 'inherit'}">
            ${fmt.int(dueTotal)}<small>${t('DA')} · ${unpaidCount} ${t('à régler')}${overdueCount > 0 ? ` · ${overdueCount} ${t('en retard')}` : ''}${hasOutOfPeriod ? ` · +${hiddenDueCount} ${t('hors période')}` : ''}</small>
          </dd>
        </div>
      </dl>

      ${panel(t('Sources de revenus de la ferme'), html`
        <div class="fm-rev-grid">
          <div class="fm-rev-donut">
            ${raw(Charts.donut({
              segments: revSegs,
              centerValue: fmt.int(rev),
              centerLabel: t('DA'),
              label: t('Sources de revenus de la ferme'),
            }))}
          </div>
          <div class="fm-rev-bars">
            ${revDist.map(s => {
              const sLabel = isAr ? (s.label_ar || s.label_fr) : (s.label_fr || s.label_ar);
              const pct = Math.max(0, Math.min(100, Number(s.share_pct || 0)));
              return html`<div class="fm-rev-row" data-rev-stream="${s.key}">
                <div class="fm-rev-row-head">
                  <span class="fm-rev-name"><i style="background:${s.color || '#2F6F4E'}"></i><b>${sLabel}</b></span>
                  <span class="fm-rev-val num">${fmt.int(s.amount || 0)} ${t('DA')} <small class="muted">(${fmt.num(s.share_pct || 0, 1)}% · ${s.count || 0})</small></span>
                </div>
                <div class="fm-rev-bar"><i style="width:${pct}%;background:${s.color || '#2F6F4E'}"></i></div>
                <div class="fm-rev-hint muted">${streamHint(s.key)}</div>
              </div>`;
            })}
          </div>
        </div>
      `, {
        aside: `${fmt.int(rev)} ${t('DA')}`,
        foot: html`<span class="muted" style="font-size:12px">
          ${t('Mouvements d’entrepôt, consommations internes d’aliments et récoltes non vendues exclus (zéro double comptage).')}
          ${(revExcluded.unlinked_production_logs || 0) > 0 ? ` (${revExcluded.unlinked_production_logs} ${t('relevés indicatifs exclus')})` : ''}
        </span>`,
      })}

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
                <b>${t('Trésorerie nette encaissée')}</b>
                <span class="muted">${t('Encaissements réels')} ${fmt.int(cashIn)} ${t('DA')} − ${t('Décaissements réels')} ${fmt.int(cashOut)} ${t('DA')}</span>
              </div>
              <strong class="num" style="color:${cashNet < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(cashNet)} ${t('DA')}</strong>
            </div>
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
                <small class="muted">${pay.recurring_count || 0} ${t('actifs')}${hiddenRecCount > 0 ? ` (+${hiddenRecCount} ${t('hors période')})` : ''}</small>
              </div>
              <div>
                <span class="muted">${t('Factures à payer')}</span>
                <strong class="num" style="color:${overdueCount > 0 ? 'var(--red)' : 'inherit'}">${fmt.int(dueTotal)} ${t('DA')}</strong>
                <small class="muted">${unpaidCount} ${t('en attente')}${hiddenDueCount > 0 ? ` (+${hiddenDueCount} ${t('hors période')})` : ''}</small>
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

    const filteredPayments = payments.filter(p => {
      if (txFilter === 'expense') return false;
      return matchQuery(`${p.day || ''} ${p.details || ''} ${p.liters || ''}`);
    });

    const customRows = allCosts.filter(c => c.category === 'custom' || c.custom_category);
    const customExpenseTotal = customRows
      .filter(c => (c.tx_type || 'expense') !== 'income')
      .reduce((s, c) => s + Number(c.amount || 0), 0);
    const customIncomeTotal = customRows
      .filter(c => (c.tx_type || 'expense') === 'income')
      .reduce((s, c) => s + Number(c.amount || 0), 0);
    const customDisplayTotal = txFilter === 'income' ? customIncomeTotal : customExpenseTotal;

    const hiddenDue = Number(pay.hidden_due_count || 0);
    const hiddenDueAmt = Number(pay.hidden_due_total || 0);
    const hiddenRec = Number(pay.hidden_recurring_count || 0);
    const periodRestricts = Boolean(pay.period_filtered) && (hiddenDue > 0 || hiddenRec > 0);

    return html`
      <dl class="kpi-strip four">
        <div><dt>${t('Échéances à payer')}</dt><dd class="num" style="color:${(pay.due_total || 0) > 0 ? 'var(--orange)' : 'inherit'}">${fmt.int(pay.due_total || 0)}<small>${t('DA')} · ${pay.unpaid_count || 0} ${t('en attente')}</small></dd></div>
        <div><dt>${t('En retard')}</dt><dd class="num" style="color:${(pay.overdue_count || 0) > 0 ? 'var(--red)' : 'inherit'}">${fmt.int(pay.overdue_total || 0)}<small>${t('DA')} · ${pay.overdue_count || 0}</small></dd></div>
        <div><dt>${t('Coûts récurrents / mois')}</dt><dd class="num">${fmt.int(pay.recurring_monthly_total || 0)}<small>${t('DA')} · ${pay.recurring_count || 0} ${t('actifs')}</small></dd></div>
        <div><dt>${t('Coûts personnalisés')}</dt><dd class="num">${fmt.int(customDisplayTotal)}<small>${t('DA')}${customIncomeTotal > 0 && txFilter !== 'income' ? ` · +${fmt.int(customIncomeTotal)} ${t('Recette')}` : ` · ${t('Trésorerie')} ${fmt.int(cash.cash_net != null ? cash.cash_net : 0)} ${t('DA')}`}</small></dd></div>
      </dl>

      ${periodRestricts ? html`<p class="note" style="margin-top:0">
        ${t('Filtre de période actif')} :
        ${hiddenDue > 0 ? html` <b>${hiddenDue}</b> ${t('échéances impayées hors période')} (${fmt.int(hiddenDueAmt)} ${t('DA')})` : ''}
        ${hiddenDue > 0 && hiddenRec > 0 ? ' · ' : ''}
        ${hiddenRec > 0 ? html` <b>${hiddenRec}</b> ${t('modèles récurrents hors période')} (${fmt.int(pay.hidden_recurring_monthly_total || 0)} ${t('DA')}/${t('mois')})` : ''}.
      </p>` : ''}

      <div class="fm-ledger-bar">
        <div class="tabs fm-ledger-tabs" role="tablist">
          <button type="button" role="tab" aria-selected="${txFilter === 'all' ? 'true' : 'false'}" data-tx-filter="all">${t('Toutes')} (${allTx.length + allCosts.length + payments.length})</button>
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

      ${section(t('Paiements du lait'), filteredPayments.length ? html`
        <div class="table-wrap" id="pay-table"><table class="t"><thead><tr>
          <th>${t('Date')}</th><th class="n">${t('Litres')}</th><th class="n">${t('Prix/L (DA)')}</th><th class="n">${t('Estimé (DA)')}</th><th class="n">${t('Reçu (DA)')}</th><th class="n">${t('Reste dû (DA)')}</th><th>${t('Référence')}</th><th></th>
        </tr></thead><tbody>
          ${filteredPayments.slice(0, 60).map(p => html`<tr class="static">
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
      ` : GT.empty(t('Aucun paiement'), t('Saisissez les livraisons et paiements du centre laitier.')), `${filteredPayments.length}`)}
    `;
  }

  function resolveDomainContext(d, mainTab) {
    const api = fmApi();
    const spec = (d && d.uiSpec) || api.DEFAULT_UI_SPEC;
    const subpages = spec.subpages || api.DEFAULT_UI_SPEC.subpages;
    const mainTabs = spec.main_tabs || api.DEFAULT_UI_SPEC.main_tabs;
    const isCustomFilter = mainTab === 'ledger' && (
      (d && d.costStatusFilter === 'custom') ||
      (fm().state && fm().state.costStatusFilter === 'custom')
    );

    let domainId = mainTab || 'overview';
    let domainLabel = '';
    if (isCustomFilter) {
      domainId = 'custom';
      domainLabel = I18N.lang === 'ar' ? 'التكاليف المخصصة والمستحقات' : 'Coûts personnalisés & Échéances';
    } else if (mainTab === 'production') {
      const prodCode = (d && d.prodTab) || (fm().state && fm().state.prodTab) || 'all';
      const baseTab = mainTabs.find(tb => tb.id === 'production');
      const baseLabel = specLabel(baseTab, 'Coûts de production & espèces');
      let prodLabel = prodCode;
      if (prodCode === 'all') prodLabel = t('Toute la ferme');
      else if (prodCode === 'general') prodLabel = t('Général');
      else if (prodCode === 'crop') prodLabel = t('Cultures');
      else if (prodCode === 'overhead') prodLabel = t('Frais généraux');
      else {
        const sp = ((d && d.catalog && d.catalog.animal_types) || api.enabledSpecies()).find(s => s && s.code === prodCode);
        if (sp) prodLabel = api.speciesLabel(sp);
      }
      domainId = `production:${prodCode}`;
      domainLabel = `${baseLabel} — ${prodLabel}`;
    } else {
      const match = subpages.find(sp => sp.id === domainId) || mainTabs.find(tb => tb.id === domainId);
      domainLabel = match ? specLabel(match, domainId) : t('Gestion financière');
    }

    const today = (GT.meta && GT.meta.today) || new Date().toISOString().slice(0, 10);
    const presets = spec.period_presets || api.DEFAULT_UI_SPEC.period_presets;
    const presetId = String((d && d.periodPreset) || (fm().state && fm().state.periodPreset) || 'all');
    let periodLabel = '';
    if ((d && (d.dateFrom || d.dateTo)) || presetId === 'custom') {
      const fromStr = (d && d.dateFrom) || '…';
      const toStr = (d && d.dateTo) || '…';
      periodLabel = `${fromStr} → ${toStr}`;
    } else {
      const pMatch = presets.find(p => String(p.id) === presetId);
      periodLabel = pMatch ? specLabel(pMatch, presetId) : t('Toutes les périodes');
    }

    const scopeCode = (d && (d.activeScope || d.scope)) || (fm().state && fm().state.scope) || 'all';
    let scopeLabel = t('Toute la ferme');
    if (scopeCode === 'species') scopeLabel = t('Tous les animaux');
    else if (scopeCode === 'crop') scopeLabel = t('Toutes les cultures');
    else if (scopeCode === 'overhead') scopeLabel = t('Frais généraux');
    else if (scopeCode.startsWith('species:')) {
      const code = scopeCode.slice(8);
      const sp = ((d && d.catalog && d.catalog.animal_types) || api.enabledSpecies()).find(s => s && s.code === code);
      scopeLabel = sp ? api.speciesLabel(sp) : code;
    } else if (scopeCode.startsWith('crop:')) {
      const code = scopeCode.slice(5);
      const cr = ((d && d.catalog && d.catalog.crop_types) || api.enabledCrops()).find(c => c && c.code === code);
      scopeLabel = cr ? api.speciesLabel(cr) : code;
    }

    const an = (d && d.analytics) || null;
    const t0 = (d && d.totals) || {};
    const cash = (d && d.cash_summary) || (an && an.cash_summary) || {};
    const pay = (an && an.payables_summary) || (d && d.payables_summary) || {};
    const en = (an && an.energy_summary) || (d && d.energy_summary) || {};
    const cw = (an && an.cows_summary) || (d && d.cows_summary) || {};
    const cs = (an && an.crops_summary) || (d && d.crops_summary) || {};
    const op = (an && an.operations_summary) || (d && d.operations_summary) || {};
    const lv = (an && an.livestock_summary) || (d && d.livestock_summary) || {};
    const dom = (an && an.domain_summary) || (d && d.domain_summary) || {};

    const rev = Number(mainTab === 'production' && d && d.revenue != null ? d.revenue : (an ? an.revenue : (t0.revenue || 0)));
    const exp = Number(mainTab === 'production' && d && d.expenses != null ? d.expenses : (an ? an.expenses : (t0.expenses != null ? t0.expenses : (t0.cost || 0))));
    const profit = Number(mainTab === 'production' && d && d.profit != null ? d.profit : (an ? an.profit : (t0.profit != null ? t0.profit : (rev - exp))));
    const marginPct = Number(mainTab === 'production' && d && d.margin_pct != null ? d.margin_pct : (an && an.margin_pct != null ? an.margin_pct : (rev > 0 ? (profit / rev * 100) : 0)));
    const cashIn = Number(cash.total_cash_in || 0);
    const cashOut = Number(cash.total_cash_out != null ? cash.total_cash_out : exp);
    const cashNet = Number(cash.cash_net != null ? cash.cash_net : (cashIn - cashOut));
    const dueTotal = Number(pay.due_total || cash.payables_due || 0);
    const overdueTotal = Number(pay.overdue_total || 0);
    const overdueCount = Number(pay.overdue_count || cash.overdue_count || 0);
    const recurringMonthly = Number(pay.recurring_monthly_total || 0);
    const milkPaid = Number(cash.milk_paid || cw.milk_paid || 0);
    const milkUnpaid = Number(cash.milk_unpaid || cw.milk_unpaid || 0);
    const milkRatePct = Number(cash.milk_payment_rate_pct || cw.milk_payment_rate_pct || 0);
    const energySolar = Number(en.solar || 0);
    const energyFuel = Number(en.fuel || 0);
    const energyOther = Number(en.other || 0);
    const isAr = I18N.lang === 'ar';

    const details = [];
    const revSum = (an && an.revenue_summary) || (d && d.revenue_summary) || {};
    const fStatus = (an && an.financial_status) || (d && d.financial_status) || null;
    const revStreams = revSum.distribution || [];
    const stKey = (fStatus && fStatus.status)
      || (profit < 0 ? 'failing' : ((rev <= 0 && exp <= 0) || profit === 0 || marginPct < 10 || cashNet < 0 ? 'at_risk' : 'succeeding'));
    const stLabel = fStatus
      ? (isAr ? fStatus.label_ar : fStatus.label_fr)
      : t(stKey === 'succeeding' ? 'Exploitation rentable / En réussite' : stKey === 'failing' ? 'En déficit / En perte' : 'À surveiller / Proche du seuil d’équilibre');
    const stSummary = fStatus ? (isAr ? fStatus.summary_ar : fStatus.summary_fr) : '';

    if (revStreams.length) {
      const streamParts = revStreams
        .filter(s => Number(s.amount || 0) > 0)
        .map(s => `${isAr ? s.label_ar : s.label_fr} ${fmt.int(s.amount)} ${isAr ? 'دج' : 'DA'} (${fmt.num(s.share_pct || 0, 1)}%)`);
      if (streamParts.length) {
        details.push((isAr ? 'مصادر الإيرادات: ' : 'Sources de recettes : ') + streamParts.join(' · '));
      }
    }
    if (stSummary) {
      details.push((isAr ? 'ملخص الأداء: ' : 'Facteurs clés : ') + stSummary);
    }
    if (milkPaid > 0 || milkUnpaid > 0) {
      details.push(isAr
        ? `الحليب: المحصل ${fmt.int(milkPaid)} دج (${fmt.num(milkRatePct, 1)}%)، المتبقي غير المدفوع ${fmt.int(milkUnpaid)} دج`
        : `Lait : encaissé ${fmt.int(milkPaid)} DA (${fmt.num(milkRatePct, 1)}%), reste dû ${fmt.int(milkUnpaid)} DA`);
    }
    if (Number(en.total || 0) > 0 || mainTab === 'energy') {
      details.push(isAr
        ? `الطاقة: الشمسي ${fmt.int(energySolar)} دج (${fmt.num(en.solar_pct || 0, 1)}%)، الوقود ${fmt.int(energyFuel)} دج (${fmt.num(en.fuel_pct || 0, 1)}%)، كهرباء/ماء ${fmt.int(energyOther)} دج`
        : `Énergie : Solaire ${fmt.int(energySolar)} DA (${fmt.num(en.solar_pct || 0, 1)}%), Carburant ${fmt.int(energyFuel)} DA (${fmt.num(en.fuel_pct || 0, 1)}%), Élec/Eau ${fmt.int(energyOther)} DA`);
    }
    if (mainTab === 'overview') {
      const domShares = [
        [isAr ? 'الماشية' : 'Élevage', (dom.livestock && dom.livestock.expenses) || 0],
        [isAr ? 'المحاصيل' : 'Cultures', (dom.crops_seeds && dom.crops_seeds.expenses) || 0],
        [isAr ? 'العمليات' : 'Opérations', (dom.operations && dom.operations.expenses) || 0],
        [isAr ? 'الطاقة' : 'Énergie', (dom.energy && dom.energy.expenses) || 0],
        [isAr ? 'مخصصة' : 'Personnalisés', (dom.custom && dom.custom.expenses) || 0],
      ].filter(x => x[1] > 0).map(([lbl, val]) => `${lbl} ${fmt.int(val)} ${isAr ? 'دج' : 'DA'}`);
      if (domShares.length) {
        details.push((isAr ? 'توزيع التكاليف: ' : 'Répartition coûts : ') + domShares.join(' · '));
      }
    } else if (mainTab === 'cows') {
      const cowMargins = (d && d.margins) || [];
      const cms = cw.margins_summary || (d && d.cow_margins_summary) || {};
      details.push(isAr
        ? `تفاصيل الأبقار: الأعلاف ${fmt.int(cw.feed_cost || 0)} دج، البيطري ${fmt.int(cw.vet_cost || 0)} دج، تكلفة اللتر ${fmt.num(cw.cost_per_liter || 0, 2)} دج/ل${cowMargins.length ? `، عدد الأبقار ${cowMargins.length} (مباشر ${fmt.int(cms.total_direct_cost || 0)} دج، قطيع مخصص ${fmt.int(cms.total_allocated_herd_cost || 0)} دج)` : ''}`
        : `Détail vaches : Aliment ${fmt.int(cw.feed_cost || 0)} DA, Véto ${fmt.int(cw.vet_cost || 0)} DA, Coût/L ${fmt.num(cw.cost_per_liter || 0, 2)} DA/L${cowMargins.length ? `, ${cowMargins.length} vaches (direct ${fmt.int(cms.total_direct_cost || 0)} DA, troupeau alloué ${fmt.int(cms.total_allocated_herd_cost || 0)} DA)` : ''}`);
    } else if (mainTab === 'livestock') {
      const spList = (lv.by_species || []).slice(0, 4).map(b => `${b.code}: ${fmt.int(b.profit)} ${isAr ? 'دج' : 'DA'}`);
      if (spList.length) details.push((isAr ? 'هامش الأنواع: ' : 'Marges par espèce : ') + spList.join(', '));
    } else if (mainTab === 'crops') {
      details.push(isAr
        ? `المحاصيل: البذور ${fmt.int(cs.seeds_cost || 0)} دج، المدخلات ${fmt.int(cs.inputs_cost || 0)} دج، أخرى ${fmt.int(cs.care_harvest_cost || 0)} دج`
        : `Cultures : Semences ${fmt.int(cs.seeds_cost || 0)} DA, Intrants ${fmt.int(cs.inputs_cost || 0)} DA, Autres ${fmt.int(cs.care_harvest_cost || 0)} DA`);
    } else if (mainTab === 'operations') {
      const pers = op.personnel_indicative || {};
      details.push(isAr
        ? `العمليات: اليد العاملة ${fmt.int(op.labor_cost || 0)} دج، الصيانة ${fmt.int(op.maintenance_cost || 0)} دج، المصاريف العامة ${fmt.int(op.overhead_cost || 0)} دج، الطاقم الإرشادي ${fmt.int(pers.active_count || 0)} (${fmt.int(pers.monthly_estimate || 0)} دج/شهر)`
        : `Opérations : Main-d’œuvre ${fmt.int(op.labor_cost || 0)} DA, Maintenance ${fmt.int(op.maintenance_cost || 0)} DA, Frais généraux ${fmt.int(op.overhead_cost || 0)} DA, Personnel indicatif ${fmt.int(pers.active_count || 0)} (${fmt.int(pers.monthly_estimate || 0)} DA/mois)`);
    } else if (mainTab === 'ledger' || isCustomFilter) {
      const customExp = (dom.custom && dom.custom.expenses) || 0;
      details.push(isAr
        ? `السجل والمستحقات: التكاليف المخصصة ${fmt.int(customExp)} دج، التكاليف المتكررة الشهرية ${fmt.int(recurringMonthly)} دج، المتأخرة ${fmt.int(overdueTotal)} دج (${overdueCount})`
        : `Journal & échéances : Coûts personnalisés ${fmt.int(customExp)} DA, Récurrents/mois ${fmt.int(recurringMonthly)} DA, En retard ${fmt.int(overdueTotal)} DA (${overdueCount})`);
    } else if (mainTab === 'production') {
      const cats = Object.entries((d && d.transactions_by_category) || {}).slice(0, 4).map(([k, v]) => `${catLabel(k)}: ${fmt.int(v)} ${isAr ? 'دج' : 'DA'}`);
      if (cats.length) details.push((isAr ? 'أبرز الفئات: ' : 'Principales catégories : ') + cats.join(', '));
    }
    const extraDetail = details.length ? (' ' + details.join(' | ') + '.') : '';

    const prompt = isAr
      ? `استشارة مالية — القسم النشط: ${domainLabel} | الحالة المالية: ${stLabel} | التاريخ: ${today} | الفترة: ${periodLabel} | النطاق: ${scopeLabel}. المؤشرات: الإيرادات ${fmt.int(rev)} دج، المصاريف ${fmt.int(exp)} دج، صافي النتيجة ${fmt.int(profit)} دج (${fmt.num(marginPct, 1)}%)، صافي السيولة النقدية ${fmt.int(cashNet)} دج (المحصّل ${fmt.int(cashIn)} دج − المدفوع ${fmt.int(cashOut)} دج)، المستحقات ${fmt.int(dueTotal)} دج (${overdueCount} متأخرة / ${fmt.int(overdueTotal)} دج).${extraDetail} حلل هذا الوضع واقترح توصيات عملية لتحسين الربحية والسيولة وضبط التكاليف.`
      : `Consultation financière — Domaine actif : ${domainLabel} | Statut : ${stLabel} | Date : ${today} | Période : ${periodLabel} | Périmètre : ${scopeLabel}. Indicateurs : Recettes ${fmt.int(rev)} DA, Dépenses ${fmt.int(exp)} DA, Résultat net ${fmt.int(profit)} DA (${fmt.num(marginPct, 1)}%), Trésorerie nette ${fmt.int(cashNet)} DA (Encaissé ${fmt.int(cashIn)} DA − Décaissé ${fmt.int(cashOut)} DA), Échéances dues ${fmt.int(dueTotal)} DA (${overdueCount} en retard / ${fmt.int(overdueTotal)} DA).${extraDetail} Analyse cette situation et propose des recommandations concrètes pour optimiser la rentabilité, la trésorerie et les coûts.`;

    return {
      domainId,
      domainLabel,
      status: stKey,
      statusLabel: stLabel,
      financialStatus: fStatus,
      revenueStreams: revStreams,
      today,
      periodLabel,
      scopeCode,
      scopeLabel,
      revenue: rev,
      expenses: exp,
      profit,
      marginPct,
      cashIn,
      cashOut,
      cashNet,
      dueTotal,
      overdueTotal,
      overdueCount,
      recurringMonthlyTotal: recurringMonthly,
      milkPaid,
      milkUnpaid,
      milkRatePct,
      energySolar,
      energyFuel,
      energyOther,
      prompt,
    };
  }

  async function consultIntelligentAgent(d, mainTab) {
    const ctx = resolveDomainContext(d, mainTab);
    if (GT.meta && GT.meta.assistant_enabled === false) {
      if (typeof GT.toast === 'function') {
        GT.toast(t('L’assistant de ferme est désactivé dans les Paramètres.'), { type: 'info' });
      }
      return { ok: false, reason: 'disabled', context: ctx };
    }
    if (typeof GT.askAssistant === 'function') {
      try {
        await GT.askAssistant(ctx.prompt);
        return { ok: true, mode: 'askAssistant', context: ctx };
      } catch (_err) {
        // Fallback ci-dessous si l'assistant échoue ou n'est pas joignable
      }
    }
    if (typeof GT.toggleAssistant === 'function') {
      try {
        await GT.toggleAssistant(true);
        const inp = document.getElementById('gt-asst-input');
        if (inp) {
          inp.value = ctx.prompt;
          if (typeof inp.focus === 'function') inp.focus();
          return { ok: true, mode: 'drawerPrefill', context: ctx };
        }
      } catch (_err2) {
        // Fallback boîte d'information
      }
    }
    if (typeof GT.infoDialog === 'function') {
      GT.infoDialog(
        t('Consultation financière'),
        html`<p class="muted">${t('L’agent intelligent est actuellement indisponible.')}</p>
             <p>${t('Le contexte financier a été préparé ci-dessous :')}</p>
             <div class="fm-agent-fallback-ctx">${ctx.prompt}</div>`,
        {}
      );
    } else if (typeof GT.alert === 'function') {
      await GT.alert(t('Consultation financière'), `${t('L’agent intelligent est actuellement indisponible.')}\n\n${ctx.prompt}`, 'info');
    } else if (typeof GT.toast === 'function') {
      GT.toast(t('L’agent intelligent est actuellement indisponible.'), { type: 'info' });
    }
    return { ok: false, reason: 'unavailable', context: ctx };
  }

  fm().shell = {
    buildUnifiedMenu,
    buildAgentContext: resolveDomainContext,
    consultAgent: consultIntelligentAgent,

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

      return html`<div class="fm-shell">
        ${head(
          t('Gestion financière'),
          t('Tableau de bord financier, sous-pages par domaine, énergie solaire/carburant et coûts personnalisés.'),
          html`
            <div class="fm-action-bar" role="toolbar" aria-label="${t('Actions financières')}">
              <div class="fm-action-group is-core">
                <button type="button" class="btn primary fm-btn fm-btn-primary" data-open-cost-drawer>
                  ${icon('plus')}<span>${t('Ajouter un coût')}</span>
                </button>
                <button type="button" class="btn fm-btn fm-btn-tonal" data-add-tx>
                  ${icon('costs')}<span>${t('Nouvelle opération')}</span>
                </button>
                <button type="button" class="btn fm-btn fm-btn-tonal" data-add-pay>
                  ${icon('milk')}<span>${t('Paiement du lait')}</span>
                </button>
              </div>
              <div class="fm-action-group is-ai">
                <button type="button" class="btn fm-btn fm-btn-ai" data-fm-ask-agent title="${t('Consulter l’agent intelligent')}">
                  ${icon('assistant')}<span>${t('Consulter l’agent intelligent')}</span>
                </button>
              </div>
              <div class="fm-action-group is-utils">
                <div class="fm-util-group" role="group" aria-label="${t('Outils et exportation')}">
                  <button type="button" class="btn fm-btn-util" data-import-costs title="${t('Importer des coûts')}">
                    ${icon('upload')}<span>${t('Importer des coûts')}</span>
                  </button>
                  <button type="button" class="btn fm-btn-util" data-export title="${t('Exporter')}">
                    ${icon('download')}<span>${t('Exporter')}</span>
                  </button>
                  <button type="button" class="btn fm-btn-util" data-print title="${t('Imprimer')}">
                    ${icon('print')}<span>${t('Imprimer')}</span>
                  </button>
                </div>
              </div>
            </div>`
        )}
        <div class="fm-nav-shell">
          ${renderUnifiedMenu(d, mainTab)}
        </div>
        ${renderFilterBar(d, mainTab)}
        ${body}
      </div>`;
    },

    bind(root, d, forcedMainTab) {
      const api = fmApi();
      const st = fm().state;
      const mainTab = forcedMainTab || d.mainTab || st.mainTab || 'overview';

      root.addEventListener('click', async e => {
        const agentBtn = e.target.closest('[data-fm-ask-agent]');
        if (agentBtn) {
          await consultIntelligentAgent(d, mainTab);
          return;
        }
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
          if (nextTab === 'ledger' && st.costStatusFilter === 'custom') {
            st.costStatusFilter = 'all';
          }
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
