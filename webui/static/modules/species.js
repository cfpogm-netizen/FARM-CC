/* Module espèces (#/species/<code>/<tab>) — contrôleur léger déléguant à sections/Animals/_shared/frontend/. */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que farm_modules.js
  const { GT, html, t, fmt, icon, P, call, HABITAT_LABELS, spName } = FMC;

  const getShared = () => (globalThis.FarmSections && globalThis.FarmSections.Animals && globalThis.FarmSections.Animals.Shared) || {};

  P.species = {
    title: (d) => (d && d.species
      ? (d.activeTab === 'settings'
        ? `${spName(d.species)} — ${t('Paramètres de l’animal')}`
        : spName(d.species))
      : t('Espèce animale')),
    _lastCode: null,
    _settingsTab: 'general',
    _ovDonutMode: '',
    _ovTrendMode: '',
    _customTypesDraft: null,
    _stagesDraft: null,
    _menuDraft: null,
    _prodPrefsDraft: null,
    _enabledTypesDraft: null,
    _listConfigDraft: null,
    _groupsConfigDraft: null,
    _activeGroupBucketId: '',
    _activeRuleMemberIds: null,
    _growthAnimalId: '',
    _cowAddedPhases: [],
    _cowDrafts: {},
    _cowDeletedKeys: [],
    _cowPhaseKeys: [],
    async load(code, tab, subKey) {
      const c = String(code || 'chicken');
      const rawTab = tab || 'overview';
      const tabAlias = {
        dashboard: 'overview',
        list: 'list',
        food: 'nutrition',
        incomes_consumption: 'production',
      };
      let activeTab = tabAlias[rawTab] || rawTab;
      if (c === 'cows' && activeTab !== 'settings') {
        let target = '#/herd';
        if (activeTab === 'nutrition') target = '#/fodder';
        else if (activeTab === 'rations') target = '#/ration';
        else if (activeTab === 'health') target = '#/health';
        else if (activeTab === 'list') target = '#/herd';
        else if (activeTab === 'habitats') target = '#/pens';
        else if (activeTab === 'tasks') target = '#/herd/tasks';
        else if (activeTab === 'production' && subKey === 'milk') target = '#/milk';
        const cowModularTabs = ['overview', 'production', 'custom', 'groups', 'resting_place', 'genealogy', 'growth'];
        if (!cowModularTabs.includes(activeTab)) {
          location.hash = target;
          return {
            _redirect: target,
            activeTab,
            species: { code: 'cows', name_fr: 'Vaches', name_ar: 'الأبقار', icon: 'cow' },
          };
        }
      }
      if (activeTab === 'rations') activeTab = 'nutrition';
      if (P.species._lastCode !== c) {
        P.species._lastCode = c;
        P.species._settingsTab = 'general';
        P.species._ovDonutMode = '';
        P.species._ovTrendMode = '';
        P.species._prodFilter = null;
        P.species._listFilter = null;
        P.species._activeGroupBucketId = '';
        P.species._activeRuleMemberIds = null;
        P.species._growthAnimalId = '';
        P.species._customTypesDraft = null;
        P.species._stagesDraft = null;
        P.species._menuDraft = null;
        P.species._prodPrefsDraft = null;
        P.species._enabledTypesDraft = null;
        P.species._characteristicsDraft = null;
        P.species._modulesDraft = null;
        P.species._listConfigDraft = null;
        P.species._groupsConfigDraft = null;
        P.species._cowAddedPhases = [];
        P.species._cowDrafts = {};
        P.species._cowDeletedKeys = [];
      }
      const isOverview = activeTab === 'overview';
      const [overview, spSettings, ovGrowth, ovFarmDash, ovCowDash] = await Promise.all([
        call('species_overview', c),
        call('get_species_settings', c).catch(() => null),
        isOverview ? call('species_growth_summary', c).catch(() => null) : Promise.resolve(null),
        isOverview ? call('farm_dashboard', null, null, 'species:' + c).catch(() => null) : Promise.resolve(null),
        (isOverview && c === 'cows') ? call('dashboard').catch(() => null) : Promise.resolve(null),
      ]);
      if (P.species._prodFilter && P.species._prodFilter.pen) {
        const habIds = new Set(((overview && overview.habitats) || []).map(h => String(h.id)));
        if (!habIds.has(String(P.species._prodFilter.pen))) {
          P.species._prodFilter.pen = '';
        }
      }
      const whItems = (overview && overview.warehouse_feeds) || [];
      let customLogs = [];
      let groupsEval = null;
      let genealogy = null;
      let growthSummary = ovGrowth;
      if (activeTab === 'custom' && subKey) {
        customLogs = await call('list_species_custom_logs', c, subKey).catch(() => []);
      } else if (activeTab === 'groups') {
        groupsEval = await call('evaluate_animal_groups', c, false).catch(() => null);
      } else if (activeTab === 'genealogy') {
        genealogy = await call('species_genealogy', c, subKey || null).catch(() => null);
      } else if (activeTab === 'growth') {
        growthSummary = await call('species_growth_summary', c).catch(() => null);
      }
      return Object.assign({}, overview, {
        activeTab,
        subKey: subKey || '',
        spSettings: spSettings || (overview && overview.species_settings) || {},
        warehouseItems: whItems,
        customLogs,
        groupsEval,
        genealogy,
        growthSummary,
        speciesDash: ovFarmDash,
        cowDash: ovCowDash,
      });
    },
    _renderSpeciesSettings(d) {
      const Sh = getShared();
      return typeof Sh.renderSpeciesSettings === 'function' ? Sh.renderSpeciesSettings(d) : '';
    },
    view(d) {
      if (d && d._redirect) return GT.empty(t('Redirection…'), '');
      if (!d || !d.species) return GT.empty(t('Espèce introuvable'), '');
      const Sh = getShared();
      const H = Sh.helpers || {};
      const sp = d.species;
      const isCows = sp.code === 'cows';
      const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
      const spSet = d.spSettings || d.species_settings || {};
      const iaThreshold = Number((spSet.alert_thresholds && spSet.alert_thresholds.insemination_max_attempts) || (d.kpis && d.kpis.ia_threshold) || 4);
      const listMeta = H.resolveUiListMeta ? H.resolveUiListMeta(sp, spSet) : { labels: {} };
      const listLabels = listMeta.labels || {};
      const habTitle = t(listMeta.habitat_title || HABITAT_LABELS[sp.habitat_type] || 'Enclos');
      const tab = d.activeTab || 'overview';
      const s = d.kpis || {};
      const animals = d.animals || [];
      const habitats = d.habitats || [];
      const nutrition = d.nutrition_logs || [];
      const health = d.health_logs || [];
      const production = d.production_logs || [];
      const linkedFeeds = d.linked_feeds || [];
      const name = spName(sp);
      const listCfg = H.resolveListConfig ? H.resolveListConfig(spSet.list_config, listMeta) : { display_mode: 'table', organization_enabled: false };
      const groupsMeta = H.resolveGroupsMeta ? H.resolveGroupsMeta(sp, spSet) : {};
      const groupsCfg = H.resolveGroupsConfig ? H.resolveGroupsConfig(spSet.groups_config, groupsMeta) : { grouping_mode: 'none', enabled_dimensions: [] };
      const groupingMode = groupsCfg.grouping_mode || 'none';
      const enabledDims = Array.isArray(groupsCfg.enabled_dimensions) ? groupsCfg.enabled_dimensions : [];
      const displayMode = listCfg.display_mode;
      const hasStructuredDivisions = !!(listCfg.organization_enabled || groupingMode === 'conditional');
      const showGroupView = displayMode === 'groups' || groupingMode !== 'none';
      const showPurposeCol = hasStructuredDivisions && (enabledDims.length === 0 || enabledDims.includes('purpose'));
      const showStageCol = hasStructuredDivisions && (enabledDims.length === 0 || enabledDims.includes('age_stage'));
      const showBatchCycleCol = enabledDims.includes('batch_cycle');
      const divs = H.buildDivisionHelpers ? H.buildDivisionHelpers(listMeta, groupsCfg) : {
        purposeOpts: [], stageOpts: [], sexOpts: [], customDims: [], purposeMap: {}, stageMap: {}, sexMap: {}, optLabel: x => x.key || '',
      };
      const prodViewCfg = spSet.production || {};
      const tasks = d.tasks || [];
      const customLogs = d.customLogs || [];
      const subKey = d.subKey || '';

      const showTopKpis = !isCows && tab === 'list';
      const kpisHtml = showTopKpis ? html`<dl class="kpi-strip">
        <div><dt>${t('Effectif actif')}</dt><dd>${fmt.int(s.total_count || 0)}</dd></div>
        <div><dt>${habTitle}</dt><dd>${fmt.int(s.habitats_count || 0)}<small>${s.total_capacity ? `/ ${fmt.int(s.total_capacity)}` : ''}</small></dd></div>
        <div><dt>${t('Coût alimentaire & soins')}</dt><dd>${fmt.int((s.feed_cost || 0) + (s.health_cost || 0))}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(s.total_revenue || 0)}<small>${t('DA')}</small></dd></div>
      </dl>` : '';

      const ctx = {
        sp, spSet, isCows, isFish, name, tab, subKey, s,
        animals, habitats, nutrition, health, production, linkedFeeds, tasks, customLogs,
        listMeta, listLabels, habTitle, iaThreshold,
        listCfg, groupsMeta, groupsCfg, groupingMode, enabledDims, displayMode,
        hasStructuredDivisions, showGroupView, showPurposeCol, showStageCol, showBatchCycleCol,
        prodViewCfg,
        ...divs,
      };

      let tabBody = '';
      if (tab === 'settings') {
        tabBody = P.species._renderSpeciesSettings(d);
      } else if (tab === 'overview') {
        tabBody = typeof Sh.renderOverviewTab === 'function' ? Sh.renderOverviewTab(d, ctx) : '';
      } else {
        tabBody = typeof Sh.renderTab === 'function' ? Sh.renderTab(d, ctx) : '';
      }

      const speciesTabSubtitle = (tb, cowsFlag, fishFlag) => {
        if (tb === 'settings') {
          if (cowsFlag) return t('Configuration complète des vaches : reproduction, alertes, production, rations et règles par phase.');
          if (fishFlag) return t('Paramètres aquacoles : seuils, qualité de l’eau, alimentation, production et règles par phase.');
          return t('Paramètres de l’animal : seuils, alimentation, production, groupes et règles par phase.');
        }
        if (tb === 'overview') {
          if (cowsFlag) return t('Tableau de bord des vaches : effectifs, production laitière, cycle, croissance et alertes.');
          if (fishFlag) return t('Tableau de bord aquacole : lots, bassins, qualité de l’eau, alimentation, santé et production.');
          return t('Tableau de bord de l’espèce : effectifs, alimentation, santé, production, croissance et vigilance.');
        }
        if (tb === 'list') return t('Liste des sujets et lots, filtres, statuts et affectation aux habitats.');
        if (tb === 'health') return t('Suivi sanitaire : traitements, vaccinations, maladies et délais d’attente.');
        if (tb === 'nutrition') return t('Aliments liés depuis l’Entrepôt central, stocks disponibles et distributions.');
        if (tb === 'production') {
          return cowsFlag
            ? t('Revenus et consommation des vaches : production, recettes, coûts et marges.')
            : t('Relevés de production, recettes, coûts et bilan net de l’espèce.');
        }
        if (tb === 'groups' || tb === 'resting_place' || tb === 'habitats') {
          return fishFlag
            ? t('Bassins aquacoles, capacités, répartition et paramètres d’eau.')
            : t('Groupes, enclos, capacités, dimensions et répartition des sujets/lots.');
        }
        if (tb === 'genealogy') return t('Arbre généalogique, lignées parentales et suivi de descendance.');
        if (tb === 'growth') return t('Suivi des pesées, courbe d’évolution du poids et GMQ moyen.');
        if (tb === 'tasks') return t('Tâches de suivi, soins planifiés et échéances de l’espèce.');
        if (tb === 'custom') return t('Section personnalisée de suivi, mesures et bilan coûts/recettes.');
        return fishFlag
          ? t('Suivi aquacole complet : lots, bassins, qualité de l’eau, alimentation, santé, production et paramètres.')
          : t('Suivi multi-espèces : sujets/lots, enclos, stock des aliments, santé, production et paramètres.');
      };

      const addHabLbl = t(listMeta.add_habitat_label || listMeta.habitat_singular || 'Enclos');
      return html`
        ${GT.head(html`<span class="sp-title-ic">${icon(sp.icon || 'paw')}</span> ${name}`,
          speciesTabSubtitle(tab, isCows, isFish),
          isCows ? '' : html`${(tab === 'list' && displayMode === 'number' && !hasStructuredDivisions) ? '' : html`<button type="button" class="btn primary" data-add-animal>${icon('plus')}${hasStructuredDivisions ? t(listLabels.org_add_item) : t(listLabels.head_add_item)}</button>`}<button type="button" class="btn" data-add-habitat>${icon('plus')}${addHabLbl}</button>`)}
        ${kpisHtml}
        <div id="gt-addons-species-tab-slot"></div>
        ${tabBody}
        <div id="gt-addons-species-slot"></div>
      `;
    },
    bind(root, d) {
      const Sh = getShared();
      if (typeof Sh.bindSpecies === 'function') Sh.bindSpecies(root, d);
    },
  };
})();
