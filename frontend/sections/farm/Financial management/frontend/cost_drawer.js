/* Tiroir latéral Ajouter / Modifier un coût (standard ou personnalisé). */
(function () {
  'use strict';
  const { $, html, raw, t, esc } = PageCommon;
  const fm = () => globalThis.FarmSections.Farm.FinancialManagement;
  const fmApi = () => fm().api;

  const SUBCAT_BY_DOMAIN = {
    livestock: [
      ['feed', 'Alimentation'],
      ['vet', 'Vétérinaire'],
      ['insemination', 'Insémination'],
      ['bedding', 'Litière'],
      ['milk', 'Vente de lait'],
      ['meat', 'Vente de viande'],
      ['live_production', 'Animaux vivants'],
      ['organic_fertilizer', 'Engrais organique / Fumier'],
      ['other', 'Autre'],
    ],
    crops: [
      ['seeds', 'Semences'],
      ['fertilizer', 'Engrais'],
      ['compost', 'Compost / Engrais organique'],
      ['phytosanitary', 'Phytosanitaire'],
      ['irrigation', 'Irrigation'],
      ['harvest', 'Récolte'],
      ['crop_sale', 'Vente culture'],
    ],
    operations: [
      ['wages', 'Salaires / Main-d’œuvre'],
      ['maintenance', 'Maintenance'],
      ['equipment', 'Équipement'],
      ['overhead', 'Frais généraux'],
    ],
    energy: [
      ['solar', 'Énergie solaire'],
      ['fuel', 'Carburant / Pétrole'],
      ['electricity', 'Électricité'],
      ['water', 'Eau'],
    ],
    custom: [
      ['custom', 'Personnalisé'],
      ['other', 'Autre'],
    ],
  };

  function inferPreset(row, opts) {
    if (opts && opts.presetDomain) return opts.presetDomain;
    if (!row) return 'livestock';
    const dom = row.domain;
    if (dom === 'crops_seeds') return 'crops';
    if (dom === 'energy' || dom === 'operations' || dom === 'custom') return dom;
    const cat = String(row.category || '').toLowerCase();
    if (cat === 'energy') return 'energy';
    if (cat === 'seeds' || cat === 'inputs' || row.scope === 'crop') return 'crops';
    if (cat === 'custom' || row.custom_category) return 'custom';
    if (cat === 'labor' || cat === 'maintenance' || row.scope === 'overhead') return 'operations';
    return 'livestock';
  }

  function todayStr() {
    try { return new Date().toISOString().slice(0, 10); } catch (e) { return '2026-01-01'; }
  }

  function openCostDrawer(d, opts) {
    const dlg = $('#dlg');
    if (!dlg) return;
    const o = opts || {};
    const row = o.row || null;
    const api = fmApi();
    const species = ((d && d.catalog && d.catalog.animal_types) || api.enabledSpecies() || []).filter(s => s && Number(s.enabled) !== 0);
    const crops = ((d && d.catalog && d.catalog.crop_types) || api.enabledCrops() || []).filter(c => c && Number(c.enabled) !== 0);

    const initPreset = inferPreset(row, o);
    const initDate = (row && row.date) || o.date || todayStr();
    const initCat = (row && row.category) || o.presetCategory || (initPreset === 'energy' ? 'energy' : initPreset === 'crops' ? 'seeds' : initPreset === 'operations' ? 'labor' : initPreset === 'custom' ? 'custom' : 'feed');
    const initSub = (row && row.subcategory) || o.presetSubcategory || '';
    const initCustomCat = (row && row.custom_category) || '';
    const initTitle = (row && row.title) || '';
    const initAmt = row && row.amount != null ? row.amount : '';
    const initType = (row && row.tx_type) || 'expense';
    const initScope = (row && row.scope) || o.presetScope || (initPreset === 'crops' ? 'crop' : (initPreset === 'energy' || initPreset === 'operations' || initPreset === 'custom') ? 'overhead' : 'species');
    const initSp = (row && row.animal_type_code) || o.presetSpecies || (species[0] && species[0].code) || 'cows';
    const initCr = (row && row.crop_type_code) || o.presetCrop || (crops[0] && crops[0].code) || '';
    const initGrp = (row && row.animal_group_code) || '';
    const initStatus = (row && row.payment_status) || 'paid';
    const initPaid = (row && row.amount_paid != null && initStatus === 'partial') ? row.amount_paid : '';
    const initDue = (row && row.due_date) || '';
    const initRec = Boolean(row && Number(row.is_recurring));
    const initInt = (row && row.recurrence_interval) || 'monthly';
    const initNotes = (row && row.notes) || '';

    const presetButtons = [
      ['livestock', 'Élevage'],
      ['crops', 'Cultures & Semences'],
      ['operations', 'Main-d’œuvre & Ferme'],
      ['energy', 'Énergie (Solaire / Carburant)'],
      ['custom', 'Coût personnalisé'],
    ];

    const subcatOptions = (domainKey, selectedVal) => {
      const list = SUBCAT_BY_DOMAIN[domainKey] || SUBCAT_BY_DOMAIN.custom;
      const hasSel = selectedVal && list.some(([k]) => k === selectedVal);
      return `<option value="">${esc(t('— Facultatif —'))}</option>` +
        list.map(([k, lbl]) => `<option value="${esc(k)}"${selectedVal === k ? ' selected' : ''}>${esc(t(lbl))}</option>`).join('') +
        (!hasSel && selectedVal ? `<option value="${esc(selectedVal)}" selected>${esc(selectedVal)}</option>` : '');
    };

    const categories = [
      ['feed', 'Alimentation'],
      ['vet', 'Vétérinaire'],
      ['labor', 'Main-d’œuvre'],
      ['energy', 'Énergie'],
      ['bedding', 'Litière'],
      ['seeds', 'Semences'],
      ['inputs', 'Intrants agricoles'],
      ['maintenance', 'Maintenance & équipement'],
      ['milk_sale', 'Vente de lait'],
      ['meat_sale', 'Vente de viande'],
      ['animal_sale', 'Vente d’animaux vivants'],
      ['fertilizer_sale', 'Vente d’engrais organique'],
      ['crop_sale', 'Vente culture'],
      ['custom', 'Coût personnalisé'],
      ['other', 'Autre'],
    ];

    dlg.classList.add('fm-drawer');
    dlg.innerHTML = html`
      <form class="fm-drawer-form" method="dialog">
        <div class="dlg-head">
          <div>
            <h3>${row ? t('Modifier le coût') : t('Ajouter un coût')}</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">${t('Standard, énergie solaire/carburant, semences ou coût personnalisé.')}</p>
          </div>
          <button type="button" class="btn small ghost" data-drawer-close aria-label="${t('Fermer')}">✕</button>
        </div>

        <div class="fm-drawer-body">
          <div class="fm-preset-strip" role="group" aria-label="${t('Domaine rapide')}">
            ${presetButtons.map(([key, lbl]) => html`<button type="button" class="fm-preset-btn${initPreset === key ? ' is-active' : ''}" data-drawer-preset="${key}">${t(lbl)}</button>`)}
          </div>

          <div class="fm-form-grid">
            <div class="fld fm-span-2">
              <label for="fm-c-title">${t('Libellé / Description courte')}</label>
              <input id="fm-c-title" name="title" class="field-in" value="${initTitle}" placeholder="${t('Ex. Facture gasoil, Semences blé, Panneaux solaires…')}">
            </div>

            <div class="fld">
              <label for="fm-c-amount">${t('Montant (DA)')} *</label>
              <input id="fm-c-amount" name="amount" type="number" step="0.01" min="0" required class="field-in num" value="${initAmt}">
            </div>

            <div class="fld">
              <label for="fm-c-date">${t('Date')} *</label>
              <input id="fm-c-date" name="date" type="date" required class="field-in" value="${initDate}">
            </div>

            <div class="fld">
              <label for="fm-c-cat">${t('Catégorie')}</label>
              <select id="fm-c-cat" name="category" class="field-in">
                ${categories.map(([k, lbl]) => html`<option value="${k}" ${initCat === k ? 'selected' : ''}>${t(lbl)}</option>`)}
              </select>
            </div>

            <div class="fld">
              <label for="fm-c-sub">${t('Sous-catégorie')}</label>
              <select id="fm-c-sub" name="subcategory" class="field-in">${raw(subcatOptions(initPreset, initSub))}</select>
            </div>

            <div class="fld fm-span-2" id="fm-custom-cat-wrap" ${initCat === 'custom' || initCustomCat ? '' : 'hidden'}>
              <label for="fm-c-custom">${t('Nom de la catégorie personnalisée')} *</label>
              <input id="fm-c-custom" name="custom_category" class="field-in" value="${initCustomCat}" placeholder="${t('Ex. Transport, Assurance, Location engin…')}">
            </div>

            <div class="fld">
              <label for="fm-c-type">${t('Nature')}</label>
              <select id="fm-c-type" name="tx_type" class="field-in">
                <option value="expense" ${initType === 'expense' ? 'selected' : ''}>${t('Dépense')}</option>
                <option value="income" ${initType === 'income' ? 'selected' : ''}>${t('Recette')}</option>
              </select>
            </div>

            <div class="fld">
              <label for="fm-c-scope">${t('Périmètre')}</label>
              <select id="fm-c-scope" name="scope" class="field-in">
                <option value="species" ${initScope === 'species' ? 'selected' : ''}>${t('Espèce animale')}</option>
                <option value="crop" ${initScope === 'crop' ? 'selected' : ''}>${t('Culture végétale')}</option>
                <option value="overhead" ${initScope === 'overhead' ? 'selected' : ''}>${t('Frais généraux')}</option>
              </select>
            </div>

            <div class="fld" id="fm-sp-wrap" ${initScope === 'species' ? '' : 'hidden'}>
              <label for="fm-c-sp">${t('Espèce')}</label>
              <select id="fm-c-sp" name="animal_type_code" class="field-in">
                ${species.map(s => html`<option value="${s.code}" ${initSp === s.code ? 'selected' : ''}>${api.speciesLabel(s)}</option>`)}
              </select>
            </div>

            <div class="fld" id="fm-cr-wrap" ${initScope === 'crop' ? '' : 'hidden'}>
              <label for="fm-c-cr">${t('Culture')}</label>
              <select id="fm-c-cr" name="crop_type_code" class="field-in">
                <option value="">${t('Toutes les cultures')}</option>
                ${crops.map(c => html`<option value="${c.code}" ${initCr === c.code ? 'selected' : ''}>${api.speciesLabel(c)}</option>`)}
              </select>
            </div>

            <div class="fld">
              <label for="fm-c-status">${t('Statut de paiement')}</label>
              <select id="fm-c-status" name="payment_status" class="field-in">
                <option value="paid" ${initStatus === 'paid' ? 'selected' : ''}>${t('Payé')}</option>
                <option value="pending" ${initStatus === 'pending' ? 'selected' : ''}>${t('En attente')}</option>
                <option value="unpaid" ${initStatus === 'unpaid' ? 'selected' : ''}>${t('Non payé')}</option>
                <option value="partial" ${initStatus === 'partial' ? 'selected' : ''}>${t('Partiel')}</option>
              </select>
            </div>

            <div class="fld" id="fm-paid-wrap" ${initStatus === 'partial' ? '' : 'hidden'}>
              <label for="fm-c-paid">${t('Montant déjà payé (DA)')}</label>
              <input id="fm-c-paid" name="amount_paid" type="number" step="0.01" min="0" class="field-in num" value="${initPaid}" placeholder="0">
              <small id="fm-c-rem-hint" class="muted" style="display:block;margin-top:3px"></small>
            </div>

            <div class="fld">
              <label for="fm-c-due">${t('Date d’échéance')}</label>
              <input id="fm-c-due" name="due_date" type="date" class="field-in" value="${initDue}">
            </div>

            <div class="fld">
              <label for="fm-c-grp">${t('Groupe / parcelle')}</label>
              <input id="fm-c-grp" name="animal_group_code" class="field-in" value="${initGrp}">
            </div>

            <div class="fld fm-rec-row">
              <label class="fm-check">
                <input id="fm-c-rec" name="is_recurring" type="checkbox" ${initRec ? 'checked' : ''}>
                <span>${t('Coût mensuel / récurrent')}</span>
              </label>
              <select id="fm-c-int" name="recurrence_interval" class="field-in" ${initRec ? '' : 'disabled'}>
                <option value="monthly" ${initInt === 'monthly' ? 'selected' : ''}>${t('Mensuel')}</option>
                <option value="weekly" ${initInt === 'weekly' ? 'selected' : ''}>${t('Hebdomadaire')}</option>
                <option value="quarterly" ${initInt === 'quarterly' ? 'selected' : ''}>${t('Trimestriel')}</option>
                <option value="annual" ${initInt === 'annual' ? 'selected' : ''}>${t('Annuel')}</option>
              </select>
            </div>

            <div class="fld fm-span-2">
              <label for="fm-c-notes">${t('Notes')}</label>
              <textarea id="fm-c-notes" name="notes" rows="2" class="field-in">${initNotes}</textarea>
            </div>
          </div>
        </div>

        <div class="dlg-foot">
          <button type="button" class="btn ghost" data-drawer-close>${t('Annuler')}</button>
          <button type="submit" class="btn primary" data-drawer-save>${row ? t('Mettre à jour') : t('Enregistrer le coût')}</button>
        </div>
      </form>
    `.s;

    const form = $('form', dlg);
    const catSel = $('#fm-c-cat', dlg);
    const subSel = $('#fm-c-sub', dlg);
    const scopeSel = $('#fm-c-scope', dlg);
    const customWrap = $('#fm-custom-cat-wrap', dlg);
    const customIn = $('#fm-c-custom', dlg);
    const spWrap = $('#fm-sp-wrap', dlg);
    const crWrap = $('#fm-cr-wrap', dlg);
    const statusSel = $('#fm-c-status', dlg);
    const paidWrap = $('#fm-paid-wrap', dlg);
    const paidIn = $('#fm-c-paid', dlg);
    const amtIn = $('#fm-c-amount', dlg);
    const remHint = $('#fm-c-rem-hint', dlg);
    const recChk = $('#fm-c-rec', dlg);
    const intSel = $('#fm-c-int', dlg);

    const syncVisibility = () => {
      const cat = catSel ? catSel.value : 'other';
      const sc = scopeSel ? scopeSel.value : 'species';
      const stVal = statusSel ? statusSel.value : 'paid';
      if (customWrap) customWrap.hidden = !(cat === 'custom' || (customIn && customIn.value.trim()));
      if (spWrap) spWrap.hidden = sc !== 'species';
      if (crWrap) crWrap.hidden = sc !== 'crop';
      if (paidWrap) paidWrap.hidden = stVal !== 'partial';
      if (remHint && stVal === 'partial') {
        const aVal = parseFloat((amtIn && amtIn.value) || '0') || 0;
        const pVal = parseFloat((paidIn && paidIn.value) || '0') || 0;
        const rem = Math.max(0, aVal - Math.min(aVal, Math.max(0, pVal)));
        remHint.textContent = aVal > 0 ? `${t('Reste à payer')} : ${Math.round(rem)} ${t('DA')}` : '';
      }
      if (intSel && recChk) intSel.disabled = !recChk.checked;
    };

    if (catSel) catSel.onchange = syncVisibility;
    if (scopeSel) scopeSel.onchange = syncVisibility;
    if (statusSel) statusSel.onchange = syncVisibility;
    if (paidIn) paidIn.oninput = syncVisibility;
    if (amtIn) amtIn.oninput = syncVisibility;
    if (recChk) recChk.onchange = syncVisibility;
    syncVisibility();

    dlg.querySelectorAll('[data-drawer-preset]').forEach(btn => {
      btn.onclick = () => {
        const key = btn.dataset.drawerPreset;
        dlg.querySelectorAll('[data-drawer-preset]').forEach(b => b.classList.toggle('is-active', b === btn));
        if (key === 'energy') {
          catSel.value = 'energy';
          scopeSel.value = 'overhead';
          subSel.innerHTML = subcatOptions('energy', 'solar');
        } else if (key === 'crops') {
          catSel.value = 'seeds';
          scopeSel.value = 'crop';
          subSel.innerHTML = subcatOptions('crops', 'seeds');
        } else if (key === 'operations') {
          catSel.value = 'labor';
          scopeSel.value = 'overhead';
          subSel.innerHTML = subcatOptions('operations', 'wages');
        } else if (key === 'custom') {
          catSel.value = 'custom';
          scopeSel.value = 'overhead';
          subSel.innerHTML = subcatOptions('custom', 'custom');
          if (customIn) customIn.focus();
        } else {
          catSel.value = 'feed';
          scopeSel.value = 'species';
          subSel.innerHTML = subcatOptions('livestock', 'feed');
        }
        syncVisibility();
      };
    });

    const cleanup = () => {
      dlg.classList.remove('fm-drawer');
    };
    const closeDrawer = () => {
      cleanup();
      if (typeof dlg.close === 'function') dlg.close();
      else dlg.open = false;
    };
    dlg.addEventListener('close', cleanup, { once: true });
    dlg.querySelectorAll('[data-drawer-close]').forEach(b => { b.onclick = closeDrawer; });

    if (form) form.onsubmit = async ev => {
      ev.preventDefault();
      const titleVal = ($('#fm-c-title', dlg) && $('#fm-c-title', dlg).value || '').trim();
      const catVal = catSel ? catSel.value : 'other';
      const customVal = customIn ? customIn.value.trim() : '';
      const amtVal = parseFloat($('#fm-c-amount', dlg).value);
      if (!isFinite(amtVal) || amtVal < 0) {
        GT.toast(t('Le montant doit être positif ou nul.'), { error: true });
        return;
      }
      if (catVal === 'custom' && !customVal && !titleVal) {
        GT.toast(t('Indiquez un libellé ou une catégorie personnalisée.'), { error: true });
        return;
      }
      const stVal = statusSel ? statusSel.value : 'paid';
      let partialPaidVal = undefined;
      if (stVal === 'partial' && paidIn && String(paidIn.value || '').trim() !== '') {
        const parsedP = parseFloat(paidIn.value);
        if (!isFinite(parsedP) || parsedP < 0) {
          GT.toast(t('Le montant payé ne peut pas être négatif.'), { error: true });
          return;
        }
        partialPaidVal = parsedP;
      }
      const payload = {
        id: row ? row.id : undefined,
        title: titleVal,
        date: $('#fm-c-date', dlg).value || todayStr(),
        category: catVal,
        subcategory: subSel ? subSel.value : '',
        custom_category: customVal,
        amount: amtVal,
        tx_type: $('#fm-c-type', dlg).value || 'expense',
        scope: scopeSel ? scopeSel.value : 'species',
        animal_type_code: $('#fm-c-sp', dlg) ? $('#fm-c-sp', dlg).value : 'cows',
        crop_type_code: $('#fm-c-cr', dlg) ? $('#fm-c-cr', dlg).value : '',
        animal_group_code: $('#fm-c-grp', dlg) ? $('#fm-c-grp', dlg).value : '',
        payment_status: stVal,
        amount_paid: partialPaidVal,
        due_date: $('#fm-c-due', dlg) ? $('#fm-c-due', dlg).value : '',
        is_recurring: recChk && recChk.checked ? 1 : 0,
        recurrence_interval: intSel ? intSel.value : 'monthly',
        notes: $('#fm-c-notes', dlg) ? $('#fm-c-notes', dlg).value : '',
      };

      const saveBtn = $('[data-drawer-save]', dlg);
      await GT.withSaving(saveBtn, async () => {
        await api.saveCustomCost(payload);
        closeDrawer();
        GT.toast(row ? t('Coût mis à jour.') : t('Coût enregistré.'), { undo: true });
        GT.refresh();
        if (GT.loadBadge) GT.loadBadge();
      });
    };

    if (typeof dlg.showModal === 'function') dlg.showModal();
    else dlg.open = true;
  }

  fm().drawer = { open: openCostDrawer };
})();
