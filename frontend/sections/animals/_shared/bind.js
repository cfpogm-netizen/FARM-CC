/* Sections/Animals/_shared/frontend/bind.js — Orchestrateur des événements d'une espèce animale.
 * Sous-modules : bind/filters_tabs.js (filtres/groupes/production) & bind/settings_handlers.js (paramètres). */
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
      resolveListConfig,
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

    $$('[data-add-animal]', root).forEach(b => { b.onclick = () => openAnimalModal(null); });
    $$('[data-add-habitat]', root).forEach(b => { b.onclick = () => openHabitatModal(null); });
    const addNut = $('[data-add-nutrition]', root); if (addNut) addNut.onclick = () => openNutritionModal(null);
    const linkFeedBtn = $('[data-link-wh-feed]', root); if (linkFeedBtn) linkFeedBtn.onclick = openLinkFeedModal;
    const addHl = $('[data-add-health]', root); if (addHl) addHl.onclick = openHealthModal;
    const addPr = $('[data-add-production]', root); if (addPr) addPr.onclick = () => openProductionModal(addPr.dataset.prodKey || '');

    Shared.BindFilters.bindFiltersAndProduction({
      root, d, BL, GT, t, $, $$, P,
      openProdSettingsModal,
      openTaskModal,
      openCustomLogModal,
    });

    const settingsCtx = {
      root, sp, isCows, ss, listMeta, groupsMeta, listLabels,
      GT, PB, html, t, $, $$, P, call,
      resolveGroupsConfig, resolveListConfig, cloneObj,
    };
    const handleSettingsField = Shared.BindSettings.createSettingsFieldHandler(settingsCtx);
    const handleSettingsClick = Shared.BindSettings.createSettingsClickHandler(settingsCtx);

    root.addEventListener('input', handleSettingsField);
    root.addEventListener('change', handleSettingsField);

    root.addEventListener('click', async (e) => {
      if (await handleSettingsClick(e)) return;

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
