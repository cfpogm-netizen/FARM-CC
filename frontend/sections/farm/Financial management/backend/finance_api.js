/* Client RPC / Data Adapter unifié pour Financial management
 * (#/finance, #/costs, #/financial-management).
 */
(function () {
  'use strict';
  const { call } = PageCommon;

  globalThis.FarmSections = globalThis.FarmSections || {};
  const Farm = (globalThis.FarmSections.Farm = globalThis.FarmSections.Farm || {});
  const FM = (Farm.FinancialManagement = Farm.FinancialManagement || {});

  const DEFAULT_UI_SPEC = {
    main_tabs: [
      { id: 'overview', label_fr: 'Vue générale', label_ar: 'نظرة عامة', route: '#/finance' },
      { id: 'production', label_fr: 'Coûts de production & espèces', label_ar: 'تكاليف الإنتاج والأنواع', route: '#/costs' },
      { id: 'ledger', label_fr: 'Journal & paiements', label_ar: 'السجل والمدفوعات', route: '#/finance/ledger' },
    ],
    tabs: [
      { id: 'all', label_fr: 'Toute la ferme', label_ar: 'المزرعة بأكملها', scope: 'all' },
      { id: 'general', label_fr: 'Général', label_ar: 'عام', scope: 'species' },
      { id: 'crop', label_fr: 'Cultures', label_ar: 'المحاصيل', scope: 'crop' },
      { id: 'overhead', label_fr: 'Frais généraux', label_ar: 'المصاريف العامة', scope: 'overhead' },
    ],
    period_presets: [
      { id: 'all', days: null, label_fr: 'Toutes les périodes', label_ar: 'كل الفترات' },
      { id: '30', days: 30, label_fr: '30 derniers jours', label_ar: 'آخر 30 يومًا' },
      { id: '90', days: 90, label_fr: '90 derniers jours', label_ar: 'آخر 90 يومًا' },
      { id: '365', days: 365, label_fr: '12 derniers mois', label_ar: 'آخر 12 شهرًا' },
    ],
    tx_types: ['expense', 'income'],
  };

  FM.state = FM.state || {
    mainTab: 'overview',
    prodTab: 'all',
    scope: 'all',
    periodPreset: 'all',
    dateFrom: '',
    dateTo: '',
    txTypeFilter: 'all',
  };

  function enabledSpecies() {
    return ((GT.meta && GT.meta.animal_types) || []).filter(s => s && Number(s.enabled) !== 0);
  }

  function enabledCrops() {
    return ((GT.meta && GT.meta.crop_types) || []).filter(c => c && Number(c.enabled) !== 0);
  }

  function speciesLabel(s) {
    if (!s) return '';
    return I18N.lang === 'ar'
      ? (s.name_ar || s.name_fr || s.code)
      : (s.name_fr || s.name_ar || s.code);
  }

  function prodTabToScope(tab) {
    if (!tab || tab === 'all') return 'all';
    if (tab === 'general') return 'species';
    if (tab === 'crop' || tab === 'overhead') return tab;
    return 'species:' + tab;
  }

  function resolvePeriod(opts) {
    const o = opts || {};
    const st = FM.state;
    const preset = o.periodPreset !== undefined ? String(o.periodPreset || 'all') : String(st.periodPreset || 'all');
    const dateFrom = o.dateFrom !== undefined ? (o.dateFrom || '') : (st.dateFrom || '');
    const dateTo = o.dateTo !== undefined ? (o.dateTo || '') : (st.dateTo || '');
    if (dateFrom || dateTo || preset === 'custom') {
      return { preset: 'custom', days: null, dateFrom: dateFrom || null, dateTo: dateTo || null };
    }
    if (preset === '30' || preset === '90' || preset === '365') {
      return { preset, days: Number(preset), dateFrom: null, dateTo: null };
    }
    return { preset: 'all', days: null, dateFrom: null, dateTo: null };
  }

  async function loadUnifiedFinance(opts) {
    const o = opts || {};
    const st = FM.state;
    const validSpecies = enabledSpecies().map(s => s.code);
    const allowedProd = ['all', 'general', 'crop', 'overhead', ...validSpecies];

    const mainTab = (o.mainTab === 'production' || o.mainTab === 'ledger' || o.mainTab === 'overview')
      ? o.mainTab
      : (st.mainTab || 'overview');
    const rawProd = o.prodTab !== undefined ? o.prodTab : st.prodTab;
    const prodTab = (rawProd && allowedProd.includes(rawProd)) ? rawProd : 'all';
    const scope = o.scope !== undefined ? (o.scope || 'all') : (st.scope || 'all');
    const period = resolvePeriod(o);

    st.mainTab = mainTab;
    st.prodTab = prodTab;
    st.scope = scope;
    st.periodPreset = period.preset;
    st.dateFrom = period.dateFrom || '';
    st.dateTo = period.dateTo || '';
    if (o.txTypeFilter) st.txTypeFilter = o.txTypeFilter;

    const prodScope = prodTabToScope(prodTab);
    const activeScope = mainTab === 'production' ? prodScope : scope;
    const wantSpecies = validSpecies.includes(prodTab) && prodTab !== 'cows';

    const [
      financeData,
      costsData,
      analytics,
      animalAnalytics,
      txSpec,
      paySpec,
      costSpec,
      catalog,
      speciesOverview,
    ] = await Promise.all([
      call('finance', period.dateFrom, period.dateTo, activeScope, '', '', period.days),
      call('costs', period.days, period.dateFrom, period.dateTo, prodScope).catch(() => null),
      call('finance_analytics', period.dateFrom, period.dateTo, activeScope, '', '', period.days).catch(() => null),
      call('finance_analytics', period.dateFrom, period.dateTo, 'species', '', '', period.days).catch(() => null),
      call('form_spec', 'transactions'),
      call('form_spec', 'milk_center_payments'),
      call('form_spec', 'costs').catch(() => null),
      call('catalog_state').catch(() => null),
      wantSpecies ? call('species_overview', prodTab).catch(() => null) : Promise.resolve(null),
    ]);

    const base = financeData || {};
    const cView = costsData || base;
    const uiSpec = base.ui_spec || cView.ui_spec || DEFAULT_UI_SPEC;

    return Object.assign({}, base, {
      uiSpec,
      mainTab,
      selectedTab: prodTab,
      prodTab,
      scope,
      activeScope,
      periodPreset: period.preset,
      periodDays: period.days,
      dateFrom: base.date_from || period.dateFrom || '',
      dateTo: base.date_to || period.dateTo || '',
      txTypeFilter: st.txTypeFilter || 'all',
      revenue: (mainTab === 'production' ? cView.revenue : (base.totals && base.totals.revenue)) || 0,
      expenses: (mainTab === 'production' ? cView.expenses : (base.totals && base.totals.expenses)) || 0,
      profit: (mainTab === 'production' ? cView.profit : (base.totals && base.totals.profit)) || 0,
      margin_pct: (mainTab === 'production' ? cView.margin_pct : (base.totals && base.totals.margin_pct)) || 0,
      service_totals: (mainTab === 'production' ? cView.service_totals : base.service_totals) || {},
      transactions_by_category: (mainTab === 'production' ? cView.transactions_by_category : base.transactions_by_category) || {},
      income_by_category: (mainTab === 'production' ? cView.income_by_category : base.income_by_category) || {},
      costsData: cView,
      analytics,
      animalAnalytics,
      species: speciesOverview,
      txSpec,
      paySpec,
      costSpec,
      catalog,
    });
  }

  function loadFinance(opts) {
    const o = opts || {};
    return loadUnifiedFinance(Object.assign({}, o, { mainTab: o.mainTab || 'overview' }));
  }

  function loadCosts(tab) {
    return loadUnifiedFinance({
      mainTab: 'production',
      prodTab: tab || FM.state.prodTab || 'all',
    });
  }

  function deleteTransaction(id) {
    return call('delete_record', 'transactions', +id);
  }

  function deleteMilkPayment(id) {
    return call('delete_record', 'milk_center_payments', +id);
  }

  function deleteCostRecord(id) {
    return call('delete_record', 'costs', +id);
  }

  function evaluateFeedIntervention(opts) {
    const o = opts || {};
    if (!GT.runInterventions || !o.slot || !(o.revenue > 0)) return;
    let feedCost = 0;
    if (Array.isArray(o.transactions)) {
      feedCost += o.transactions
        .filter(x => (!x.tx_type || x.tx_type === 'expense') && /alim|feed|concentr|fourr/i.test(String(x.category || '')))
        .reduce((s, x) => s + Number(x.amount || 0), 0);
      if (o.serviceTotals && o.serviceTotals.by_category) {
        feedCost += Number(o.serviceTotals.by_category.feed || 0);
      }
    } else if (o.transactionsByCategory) {
      feedCost += Object.entries(o.transactionsByCategory).reduce(
        (sum, [k, v]) => (/aliment|feed/i.test(k) ? sum + Number(v || 0) : sum),
        0
      );
      const srv = (o.serviceTotals && o.serviceTotals.by_category) || {};
      feedCost += Number(srv.feed || 0);
    }
    const share = Math.round((feedCost / o.revenue) * 1000) / 10;
    GT.runInterventions('expense_save', { feed_cost_share_pct: share }, o.slot);
  }

  FM.api = {
    DEFAULT_UI_SPEC,
    enabledSpecies,
    enabledCrops,
    speciesLabel,
    prodTabToScope,
    resolvePeriod,
    loadUnifiedFinance,
    loadFinance,
    loadCosts,
    deleteTransaction,
    deleteMilkPayment,
    deleteCostRecord,
    evaluateFeedIntervention,
  };
})();
