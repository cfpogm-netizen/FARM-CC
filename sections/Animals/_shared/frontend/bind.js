/* Sections/Animals/_shared/frontend/bind.js — Liaison des événements d'une espèce animale. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  Shared.bindSpecies = function bindSpecies(root, d) {
    if (!d || !d.species) return;
    const H = Shared.helpers;
    const { GT, PB, BL, html, t, FMC } = H.getEnv();
    const { $, $$, P, call } = FMC;
    const {
      resolveUiListMeta,
      resolveGroupsMeta,
      resolveGroupsConfig,
      cloneObj,
      buildDivisionHelpers,
    } = H;

    const sp = d.species;
    const isCows = sp.code === 'cows';
    const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
    const habitats = d.habitats || [];
    const linkedFeeds = d.linked_feeds || [];
    const availFeeds = d.available_warehouse_feeds || [];
    const medItems = d.warehouse_meds || [];
    const ss = d.spSettings || d.species_settings || {};
    const listMeta = resolveUiListMeta(sp, ss);
    const groupsMeta = resolveGroupsMeta(sp, ss);
    const listLabels = listMeta.labels || {};
    const activeGroupsCfg = resolveGroupsConfig(ss.groups_config, groupsMeta);
    const { purposeOpts, stageOpts, sexOpts, customDims, optLabel } = buildDivisionHelpers(listMeta, activeGroupsCfg);

    const modals = Shared.createModals(d, {
      sp,
      isFish,
      habitats,
      linkedFeeds,
      availFeeds,
      medItems,
      ss,
      listMeta,
      activeGroupsCfg,
      purposeOpts,
      stageOpts,
      sexOpts,
      customDims,
      optLabel,
    });
    const {
      openAnimalModal,
      openHabitatModal,
      openLinkFeedModal,
      openNutritionModal,
      openHealthModal,
      openProductionModal,
      openProdSettingsModal,
      openTaskModal,
      openCustomLogModal,
    } = modals;

    const collectSpeciesSettingsPayload = () => {
      const payload = {};
      const stTab = P.species._settingsTab || 'general';
      $$('[data-sp-field]', root).forEach(el => {
        const [sec, key] = el.dataset.spField.split(':');
        if (!sec || sec === 'production') return;
        if (!payload[sec]) payload[sec] = {};
        payload[sec][key] = el.value;
      });
      const hasProdDraft = !!P.species._enabledTypesDraft || !!P.species._customTypesDraft;
      if (stTab === 'production' || hasProdDraft) {
        const enabled = P.species._enabledTypesDraft
          ? P.species._enabledTypesDraft.slice()
          : [];
        if (stTab === 'production') {
          enabled.length = 0;
          $$('[data-prod-type]', root).forEach(cb => { if (cb.checked) enabled.push(cb.dataset.prodType); });
          P.species._enabledTypesDraft = enabled.slice();
        }
        const customList = (P.species._customTypesDraft || [])
          .filter(ct => String(ct.label_fr || ct.label_ar || '').trim());
        payload.production = {
          enabled_types: enabled,
          custom_types: customList,
        };
        if (stTab === 'production') {
          $$('[data-sp-field^="production:"]', root).forEach(el => {
            const key = el.dataset.spField.split(':')[1];
            payload.production[key] = el.value;
          });
        }
      }
      if (!isCows && (stTab === 'health_rules' || P.species._stagesDraft)) {
        payload.health_rules = {
          stages: (P.species._stagesDraft || []).filter(s => String(s.stage || '').trim()),
        };
      }
      if (P.species._characteristicsDraft) {
        const ch = P.species._characteristicsDraft;
        payload.characteristics = {
          activity_seasonal: !!ch.activity_seasonal,
          breeding_seasonal: !!ch.breeding_seasonal,
          production_seasonal: !!ch.production_seasonal,
          activity_season_months: ch.activity_season_months || [],
          breeding_season_months: ch.breeding_season_months || [],
          production_season_months: ch.production_season_months || [],
          traits: (ch.traits || []).filter(tr => String(tr.label_fr || tr.label_ar || '').trim()),
          notes: ch.notes || '',
        };
      }
      if (P.species._modulesDraft) {
        payload.modules = Object.assign({}, P.species._modulesDraft);
      }
      if (!isCows && P.species._listConfigDraft) {
        payload.list_config = Object.assign({}, P.species._listConfigDraft);
      }
      if (!isCows && P.species._groupsConfigDraft) {
        payload.groups_config = cloneObj(P.species._groupsConfigDraft);
      }
      if (P.species._menuDraft) {
        payload.menu_config = {
          base_items: P.species._menuDraft.base_items.map((it, idx) => ({
            key: it.key,
            label_fr: it.label_fr || '',
            label_ar: it.label_ar || '',
            icon: it.icon || 'paw',
            visible: it.visible !== false,
            order: it.order == null ? idx * 10 : it.order,
          })),
          custom_sections: (P.species._menuDraft.custom_sections || [])
            .filter(s => String(s.label_fr || s.label_ar || '').trim()),
        };
      }
      if (P.species._prodPrefsDraft && Object.keys(P.species._prodPrefsDraft).length) {
        payload.production = payload.production || {};
        payload.production.type_prefs = P.species._prodPrefsDraft;
      }
      if (isCows) {
        const cowVals = {};
        const cowSw = {};
        $$('[data-cow-set]', root).forEach(el => { cowVals[el.dataset.cowSet] = el.value; });
        $$('[data-cow-sw]', root).forEach(el => { cowSw[el.dataset.cowSw] = !!el.checked; });
        if (Object.keys(cowVals).length) payload.cow_values = cowVals;
        if (Object.keys(cowSw).length) payload.cow_switches = cowSw;
        if (stTab === 'health_rules') {
          const num = (v) => (v === '' || v == null ? null : Number(v));
          const daysPayload = {};
          ['peak_max', 'declining_max', 'late_max', 'dry_before_calving'].forEach(k => {
            const el = $(`[data-cow-rule-day="${k}"]`, root);
            if (el && el.value !== '') daysPayload[k] = el.value;
          });
          const tolEl = $('[data-cow-rule-tol]', root);
          const vl14El = $('[data-cow-rule-vl14]', root);
          const deleted = P.species._cowDeletedKeys || [];
          const phasesPayload = {};
          (P.species._cowPhaseKeys || []).filter(k => !deleted.includes(k)).forEach(k => {
            const g = (f) => num($(`[data-cow-rp="${k}"][data-cow-rf="${f}"]`, root).value);
            phasesPayload[k] = {
              pdin_ufl: [g('pdin_min'), g('pdin_max')],
              ufl_per_kg_dm: g('ufl'),
              concentrate_pct: g('conc'),
              hay_pct: g('hay'),
            };
          });
          payload.cow_phase_rules = {
            days: daysPayload,
            ufl_per_kg_dm_tolerance: tolEl && tolEl.value !== '' ? tolEl.value : null,
            phases: phasesPayload,
            ...(vl14El ? { dry_mandatory_vl14: !!vl14El.checked } : {}),
          };
        }
      }
      return payload;
    };

    $$('[data-add-animal]', root).forEach(b => { b.onclick = () => openAnimalModal(null); });
    $$('[data-add-habitat]', root).forEach(b => { b.onclick = () => openHabitatModal(null); });
    const addNut = $('[data-add-nutrition]', root); if (addNut) addNut.onclick = () => openNutritionModal(null);
    const linkFeedBtn = $('[data-link-wh-feed]', root); if (linkFeedBtn) linkFeedBtn.onclick = openLinkFeedModal;
    const addHl = $('[data-add-health]', root); if (addHl) addHl.onclick = openHealthModal;
    const addPr = $('[data-add-production]', root); if (addPr) addPr.onclick = () => openProductionModal(addPr.dataset.prodKey || '');

    const ensureListFilter = () => {
      if (!P.species._listFilter) P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
      if (!P.species._listFilter.custom || typeof P.species._listFilter.custom !== 'object') P.species._listFilter.custom = {};
      return P.species._listFilter;
    };
    const onListFilter = (el, key) => {
      if (!el) return;
      const ev = el.tagName === 'SELECT' ? 'onchange' : 'oninput';
      el[ev] = () => {
        const f = ensureListFilter();
        f[key] = el.value;
        P.species._activeGroupBucketId = '';
        P.species._activeRuleMemberIds = null;
        if (P.species._listRedraw) P.species._listRedraw();
      };
    };
    onListFilter($('[data-list-q]', root), 'q');
    onListFilter($('[data-list-status]', root), 'status');
    onListFilter($('[data-list-sex]', root), 'sex');
    onListFilter($('[data-list-pen]', root), 'pen');
    onListFilter($('[data-list-group]', root), 'group');
    onListFilter($('[data-list-purpose]', root), 'purpose');
    onListFilter($('[data-list-stage]', root), 'stage');
    onListFilter($('[data-list-batch-cycle]', root), 'batch_cycle');
    $$('[data-list-custom]', root).forEach(el => {
      el.onchange = () => {
        const f = ensureListFilter();
        f.custom[el.dataset.listCustom] = el.value;
        P.species._activeGroupBucketId = '';
        P.species._activeRuleMemberIds = null;
        if (P.species._listRedraw) P.species._listRedraw();
      };
    });
    const listReset = $('[data-list-reset]', root);
    if (listReset) listReset.onclick = () => {
      P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
      P.species._activeGroupBucketId = '';
      P.species._activeRuleMemberIds = null;
      GT.rerender();
    };
    $$('[data-group-filter]', root).forEach(card => {
      card.onclick = () => {
        const bid = card.dataset.groupFilter || '';
        const dim = card.dataset.groupDim || '';
        const val = card.dataset.groupVal || '';
        const cKey = card.dataset.groupCustomKey || '';
        if (P.species._activeGroupBucketId === bid) {
          P.species._activeGroupBucketId = '';
          P.species._activeRuleMemberIds = null;
          P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
          GT.rerender();
          return;
        }
        const f = { q: '', status: 'active', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
        P.species._activeRuleMemberIds = null;
        if (bid.startsWith('rule:')) {
          const parts = (P.species._lastPartitions && P.species._lastPartitions.buckets) || [];
          const found = parts.find(b => String(b.id) === bid);
          if (found && Array.isArray(found.members)) {
            P.species._activeRuleMemberIds = new Set(found.members.map(m => String(m.id)));
          } else if (val) {
            f.group = val;
          }
        } else if (dim === 'group') f.group = val;
        else if (dim === 'purpose') f.purpose = val;
        else if (dim === 'age_stage') f.stage = val;
        else if (dim === 'sex') f.sex = val;
        else if (dim === 'housing') f.pen = val;
        else if (dim === 'batch_cycle') f.batch_cycle = val;
        else if (cKey) f.custom[cKey] = val;
        P.species._listFilter = f;
        P.species._activeGroupBucketId = bid;
        GT.rerender();
      };
    });
    const clearGrpBtn = $('[data-group-clear]', root);
    if (clearGrpBtn) clearGrpBtn.onclick = () => {
      P.species._activeGroupBucketId = '';
      P.species._activeRuleMemberIds = null;
      P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
      GT.rerender();
    };
    const createGrpBtn = $('[data-group-create]', root);
    if (createGrpBtn) createGrpBtn.onclick = () => {
      if (BL.openGroupModal) BL.openGroupModal(d, null);
    };

    const onProdFilter = (el, key) => {
      if (!el) return;
      const ev = el.tagName === 'SELECT' ? 'onchange' : 'oninput';
      el[ev] = () => {
        if (!P.species._prodFilter) P.species._prodFilter = { q: '', disp: 'all', pen: '', from: '', to: '' };
        P.species._prodFilter[key] = el.value;
        if (P.species._prodRedraw) P.species._prodRedraw();
      };
    };
    onProdFilter($('[data-prod-q]', root), 'q');
    onProdFilter($('[data-prod-disp]', root), 'disp');
    onProdFilter($('[data-prod-pen]', root), 'pen');
    onProdFilter($('[data-prod-from]', root), 'from');
    onProdFilter($('[data-prod-to]', root), 'to');
    const prodReset = $('[data-prod-reset]', root);
    if (prodReset) prodReset.onclick = () => {
      P.species._prodFilter = { q: '', disp: 'all', pen: '', from: '', to: '' };
      const f = P.species._prodFilter;
      [['data-prod-q', 'q'], ['data-prod-disp', 'disp'], ['data-prod-pen', 'pen'],
       ['data-prod-from', 'from'], ['data-prod-to', 'to']].forEach(([attr, key]) => {
        const el = $(`[${attr}]`, root);
        if (el) el.value = f[key];
      });
      if (P.species._prodRedraw) P.species._prodRedraw();
    };
    const prodSet = $('[data-prod-settings]', root);
    if (prodSet) prodSet.onclick = () => openProdSettingsModal(prodSet.dataset.prodSettingsKey || '');
    const prodPrint = $('[data-prod-print]', root);
    if (prodPrint) prodPrint.onclick = () => {
      const list = (P.species._prodAll || []).filter(p => {
        const f = P.species._prodFilter || {};
        if (f.disp && f.disp !== 'all' && String(p.disposition || 'sold') !== f.disp) return false;
        if (f.pen && String(p.pen_id == null ? '' : p.pen_id) !== String(f.pen)) return false;
        const day = String(p.log_date || '');
        if (f.from && day < f.from) return false;
        if (f.to && day > f.to) return false;
        const q = String(f.q || '').trim().toLowerCase();
        if (q) {
          const mLbl = P.species._prodMetricLabel ? P.species._prodMetricLabel(p.metric_type) : p.metric_type;
          const hay = [p.notes, p.quality_notes, p.lot_or_batch, p.metric_type, mLbl].join(' ').toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      GT.printTable(
        t('Suivi de la production'),
        t('Relevés de production'),
        [t('Date'), t('Lot / Client'), t('Destination'), t('Quantité'), t('Unité'), t('Prix unitaire (DA)'), t('Recette (DA)')],
        list.map(p => [p.log_date, p.lot_or_batch || '—', t(p.disposition === 'stored' ? 'Stocké' : p.disposition === 'used' ? 'Usage interne' : 'Vendu'),
          p.quantity, p.unit || 'kg', p.unit_price || '—', p.revenue_amount || 0]),
      );
    };
    const addTask = $('[data-add-task]', root); if (addTask) addTask.onclick = () => openTaskModal(null);
    const addCustomLog = $('[data-add-custom-log]', root); if (addCustomLog) addCustomLog.onclick = () => openCustomLogModal(null);

    const handleSettingsField = (e) => {
      const charEl = e.target.closest('[data-sp-char]');
      if (charEl && P.species._characteristicsDraft) {
        const key = charEl.dataset.spChar;
        if (charEl.type === 'checkbox') P.species._characteristicsDraft[key] = !!charEl.checked;
        else P.species._characteristicsDraft[key] = charEl.value;
        return;
      }
      const charMonth = e.target.closest('[data-sp-char-month]');
      if (charMonth && P.species._characteristicsDraft) {
        const [key, monthStr] = charMonth.dataset.spCharMonth.split(':');
        const month = Number(monthStr);
        const list = new Set((P.species._characteristicsDraft[key] || []).map(Number));
        if (charMonth.checked) list.add(month); else list.delete(month);
        P.species._characteristicsDraft[key] = Array.from(list).sort((a, b) => a - b);
        return;
      }
      const traitEl = e.target.closest('[data-sp-trait]');
      if (traitEl && P.species._characteristicsDraft) {
        const [idxStr, fld] = traitEl.dataset.spTrait.split(':');
        const item = (P.species._characteristicsDraft.traits || [])[Number(idxStr)];
        if (item) item[fld] = traitEl.value;
        return;
      }
      const ensureGroupsDraft = () => {
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        if (!Array.isArray(gc.enabled_dimensions)) gc.enabled_dimensions = [];
        if (!Array.isArray(gc.custom_dimensions)) gc.custom_dimensions = [];
        if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
        return gc;
      };
      const listModeEl = e.target.closest('[data-sp-list-mode]');
      if (listModeEl && P.species._listConfigDraft) {
        if (e.type !== 'change') return;
        const nextMode = listModeEl.value === 'number' ? 'number' : (listModeEl.value === 'groups' ? 'groups' : 'table');
        if (P.species._listConfigDraft.display_mode === nextMode && ss.list_config && ss.list_config.display_mode === nextMode) return;
        P.species._listConfigDraft.display_mode = nextMode;
        const gc = ensureGroupsDraft();
        if (nextMode === 'groups' && gc.grouping_mode === 'none') {
          gc.grouping_mode = gc.enabled_dimensions.length ? 'conditional' : 'unconditional';
          P.species._listConfigDraft.organization_enabled = true;
        }
        ss.list_config = Object.assign({}, P.species._listConfigDraft);
        ss.groups_config = cloneObj(gc);
        call('save_species_settings', sp.code, {
          list_config: Object.assign({}, P.species._listConfigDraft),
          groups_config: cloneObj(gc),
        })
          .then(() => { GT.toast(t('Mode d’affichage enregistré.')); GT.rerender(); })
          .catch(err => { GT.toast(err.message, { error: true }); });
        return;
      }
      const orgToggleEl = e.target.closest('[data-sp-org-enabled], [data-sp-poultry-org]');
      if (orgToggleEl && P.species._listConfigDraft) {
        if (e.type !== 'change') return;
        const nextOrg = !!orgToggleEl.checked;
        const curSavedOrg = ss.list_config && !!(ss.list_config.organization_enabled != null ? ss.list_config.organization_enabled : ss.list_config.poultry_organization);
        if (P.species._listConfigDraft.organization_enabled === nextOrg && curSavedOrg === nextOrg) return;
        P.species._listConfigDraft.organization_enabled = nextOrg;
        const gc = ensureGroupsDraft();
        if (nextOrg && gc.grouping_mode === 'none') {
          if (!gc.enabled_dimensions.length && groupsMeta.default_groups_config && Array.isArray(groupsMeta.default_groups_config.enabled_dimensions)) {
            gc.enabled_dimensions = groupsMeta.default_groups_config.enabled_dimensions.slice();
          }
          gc.grouping_mode = gc.enabled_dimensions.length ? 'conditional' : 'unconditional';
        } else if (!nextOrg) {
          gc.grouping_mode = 'none';
        }
        ss.list_config = Object.assign({}, P.species._listConfigDraft);
        ss.groups_config = cloneObj(gc);
        call('save_species_settings', sp.code, {
          list_config: Object.assign({}, P.species._listConfigDraft),
          groups_config: cloneObj(gc),
        })
          .then(() => { GT.toast(t(listLabels.org_toast || 'Option d’organisation enregistrée.')); GT.rerender(); })
          .catch(err => { GT.toast(err.message, { error: true }); });
        return;
      }
      const gcModeEl = e.target.closest('[data-gc-mode]');
      if (gcModeEl) {
        if (e.type !== 'change') return;
        const gc = ensureGroupsDraft();
        const nextGMode = ['none', 'unconditional', 'conditional'].includes(gcModeEl.value) ? gcModeEl.value : 'none';
        gc.grouping_mode = nextGMode;
        gc.scale_preset = '';
        if (nextGMode === 'conditional' && !gc.enabled_dimensions.length) {
          const defDims = (groupsMeta.default_groups_config && groupsMeta.default_groups_config.enabled_dimensions) || [];
          gc.enabled_dimensions = defDims.length ? defDims.slice() : ['housing', 'batch_cycle'];
        }
        if (P.species._listConfigDraft) {
          P.species._listConfigDraft.organization_enabled = nextGMode !== 'none';
          if (nextGMode !== 'none' && P.species._listConfigDraft.display_mode === 'number') {
            P.species._listConfigDraft.display_mode = 'groups';
          }
          ss.list_config = Object.assign({}, P.species._listConfigDraft);
        }
        ss.groups_config = cloneObj(gc);
        call('save_species_settings', sp.code, {
          list_config: P.species._listConfigDraft ? Object.assign({}, P.species._listConfigDraft) : undefined,
          groups_config: cloneObj(gc),
        })
          .then(() => { GT.toast(t('Mode de groupement enregistré.')); GT.rerender(); })
          .catch(err => { GT.toast(err.message, { error: true }); });
        return;
      }
      const gcDimEl = e.target.closest('[data-gc-dim]');
      if (gcDimEl) {
        if (e.type !== 'change') return;
        const gc = ensureGroupsDraft();
        const dk = gcDimEl.dataset.gcDim;
        const set = new Set(gc.enabled_dimensions);
        if (gcDimEl.checked) set.add(dk);
        else set.delete(dk);
        gc.enabled_dimensions = Array.from(set);
        gc.scale_preset = '';
        if (gcDimEl.checked && ['purpose', 'age_stage', 'sex'].includes(dk) && !Array.isArray(gc.dimension_options[dk])) {
          const fbOpts = dk === 'purpose'
            ? (listMeta.divisions && listMeta.divisions.purpose) || []
            : (dk === 'age_stage'
              ? (listMeta.divisions && listMeta.divisions.stage) || []
              : (listMeta.divisions && listMeta.divisions.sex) || []);
          gc.dimension_options[dk] = cloneObj(fbOpts);
        }
        ss.groups_config = cloneObj(gc);
        GT.rerender();
        return;
      }
      const optFrEl = e.target.closest('[data-gc-opt-fr]');
      if (optFrEl) {
        const [dk, idxStr] = optFrEl.dataset.gcOptFr.split(':');
        const gc = ensureGroupsDraft();
        const list = Array.isArray(gc.dimension_options[dk]) ? gc.dimension_options[dk] : [];
        const item = list[Number(idxStr)];
        if (item) {
          item.label_fr = optFrEl.value;
          if (!item.key && typeof PB.slugify === 'function') item.key = PB.slugify(optFrEl.value, 'opt');
        }
        return;
      }
      const optArEl = e.target.closest('[data-gc-opt-ar]');
      if (optArEl) {
        const [dk, idxStr] = optArEl.dataset.gcOptAr.split(':');
        const gc = ensureGroupsDraft();
        const list = Array.isArray(gc.dimension_options[dk]) ? gc.dimension_options[dk] : [];
        const item = list[Number(idxStr)];
        if (item) item.label_ar = optArEl.value;
        return;
      }
      const cdimFrEl = e.target.closest('[data-gc-cdim-fr]');
      if (cdimFrEl) {
        const gc = ensureGroupsDraft();
        const item = gc.custom_dimensions[Number(cdimFrEl.dataset.gcCdimFr)];
        if (item) {
          item.label_fr = cdimFrEl.value;
          if (!item.key && typeof PB.slugify === 'function') item.key = PB.slugify(cdimFrEl.value, 'crit');
        }
        return;
      }
      const cdimArEl = e.target.closest('[data-gc-cdim-ar]');
      if (cdimArEl) {
        const gc = ensureGroupsDraft();
        const item = gc.custom_dimensions[Number(cdimArEl.dataset.gcCdimAr)];
        if (item) item.label_ar = cdimArEl.value;
        return;
      }
      const cdimOptsEl = e.target.closest('[data-gc-cdim-opts]');
      if (cdimOptsEl) {
        const gc = ensureGroupsDraft();
        const item = gc.custom_dimensions[Number(cdimOptsEl.dataset.gcCdimOpts)];
        if (item) {
          item.options = String(cdimOptsEl.value || '')
            .split(',')
            .map(s => s.trim())
            .filter(Boolean)
            .map(lbl => ({
              key: typeof PB.slugify === 'function' ? PB.slugify(lbl, 'opt') : lbl.toLowerCase().replace(/[^a-z0-9_]+/g, '_'),
              label_fr: lbl,
              label_ar: lbl,
            }));
        }
        return;
      }
      const modEl = e.target.closest('[data-sp-module]');
      if (modEl && P.species._modulesDraft) {
        const mKey = modEl.dataset.spModule;
        const val = !!modEl.checked;
        P.species._modulesDraft[mKey] = val;
        if (mKey === 'groups') P.species._modulesDraft.habitats = val;
        return;
      }
      const ptCb = e.target.closest('[data-prod-type]');
      if (ptCb) {
        const key = ptCb.dataset.prodType;
        const cur = (P.species._enabledTypesDraft || []).filter(x => x !== key);
        if (ptCb.checked) cur.push(key);
        P.species._enabledTypesDraft = cur;
        return;
      }
      const mi = e.target.closest('[data-sp-menu]');
      if (mi && P.species._menuDraft) {
        const [idxStr, fld] = mi.dataset.spMenu.split(':');
        const item = P.species._menuDraft.base_items[Number(idxStr)];
        if (item) item[fld] = mi.value;
        return;
      }
      const miv = e.target.closest('[data-sp-menu-visible]');
      if (miv && P.species._menuDraft) {
        const item = P.species._menuDraft.base_items[Number(miv.dataset.spMenuVisible)];
        if (item) item.visible = !!miv.checked;
        return;
      }
      const pp = e.target.closest('[data-sp-prodpref]');
      if (pp && P.species._prodPrefsDraft) {
        const [key, fld] = pp.dataset.spProdpref.split(':');
        const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
        pref[fld] = pp.value;
        return;
      }
      const ppv = e.target.closest('[data-sp-prodpref-visible]');
      if (ppv && P.species._prodPrefsDraft) {
        const key = ppv.dataset.spProdprefVisible;
        const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
        pref.show_in_menu = !!ppv.checked;
        return;
      }
      const sc = e.target.closest('[data-sp-section]');
      if (sc && P.species._menuDraft) {
        const [idxStr, fld] = sc.dataset.spSection.split(':');
        const item = P.species._menuDraft.custom_sections[Number(idxStr)];
        if (item) item[fld] = sc.value;
        return;
      }
      const scv = e.target.closest('[data-sp-section-visible]');
      if (scv && P.species._menuDraft) {
        const item = P.species._menuDraft.custom_sections[Number(scv.dataset.spSectionVisible)];
        if (item) item.show_in_menu = !!scv.checked;
        return;
      }
      const cpv = e.target.closest('[data-custom-prod-visible]');
      if (cpv && P.species._customTypesDraft) {
        const item = P.species._customTypesDraft[Number(cpv.dataset.customProdVisible)];
        if (item) item.show_in_menu = !!cpv.checked;
        return;
      }
      const cp = e.target.closest('[data-custom-prod]');
      if (cp && P.species._customTypesDraft) {
        const [idxStr, fld] = cp.dataset.customProd.split(':');
        const item = P.species._customTypesDraft[Number(idxStr)];
        if (item) item[fld] = cp.value;
        return;
      }
      const stEl = e.target.closest('[data-sp-stage]');
      if (stEl && P.species._stagesDraft) {
        const [idxStr, fld] = stEl.dataset.spStage.split(':');
        const item = P.species._stagesDraft[Number(idxStr)];
        if (item) item[fld] = stEl.value;
      }
    };
    root.addEventListener('input', handleSettingsField);
    root.addEventListener('change', handleSettingsField);

    root.addEventListener('click', async (e) => {
      const ovDonutBtn = e.target.closest('[data-sp-ov-donut]');
      if (ovDonutBtn) {
        const mode = ovDonutBtn.dataset.spOvDonut;
        if (mode && mode !== P.species._ovDonutMode) {
          P.species._ovDonutMode = mode;
          GT.rerender();
        }
        return;
      }
      const ovTrendBtn = e.target.closest('[data-sp-ov-trend]');
      if (ovTrendBtn) {
        const mode = ovTrendBtn.dataset.spOvTrend;
        if (mode && mode !== P.species._ovTrendMode) {
          P.species._ovTrendMode = mode;
          GT.rerender();
        }
        return;
      }
      const spSetTab = e.target.closest('[data-sp-set-tab]');
      if (spSetTab) {
        P.species._settingsTab = spSetTab.dataset.spSetTab;
        GT.rerender();
        return;
      }
      const menuIconBtn = e.target.closest('[data-sp-menu-icon]');
      if (menuIconBtn && P.species._menuDraft) {
        const item = P.species._menuDraft.base_items[Number(menuIconBtn.dataset.spMenuIcon)];
        if (item) GT.openIconPickerModal('', item.icon || 'paw', (key) => { item.icon = key; GT.rerender(); });
        return;
      }
      const menuMove = e.target.closest('[data-sp-menu-move]');
      if (menuMove && P.species._menuDraft) {
        const [idxStr, dirStr] = menuMove.dataset.spMenuMove.split(':');
        const idx = Number(idxStr);
        const j = idx + Number(dirStr);
        const items = P.species._menuDraft.base_items;
        if (j >= 0 && j < items.length) {
          const a = items[idx], b = items[j];
          const oa = a.order == null ? idx * 10 : a.order;
          const ob = b.order == null ? j * 10 : b.order;
          a.order = ob; b.order = oa;
          items[idx] = b; items[j] = a;
          GT.rerender();
        }
        return;
      }
      const customProdIconBtn = e.target.closest('[data-sp-custom-prod-icon]');
      if (customProdIconBtn && P.species._customTypesDraft) {
        const item = P.species._customTypesDraft[Number(customProdIconBtn.dataset.spCustomProdIcon)];
        if (item) GT.openIconPickerModal('', item.icon || 'other', (key) => { item.icon = key; GT.rerender(); });
        return;
      }
      const prodPrefIconBtn = e.target.closest('[data-sp-prodpref-icon]');
      if (prodPrefIconBtn && P.species._prodPrefsDraft) {
        const key = prodPrefIconBtn.dataset.spProdprefIcon;
        const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
        GT.openIconPickerModal('', pref.icon || 'other', (iconKey) => { pref.icon = iconKey; GT.rerender(); });
        return;
      }
      const sectionIconBtn = e.target.closest('[data-sp-section-icon]');
      if (sectionIconBtn && P.species._menuDraft) {
        const section = P.species._menuDraft.custom_sections[Number(sectionIconBtn.dataset.spSectionIcon)];
        if (section) GT.openIconPickerModal('', section.icon || 'tag', (key) => { section.icon = key; GT.rerender(); });
        return;
      }
      if (e.target.closest('[data-sp-add-trait]')) {
        if (!P.species._characteristicsDraft) P.species._characteristicsDraft = { traits: [] };
        if (!Array.isArray(P.species._characteristicsDraft.traits)) P.species._characteristicsDraft.traits = [];
        P.species._characteristicsDraft.traits.push({ label_fr: '', label_ar: '', value: '' });
        GT.rerender();
        return;
      }
      const delTrait = e.target.closest('[data-sp-del-trait]');
      if (delTrait && P.species._characteristicsDraft) {
        const idx = Number(delTrait.dataset.spDelTrait);
        P.species._characteristicsDraft.traits = (P.species._characteristicsDraft.traits || []).filter((_, i) => i !== idx);
        GT.rerender();
        return;
      }
      if (e.target.closest('[data-sp-add-section]')) {
        if (!P.species._menuDraft) P.species._menuDraft = { base_items: [], custom_sections: [] };
        P.species._menuDraft.custom_sections.push({
          key: '', label_fr: '', label_ar: '', icon: 'tag', unit: '', template: 'log', show_in_menu: true,
        });
        GT.rerender();
        return;
      }
      const delSection = e.target.closest('[data-sp-del-section]');
      if (delSection && P.species._menuDraft) {
        const idx = Number(delSection.dataset.spDelSection);
        P.species._menuDraft.custom_sections = P.species._menuDraft.custom_sections.filter((_, i) => i !== idx);
        GT.rerender();
        return;
      }
      const editTask = e.target.closest('[data-edit-task]');
      if (editTask) {
        const row = (d.tasks || []).find(x => String(x.id) === editTask.dataset.editTask);
        if (row) openTaskModal(row);
        return;
      }
      const toggleTask = e.target.closest('[data-toggle-task]');
      if (toggleTask) {
        const done = toggleTask.dataset.taskDone === '1';
        try {
          await call('toggle_species_task', +toggleTask.dataset.toggleTask, !done);
          GT.toast(t(!done ? 'Tâche terminée.' : 'Tâche rouverte.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const delTask = e.target.closest('[data-del-task]');
      if (delTask) {
        if (!await GT.confirm(t('Supprimer cette tâche ?'), { danger: true })) return;
        try { await call('delete_species_task', +delTask.dataset.delTask); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const editCustomLog = e.target.closest('[data-edit-custom-log]');
      if (editCustomLog) {
        const row = (d.customLogs || []).find(x => String(x.id) === editCustomLog.dataset.editCustomLog);
        if (row) openCustomLogModal(row);
        return;
      }
      const delCustomLog = e.target.closest('[data-del-custom-log]');
      if (delCustomLog) {
        if (!await GT.confirm(t('Supprimer cette fiche ?'), { danger: true })) return;
        try { await call('delete_species_custom_log', +delCustomLog.dataset.delCustomLog); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      if (e.target.closest('[data-sp-add-custom-prod]')) {
        P.species._customTypesDraft = (P.species._customTypesDraft || []).concat({
          key: '', label_fr: '', label_ar: '', unit: 'kg', icon: 'other', show_in_menu: true,
        });
        GT.rerender();
        return;
      }
      const delCp = e.target.closest('[data-sp-del-custom-prod]');
      if (delCp) {
        const idx = Number(delCp.dataset.spDelCustomProd);
        P.species._customTypesDraft = (P.species._customTypesDraft || []).filter((_, i) => i !== idx);
        GT.rerender();
        return;
      }
      if (e.target.closest('[data-sp-add-stage]')) {
        P.species._stagesDraft = (P.species._stagesDraft || []).concat({
          stage_key: '', stage: '', age_range_days: '', vaccine_or_protocol: '', isolation_days: 7, withdrawal_days: 0, repeat_days: 0, notes: '',
        });
        GT.rerender();
        return;
      }
      const delSt = e.target.closest('[data-sp-del-stage]');
      if (delSt) {
        const idx = Number(delSt.dataset.spDelStage);
        P.species._stagesDraft = (P.species._stagesDraft || []).filter((_, i) => i !== idx);
        GT.rerender();
        return;
      }
      if (e.target.closest('[data-cow-add-rule]')) {
        const rr = ss.cow_phase_rules && ss.cow_phase_rules.rules && ss.cow_phase_rules.rules.phases;
        const maxKey = Math.max(4, ...Object.keys(rr || {}).map(x => Number(x) || 0), ...(P.species._cowAddedPhases || []).map(x => Number(x) || 0));
        const nextKey = String(maxKey + 1);
        P.species._cowAddedPhases = (P.species._cowAddedPhases || []).concat(nextKey);
        P.species._cowDrafts[nextKey] = { pdin_ufl: [62, 130], ufl_per_kg_dm: 0.4, concentrate_pct: 20, hay_pct: 60 };
        GT.rerender();
        return;
      }
      const delCowRule = e.target.closest('[data-cow-rule-del]');
      if (delCowRule) {
        const k = delCowRule.dataset.cowRuleDel;
        P.species._cowDeletedKeys = (P.species._cowDeletedKeys || []).concat(k);
        P.species._cowAddedPhases = (P.species._cowAddedPhases || []).filter(x => x !== k);
        delete P.species._cowDrafts[k];
        GT.rerender();
        return;
      }
      const gcPresetBtn = e.target.closest('[data-gc-preset]');
      if (gcPresetBtn) {
        const pKey = gcPresetBtn.dataset.gcPreset;
        const preset = (groupsMeta.scale_presets || []).find(pr => pr.key === pKey);
        if (preset) {
          if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
          const gc = P.species._groupsConfigDraft;
          gc.grouping_mode = preset.grouping_mode || 'none';
          gc.enabled_dimensions = Array.isArray(preset.enabled_dimensions) ? preset.enabled_dimensions.slice() : [];
          gc.scale_preset = preset.key;
          if (!P.species._listConfigDraft) P.species._listConfigDraft = resolveListConfig(ss.list_config, listMeta);
          P.species._listConfigDraft.display_mode = preset.display_mode || (gc.grouping_mode === 'none' ? 'number' : 'groups');
          P.species._listConfigDraft.organization_enabled = gc.grouping_mode !== 'none';
          ss.list_config = Object.assign({}, P.species._listConfigDraft);
          ss.groups_config = cloneObj(gc);
          call('save_species_settings', sp.code, {
            list_config: Object.assign({}, P.species._listConfigDraft),
            groups_config: cloneObj(gc),
          })
            .then(() => { GT.toast(t('Profil de groupes appliqué.')); GT.rerender(); })
            .catch(err => { GT.toast(err.message, { error: true }); });
        }
        return;
      }
      const gcAddOptBtn = e.target.closest('[data-gc-add-opt]');
      if (gcAddOptBtn) {
        const dk = gcAddOptBtn.dataset.gcAddOpt;
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
        if (!Array.isArray(gc.dimension_options[dk])) {
          const fbOpts = dk === 'purpose'
            ? (listMeta.divisions && listMeta.divisions.purpose) || []
            : (dk === 'age_stage'
              ? (listMeta.divisions && listMeta.divisions.stage) || []
              : (listMeta.divisions && listMeta.divisions.sex) || []);
          gc.dimension_options[dk] = cloneObj(fbOpts);
        }
        const idx = gc.dimension_options[dk].length + 1;
        gc.dimension_options[dk].push({ key: `opt_${idx}`, label_fr: '', label_ar: '' });
        GT.rerender();
        return;
      }
      const gcDelOptBtn = e.target.closest('[data-gc-del-opt]');
      if (gcDelOptBtn) {
        const [dk, idxStr] = gcDelOptBtn.dataset.gcDelOpt.split(':');
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
        if (!Array.isArray(gc.dimension_options[dk])) {
          const fbOpts = dk === 'purpose'
            ? (listMeta.divisions && listMeta.divisions.purpose) || []
            : (dk === 'age_stage'
              ? (listMeta.divisions && listMeta.divisions.stage) || []
              : (listMeta.divisions && listMeta.divisions.sex) || []);
          gc.dimension_options[dk] = cloneObj(fbOpts);
        }
        const delIdx = Number(idxStr);
        gc.dimension_options[dk] = gc.dimension_options[dk].filter((_, i) => i !== delIdx);
        GT.rerender();
        return;
      }
      if (e.target.closest('[data-gc-add-cdim]')) {
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        if (!Array.isArray(gc.custom_dimensions)) gc.custom_dimensions = [];
        if (!Array.isArray(gc.enabled_dimensions)) gc.enabled_dimensions = [];
        if (!gc.enabled_dimensions.includes('custom')) gc.enabled_dimensions.push('custom');
        gc.custom_dimensions.push({ key: `crit_${gc.custom_dimensions.length + 1}`, label_fr: '', label_ar: '', options: [] });
        GT.rerender();
        return;
      }
      const gcDelCdimBtn = e.target.closest('[data-gc-del-cdim]');
      if (gcDelCdimBtn) {
        const delIdx = Number(gcDelCdimBtn.dataset.gcDelCdim);
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        gc.custom_dimensions = (gc.custom_dimensions || []).filter((_, i) => i !== delIdx);
        GT.rerender();
        return;
      }
      const saveSpBtn = e.target.closest('[data-sp-save-settings]');
      if (saveSpBtn) {
        await GT.withSaving(saveSpBtn, async () => {
          const payload = collectSpeciesSettingsPayload();
          await call('save_species_settings', sp.code, payload);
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
          GT.toast(t('Paramètres de l’animal enregistrés.'));
          if (GT.refreshMeta) await GT.refreshMeta();
          GT.refresh();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
        return;
      }
      const resetSpBtn = e.target.closest('[data-sp-reset-settings]');
      if (resetSpBtn) {
        if (!await GT.confirm(t('Rétablir les paramètres par défaut pour cette espèce ?'), { danger: true })) return;
        await GT.withSaving(resetSpBtn, async () => {
          await call('reset_species_settings', sp.code);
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
          GT.toast(t('Paramètres de l’animal réinitialisés.'));
          if (GT.refreshMeta) await GT.refreshMeta();
          GT.refresh();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
        return;
      }
      const feedLinkBtn = e.target.closest('[data-feed-from-link]');
      if (feedLinkBtn) {
        openNutritionModal(feedLinkBtn.dataset.feedFromLink);
        return;
      }
      const unlinkBtn = e.target.closest('[data-unlink-wh-feed]');
      if (unlinkBtn) {
        if (!await GT.confirm(t('Délier cet aliment de l’espèce (sans supprimer le stock de l’entrepôt) ?'), { danger: true })) return;
        try { await call('unlink_species_feed', sp.code, +unlinkBtn.dataset.unlinkWhFeed); GT.toast(t('Aliment délié.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const hcDeltaBtn = e.target.closest('[data-hc-delta]');
      if (hcDeltaBtn) {
        const deltaVal = Number(hcDeltaBtn.dataset.hcDelta);
        try {
          await call('set_species_headcount', sp.code, null, deltaVal);
          GT.toast(t('Effectif mis à jour.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      if (e.target.closest('[data-hc-apply]')) {
        const inp = $('[data-hc-input]', root);
        const rawVal = inp ? inp.value : '';
        const parsed = Number(rawVal);
        if (rawVal === '' || Number.isNaN(parsed) || parsed < 0) {
          GT.toast(t('Saisissez un effectif valide (0 ou plus).'), { error: true });
          return;
        }
        try {
          await call('set_species_headcount', sp.code, Math.round(parsed), null);
          GT.toast(t('Effectif mis à jour.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const toggleStatusBtn = e.target.closest('[data-toggle-animal-status]');
      if (toggleStatusBtn) {
        const rid = +toggleStatusBtn.dataset.toggleAnimalStatus;
        const nextSt = toggleStatusBtn.dataset.nextStatus || 'closed';
        try {
          await call('set_species_animal_status', rid, nextSt);
          GT.toast(t(nextSt === 'closed' ? 'Lot clôturé.' : 'Lot réouvert.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const insemBtn = e.target.closest('[data-species-inseminations]');
      if (insemBtn) {
        if (typeof GT.openInseminationsModal === 'function') {
          GT.openInseminationsModal(sp.code, +insemBtn.dataset.speciesInseminations);
        }
        return;
      }
      const ea = e.target.closest('[data-edit-animal]');
      if (ea) {
        const row = d.animals.find(x => String(x.id) === ea.dataset.editAnimal);
        if (row) openAnimalModal(row);
        return;
      }
      const da = e.target.closest('[data-del-animal]');
      if (da) {
        if (!await GT.confirm(t('Supprimer ce sujet / lot ?'), { danger: true, ok: t('Supprimer') })) return;
        try { await call('delete_species_animal', +da.dataset.delAnimal); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const eh = e.target.closest('[data-edit-habitat]');
      if (eh) {
        const row = habitats.find(x => String(x.id) === eh.dataset.editHabitat);
        if (row) openHabitatModal(row);
        return;
      }
      const dh = e.target.closest('[data-del-habitat]');
      if (dh) {
        if (!await GT.confirm(t('Supprimer cet habitat ?'), { danger: true, ok: t('Supprimer') })) return;
        try { await call('delete_habitat', +dh.dataset.delHabitat); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const dn = e.target.closest('[data-del-nutrition]');
      if (dn) {
        if (!await GT.confirm(t('Supprimer cette entrée alimentaire ?'), { danger: true })) return;
        try { await call('delete_species_nutrition', +dn.dataset.delNutrition); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const dhl = e.target.closest('[data-del-health]');
      if (dhl) {
        if (!await GT.confirm(t('Supprimer cette intervention sanitaire ?'), { danger: true })) return;
        try { await call('delete_species_health', +dhl.dataset.delHealth); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const editPr = e.target.closest('[data-edit-production]');
      if (editPr) {
        const row = (P.species._prodAll || []).find(x => String(x.id) === editPr.dataset.editProduction);
        openProductionModal(d.subKey || '', row || null);
        return;
      }
      const expWh = e.target.closest('[data-export-prod-wh]');
      if (expWh) {
        try {
          await call('export_species_production_to_warehouse', +expWh.dataset.exportProdWh);
          GT.toast(t('Produit envoyé à l’entrepôt.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const dp = e.target.closest('[data-del-production]');
      if (dp) {
        if (!await GT.confirm(t('Supprimer ce relevé de production ?'), { danger: true })) return;
        try { await call('delete_species_production', +dp.dataset.delProduction); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      if (e.target.closest('[data-sp-apply-template]')) {
        const tplEl = $('[data-sp-template-select]', root);
        const cloneEl = $('[data-sp-clone-select]', root);
        const modeEl = $('[data-sp-template-mode]', root);
        const templateKey = tplEl ? tplEl.value : '';
        const sourceCode = cloneEl ? cloneEl.value : '';
        const mode = modeEl ? modeEl.value : 'replace';
        if (!templateKey && !sourceCode) {
          GT.toast(t('Sélectionnez un modèle ou une espèce à cloner.'), { error: true });
          return;
        }
        try {
          await call('apply_species_template', sp.code, templateKey, mode, sourceCode);
          P.species._customTypesDraft = null;
          P.species._stagesDraft = null;
          P.species._menuDraft = null;
          P.species._prodPrefsDraft = null;
          P.species._enabledTypesDraft = null;
          P.species._characteristicsDraft = null;
          P.species._modulesDraft = null;
          P.species._listConfigDraft = null;
          P.species._groupsConfigDraft = null;
          GT.toast(t('Modèle appliqué.'));
          if (GT.refreshMeta) await GT.refreshMeta();
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      if (e.target.closest('[data-sp-sync-stage-tasks]')) {
        try {
          const res = await call('sync_stage_health_tasks', sp.code);
          if (res && (res.updated || res.cleaned)) {
            GT.toast(t('{c} créée(s), {u} mise(s) à jour, {n} nettoyée(s).', { c: res.created || 0, u: res.updated || 0, n: res.cleaned || 0 }));
          } else {
            GT.toast(t('{n} tâche(s) générée(s).', { n: (res && res.created) || 0 }));
          }
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      if (e.target.closest('[data-add-group]')) {
        if (BL.openGroupModal) BL.openGroupModal(d, null);
        return;
      }
      const editGrp = e.target.closest('[data-edit-group]');
      if (editGrp) {
        const grps = (d.groupsEval && d.groupsEval.groups) || (d.groups_summary && d.groups_summary.groups) || [];
        const grp = grps.find(x => String(x.id) === editGrp.dataset.editGroup);
        if (grp && BL.openGroupModal) BL.openGroupModal(d, grp);
        return;
      }
      const delGrp = e.target.closest('[data-del-group]');
      if (delGrp) {
        if (!await GT.confirm(t('Supprimer ce groupe ?'), { danger: true })) return;
        try { await call('delete_animal_group', sp.code, +delGrp.dataset.delGroup); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      if (e.target.closest('[data-eval-groups]')) {
        try {
          await call('evaluate_animal_groups', sp.code, true);
          GT.toast(t('Groupes réévalués.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return;
      }
      const moreRest = e.target.closest('[data-more-resting]');
      if (moreRest) {
        const hid = moreRest.dataset.moreResting;
        const hab = (d.habitats || []).find(x => String(x.id) === String(hid));
        const list = (d.animals || []).filter(a => a.status === 'active' && String(a.pen_id) === String(hid));
        const title = hab ? `${hab.code}${hab.name ? ' — ' + hab.name : ''}` : t('Lieux de repos');
        GT.openListModal(title, html`<div class="tag-row">${list.map(a => a.is_legacy_cattle && a.legacy_kind && a.legacy_id
          ? html`<a class="tag sm p-open" href="#/animal/${a.legacy_kind}/${a.legacy_id}">${a.tag_or_batch}</a>`
          : html`<span class="tag sm p-open">${a.tag_or_batch}${Number(a.count || 1) > 1 ? ` ×${a.count}` : ''}</span>`)}</div>`.s, true);
        return;
      }
      if (e.target.closest('[data-add-weight]')) {
        if (BL.openWeightModal) BL.openWeightModal(d, null);
        return;
      }
      const editW = e.target.closest('[data-edit-weight]');
      if (editW) {
        const weightsList = (d.growthSummary && d.growthSummary.weights) || [];
        const wRow = weightsList.find(x => String(x.id) === editW.dataset.editWeight);
        if (wRow && BL.openWeightModal) BL.openWeightModal(d, wRow);
        return;
      }
      const delW = e.target.closest('[data-del-weight]');
      if (delW) {
        if (!await GT.confirm(t('Supprimer cette pesée ?'), { danger: true })) return;
        try {
          await call('delete_species_weight', sp.code, +delW.dataset.delWeight);
          GT.toast(t('Pesée supprimée.'));
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
      }
    });

    const hcInputEl = $('[data-hc-input]', root);
    if (hcInputEl) {
      hcInputEl.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          const applyBtn = $('[data-hc-apply]', root);
          if (applyBtn) applyBtn.click();
        }
      });
    }

    const genSel = $('[data-gen-animal-select]', root);
    if (genSel) {
      genSel.addEventListener('change', () => {
        const val = genSel.value;
        location.hash = val ? `#/species/${sp.code}/genealogy/${val}` : `#/species/${sp.code}/genealogy`;
      });
    }

    const growthSel = $('[data-growth-animal-select]', root);
    if (growthSel) {
      growthSel.addEventListener('change', () => {
        P.species._growthAnimalId = growthSel.value || '';
        GT.rerender();
      });
    }

    if (GT.addons && typeof GT.addons.mountSlot === 'function') {
      const slotCtx = { species: sp, species_settings: ss, tab: d.activeTab, subKey: d.subKey, data: d };
      GT.addons.mountSlot('species', $('#gt-addons-species-slot', root), slotCtx);
      GT.addons.mountSlot('species_overview', $('#gt-addons-species-overview-slot', root), slotCtx);
      GT.addons.mountSlot('species_tab', $('#gt-addons-species-tab-slot', root), slotCtx);
    }
  };
})();
