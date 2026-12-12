/* Sections/Animals/_shared/frontend/bind/filters_tabs.js — Filtres liste, partitions de groupes & suivi production. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  Shared.BindFilters = {
    bindFiltersAndProduction(ctx) {
      const { root, d, BL, GT, t, $, $$, P, openProdSettingsModal, openTaskModal, openCustomLogModal } = ctx;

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
    },
  };
})();
