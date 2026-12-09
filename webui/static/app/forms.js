/* Formulaires (GT.form / GT.confirm) & cache des listes d'animaux — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, KIND, beginBtnSaving, endBtnSaving, esc, hasSwal, html, markBtnSaved, nextFrame, raw, sleep, swalBase, t } = AC;

  /* ---------------------------------------------------------------- formulaires */
  const animalLists = {};
  async function animalsOf(kind) { return animalLists[kind] || (animalLists[kind] = await Bridge.call('herd', kind)); }
  GT.forgetAnimals = () => { Object.keys(animalLists).forEach(k => delete animalLists[k]); };

  const fieldName = f => f.key || f.name;
  const fieldLabel = f => f.label || f.key || f.name || '';
  function labelText(value) {
    const s = String(value == null ? '' : value), i = s.indexOf(' — ');
    return i > 0 ? s.slice(0, i + 3) + t(s.slice(i + 3)) : t(s);
  }
  GT.labelText = labelText;
  function fieldOptions(f) {
    const list = f.choices || f.options || [];
    return list.map(o => ({ v: o.value != null ? o.value : o.v, l: labelText(o.label != null ? o.label : o.l) }));
  }
  function fieldKind(f) {
    const type = f.type || 'text';
    if (type === 'choice') return 'select';
    if (type === 'bool' || type === 'switch') return 'checkbox';
    if (type === 'int' || type === 'float') return 'number';
    return type;
  }

  function fieldHTML(f, v) {
    const name = fieldName(f), value = v[name], id = 'f_' + name.replace(/[^a-zA-Z0-9_-]/g, '_');
    const hint = f.hint ? html`<div class="hint">${t(f.hint)}</div>` : '';
    const req = f.required ? raw(' required') : '';
    const ro = f.readonly ? raw(' readonly') : '';
    if (f.type === 'animal') {
      const kinds = f.kinds || ['cow', 'heifer'];
      return html`<div class="fld" data-name="${name}"><span class="lbl">${t(fieldLabel(f))}${f.required ? ' *' : ''}</span>
        <div class="fld-pair"><select name="${name}_type" aria-label="${t('Type')}">${kinds.map(k => html`<option value="${k}" ${v[name + '_type'] === k ? raw('selected') : ''}>${t(KIND[k])}</option>`)}</select>
        <select name="${name}_id" aria-label="${t('Numéro')}" ${req}></select></div>${hint}</div>`;
    }
    const kind = fieldKind(f);
    let ctl;
    if (kind === 'select') {
      const options = fieldOptions(f);
      ctl = html`<select id="${id}" name="${name}" ${req}>${options.map(o => html`<option value="${o.v}" ${String(value == null ? '' : value) === String(o.v) ? raw('selected') : ''}>${o.l}</option>`)}</select>`;
    } else if (kind === 'textarea') {
      ctl = html`<textarea id="${id}" name="${name}" rows="${f.rows || 3}" ${req} ${ro}>${value == null ? '' : value}</textarea>`;
    } else if (kind === 'checkbox') {
      ctl = html`<label class="switch-line"><input id="${id}" name="${name}" type="checkbox" value="1" ${value ? raw('checked') : ''} ${ro}><span>${f.checkboxLabel ? t(f.checkboxLabel) : t('Oui')}</span></label>`;
    } else {
      const step = f.step != null ? f.step : (f.type === 'int' ? '1' : f.type === 'float' ? 'any' : null);
      ctl = html`<input id="${id}" name="${name}" type="${kind === 'number' ? 'number' : kind}" value="${value == null ? '' : value}" ${req} ${ro}
        ${step != null ? raw(`step="${step}"`) : ''} ${f.min != null ? raw(`min="${f.min}"`) : ''} ${f.max != null ? raw(`max="${f.max}"`) : ''}
        ${f.placeholder ? raw(`placeholder="${esc(t(f.placeholder))}"`) : ''} ${kind === 'number' ? raw('inputmode="decimal"') : ''}>`;
    }
    return html`<div class="fld" data-name="${name}"><label for="${id}">${t(fieldLabel(f))}${f.required ? ' *' : ''}</label>${ctl}${hint}</div>`;
  }

  GT.form = function (spec) {
    const dlg = $('#dlg'), vals = Object.assign({}, spec.values || {}), fields = spec.fields || [];
    let body = '';
    fields.forEach(f => {
      if (f.section) body += `<div class="form-section"><h3>${esc(t(f.section))}</h3></div>`;
      body += String(fieldHTML(f, vals));
    });
    dlg.classList.toggle('wide', !!spec.wide);
    dlg.onclose = null;
    dlg.innerHTML = html`<form method="dialog" novalidate>
      <div class="dlg-head"><h2>${spec.title}</h2></div>
      <div class="dlg-body"><div class="form-error" hidden></div>${raw(body)}<div class="form-preview panel" hidden></div></div>
      <div class="dlg-foot"><button type="button" class="btn" data-x>${t('Annuler')}</button><button class="btn primary" type="submit">${spec.submit || t('Enregistrer')}</button></div></form>`.s;
    const form = $('form', dlg), err = $('.form-error', dlg), previewEl = $('.form-preview', dlg);
    const setValue = (name, val) => {
      const el = form.elements[name];
      if (!el) return;
      if (el.type === 'checkbox') el.checked = !!val && val !== '0' && val !== 'false';
      else el.value = val == null ? '' : String(val);
    };
    const collect = () => {
      const out = {};
      new FormData(form).forEach((value, key) => { out[key] = value; });
      fields.forEach(f => {
        const name = fieldName(f), el = form.elements[name];
        if (fieldKind(f) === 'checkbox' && el) out[name] = el.checked ? '1' : '0';
      });
      return out;
    };
    async function fillAnimals(name) {
      const f = fields.find(x => fieldName(x) === name), kindSel = form.elements[name + '_type'], idSel = form.elements[name + '_id'];
      if (!f || !kindSel || !idSel) return;
      const kind = kindSel.value;
      if (kind === 'herd') { idSel.innerHTML = '<option value="0">—</option>'; idSel.disabled = true; return; }
      idSel.disabled = false;
      const list = await animalsOf(kind);
      const want = vals[name + '_id'] != null ? String(vals[name + '_id']) : '';
      idSel.innerHTML = list.length ? list.map(a => `<option value="${a.id}" ${String(a.id) === want ? 'selected' : ''}>${esc(a.number)}</option>`).join('') : `<option value="">${esc(t('Aucun animal'))}</option>`;
      if (f.lockAnimal) { kindSel.disabled = true; idSel.disabled = true; }
    }
    function sync() {
      const cur = collect();
      fields.forEach(f => { const el = $(`.fld[data-name="${fieldName(f)}"]`, form); if (el && f.show) el.hidden = !f.show(cur); });
      if (previewEl && typeof spec.preview === 'function') {
        const out = spec.preview(cur);
        const s = out && typeof out === 'object' && typeof out.s === 'string' ? out.s : String(out || '');
        previewEl.innerHTML = s;
        previewEl.hidden = !s.trim();
      }
    }
    fields.filter(f => f.type === 'animal').forEach(f => {
      const name = fieldName(f);
      fillAnimals(name);
      form.elements[name + '_type'].addEventListener('change', () => { vals[name + '_id'] = null; fillAnimals(name); });
    });
    form.addEventListener('input', ev => {
      if (typeof spec.onFieldInput === 'function' && ev.target && ev.target.name) {
        const tgt = ev.target;
        const val = tgt.type === 'checkbox' ? (tgt.checked ? '1' : '0') : tgt.value;
        spec.onFieldInput(tgt.name, val, { form, collect, setValue, values: collect() });
      }
      sync();
    });
    form.addEventListener('change', ev => {
      if (typeof spec.onFieldChange === 'function' && ev.target && ev.target.name) {
        const tgt = ev.target;
        const val = tgt.type === 'checkbox' ? (tgt.checked ? '1' : '0') : tgt.value;
        spec.onFieldChange(tgt.name, val, { form, collect, setValue, values: collect() });
      }
      sync();
    });
    sync();
    $('[data-x]', dlg).onclick = () => dlg.close();
    form.onsubmit = async ev => {
      ev.preventDefault();
      if (form.dataset.busy === '1') return;
      err.hidden = true;
      // champs animal verrouillés : FormData ignore les champs désactivés -> on les relit
      const data = collect();
      fields.filter(f => f.type === 'animal').forEach(f => {
        const name = fieldName(f);
        data[name + '_type'] = form.elements[name + '_type'].value;
        data[name + '_id'] = form.elements[name + '_id'].value;
      });
      for (const f of fields) {
        const name = fieldName(f), el = $(`.fld[data-name="${name}"]`, form);
        if (f.required && fieldKind(f) !== 'checkbox' && !(el && el.hidden) && !String(data[f.type === 'animal' ? name + '_id' : name] || '').trim()) {
          const msg = t('Renseignez : {champ}.', { champ: t(fieldLabel(f)) || t('Animal') });
          const first = form.elements[f.type === 'animal' ? name + '_id' : name];
          if (hasSwal()) {
            await GT.alert(t('Vérification requise'), msg, 'warning');
          } else {
            err.textContent = msg; err.hidden = false;
          }
          if (first) first.focus();
          return;
        }
        if (el && el.hidden) { delete data[name]; if (f.type === 'animal') { delete data[name + '_type']; delete data[name + '_id']; } }
      }
      const btn = $('button[type=submit]', dlg), cancelBtn = $('[data-x]', dlg);
      const origAria = btn.getAttribute('aria-label');
      form.dataset.busy = '1';
      btn.disabled = true;
      if (cancelBtn) cancelBtn.disabled = true;
      const veil = beginBtnSaving(btn, t('Enregistrement…'));
      dlg.classList.add('is-saving');
      try {
        await nextFrame();
        await spec.onSubmit(data);
        dlg.classList.remove('is-saving');
        markBtnSaved(btn, veil, t('Enregistré'));
        await sleep(140);
        endBtnSaving(btn, veil, origAria);
        btn.disabled = false;
        if (cancelBtn) cancelBtn.disabled = false;
        dlg.close();
        if (spec.done !== false) GT.toast(spec.done || t('Enregistré.'), { undo: spec.undo === true });
        if (spec.refresh !== false) GT.refresh();
      } catch (e) {
        dlg.classList.remove('is-saving');
        endBtnSaving(btn, veil, origAria);
        btn.disabled = false;
        if (cancelBtn) cancelBtn.disabled = false;
        if (hasSwal()) {
          await GT.error(e.message || t('Erreur lors de l’opération'));
        } else {
          err.textContent = e.message; err.hidden = false; $('.dlg-body', dlg).scrollTop = 0;
        }
      } finally {
        delete form.dataset.busy;
      }
    };
    if (dlg.open) dlg.close();
    dlg.showModal();
    const first = form.querySelector('input:not([type=hidden]), select, textarea'); if (first) setTimeout(() => first.focus(), 30);
  };

  GT.confirm = function (message, options) {
    const o = options || {};
    if (hasSwal()) {
      return Swal.fire(Object.assign(swalBase(), {
        title: o.title || t('Confirmer'),
        text: String(message || ''),
        icon: o.danger ? 'warning' : 'question',
        showCancelButton: true,
        confirmButtonText: o.ok || t('Confirmer'),
        cancelButtonText: o.cancel || t('Annuler'),
        reverseButtons: true,
        customClass: {
          popup: 'gt-swal',
          title: 'gt-swal-title',
          htmlContainer: 'gt-swal-text',
          confirmButton: o.danger ? 'btn-danger-swal' : 'btn-primary-swal',
          cancelButton: 'btn-cancel-swal',
        },
      })).then(res => !!(res && res.isConfirmed));
    }
    const dlg = $('#dlg');
    return new Promise(resolve => {
      let answered = false;
      const finish = value => { answered = true; dlg.close(); resolve(value); };
      dlg.classList.remove('wide');
      dlg.innerHTML = html`<form method="dialog" novalidate class="confirm">
        <div class="dlg-head"><h2>${o.title || t('Confirmer')}</h2></div>
        <div class="dlg-body"><p class="confirm-text">${message}</p></div>
        <div class="dlg-foot"><button type="button" class="btn" data-x>${o.cancel || t('Annuler')}</button>
        <button class="btn ${o.danger ? 'danger' : 'primary'}" type="submit">${o.ok || t('Confirmer')}</button></div></form>`.s;
      $('[data-x]', dlg).onclick = () => finish(false);
      $('form', dlg).onsubmit = ev => { ev.preventDefault(); finish(true); };
      dlg.onclose = () => { if (!answered) resolve(false); };
      if (dlg.open) dlg.close();
      dlg.showModal();
      const b = $('button[type=submit]', dlg); if (b) setTimeout(() => b.focus(), 30);
    });
  };
  GT.today = () => GT.meta.today;


  Object.assign(AC, { animalLists, animalsOf, fieldName, fieldLabel, labelText, fieldOptions, fieldKind, fieldHTML });
})();
