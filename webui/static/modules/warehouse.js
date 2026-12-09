/* Module entrepôt & stocks (#/warehouse) — extrait de farm_modules.js (comportement inchangé). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que farm_modules.js
  const { GT, html, raw, t, fmt, icon, $, P, call, WAREHOUSE_CATEGORIES } = FMC;

  P.warehouse = {
    title: () => t('Entrepôt & Stocks'),
    _cat: 'all',
    _lowOnly: false,
    _search: '',
    _sec: 'inventory',
    async load() {
      const cat = P.warehouse._cat === 'all' ? '' : P.warehouse._cat;
      const [wh, forage] = await Promise.all([
        call('warehouse_overview', cat, !!P.warehouse._lowOnly, P.warehouse._search || ''),
        call('warehouse_forage_overview'),
      ]);
      return { ...wh, forage };
    },
    view(d) {
      const s = d.summary || {};
      const items = d.items || [];
      const movs = d.movements || [];
      const sec = P.warehouse._sec === 'suppliers' ? 'suppliers' : 'inventory';
      const forage = d.forage || { plots: [], suppliers: [], supply_lines: [], feeds: [] };
      const sups = forage.suppliers || [];
      const lines = forage.supply_lines || [];
      const feeds = forage.feeds || [];
      const feedName = idx => {
        const f = feeds.find(x => x.idx === idx);
        return f ? t(f.name_fr || f.name || ('Aliment ' + idx)) : 'Aliment ' + idx;
      };
      const DUE_STATE = { paid: ['Réglé', 'green'], overdue: ['En retard', 'red'], due: ['Échéance', 'warn'], open: ['À venir', ''] };
      const totalBalance = lines.reduce((acc, l) => acc + Math.max(0, Number(l.balance || 0)), 0);
      const overdueCount = lines.filter(l => l.due_state === 'overdue').length;

      const inventoryPane = html`
        ${s.low_stock_count > 0 ? html`<div class="alert-band" role="alert">${icon('warn')}<div>
          <b>${t('{n} article(s) en alerte stock bas', { n: s.low_stock_count })}</b>
          <div class="muted">${(d.low_stock || items.filter(i => i.is_low)).map(i => `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit})`).join(' · ')}</div>
        </div></div>` : ''}
        <dl class="kpi-strip three">
          <div><dt>${t('Articles en stock')}</dt><dd>${fmt.int(s.total_items || 0)}</dd></div>
          <div><dt>${t('Alertes stock bas')}</dt><dd style="color:${s.low_stock_count ? 'var(--red)' : 'inherit'}">${fmt.int(s.low_stock_count || 0)}</dd></div>
          <div><dt>${t('Valeur totale du stock')}</dt><dd>${fmt.int(s.total_value || 0)}<small>${t('DA')}</small></dd></div>
        </dl>
        <div class="toolbar">
          <div class="tabs grow" role="tablist">
            ${WAREHOUSE_CATEGORIES.map(([k, lbl]) => html`<button type="button" role="tab" aria-selected="${P.warehouse._cat === k ? 'true' : 'false'}" data-wh-cat="${k}">${t(lbl)}</button>`)}
          </div>
          <input type="search" id="wh-search" class="field-in" style="max-width:220px" value="${P.warehouse._search || ''}" placeholder="${t('Rechercher...')}">
          <label class="switch-line"><input type="checkbox" id="wh-low-only" ${P.warehouse._lowOnly ? raw('checked') : ''}><span>${t('Stock bas uniquement')}</span></label>
        </div>
        ${GT.section(t('Inventaire'), html`<div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Article')}</th><th>${t('N° de lot')}</th><th>${t('Catégorie')}</th><th>${t('Emplacement')}</th><th>${t('Date d’expiration')}</th><th class="n">${t('Quantité')}</th><th class="n">${t('Seuil min')}</th><th class="n">${t('Coût unit. (DA)')}</th><th></th></tr></thead>
          <tbody>
            ${items.length ? items.map(it => html`<tr class="static">
              <td><b>${it.name}</b>${it.is_low ? html` <span class="pill red">${t('Stock bas')}</span>` : ''}</td>
              <td><code>${it.batch_id || '—'}</code></td>
              <td>${t(Object.fromEntries(WAREHOUSE_CATEGORIES)[it.category] || it.category)}</td>
              <td>${it.location || '—'}</td>
              <td>${it.expiry_date ? fmt.date(it.expiry_date) : (it.harvest_date ? fmt.date(it.harvest_date) : '—')}</td>
              <td class="n"><b>${fmt.num(it.quantity, 1)}</b> ${it.unit}</td>
              <td class="n">${fmt.num(it.min_stock_threshold, 1)}</td>
              <td class="n">${fmt.num(it.unit_cost, 2)}</td>
              <td class="n"><div class="row-actions">
                <button type="button" class="btn small" data-adj-item="${it.id}">± ${t('Stock')}</button>
                <button type="button" class="btn small" data-edit-item="${it.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-item="${it.id}">${t('Supprimer')}</button>
              </div></td>
            </tr>`) : html`<tr class="static"><td colspan="9">${GT.empty(t('Aucun article dans cette catégorie'), '')}</td></tr>`}
          </tbody>
        </table></div>`)}
        ${GT.section(t('Mouvements récents'), html`<div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Date')}</th><th>${t('Article')}</th><th>${t('Type')}</th><th class="n">${t('Variation')}</th><th class="n">${t('Solde après')}</th><th>${t('Motif')}</th></tr></thead>
          <tbody>
            ${movs.length ? movs.slice(0, 40).map(m => html`<tr class="static">
              <td>${fmt.date(m.movement_date)}</td>
              <td><b>${m.item_name}</b></td>
              <td>${m.movement_type}</td>
              <td class="n" style="color:${m.quantity_delta < 0 ? 'var(--red)' : 'var(--green)'}">${m.quantity_delta > 0 ? '+' : ''}${fmt.num(m.quantity_delta, 1)} ${m.unit || ''}</td>
              <td class="n">${fmt.num(m.balance_after, 1)}</td>
              <td>${m.reason || '—'}</td>
            </tr>`) : html`<tr class="static"><td colspan="6">${GT.empty(t('Aucun mouvement enregistré'), '')}</td></tr>`}
          </tbody>
        </table></div>`)}
      `;

      const suppliersPane = html`
        <dl class="kpi-strip three">
          <div><dt>${t('Fournisseurs')}</dt><dd>${fmt.int(sups.length)}</dd></div>
          <div><dt>${t('Solde total à payer')}</dt><dd style="color:${totalBalance > 0 ? 'var(--red)' : 'inherit'}">${fmt.num(totalBalance, 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Échéances en retard')}</dt><dd style="color:${overdueCount ? 'var(--red)' : 'inherit'}">${fmt.int(overdueCount)}</dd></div>
        </dl>
        ${GT.section(t('Liste des fournisseurs ({n})', { n: sups.length }), html`
          <div class="toolbar" style="margin-bottom:10px">
            <button type="button" class="btn primary small" data-wh-act="add-supplier">+ ${t('Ajouter un fournisseur')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Nom du fournisseur')}</th><th>${t('Téléphone')}</th><th class="n">${t('Délai de paiement (j)')}</th><th>${t('Note')}</th><th></th></tr></thead>
            <tbody>
              ${sups.length ? sups.map(sp => html`<tr class="static">
                <td><b>${sp.name || '—'}</b></td>
                <td>${sp.phone || '—'}</td>
                <td class="n">${fmt.int(sp.payment_term_days || 0)}</td>
                <td>${sp.note || '—'}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small" data-edit-sup="${sp.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ghost" data-del-sup="${sp.id}">${t('Supprimer')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="5">${GT.empty(t('Aucun fournisseur enregistré.'), '')}</td></tr>`}
            </tbody>
          </table></div>
        `)}
        ${GT.section(t('Contrats, lignes d’approvisionnement et échéances ({n})', { n: lines.length }), html`
          <div class="toolbar" style="margin-bottom:10px">
            <button type="button" class="btn primary small" data-wh-act="add-line" ${!sups.length ? raw('disabled') : ''}>+ ${t('Ajouter une ligne d’approvisionnement')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr>
              <th>${t('Fournisseur')}</th><th>${t('Aliment')}</th><th class="n">${t('Part %')}</th><th class="n">${t('Prix (DA/kg)')}</th>
              <th class="n">${t('Livré (unités)')}</th><th>${t('Date de livraison')}</th><th class="n">${t('Payé (DA)')}</th><th class="n">${t('Solde (DA)')}</th><th>${t('Échéance')}</th><th></th>
            </tr></thead>
            <tbody>
              ${lines.length ? lines.map(ln => {
                const st = DUE_STATE[ln.due_state] || DUE_STATE.open;
                return html`<tr class="static">
                  <td>${ln.sup_name || '—'}</td>
                  <td>${feedName(ln.feed_idx)}</td>
                  <td class="n">${fmt.num(ln.share_pct, 0)}</td>
                  <td class="n">${fmt.num(ln.agreed_price_per_kg, 2)}</td>
                  <td class="n">${fmt.num(ln.delivered_units, 1)}${ln.feed_unit ? html` <small class="muted">${ln.feed_unit}</small>` : ''}</td>
                  <td>${ln.delivery_date ? fmt.date(ln.delivery_date) : '—'}</td>
                  <td class="n">${fmt.num(ln.paid_amount, 0)}</td>
                  <td class="n" style="color:${Number(ln.balance) > 0 ? 'var(--red)' : 'inherit'}"><b>${fmt.num(ln.balance || 0, 0)}</b></td>
                  <td>${ln.due_date ? html`<span class="pill ${st[1]}">${fmt.date(ln.due_date)} ${t(st[0])}</span>` : '—'}</td>
                  <td class="n"><div class="row-actions">
                    <button type="button" class="btn small" data-deliver-line="${ln.id}">${t('Livrer au stock')}</button>
                    <button type="button" class="btn small" data-pay-line="${ln.id}">${t('Payer')}</button>
                    <button type="button" class="btn small" data-edit-line="${ln.id}">${t('Modifier')}</button>
                    <button type="button" class="btn small ghost" data-del-line="${ln.id}">${t('Supprimer')}</button>
                  </div></td>
                </tr>`;
              }) : html`<tr class="static"><td colspan="10">${GT.empty(t('Aucune ligne d’approvisionnement enregistrée.'), '')}</td></tr>`}
            </tbody>
          </table></div>
        `)}
      `;

      return html`
        ${GT.head(t('Entrepôt & Stocks'), t('Inventaire central : aliments, suppléments, équipements, récoltes exportées et pharmacie vétérinaire.'),
          sec === 'inventory' ? html`<button type="button" class="btn" data-wh-clean>${t('Nettoyer données invalides')}</button><button type="button" class="btn primary" data-add-item>${icon('plus')}${t('Nouvel article')}</button>` : '')}
        <div class="toolbar">
          <div class="tabs grow" role="tablist">
            ${[['inventory', 'Inventaire'], ['suppliers', 'Fournisseurs & échéances']].map(([k, lbl]) => html`<button type="button" role="tab" aria-selected="${sec === k ? 'true' : 'false'}" data-wh-sec="${k}">${t(lbl)}</button>`)}
          </div>
        </div>
        ${sec === 'inventory' ? inventoryPane : suppliersPane}
      `;
    },
    bind(root, d) {
      const items = d.items || [];
      const forage = d.forage || { plots: [], suppliers: [], supply_lines: [], feeds: [] };
      const sups = forage.suppliers || [];
      const lines = forage.supply_lines || [];
      const feeds = forage.feeds || [];
      const feedLabel = f => t(f.name_fr || f.name || ('Aliment ' + f.idx));
      const openItemModal = (existing) => {
        const cur = existing || { category: 'feed', unit: 'kg', quantity: 0, min_stock_threshold: 0, unit_cost: 0 };
        GT.form({
          title: existing ? t('Modifier l’article') : t('Nouvel article en entrepôt'),
          wide: true,
          values: cur,
          fields: [
            { name: 'name', label: t('Nom de l’article'), required: true },
            { name: 'batch_id', label: t('N° de lot') },
            { name: 'category', type: 'choice', label: t('Catégorie'), choices: WAREHOUSE_CATEGORIES.filter(([k]) => k !== 'all').map(([v, l]) => ({ value: v, label: t(l) })) },
            { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité'), required: true },
            { name: 'unit', label: t('Unité (kg, L, unités…)') },
            { name: 'min_stock_threshold', type: 'number', step: '0.1', label: t('Seuil d’alerte stock bas') },
            { name: 'unit_cost', type: 'number', step: '0.1', label: t('Coût unitaire (DA)') },
            { name: 'location', label: t('Emplacement') },
            { name: 'harvest_date', type: 'date', label: t('Date d’entrée / récolte') },
            { name: 'expiry_date', type: 'date', label: t('Date d’expiration') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_warehouse_item', { ...v, id: existing ? existing.id : undefined }),
          done: t('Article enregistré.'),
        });
      };

      const openSupplierModal = (existing) => {
        const vals = existing
          ? { ...existing, phone: existing.phone || '', note: existing.note || '' }
          : { name: '', phone: '', payment_term_days: 30, note: '' };
        GT.form({
          title: existing ? t('Modifier le fournisseur') : t('Nouveau fournisseur'),
          values: vals,
          fields: [
            { name: 'name', label: t('Nom du fournisseur'), required: true },
            { name: 'phone', label: t('Téléphone') },
            { name: 'payment_term_days', type: 'number', step: '1', label: t('Délai de paiement (j)') },
            { name: 'note', type: 'textarea', label: t('Note') },
          ],
          onSubmit: v => call('fodder_save_supplier', { ...v, id: existing ? existing.id : undefined }),
          done: t('Fournisseur enregistré.'),
        });
      };

      const openLineModal = (existing) => {
        const vals = existing
          ? { ...existing, share_pct: Number(existing.share_pct || 100), agreed_price_per_kg: Number(existing.agreed_price_per_kg || 0), delivered_units: Number(existing.delivered_units || 0), delivery_date: existing.delivery_date || '', paid_amount: Number(existing.paid_amount || 0) }
          : { share_pct: 100, agreed_price_per_kg: 0, delivered_units: 0, delivery_date: '', paid_amount: 0 };
        GT.form({
          title: existing ? t('Modifier la ligne') : t('Nouvelle ligne d’approvisionnement'),
          wide: true,
          values: vals,
          fields: [
            { name: 'supplier_id', type: 'choice', label: t('Fournisseur'), required: true, choices: sups.map(sp => ({ value: sp.id, label: sp.name })) },
            { name: 'feed_idx', type: 'choice', label: t('Aliment'), required: true, choices: feeds.filter(f => f.idx !== 22).map(f => ({ value: f.idx, label: feedLabel(f) })) },
            { name: 'share_pct', type: 'number', step: '5', label: t('Part %') },
            { name: 'agreed_price_per_kg', type: 'number', step: '0.5', label: t('Prix (DA/kg)') },
            { name: 'delivered_units', type: 'number', step: '1', label: t('Livré (unités)') },
            { name: 'delivery_date', type: 'date', label: t('Date de livraison') },
            { name: 'paid_amount', type: 'number', step: '100', label: t('Payé (DA)') },
          ],
          onSubmit: v => call('fodder_save_supply_line', { ...v, id: existing ? existing.id : undefined }),
          done: t('Ligne enregistrée.'),
        });
      };

      const addItemBtn = $('[data-add-item]', root);
      if (addItemBtn) addItemBtn.onclick = () => openItemModal(null);
      const cleanBtn = $('[data-wh-clean]', root);
      if (cleanBtn) {
        cleanBtn.onclick = async () => {
          try {
            const res = await call('clean_warehouse_placeholders');
            const n = (res && res.removed_count) || 0;
            GT.toast(n ? t('{n} entrée(s) invalide(s) nettoyée(s).', { n }) : t('Aucune donnée invalide détectée.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
        };
      }
      const searchIn = $('#wh-search', root);
      if (searchIn) {
        let timer = null;
        searchIn.addEventListener('input', () => {
          P.warehouse._search = searchIn.value;
          clearTimeout(timer);
          timer = setTimeout(() => GT.refresh(), 250);
        });
      }
      const lowCb = $('#wh-low-only', root);
      if (lowCb) lowCb.onchange = () => { P.warehouse._lowOnly = !!lowCb.checked; GT.refresh(); };

      root.addEventListener('click', async (e) => {
        const secTab = e.target.closest('[data-wh-sec]');
        if (secTab) { P.warehouse._sec = secTab.dataset.whSec; GT.refresh(); return; }
        const act = e.target.closest('[data-wh-act]');
        if (act) {
          const which = act.dataset.whAct;
          if (which === 'add-supplier') openSupplierModal(null);
          else if (which === 'add-line') openLineModal(null);
          return;
        }
        const cat = e.target.closest('[data-wh-cat]');
        if (cat) { P.warehouse._cat = cat.dataset.whCat; GT.refresh(); return; }
        const es = e.target.closest('[data-edit-sup]');
        if (es) { const sp = sups.find(x => String(x.id) === es.dataset.editSup); if (sp) openSupplierModal(sp); return; }
        const ds = e.target.closest('[data-del-sup]');
        if (ds) {
          if (!await GT.confirm(t('Supprimer ce fournisseur et ses lignes ?'), { danger: true })) return;
          try { await call('fodder_delete_supplier', +ds.dataset.delSup); GT.toast(t('Fournisseur supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const el = e.target.closest('[data-edit-line]');
        if (el) { const ln = lines.find(x => String(x.id) === el.dataset.editLine); if (ln) openLineModal(ln); return; }
        const dl = e.target.closest('[data-deliver-line]');
        if (dl) {
          const ln = lines.find(x => String(x.id) === dl.dataset.deliverLine);
          if (!ln) return;
          GT.form({
            title: `${ln.sup_name || t('Fournisseur')} — ${t('Livrer au stock')}`,
            values: { units: Number(ln.delivered_units || 0), delivery_date: ln.delivery_date || '' },
            fields: [
              { name: 'units', type: 'number', step: '1', label: t('Quantité livrée (unités)'), required: true },
              { name: 'delivery_date', type: 'date', label: t('Date de livraison') },
            ],
            onSubmit: v => call('record_supplier_delivery', ln.id, Number(v.units || 0), v.delivery_date || ''),
            done: t('Livraison enregistrée au stock.'),
          });
          return;
        }
        const pay = e.target.closest('[data-pay-line]');
        if (pay) {
          const ln = lines.find(x => String(x.id) === pay.dataset.payLine);
          if (!ln) return;
          GT.form({
            title: `${ln.sup_name || t('Fournisseur')} — ${t('Payer')}`,
            values: { paid_amount: Number(ln.paid_amount || 0) },
            fields: [{ name: 'paid_amount', type: 'number', step: '100', label: t('Montant payé (DA)'), required: true }],
            onSubmit: v => call('fodder_save_supply_line', {
              id: ln.id, supplier_id: ln.supplier_id, feed_idx: ln.feed_idx,
              share_pct: Number(ln.share_pct || 100), agreed_price_per_kg: Number(ln.agreed_price_per_kg || 0),
              delivered_units: Number(ln.delivered_units || 0), delivery_date: ln.delivery_date || '',
              paid_amount: Number(v.paid_amount || 0),
            }),
            done: t('Paiement enregistré.'),
          });
          return;
        }
        const dl2 = e.target.closest('[data-del-line]');
        if (dl2) {
          if (!await GT.confirm(t('Supprimer cette ligne ?'), { danger: true })) return;
          try { await call('fodder_delete_supply_line', +dl2.dataset.delLine); GT.toast(t('Ligne supprimée.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        }
        const edit = e.target.closest('[data-edit-item]');
        if (edit) {
          const row = items.find(x => String(x.id) === edit.dataset.editItem);
          if (row) openItemModal(row);
          return;
        }
        const adj = e.target.closest('[data-adj-item]');
        if (adj) {
          const row = items.find(x => String(x.id) === adj.dataset.adjItem);
          if (!row) return;
          GT.form({
            title: `${row.name} (${fmt.num(row.quantity, 1)} ${row.unit})`,
            values: { movement_type: 'in', delta: 0, reason: '' },
            fields: [
              { name: 'movement_type', type: 'choice', label: t('Opération'), choices: [
                { value: 'in', label: t('Réapprovisionner (+)') },
                { value: 'out', label: t('Sortie (−)') },
                { value: 'adjustment', label: t('Ajustement (±)') },
              ] },
              { name: 'delta', type: 'number', step: '0.1', label: t('Quantité'), required: true },
              { name: 'reason', label: t('Motif') },
            ],
            onSubmit: v => {
              const raw = Number(v.delta || 0);
              const signed = v.movement_type === 'out' ? -Math.abs(raw) : (v.movement_type === 'in' ? Math.abs(raw) : raw);
              return call('adjust_warehouse_stock', row.id, signed, v.movement_type, v.reason || '');
            },
            done: t('Stock mis à jour.'),
          });
          return;
        }
        const del = e.target.closest('[data-del-item]');
        if (del) {
          if (!await GT.confirm(t('Supprimer cet article et son historique ?'), { danger: true })) return;
          try { await call('delete_warehouse_item', +del.dataset.delItem); GT.toast(t('Article supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        }
      });
    },
  };

})();
