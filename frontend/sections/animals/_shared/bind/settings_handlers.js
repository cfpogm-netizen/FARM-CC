/* Sections/Animals/_shared/frontend/bind/settings_handlers.js — Brouillons & sauvegarde des paramètres d'espèce. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  function collectSpeciesSettingsPayload(ctx) {
    const { root, isCows, ss, $, $$, P, cloneObj } = ctx;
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
  }

  function clearDrafts(P) {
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

  function createSettingsFieldHandler(ctx) {
    const {
      sp, ss, listMeta, groupsMeta, listLabels,
      GT, PB, t, P, call,
      resolveGroupsConfig, cloneObj,
    } = ctx;

    const ensureGroupsDraft = () => {
      if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
      const gc = P.species._groupsConfigDraft;
      if (!Array.isArray(gc.enabled_dimensions)) gc.enabled_dimensions = [];
      if (!Array.isArray(gc.custom_dimensions)) gc.custom_dimensions = [];
      if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
      return gc;
    };

    return (e) => {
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
  }

  function createSettingsClickHandler(ctx) {
    const {
      root, sp, ss, listMeta, groupsMeta,
      GT, t, $, P, call,
      resolveGroupsConfig, resolveListConfig, cloneObj,
    } = ctx;

    return async (e) => {
      const ovDonutBtn = e.target.closest('[data-sp-ov-donut]');
      if (ovDonutBtn) {
        const mode = ovDonutBtn.dataset.spOvDonut;
        if (mode && mode !== P.species._ovDonutMode) {
          P.species._ovDonutMode = mode;
          GT.rerender();
        }
        return true;
      }
      const ovTrendBtn = e.target.closest('[data-sp-ov-trend]');
      if (ovTrendBtn) {
        const mode = ovTrendBtn.dataset.spOvTrend;
        if (mode && mode !== P.species._ovTrendMode) {
          P.species._ovTrendMode = mode;
          GT.rerender();
        }
        return true;
      }
      const spSetTab = e.target.closest('[data-sp-set-tab]');
      if (spSetTab) {
        P.species._settingsTab = spSetTab.dataset.spSetTab;
        GT.rerender();
        return true;
      }
      const menuIconBtn = e.target.closest('[data-sp-menu-icon]');
      if (menuIconBtn && P.species._menuDraft) {
        const item = P.species._menuDraft.base_items[Number(menuIconBtn.dataset.spMenuIcon)];
        if (item) GT.openIconPickerModal('', item.icon || 'paw', (key) => { item.icon = key; GT.rerender(); });
        return true;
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
        return true;
      }
      const customProdIconBtn = e.target.closest('[data-sp-custom-prod-icon]');
      if (customProdIconBtn && P.species._customTypesDraft) {
        const item = P.species._customTypesDraft[Number(customProdIconBtn.dataset.spCustomProdIcon)];
        if (item) GT.openIconPickerModal('', item.icon || 'other', (key) => { item.icon = key; GT.rerender(); });
        return true;
      }
      const prodPrefIconBtn = e.target.closest('[data-sp-prodpref-icon]');
      if (prodPrefIconBtn && P.species._prodPrefsDraft) {
        const key = prodPrefIconBtn.dataset.spProdprefIcon;
        const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
        GT.openIconPickerModal('', pref.icon || 'other', (iconKey) => { pref.icon = iconKey; GT.rerender(); });
        return true;
      }
      const sectionIconBtn = e.target.closest('[data-sp-section-icon]');
      if (sectionIconBtn && P.species._menuDraft) {
        const section = P.species._menuDraft.custom_sections[Number(sectionIconBtn.dataset.spSectionIcon)];
        if (section) GT.openIconPickerModal('', section.icon || 'tag', (key) => { section.icon = key; GT.rerender(); });
        return true;
      }
      if (e.target.closest('[data-sp-add-trait]')) {
        if (!P.species._characteristicsDraft) P.species._characteristicsDraft = { traits: [] };
        if (!Array.isArray(P.species._characteristicsDraft.traits)) P.species._characteristicsDraft.traits = [];
        P.species._characteristicsDraft.traits.push({ label_fr: '', label_ar: '', value: '' });
        GT.rerender();
        return true;
      }
      const delTrait = e.target.closest('[data-sp-del-trait]');
      if (delTrait && P.species._characteristicsDraft) {
        const idx = Number(delTrait.dataset.spDelTrait);
        P.species._characteristicsDraft.traits = (P.species._characteristicsDraft.traits || []).filter((_, i) => i !== idx);
        GT.rerender();
        return true;
      }
      if (e.target.closest('[data-sp-add-section]')) {
        if (!P.species._menuDraft) P.species._menuDraft = { base_items: [], custom_sections: [] };
        P.species._menuDraft.custom_sections.push({
          key: '', label_fr: '', label_ar: '', icon: 'tag', unit: '', template: 'log', show_in_menu: true,
        });
        GT.rerender();
        return true;
      }
      const delSection = e.target.closest('[data-sp-del-section]');
      if (delSection && P.species._menuDraft) {
        const idx = Number(delSection.dataset.spDelSection);
        P.species._menuDraft.custom_sections = P.species._menuDraft.custom_sections.filter((_, i) => i !== idx);
        GT.rerender();
        return true;
      }
      if (e.target.closest('[data-sp-add-custom-prod]')) {
        P.species._customTypesDraft = (P.species._customTypesDraft || []).concat({
          key: '', label_fr: '', label_ar: '', unit: 'kg', icon: 'other', show_in_menu: true,
        });
        GT.rerender();
        return true;
      }
      const delCp = e.target.closest('[data-sp-del-custom-prod]');
      if (delCp) {
        const idx = Number(delCp.dataset.spDelCustomProd);
        P.species._customTypesDraft = (P.species._customTypesDraft || []).filter((_, i) => i !== idx);
        GT.rerender();
        return true;
      }
      if (e.target.closest('[data-sp-add-stage]')) {
        P.species._stagesDraft = (P.species._stagesDraft || []).concat({
          stage_key: '', stage: '', age_range_days: '', vaccine_or_protocol: '', isolation_days: 7, withdrawal_days: 0, repeat_days: 0, notes: '',
        });
        GT.rerender();
        return true;
      }
      const delSt = e.target.closest('[data-sp-del-stage]');
      if (delSt) {
        const idx = Number(delSt.dataset.spDelStage);
        P.species._stagesDraft = (P.species._stagesDraft || []).filter((_, i) => i !== idx);
        GT.rerender();
        return true;
      }
      if (e.target.closest('[data-cow-add-rule]')) {
        const rr = ss.cow_phase_rules && ss.cow_phase_rules.rules && ss.cow_phase_rules.rules.phases;
        const maxKey = Math.max(4, ...Object.keys(rr || {}).map(x => Number(x) || 0), ...(P.species._cowAddedPhases || []).map(x => Number(x) || 0));
        const nextKey = String(maxKey + 1);
        P.species._cowAddedPhases = (P.species._cowAddedPhases || []).concat(nextKey);
        P.species._cowDrafts[nextKey] = { pdin_ufl: [62, 130], ufl_per_kg_dm: 0.4, concentrate_pct: 20, hay_pct: 60 };
        GT.rerender();
        return true;
      }
      const delCowRule = e.target.closest('[data-cow-rule-del]');
      if (delCowRule) {
        const k = delCowRule.dataset.cowRuleDel;
        P.species._cowDeletedKeys = (P.species._cowDeletedKeys || []).concat(k);
        P.species._cowAddedPhases = (P.species._cowAddedPhases || []).filter(x => x !== k);
        delete P.species._cowDrafts[k];
        GT.rerender();
        return true;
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
        return true;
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
        return true;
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
        return true;
      }
      if (e.target.closest('[data-gc-add-cdim]')) {
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        if (!Array.isArray(gc.custom_dimensions)) gc.custom_dimensions = [];
        if (!Array.isArray(gc.enabled_dimensions)) gc.enabled_dimensions = [];
        if (!gc.enabled_dimensions.includes('custom')) gc.enabled_dimensions.push('custom');
        gc.custom_dimensions.push({ key: `crit_${gc.custom_dimensions.length + 1}`, label_fr: '', label_ar: '', options: [] });
        GT.rerender();
        return true;
      }
      const gcDelCdimBtn = e.target.closest('[data-gc-del-cdim]');
      if (gcDelCdimBtn) {
        const delIdx = Number(gcDelCdimBtn.dataset.gcDelCdim);
        if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
        const gc = P.species._groupsConfigDraft;
        gc.custom_dimensions = (gc.custom_dimensions || []).filter((_, i) => i !== delIdx);
        GT.rerender();
        return true;
      }
      const saveSpBtn = e.target.closest('[data-sp-save-settings]');
      if (saveSpBtn) {
        await GT.withSaving(saveSpBtn, async () => {
          const payload = collectSpeciesSettingsPayload(ctx);
          await call('save_species_settings', sp.code, payload);
          clearDrafts(P);
          GT.toast(t('Paramètres de l’animal enregistrés.'));
          if (GT.refreshMeta) await GT.refreshMeta();
          GT.refresh();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
        return true;
      }
      const resetSpBtn = e.target.closest('[data-sp-reset-settings]');
      if (resetSpBtn) {
        if (!await GT.confirm(t('Rétablir les paramètres par défaut pour cette espèce ?'), { danger: true })) return true;
        await GT.withSaving(resetSpBtn, async () => {
          await call('reset_species_settings', sp.code);
          clearDrafts(P);
          GT.toast(t('Paramètres de l’animal réinitialisés.'));
          if (GT.refreshMeta) await GT.refreshMeta();
          GT.refresh();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
        return true;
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
          return true;
        }
        try {
          await call('apply_species_template', sp.code, templateKey, mode, sourceCode);
          clearDrafts(P);
          GT.toast(t('Modèle appliqué.'));
          if (GT.refreshMeta) await GT.refreshMeta();
          GT.refresh();
        } catch (err) { GT.toast(err.message, { error: true }); }
        return true;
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
        return true;
      }
      return false;
    };
  }

  Shared.BindSettings = {
    collectSpeciesSettingsPayload,
    createSettingsFieldHandler,
    createSettingsClickHandler,
  };
})();
