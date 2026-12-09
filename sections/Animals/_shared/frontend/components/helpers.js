/* Sections/Animals/_shared/frontend/components/helpers.js — Helpers partagés des espèces. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  const DEFAULT_NEUTRAL_LIST_META = {
    default_display_mode: 'table',
    use_tag_icon: true,
    batch_unit: false,
    show_organization_option: false,
    suppress_individual_growth: false,
    default_sex: '',
    habitat_title: 'Enclos',
    habitat_singular: 'Enclos',
    add_habitat_label: 'Enclos',
    organization_toggle: {
      label_fr: 'Organisation avancée par lots (facultatif)',
      description_fr: 'Active le suivi structuré par lot/bande, objectif, stade et habitat.',
    },
    divisions: { purpose: [], stage: [] },
    labels: {
      list_title: '{name} — liste des sujets et lots',
      org_list_title: '{name} — lots structurés',
      overview_list_title: 'Aperçu des sujets & lots récents',
      org_overview_list_title: 'Aperçu des lots / bandes récents',
      tag_column: 'Boucle / Lot',
      org_tag_column: 'Lot / Bande',
      tag_field: 'N° boucle / code lot',
      name_field: 'Nom / Désignation',
      breed_column: 'Race',
      breed_field: 'Race / Souche',
      date_column: 'Âge',
      org_date_column: 'Mise en place',
      date_field: 'Naissance / Entrée',
      add_item: 'Ajouter un sujet / lot',
      org_add_item: 'Nouveau lot / bande',
      head_add_item: 'Sujet / Lot',
      empty_title: 'Aucun sujet ou lot enregistré',
      empty_text: 'Ajustez les filtres ou ajoutez un sujet / lot.',
      org_empty_title: 'Aucun lot ou bande enregistré',
      org_empty_text: 'Ajustez les filtres ou ajoutez un lot / bande.',
      purpose_column: 'Type / Objectif',
      stage_column: 'Stade / Âge',
      purpose_filter_all: 'Tous types',
      stage_filter_all: 'Tous stades',
      purpose_field: 'Type de production / Objectif',
      stage_field: 'Âge / Stade',
      org_toast: 'Option d’organisation enregistrée.',
    },
  };

  const getEnv = () => {
    const FMC = globalThis.FarmModuleCommon || {};
    const GT = FMC.GT || globalThis.GT || {};
    const I18N = globalThis.I18N || { lang: 'fr' };
    return {
      FMC,
      GT,
      I18N,
      PUI: globalThis.PreloadUI || GT.preload || {},
      PB: globalThis.PreloadBackend || GT.preloadBackend || {},
      BL: globalThis.FarmLegoBlocks || {},
      html: FMC.html,
      esc: FMC.esc,
      raw: FMC.raw,
      t: FMC.t,
      fmt: FMC.fmt,
      icon: FMC.icon,
    };
  };

  const resolveUiListMeta = (sp, ss) => {
    const rawMeta = (ss && ss.list_meta && typeof ss.list_meta === 'object') ? ss.list_meta : {};
    const merged = Object.assign({}, DEFAULT_NEUTRAL_LIST_META, rawMeta);
    merged.organization_toggle = Object.assign({}, DEFAULT_NEUTRAL_LIST_META.organization_toggle, rawMeta.organization_toggle || {});
    merged.divisions = Object.assign({}, DEFAULT_NEUTRAL_LIST_META.divisions, rawMeta.divisions || {});
    merged.labels = Object.assign({}, DEFAULT_NEUTRAL_LIST_META.labels, rawMeta.labels || {});
    return merged;
  };

  const resolveListConfig = (rawCfg, listMeta) => {
    const { PB } = getEnv();
    const fb = {
      display_mode: (listMeta && listMeta.default_display_mode) || 'table',
      organization_enabled: false,
    };
    if (typeof PB.normalizeListConfig === 'function') {
      return PB.normalizeListConfig(rawCfg, fb, { orgKey: 'organization_enabled' });
    }
    const rawMode = String((rawCfg && rawCfg.display_mode) || fb.display_mode).toLowerCase();
    const dm = (rawMode === 'number' || rawMode === 'count')
      ? 'number'
      : ((rawMode === 'groups' || rawMode === 'group' || rawMode === 'grouped' || rawMode === 'flock') ? 'groups' : 'table');
    return {
      display_mode: dm,
      organization_enabled: !!(rawCfg && (rawCfg.organization_enabled != null ? rawCfg.organization_enabled : rawCfg.poultry_organization)),
    };
  };

  const resolveGroupsMeta = (sp, ss) => {
    const rawMeta = (ss && ss.groups_meta && typeof ss.groups_meta === 'object') ? ss.groups_meta : {};
    return Object.assign({
      default_groups_config: {
        grouping_mode: 'none',
        enabled_dimensions: [],
        custom_dimensions: [],
        dimension_options: {},
        scale_preset: '',
      },
      dimension_catalog: [],
      scale_presets: [],
      labels: {},
    }, rawMeta);
  };

  const resolveGroupsConfig = (rawCfg, groupsMeta) => {
    const { PB } = getEnv();
    const fb = (groupsMeta && groupsMeta.default_groups_config) || {};
    if (typeof PB.normalizeGroupsConfig === 'function') {
      return PB.normalizeGroupsConfig(rawCfg, fb);
    }
    return Object.assign({
      grouping_mode: 'none',
      enabled_dimensions: [],
      custom_dimensions: [],
      dimension_options: {},
      scale_preset: '',
    }, rawCfg || {});
  };

  const cloneObj = (v) => JSON.parse(JSON.stringify(v == null ? {} : v));

  const buildDivisionHelpers = (listMeta, groupsConfig) => {
    const { I18N } = getEnv();
    const divs = (listMeta && listMeta.divisions) || {};
    const gc = (groupsConfig && typeof groupsConfig === 'object') ? groupsConfig : {};
    const dimOpts = (gc.dimension_options && typeof gc.dimension_options === 'object') ? gc.dimension_options : {};
    const purposeOpts = Array.isArray(dimOpts.purpose) ? dimOpts.purpose : (Array.isArray(divs.purpose) ? divs.purpose : []);
    const stageOpts = Array.isArray(dimOpts.age_stage) ? dimOpts.age_stage : (Array.isArray(divs.stage) ? divs.stage : []);
    const sexOpts = Array.isArray(dimOpts.sex) && dimOpts.sex.length
      ? dimOpts.sex
      : (Array.isArray(divs.sex) && divs.sex.length
        ? divs.sex
        : [
          { key: 'Femelle', label_fr: 'Femelle', label_ar: 'أنثى' },
          { key: 'Mâle', label_fr: 'Mâle', label_ar: 'ذكر' },
          { key: 'Mixte', label_fr: 'Mixte', label_ar: 'مختلط' },
        ]);
    const customDims = Array.isArray(gc.custom_dimensions)
      ? gc.custom_dimensions
      : (Array.isArray(divs.custom_dimensions) ? divs.custom_dimensions : []);
    const optLabel = (it) => (I18N.lang === 'ar' ? (it.label_ar || it.label_fr || it.key || '') : (it.label_fr || it.label_ar || it.key || ''));
    const purposeMap = Object.fromEntries(purposeOpts.map(it => [String(it.key || ''), optLabel(it)]));
    const stageMap = Object.fromEntries(stageOpts.map(it => [String(it.key || ''), optLabel(it)]));
    const sexMap = Object.fromEntries(sexOpts.map(it => [String(it.key || ''), optLabel(it)]));
    return { purposeOpts, stageOpts, sexOpts, customDims, purposeMap, stageMap, sexMap, optLabel };
  };

  const FEMALE_SEX_SET = new Set(['femelle', 'f', 'female', 'أنثى', 'انثى', 'brebis', 'chamelle', 'chèvre', 'jument', 'vache', 'génisse']);
  const isFemaleSpeciesRow = a => !!(a && (a.is_female === true || FEMALE_SEX_SET.has(String(a.sex || '').trim().toLowerCase())));

  const SP_CHART_COLORS = {
    cow: '#4c9a3a',
    heifer: '#a8cf93',
    blue: '#2c74a7',
    hay: '#c6a05a',
    red: '#c13a29',
    orange: '#de8729',
    purple: '#7a6aa8',
  };

  const ovCompactNum = (v) => {
    const { fmt } = getEnv();
    const n = Number(v || 0);
    const abs = Math.abs(n);
    if (abs >= 1000000) return (Math.round(n / 100000) / 10) + 'M';
    if (abs >= 10000) return Math.round(n / 1000) + 'k';
    if (abs >= 1000) return (Math.round(n / 100) / 10) + 'k';
    return fmt.int(n);
  };

  const ovSumNums = (arr, getter) => (arr || []).reduce((acc, item) => acc + (Number(getter(item)) || 0), 0);

  const ovChartLine = (o) => {
    const { raw } = getEnv();
    return (typeof Charts !== 'undefined' && Charts.line) ? raw(Charts.line(o)) : '';
  };
  const ovChartBars = (o) => {
    const { raw } = getEnv();
    return (typeof Charts !== 'undefined' && Charts.bars) ? raw(Charts.bars(o)) : '';
  };
  const ovChartDonut = (o) => {
    const { raw } = getEnv();
    return (typeof Charts !== 'undefined' && Charts.donut) ? raw(Charts.donut(o)) : '';
  };

  const ovPanel = (title, body, opts) => {
    const { html } = getEnv();
    const o = opts || {};
    return html`<div class="panel ${o.cls || ''}">${title ? html`<div class="panel-head"><h2>${title}</h2>${o.aside ? html`<span class="aside">${o.aside}</span>` : ''}</div>` : ''}<div class="panel-body">${body}</div>${o.foot ? html`<div class="panel-foot">${o.foot}</div>` : ''}</div>`;
  };

  const ovParseIsoMs = (iso) => {
    const { fmt } = getEnv();
    const clean = String(iso || '').slice(0, 10);
    if (!clean) return NaN;
    if (fmt && typeof fmt.parse === 'function') {
      const parsed = fmt.parse(clean);
      if (parsed && !Number.isNaN(parsed.getTime())) return parsed.getTime();
    }
    return Date.parse(clean + 'T00:00:00');
  };

  const ovDateLabels = (pts, n) => {
    const { fmt } = getEnv();
    if (!pts || !pts.length) return [];
    if (pts.length === 1) return [{ x: pts[0].x, label: fmt.dayMonth(pts[0].iso) }];
    const out = [];
    const step = Math.max(1, Math.floor((pts.length - 1) / Math.max(1, (n || 5) - 1)));
    for (let i = 0; i < pts.length; i += step) {
      out.push({ x: pts[i].x, label: fmt.dayMonth(pts[i].iso) });
    }
    return out;
  };

  const ovSeriesDelta = (pts) => {
    if (!pts || pts.length < 6) return null;
    const half = Math.floor(pts.length / 2);
    const prev = ovSumNums(pts.slice(0, half), p => p.y) / half;
    const cur = ovSumNums(pts.slice(pts.length - half), p => p.y) / half;
    if (prev <= 0) return null;
    return Math.round(((cur - prev) / prev) * 100);
  };

  const ovGroupDailyPoints = (rows, dateKey, valFn, opts) => {
    const { fmt, esc } = getEnv();
    const o = opts || {};
    const buckets = new Map();
    (rows || []).forEach(r => {
      if (!r) return;
      const iso = String(r[dateKey] || '').slice(0, 10);
      const val = Number(valFn(r));
      if (!iso || !Number.isFinite(val)) return;
      const b = buckets.get(iso) || { iso, sum: 0, count: 0, extra: 0 };
      b.sum += val;
      b.count += 1;
      if (o.extraFn) b.extra += Number(o.extraFn(r) || 0);
      buckets.set(iso, b);
    });
    return Array.from(buckets.values())
      .sort((a, b) => a.iso.localeCompare(b.iso))
      .map(b => {
        const y = o.average ? (b.sum / b.count) : b.sum;
        const x = ovParseIsoMs(b.iso);
        if (!Number.isFinite(x)) return null;
        return {
          x,
          y,
          iso: b.iso,
          count: b.count,
          extra: b.extra,
          tip: o.tipFn ? o.tipFn(y, b) : `<b>${esc(fmt.num(y, 1))}</b> · ${esc(fmt.date(b.iso))}`,
        };
      })
      .filter(Boolean);
  };

  const ageLabel = (birthIso) => {
    const { t } = getEnv();
    if (!birthIso) return '—';
    const dms = Date.parse(String(birthIso).slice(0, 10) + 'T00:00:00');
    if (Number.isNaN(dms)) return '—';
    const days = Math.max(0, Math.floor((Date.now() - dms) / 86400000));
    if (days < 60) return `${days} ${t('j')}`;
    return `${Math.floor(days / 30.4)} ${t('mois')}`;
  };

  const statusPill = (st) => {
    const { html, t } = getEnv();
    const sClean = String(st || 'active').toLowerCase();
    const cls = sClean === 'active' ? 'green' : (sClean === 'sick' || sClean === 'dead' || sClean === 'deceased' ? 'red' : 'dry');
    const lbl = sClean === 'active' ? t('Actif')
      : (sClean === 'closed' ? t('Clôturé')
        : (sClean === 'sold' ? t('Vendu')
          : ((sClean === 'deceased' || sClean === 'dead') ? t('Décédé')
            : (sClean === 'sick' ? t('Malade') : t(st || 'Actif')))));
    return html`<span class="pill ${cls}">${lbl}</span>`;
  };

  const renderSubjectAction = (a, withStatusToggle = false) => {
    const { html, t, fmt } = getEnv();
    return (a.is_legacy_cattle && a.legacy_kind && a.legacy_id)
      ? html`<button type="button" class="btn small" data-go="#/animal/${a.legacy_kind}/${a.legacy_id}">${t('Ouvrir fiche')}</button>`
      : html`<div class="row-actions">
          ${isFemaleSpeciesRow(a) ? html`<button type="button" class="btn small ${a.ia_alert_repeat ? 'danger' : ''}" data-species-inseminations="${a.id}">${t('Inséminations')}${a.ia_count ? ` (${fmt.int(a.ia_count)})` : ''}</button>` : ''}
          ${withStatusToggle ? (a.status === 'active'
            ? html`<button type="button" class="btn small" data-toggle-animal-status="${a.id}" data-next-status="closed">${t('Clôturer')}</button>`
            : html`<button type="button" class="btn small" data-toggle-animal-status="${a.id}" data-next-status="active">${t('Réouvrir')}</button>`) : ''}
          <button type="button" class="btn small" data-edit-animal="${a.id}">${t('Modifier')}</button>
          <button type="button" class="btn small ghost" data-del-animal="${a.id}">${t('Supprimer')}</button>
        </div>`;
  };

  Shared.helpers = {
    DEFAULT_NEUTRAL_LIST_META,
    getEnv,
    resolveUiListMeta,
    resolveListConfig,
    resolveGroupsMeta,
    resolveGroupsConfig,
    cloneObj,
    buildDivisionHelpers,
    FEMALE_SEX_SET,
    isFemaleSpeciesRow,
    SP_CHART_COLORS,
    ovCompactNum,
    ovSumNums,
    ovChartLine,
    ovChartBars,
    ovChartDonut,
    ovPanel,
    ovParseIsoMs,
    ovDateLabels,
    ovSeriesDelta,
    ovGroupDailyPoints,
    ageLabel,
    statusPill,
    renderSubjectAction,
  };
})();
