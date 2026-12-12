/* Pages Animal, Reproduction & Santé — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, tag, phasePill, alertPills, icon, P, call, chartLine, chartBars, COLORS, num, sub, dateLabels, monthYearLabel, seriesPts, head, btn, section, panel, moreBtn, evLabel, histLabel, recordForm, sheetTable, sheetFacts } = PageCommon;

  const isLegacyCattle = kind => ['cow', 'heifer', 'calf'].includes(kind);
  const speciesLabel = d => {
    if (d && d.species) {
      return (I18N.lang === 'ar'
        ? (d.species.name_ar || d.species.name_fr || d.species.name)
        : (d.species.name_fr || d.species.name || d.species.name_ar)) || d.kind;
    }
    return t(GT.KIND[d && d.kind] || (d && d.kind) || '');
  };

  P.animal = {
    title: d => `${speciesLabel(d)} ${d.record.number}`,
    async load(kind, id) {
      const [data, form, photo] = await Promise.all([
        call('animal', kind, +id), call('animal_form', kind),
        call('animal_photo', kind, +id).catch(() => ({ url: null }))]);
      return Object.assign({}, data, { form, photo: photo && photo.url });
    },
    view(d) {
      const r = d.record, s = d.summary, kind = d.kind, id = r.id;
      const isSp = !!d.is_species || !isLegacyCattle(kind);
      const spLbl = speciesLabel(d);
      const fact = (l, v) => html`<div><dt>${l}</dt><dd>${v}</dd></div>`;
      const spAgeText = () => {
        if (s.age_days == null) return '—';
        if (s.age_days < 60) return `${fmt.int(s.age_days)} ${t('j')}`;
        return t('{n} mois', { n: fmt.num(s.age_months) });
      };
      const facts = isSp
        ? [
          ...(r.name ? [fact(t('Nom'), r.name)] : []),
          fact(t('Race'), r.race || r.breed || '—'),
          fact(t('Sexe'), r.sex ? t(r.sex) : '—'),
          ...(r.group_name || r.lot ? [fact(t('Groupe / Lot'), r.group_name || r.lot)] : []),
          fact(t('Enclos'), s.habitat_label || '—'),
          fact(t('Naissance'), fmt.date(r.birth_or_stock_date || r.birth)),
          fact(t('Âge'), spAgeText()),
          fact(t('Poids'), s.weight != null ? fmt.num(s.weight) + ' ' + t('kg') : '—'),
          ...(Number(s.count || 1) > 1 ? [fact(t('Effectif'), fmt.int(s.count))] : []),
          ...(!s.is_male ? [fact(t('IA'), fmt.int(s.n_ia || 0))] : []),
          ...(r.father ? [fact(t('Père'), r.father)] : []),
          ...(r.mother ? [fact(t('Mère'), r.mother)] : []),
        ]
        : (kind === 'cow' ? [fact(t('Race'), r.race || '—'), fact(t('Lactation'), r.lactation_no ? '#' + r.lactation_no : '—'), fact(t('Poids'), s.weight != null ? fmt.num(s.weight) + ' ' + t('kg') : '—'), fact(t('Dernier vêlage'), fmt.date(r.last_calving)),
          fact(t('Jours en lait'), s.days_since_calving != null ? fmt.int(s.days_since_calving) : '—'), fact(t('Vêlage prévu'), s.exp_calving ? fmt.date(s.exp_calving) : '—'), fact(t('Tarissement prévu'), s.exp_dry ? fmt.date(s.exp_dry) : '—')]
          : kind === 'heifer' ? [fact(t('Naissance'), fmt.date(r.birth)), fact(t('Âge'), s.age_months != null ? t('{n} mois', { n: fmt.num(s.age_months) }) : '—'), fact(t('IA'), fmt.int(s.n_ia)), fact(t('Vêlage prévu'), s.exp_calving ? fmt.date(s.exp_calving) : '—')]
            : [fact(t('Sexe'), r.sex ? t(r.sex) : '—'), fact(t('Mère'), r.mother || '—'), fact(t('Naissance'), fmt.date(r.birth)), fact(t('Âge'), s.age_months != null ? t('{n} mois', { n: fmt.num(s.age_months) }) : '—'), fact(t('Sevrage prévu'), s.weaning_date ? fmt.date(s.weaning_date) : '—')]);
      const actions = isSp
        ? html`${!s.is_male ? html`<button type="button" class="btn ${s.ia_alert_repeat ? 'danger' : ''}" data-inseminations="${kind}:${id}">${t('Inséminations')}${s.n_ia ? ` (${fmt.int(s.n_ia)})` : ''}</button>` : ''}<button type="button" class="btn" data-sp-health>${t('Santé')}</button><button type="button" class="btn" data-sp-weight>${t('Pesée')}</button><button type="button" class="btn" data-sp-task>${t('Tâche')}</button><button type="button" class="btn" data-sp-edit>${t('Modifier la fiche')}</button>${btn(`photo:${kind}:${id}`, d.photo ? t('Changer la photo') : t('Ajouter une photo'))}<button type="button" class="btn" data-show-qr>${icon('qrcode')}${t('QR Boucle')}</button><button type="button" class="btn" data-print-sheet>${t('Imprimer la fiche')}</button><button type="button" class="btn ghost" data-sp-del>${t('Supprimer')}</button>`
        : html`${kind !== 'calf' ? btn(`event:${kind}:${id}`, t('Événement'), 'primary', 'plus') : ''}${kind !== 'calf' ? html`<button type="button" class="btn" data-inseminations="${kind}:${id}">${t('Inséminations')}</button>` : ''}${btn(`health:${kind}:${id}`, t('Santé'))}${btn(`weight:${kind}:${id}`, t('Pesée'))}${btn(`task:${kind}:${id}`, t('Tâche'))}${kind === 'cow' ? btn(`cowmilk:cow:${id}`, t('Lait du jour')) : ''}
          ${btn(`animaledit:${kind}:${id}`, t('Modifier la fiche'))}${btn(`photo:${kind}:${id}`, d.photo ? t('Changer la photo') : t('Ajouter une photo'))}<button type="button" class="btn" data-show-qr>${icon('qrcode')}${t('QR Boucle')}</button><button class="btn" data-print-sheet>${t('Imprimer la fiche')}</button>${btn(`delanimal:${kind}:${id}`, t('Supprimer'), 'ghost')}`;
      const crumbHtml = isSp
        ? html`<div class="crumb"><a data-go="#/species/${kind}/list">← ${spLbl}</a></div>`
        : html`<div class="crumb"><a data-go="#/herd/${kind}">← ${t({ cow: 'Vaches', heifer: 'Génisses', calf: 'Veaux' }[kind])}</a></div>`;
      return html`${crumbHtml}
        <div class="profile-head">${d.photo ? html`<img class="profile-photo" src="${d.photo}" alt="${t('Photo de {n}', { n: r.number })}">` : ''}${tag({ id, kind, kindLabel: spLbl, number: r.number, phase: s.phase, alerts: [] }, { size: 'lg', plain: 1 })}
          <div class="who"><h1>${spLbl} ${r.number}</h1><div style="margin-top:8px">${phasePill(s.phase)} ${alertPills(s.alerts)}</div><dl class="facts">${facts}</dl></div>
          <div class="actions">${actions}</div></div>
        ${r.notes ? html`<div class="note">${r.notes}</div>` : ''}
        <div class="cols two">
          ${section(t('Parcours'), this.timeline(d.history))}
          <div>${kind === 'cow' ? this.milkBlock(d.milk) : ''}${this.weightBlock(d.weights)}${this.eventsBlock(d.events)}${isSp ? this.lineageBlock(d.parents, d.offspring) : (kind === 'cow' ? this.offspring(d.offspring) : '')}${this.tasks(d.tasks, kind, isSp)}</div>
        </div>`;
    },
    timeline(hist) {
      if (!hist.length) return GT.empty(t("Aucun événement enregistré"), t("Utilisez « Événement » pour commencer l'historique."));
      const fut = hist.filter(h => h.forecast).sort((a, b) => a.date.localeCompare(b.date)), past = hist.filter(h => !h.forecast).sort((a, b) => b.date.localeCompare(a.date));
      let year = null, out = '';
      const li = h => { const dd = fmt.days(h.date); return html`<li class="k-${h.kind} ${h.forecast ? 'fc' : ''}"><div class="d"><b>${fmt.dayMonth(h.date)}</b></div><span class="node"></span><div class="txt">${histLabel(h.label)}<div class="sub">${h.forecast ? t('Prévu, {r}', { r: fmt.rel(dd) }) : fmt.rel(dd)}</div></div></li>`.s; };
      fut.forEach(h => { out += li(h); });
      past.forEach(h => { const y = h.date.slice(0, 4); if (y !== year) { year = y; out += `<li class="year"><span>${y}</span></li>`; } out += li(h); });
      return html`<ol class="timeline">${raw(out)}</ol>`;
    },
    milkBlock(m) {
      const st = m.stats, pr = m.projection, pts = seriesPts(m.series, 'liters', 'L');
      const curve = (pr.curve || []).map(([dim, l]) => ({ x: dim, y: l, tip: `<b>${fmt.num(l)} ${esc(t('L'))}</b> · ${t('jour {n}', { n: dim })}` }));
      return section(t('Lait'), html`${st.n ? html`<dl class="facts"><div><dt>${t('7 derniers jours')}</dt><dd>${fmt.num(st.avg7)} ${t('L')}</dd></div><div><dt>${t('30 derniers jours')}</dt><dd>${fmt.num(st.avg30)} ${t('L')}</dd></div><div><dt>${t('Meilleure journée')}</dt><dd>${fmt.num(st.best)} ${t('L')}</dd></div>${pr.projected_305 ? html`<div><dt>${t('Projection sur 305 jours')}</dt><dd>${fmt.int(pr.projected_305)} ${t('L')}</dd></div>` : ''}</dl>
        ${chartLine({ points: pts, area: true, color: COLORS.blue, w: 480, height: 190, xLabels: dateLabels(pts, 4), yFmt: v => fmt.int(v), label: t('Lait par jour') })}
        ${curve.length > 2 ? html`<p class="muted" style="margin-bottom:0">${t('Courbe de lactation (litres selon le jour depuis le vêlage)')}</p>${chartLine({ points: curve, color: COLORS.cow, w: 480, height: 170, markers: curve.length < 25, xLabels: curve.filter((_, i) => i % Math.max(1, Math.floor(curve.length / 5)) === 0).map(p => ({ x: p.x, label: p.x })), yFmt: v => fmt.int(v), label: t('Courbe de lactation') })}` : ''}` : GT.empty(t('Pas de relevé individuel'), t('Ajoutez le lait de cette vache avec « Lait du jour ».'))}`);
    },
    weightBlock(w) {
      if (!w.length) return section(t('Poids'), html`<p class="muted">${t('Aucune pesée enregistrée.')}</p>`);
      const pts = w.map(x => ({ x: fmt.parse(x.day).getTime(), y: x.weight, tip: `<b>${fmt.num(x.weight)} ${esc(t('kg'))}</b> · ${esc(fmt.date(x.day))}` }));
      return section(t('Poids'), html`${chartLine({ points: pts, color: '#7a6aa8', markers: true, w: 480, height: 170, xLabels: pts.length > 1 ? [pts[0], pts[pts.length - 1]].map((p, i) => ({ x: p.x, label: fmt.dayMonth(w[i ? w.length - 1 : 0].day) })) : [], yFmt: v => fmt.int(v), label: t('Poids') })}<p class="muted">${t('Dernière pesée : {v} kg, {d}.', { v: fmt.num(w[w.length - 1].weight), d: fmt.date(w[w.length - 1].day) })}</p>`);
    },
    eventsBlock(list) {
      if (!list || !list.length) return '';
      const rows = list.slice().sort((a, b) => String(b.event_date).localeCompare(String(a.event_date)));
      const strawLabel = v => v === 'sexed' ? t('Sélectionnée par sexe') : (v === 'standard' ? t('Standard') : '');
      const detailText = e => {
        const serial = e.straw_serial || e.sire || '';
        const stype = strawLabel(e.straw_type);
        const sireDiff = e.sire && e.sire !== serial ? e.sire : '';
        return [e.details, serial, stype, sireDiff, e.inseminator, e.result ? t(e.result) : ''].filter(Boolean).join(' · ') || '—';
      };
      return section(t('Événements enregistrés'), html`<div class="table-wrap" id="events-table"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Événement')}</th><th>${t('Détails')}</th><th>${t('Délai')}</th><th></th></tr></thead><tbody>
        ${rows.map(e => html`<tr class="static"><td>${fmt.date(e.event_date)}</td><td>${evLabel(e.event_type)}</td><td>${detailText(e)}</td>
          <td>${e.withdrawal_until ? t("jusqu'au {d}", { d: fmt.date(e.withdrawal_until) }) : '—'}</td>
          <td class="n"><button class="btn small ghost" data-del-event="${e.id}" data-event-source="${e.source || ''}">${t('Supprimer')}</button></td></tr>`)}</tbody></table></div>`, t('{n}', { n: rows.length }));
    },
    sheet(d) {
      const r = d.record, s = d.summary, kind = d.kind;
      const isSp = !!d.is_species || !isLegacyCattle(kind);
      const spLbl = speciesLabel(d);
      const info = isSp
        ? [
          [t('Catégorie'), spLbl],
          [t('Numéro'), r.number],
          [t('Nom'), r.name || '—'],
          [t('Race'), r.race || r.breed || '—'],
          [t('Sexe'), r.sex ? t(r.sex) : '—'],
          [t('Groupe / Lot'), r.group_name || r.lot || '—'],
          [t('Enclos'), s.habitat_label || '—'],
          [t('Poids'), s.weight != null ? fmt.num(s.weight) + ' ' + t('kg') : '—'],
          [t('Naissance'), (r.birth_or_stock_date || r.birth) ? fmt.date(r.birth_or_stock_date || r.birth) : '—'],
          [t('Effectif'), fmt.int(s.count || 1)],
          [t('Père'), r.father || '—'],
          [t('Mère'), r.mother || '—'],
          [t('Alertes'), (s.alerts || []).map(a => t(GT.ALERT[a] || a)).join(' · ') || t('aucune')],
        ]
        : [[t('Catégorie'), spLbl], [t('Numéro'), r.number],
          [t('Race'), r.race || '—'], [t('Lactation'), r.lactation_no ? '#' + r.lactation_no : '—'],
          [t('Poids'), s.weight != null ? fmt.num(s.weight) + ' ' + t('kg') : '—'],
          [t('Naissance'), r.birth ? fmt.date(r.birth) : '—'], [t('Mère'), r.mother || '—'],
          [t('Dernier vêlage'), r.last_calving ? fmt.date(r.last_calving) : '—'],
          [t('Jours en lait'), s.days_since_calving != null ? fmt.int(s.days_since_calving) : '—'],
          [t('Vêlage prévu'), s.exp_calving ? fmt.date(s.exp_calving) : '—'],
          [t('Tarissement prévu'), s.exp_dry ? fmt.date(s.exp_dry) : '—'],
          [t('Alertes'), (s.alerts || []).map(a => t(GT.ALERT[a] || a)).join(' · ') || t('aucune')]];
      let body = sheetFacts(t('Informations'), info);
      if (kind === 'cow' && d.milk && d.milk.stats && d.milk.stats.n) {
        const st = d.milk.stats;
        body += sheetFacts(t('Production laitière'), [[t('Moyenne de la vache (L/jour)'), fmt.num(st.avg)],
          [t('Nombre de relevés'), fmt.int(st.n)], [t('7 derniers jours'), fmt.num(st.avg7) + ' ' + t('L')],
          [t('30 derniers jours'), fmt.num(st.avg30) + ' ' + t('L')], [t('Meilleure journée'), fmt.num(st.best) + ' ' + t('L')]]);
      }
      if (d.weights && d.weights.length) {
        body += `<h2>${esc(t('Poids'))}</h2>` + sheetTable([t('Date'), t('Poids (kg)')],
          d.weights.slice().reverse().map(w => [fmt.date(w.day), fmt.num(w.weight)]));
      }
      if (d.history && d.history.length) {
        body += `<h2>${esc(t('Parcours'))}</h2>` + sheetTable([t('Date'), t('Événement'), t('Statut')],
          d.history.slice().sort((a, b) => String(b.date).localeCompare(String(a.date)))
            .map(h => [fmt.date(h.date), histLabel(h.label), h.forecast ? t('prévu') : t('réel')]));
      }
      if (r.notes) body += `<h2>${esc(t('Observations'))}</h2><p>${esc(r.notes)}</p>`;
      return GT.printDoc(t('Fiche {k} n° {n}', { k: String(spLbl).toLowerCase(), n: r.number }), t('Historique et production'), body, false);
    },
    async openInseminationsModal(kind, id) {
      const dlg = $('#dlg');
      if (!dlg) return;
      let data = await call('animal_inseminations', kind, id);
      let editing = null;
      let dirty = false;
      let pendingDelId = null;

      const PUI = globalThis.PreloadUI || GT.preload || {};
      const PB = globalThis.PreloadBackend || GT.preloadBackend || {};
      const isMultiSpecies = !['cow', 'heifer'].includes(kind);
      const strawTypeLabel = v => v === 'sexed' ? t('Sélectionnée par sexe') : t('Standard');
      const render = () => {
        const items = (data && data.items) || [];
        const fDate = editing ? editing.event_date : GT.today();
        const fSerial = editing ? (editing.straw_serial || '') : '';
        const fType = editing ? (editing.straw_type || 'standard') : 'standard';
        const fInsem = editing ? (editing.inseminator || '') : '';
        const fDetails = editing ? (editing.details || '') : '';
        const fFertile = editing ? !!editing.is_fertile : false;

        const columns = [
          { key: 'index', label: '#', render: it => `<b>${esc(it.index)}</b>` },
          { key: 'event_date', label: t("Date d'insémination"), render: it => esc(fmt.date(it.event_date)) },
          { key: 'straw_serial', label: t('N° série paillette (semence)'), render: it => esc(it.straw_serial || '—') },
          {
            key: 'straw_type',
            label: t('Type de paillette'),
            render: it => `<span class="badge-soft ${it.straw_type === 'sexed' ? 'warn' : ''}">${esc(strawTypeLabel(it.straw_type))}</span>`,
          },
          {
            key: 'is_fertile',
            label: t('Statut'),
            render: it => it.is_fertile ? `<span class="pill pregnant">${esc(t('Fécondante'))}</span>` : '—',
          },
          {
            key: '_actions',
            label: '',
            align: 'n',
            cls: 'n row-actions',
            render: it => `<button type="button" class="btn small" data-ia-edit="${esc(it.id)}">${esc(t('Modifier'))}</button><button type="button" class="btn small ${pendingDelId === it.id ? 'danger' : 'ghost'}" data-ia-del="${esc(it.id)}">${esc(pendingDelId === it.id ? t('Confirmer') : t('Supprimer'))}</button>`,
          },
        ];

        const fields = [
          { id: 'ia-date', name: 'event_date', type: 'date', label: t("Date d'insémination") + ' *', value: fDate, required: true },
          { id: 'ia-serial', name: 'straw_serial', type: 'text', label: t('N° série paillette (semence)') + ' *', value: fSerial, placeholder: t('Ex. FR-2026-00412'), required: true },
          {
            id: 'ia-type',
            name: 'straw_type',
            type: 'select',
            label: t('Type de paillette') + ' *',
            value: fType,
            required: true,
            choices: [
              { value: 'standard', label: t('Standard') },
              { value: 'sexed', label: t('Sélectionnée par sexe') },
            ],
          },
          { id: 'ia-insem', name: 'inseminator', type: 'text', label: t('Inséminateur'), value: fInsem },
          { id: 'ia-details', name: 'details', type: 'text', label: t('Remarques'), value: fDetails, full: true },
        ];

        const extraFieldsHtml = isMultiSpecies
          ? `<div class="switch-list" style="margin-top:10px"><label class="switch-line"><input type="checkbox" id="ia-fertile" name="is_fertile"${fFertile ? ' checked' : ''}><span><b>${esc(t('Insémination fécondante (gestation)'))}</b></span></label></div>`
          : '';

        const iaThr = Number((data && data.threshold) || 4);
        const alertCfg = (data && data.alert_repeat)
          ? {
            severity: 'danger',
            title: iaThr === 4 ? t('ALERTE 4+ INSÉMINATIONS') : t('ALERTE {n}+ INSÉMINATIONS', { n: iaThr }),
            message: t('Cette femelle n’est pas gestante après {n} inséminations. Elle doit être examinée par le vétérinaire ou la paillette (semence) doit être changée.', { n: data.n_ia }),
          }
          : null;

        const panelContent = (typeof PUI.inseminationRecordsPanel === 'function')
          ? PUI.inseminationRecordsPanel({
            alert: alertCfg,
            records: items,
            columns,
            emptyTitle: t('Aucune insémination enregistrée'),
            emptyText: t('Ajoutez une insémination avec le formulaire ci-dessous.'),
            formId: 'ia-modal-form',
            errorId: 'ia-form-err',
            formTitle: editing ? t("Modifier l'insémination #{n}", { n: editing.index }) : t('Ajouter une insémination'),
            fields,
            extraFieldsHtml,
            editing: !!editing,
            cancelLabel: t('Annuler'),
            submitLabel: editing ? t('Enregistrer') : t('Ajouter'),
          })
          : '';

        dlg.classList.add('wide');
        dlg.innerHTML = html`<div class="dlg-head"><h2>${t('Inséminations — {n}', { n: data.number })}</h2><span class="badge-soft">${t('{n} insémination(s)', { n: items.length })}</span></div>
          <div class="dlg-body">${raw(panelContent)}</div>
          <div class="dlg-foot"><button type="button" class="btn primary" data-ia-close>${t('Fermer')}</button></div>`.s;

        const form = $('#ia-modal-form', dlg);
        const errEl = $('#ia-form-err', dlg);
        $('[data-ia-close]', dlg).onclick = () => dlg.close();
        const cancelEditBtn = $('#ia-cancel-edit', dlg);
        if (cancelEditBtn) {
          cancelEditBtn.onclick = () => { editing = null; render(); };
        }
        dlg.querySelectorAll('[data-ia-edit]').forEach(btnEl => {
          btnEl.onclick = () => {
            pendingDelId = null;
            editing = items.find(x => String(x.id) === String(btnEl.dataset.iaEdit)) || null;
            render();
            const inp = $('#ia-date', dlg);
            if (inp) setTimeout(() => inp.focus(), 20);
          };
        });
        dlg.querySelectorAll('[data-ia-del]').forEach(btnEl => {
          btnEl.onclick = async () => {
            const eid = +btnEl.dataset.iaDel;
            if (window.Swal && typeof window.Swal.fire === 'function') {
              const ok = await GT.confirm(t('Supprimer cette insémination ?'), { danger: true, ok: t('Supprimer') });
              if (!ok) return;
            } else if (pendingDelId !== eid) {
              pendingDelId = eid;
              render();
              return;
            }
            pendingDelId = null;
            try {
              await call('delete_animal_insemination', kind, id, eid);
              dirty = true;
              if (editing && editing.id === eid) editing = null;
              data = await call('animal_inseminations', kind, id);
              GT.toast(t('Insémination supprimée.'));
              render();
            } catch (er) {
              GT.toast(er.message, { error: true });
            }
          };
        });
        form.onsubmit = async ev => {
          ev.preventDefault();
          errEl.hidden = true;
          const fd = new FormData(form);
          const rawInput = {
            event_date: String(fd.get('event_date') || '').trim(),
            straw_serial: String(fd.get('straw_serial') || '').trim(),
            straw_type: String(fd.get('straw_type') || 'standard').trim(),
            inseminator: String(fd.get('inseminator') || '').trim(),
            details: String(fd.get('details') || '').trim(),
            is_fertile: isMultiSpecies ? !!(form.querySelector('#ia-fertile') && form.querySelector('#ia-fertile').checked) : false,
          };
          if (typeof PB.validateInseminationInput === 'function') {
            const res = PB.validateInseminationInput(rawInput, { requireStrawSerial: true });
            if (!res.ok) {
              errEl.textContent = t(res.error);
              errEl.hidden = false;
              return;
            }
            Object.assign(rawInput, res.value);
          } else {
            if (!rawInput.event_date) {
              errEl.textContent = t("La date d'insémination est obligatoire.");
              errEl.hidden = false;
              return;
            }
            if (!rawInput.straw_serial) {
              errEl.textContent = t('Le numéro de série de la paillette est obligatoire.');
              errEl.hidden = false;
              return;
            }
          }
          const payload = {
            event_date: rawInput.event_date,
            straw_serial: rawInput.straw_serial,
            straw_type: rawInput.straw_type,
            inseminator: rawInput.inseminator,
            details: rawInput.details,
          };
          if (isMultiSpecies) payload.is_fertile = !!rawInput.is_fertile;
          if (editing) payload.id = editing.id;
          try {
            await call('save_animal_insemination', kind, id, payload);
            dirty = true;
            editing = null;
            data = await call('animal_inseminations', kind, id);
            GT.toast(t('Insémination enregistrée.'));
            render();
          } catch (er) {
            errEl.textContent = er.message || t('Erreur lors de l’opération');
            errEl.hidden = false;
          }
        };
      };

      dlg.onclose = () => {
        dlg.onclose = null;
        if (dirty) {
          GT.refresh();
          if (GT.loadBadge) GT.loadBadge();
        }
      };
      render();
      if (!dlg.open) dlg.showModal();
    },
    bind(root, d) {
      const isSp = !!d.is_species || !isLegacyCattle(d.kind);
      const spLbl = speciesLabel(d);
      const pr = $('[data-print-sheet]', root);
      if (pr) pr.onclick = () => this.sheet(d);
      const qr = $('[data-show-qr]', root);
      if (qr && window.EarTagQR) {
        qr.onclick = () => {
          if (isSp && !GT.KIND[d.kind]) GT.KIND[d.kind] = spLbl;
          window.EarTagQR.openTagCard({ id: d.record.id, kind: d.kind, number: d.record.number, phase: d.summary && d.summary.phase, race: d.record.race });
        };
      }
      const iaBtn = $('[data-inseminations]', root);
      if (iaBtn) iaBtn.onclick = () => this.openInseminationsModal(d.kind, d.record.id);

      if (isSp) {
        const hlBtn = $('[data-sp-health]', root);
        if (hlBtn) {
          hlBtn.onclick = () => GT.form({
            title: t('Nouvelle intervention sanitaire'),
            wide: true,
            values: { event_date: GT.today(), event_type: 'treatment', title: '' },
            fields: [
              { name: 'event_date', type: 'date', label: t('Date'), required: true },
              { name: 'title', label: t('Libellé du soin'), required: true },
              { name: 'event_type', type: 'choice', label: t('Type'), choices: [
                { value: 'treatment', label: t('Traitement') },
                { value: 'vaccination', label: t('Vaccination') },
                { value: 'vet_visit', label: t('Visite vétérinaire') },
                { value: 'disease', label: t('Maladie') },
              ] },
              { name: 'treatment', label: t('Traitement / Protocole') },
              { name: 'withdrawal_until', type: 'date', label: t('Délai d’attente jusqu’au') },
              { name: 'cost', type: 'number', step: '1', label: t('Coût (DA)') },
              { name: 'notes', type: 'textarea', label: t('Notes') },
            ],
            onSubmit: v => call('save_species_health', Object.assign({}, v, { animal_type_code: d.kind, animal_ref_id: d.record.id })),
            done: t('Intervention sanitaire enregistrée.'),
          });
        }
        const wtBtn = $('[data-sp-weight]', root);
        if (wtBtn) {
          wtBtn.onclick = () => GT.form({
            title: t('Nouvelle pesée'),
            values: { day: GT.today(), weight: '', notes: '' },
            fields: [
              { name: 'day', type: 'date', label: t('Date de pesée'), required: true },
              { name: 'weight', type: 'number', step: '0.1', label: t('Poids (kg)'), required: true },
              { name: 'notes', label: t('Notes') },
            ],
            onSubmit: v => call('save_species_weight', d.kind, Object.assign({}, v, { animal_id: d.record.id })),
            done: t('Pesée enregistrée.'),
          });
        }
        const tkBtn = $('[data-sp-task]', root);
        if (tkBtn) {
          tkBtn.onclick = () => GT.form({
            title: t('Nouvelle tâche'),
            wide: true,
            values: { due_date: GT.today(), title: '', details: '' },
            fields: [
              { name: 'title', label: t('Tâche'), required: true, placeholder: t('Parage, contrôle, traitement…') },
              { name: 'due_date', type: 'date', label: t('Échéance'), required: true },
              { name: 'details', type: 'textarea', label: t('Détails') },
            ],
            onSubmit: v => call('save_species_task', Object.assign({}, v, { animal_type: d.kind, animal_id: d.record.id })),
            done: t('Tâche enregistrée.'),
          });
        }
        const edBtn = $('[data-sp-edit]', root);
        if (edBtn) {
          edBtn.onclick = () => {
            const rec = d.record || {};
            const ss = d.species_settings || {};
            const lm = ss.list_meta || {};
            const labels = lm.labels || {};
            const divs = lm.divisions || {};
            const sexList = Array.isArray(divs.sex) && divs.sex.length
              ? divs.sex
              : [{ key: 'Femelle', label_fr: 'Femelle', label_ar: 'أنثى' }, { key: 'Mâle', label_fr: 'Mâle', label_ar: 'ذكر' }, { key: 'Mixte', label_fr: 'Mixte', label_ar: 'مختلط' }];
            const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
            const optLbl = it => (lang === 'ar' ? (it.label_ar || it.label_fr || it.key) : (it.label_fr || it.label_ar || it.key));
            const habChoices = [{ value: '', label: '—' }].concat((d.habitats || []).map(h => ({ value: String(h.id), label: `${h.code}${h.name ? ' — ' + h.name : ''}` })));
            const mods = ss.modules || {};
            const fmc = globalThis.FarmModuleCommon || {};
            const lotLabels = fmc.SHEEP_LOT_LABELS || {};
            const fields = [
              { name: 'tag_or_batch', label: t(labels.tag_field || 'N° boucle / code lot'), required: true },
              { name: 'name', label: t(labels.name_field || 'Nom / Désignation') },
              { name: 'breed', label: t(labels.breed_field || 'Race / Souche') },
              { name: 'sex', type: 'choice', label: t('Sexe'), choices: [{ value: '', label: '—' }].concat(sexList.map(it => ({ value: it.key, label: optLbl(it) }))) },
              { name: 'birth_or_stock_date', type: 'date', label: t(labels.date_field || 'Naissance / Entrée') },
              { name: 'count', type: 'number', step: '1', label: t('Effectif'), required: true },
              { name: 'avg_weight_kg', type: 'number', step: '0.1', label: t('Poids moyen (kg)') },
              { name: 'pen_id', type: 'choice', label: t(lm.habitat_singular || 'Enclos'), choices: habChoices },
              { name: 'status', type: 'choice', label: t('Statut'), choices: [{ value: 'active', label: t('Actif') }, { value: 'closed', label: t('Clôturé') }, { value: 'sold', label: t('Vendu') }, { value: 'sick', label: t('Malade') }, { value: 'deceased', label: t('Décédé') }] },
              { name: 'color', label: t('Couleur') },
              { name: 'group_name', label: t('Groupe') },
              { name: 'notes', type: 'textarea', label: t('Notes') },
            ];
            if (mods.sheep_program || Object.keys(lotLabels).length) {
              fields.push({ name: 'lot', type: 'choice', label: t('Lot / Catégorie ovin'), choices: [{ value: '', label: '—' }].concat(Object.entries(lotLabels).map(([k, l]) => ({ value: k, label: t(l) }))) });
            }
            if (mods.genealogy || mods.sheep_program) {
              const others = Array.isArray(d.all_animals) ? d.all_animals : [];
              fields.push(
                { name: 'dam_id', type: 'choice', label: t('Mère (généalogie)'), choices: [{ value: '', label: '—' }].concat(others.filter(a => !a.sex || a.sex === 'Femelle').map(a => ({ value: String(a.id), label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` }))) },
                { name: 'sire_id', type: 'choice', label: t('Père (généalogie)'), choices: [{ value: '', label: '—' }].concat(others.filter(a => !a.sex || a.sex === 'Mâle').map(a => ({ value: String(a.id), label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` }))) },
                { name: 'sire_ref', label: t('Père (N° animal)') },
                { name: 'dam_ref', label: t('Mère (N° animal)') },
              );
            }
            GT.form({
              title: t('Modifier le sujet / lot'),
              wide: true,
              values: Object.assign({}, rec, {
                pen_id: rec.pen_id == null ? '' : String(rec.pen_id),
                dam_id: rec.dam_id == null ? '' : String(rec.dam_id),
                sire_id: rec.sire_id == null ? '' : String(rec.sire_id),
                status: String(rec.status || 'active').toLowerCase() === 'dead' ? 'deceased' : (rec.status || 'active'),
              }),
              fields,
              onSubmit: v => call('save_species_animal', Object.assign({}, v, { id: rec.id, animal_type_code: d.kind })),
              done: t('Enregistrement sauvegardé.'),
            });
          };
        }
        const dlBtn = $('[data-sp-del]', root);
        if (dlBtn) {
          dlBtn.onclick = async () => {
            if (!await GT.confirm(t('Supprimer définitivement la fiche {n} ?', { n: d.record.number }), { danger: true, ok: t('Supprimer') })) return;
            try {
              await call('delete_animal', d.kind, d.record.id);
              GT.toast(t('Fiche supprimée.'));
              location.hash = '#/species/' + d.kind + '/list';
            } catch (er) { GT.toast(er.message, { error: true }); }
          };
        }
      }

      const host = $('#events-table', root);
      if (!host) return;
      host.addEventListener('click', async e => {
        const b = e.target.closest('[data-del-event]'); if (!b) return;
        e.preventDefault(); e.stopPropagation();
        if (!await GT.confirm(t('Supprimer cet événement ?'), { danger: true, ok: t('Supprimer') })) return;
        try {
          const src = b.dataset.eventSource || '';
          if (src === 'species_health') {
            await call('delete_species_health', +b.dataset.delEvent);
            GT.toast(t('Intervention supprimée.'));
          } else if (src === 'species_insemination') {
            await call('delete_animal_insemination', d.kind, d.record.id, +b.dataset.delEvent);
            GT.toast(t('Insémination supprimée.'));
          } else {
            await call('delete_event', +b.dataset.delEvent);
            GT.toast(t('Événement supprimé.'), { undo: true });
          }
          GT.refresh();
        } catch (er) { GT.toast(er.message, { error: true }); }
      });
    },
    lineageBlock(parents, offspringList) {
      const p = parents || {};
      const items = [];
      if (p.dam) items.push({ node: p.dam, role: t('Mère') });
      if (p.sire) items.push({ node: p.sire, role: t('Père') });
      const off = Array.isArray(offspringList) ? offspringList : [];
      if (!items.length && !off.length) return '';
      return section(t('Ascendance & descendance'), html`<div class="tag-row">
        ${items.map(it => html`<div style="text-align:center">${tag(it.node, { size: 'sm', plain: 1 })}<div class="muted" style="font-size:13px">${it.role}</div></div>`)}
        ${off.map(c => html`<div style="text-align:center">${tag(c, { size: 'sm', plain: 1 })}<div class="muted" style="font-size:13px">${c.sex ? t(c.sex) : t('Descendance')}</div></div>`)}
      </div>`);
    },
    offspring(list) {
      if (!list.length) return '';
      return section(t('Descendance'), html`<div class="tag-row">${list.map(c => html`<div style="text-align:center">${tag(c, { size: 'sm', plain: 1 })}<div class="muted" style="font-size:13px">${c.sex ? t(c.sex) : ''}</div></div>`)}</div>`);
    },
    tasks(list, kind, isSp) {
      const open = list.filter(x => !x.completed);
      const route = isSp ? `#/species/${kind}/tasks` : `#/herd/tasks/${kind || 'cow'}`;
      const manage = html`<div class="toolbar" style="margin-bottom:8px"><button type="button" class="btn small" data-go="${route}">${t('Gérer les tâches')}</button></div>`;
      return section(t('Tâches'), html`${manage}${open.length ? html`${open.map(x => html`<div class="row-line"><button class="tick agenda-tick" style="width:24px;height:24px;border-radius:50%;border:2px solid var(--ink-3);background:none;cursor:pointer" data-do="done:${x.id}" aria-label="${t('Marquer comme terminée')}"></button><div class="grow"><b>${x.title}</b><div class="sub">${fmt.date(x.due_date)}</div></div></div>`)}` : html`<p class="muted">${t('Aucune tâche ouverte.')}</p>`}`);
    },
  };

  GT.openInseminationsModal = (kind, id) => P.animal.openInseminationsModal(kind, id);

  P.repro = {
    title: () => t('Reproduction'),
    load: () => call('repro'),
    view(d) {
      const k = d.kpis, pipe = [['open', 'Vides', 'Ni chaleur ni IA enregistrée'], ['heat', 'En chaleur', 'À inséminer'], ['inseminated', 'Inséminées', 'En attente de diagnostic'], ['pregnant', 'Gestantes', 'Triées par date de vêlage'], ['dry', 'Taries', 'En préparation au vêlage']];
      const cap = r => r.phase === 'pregnant' && r.days_to_calving != null ? html`<div class="cap" style="font-size:12.5px;color:var(--ink-3);text-align:center">${r.days_to_calving < 0 ? fmt.late(r.days_to_calving) : fmt.rel(r.days_to_calving)}</div>` : r.phase === 'inseminated' ? html`<div class="cap" style="font-size:12.5px;color:var(--ink-3);text-align:center">${r.alerts.length ? t('à diagnostiquer') : ''}</div>` : '';
      const PIPE_MAX = 6, DUE_MAX = 5, HEIFER_MAX = 12;
      return html`${head(t('Reproduction'), t('Où en est chaque vache dans son cycle.'), btn('event', t('Enregistrer un événement'), 'primary', 'plus'))}
        ${globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar ? globalThis.FarmLegoBlocks.renderCowsSectionBar('list') : ''}
        <dl class="kpi-strip">
          <div><dt>${t('Vêlage à première chaleur')}</dt><dd>${sub('', k.avg_ivc1)}<small>${t('jours')}</small></dd></div><div><dt>${t('Vêlage à première IA')}</dt><dd>${sub('', k.avg_vi1)}<small>${t('jours')}</small></dd></div>
          <div><dt>${t('Vêlage à IA fécondante')}</dt><dd>${sub('', k.avg_vif)}<small>${t('jours')}</small></dd></div><div><dt>${t('Entre deux vêlages')}</dt><dd>${sub('', k.avg_ivv)}<small>${t('jours')}</small></dd></div></dl>
        ${section(t('Cycle du troupeau'), html`<div class="pipeline">${pipe.map(([p, title, desc]) => {
          const list = d.pipeline[p] || [];
          return html`<div class="pipe pipe-${p}"><h3>${t(title)}<span class="num">${list.length}</span></h3><p>${t(desc)}</p>
            <div class="tags">${list.slice(0, PIPE_MAX).map(r => html`<div>${tag(r, { size: 'sm', plain: 0 })}${cap(r)}</div>`)}${list.length ? '' : html`<span class="muted">—</span>`}</div>
            ${list.length > PIPE_MAX ? html`<div class="panel-foot">${moreBtn('repro-pipe:' + p, list.length, PIPE_MAX)}</div>` : ''}</div>`;
        })}</div>`)}
        <div class="cols two">
          ${panel(t('Vêlages attendus'), html`<div class="legend-inline"><span><i style="background:${COLORS.cow}"></i>${t('Vaches')}</span><span><i style="background:${COLORS.heifer}"></i>${t('Génisses')}</span></div>${chartBars({ items: d.calendar.map(m => ({ label: monthYearLabel(m), values: [m.cows, m.heifers] })), colors: [COLORS.cow, COLORS.heifer], height: 210, w: 600, label: t('Vêlages attendus') })}`, { cls: 'fixed-sm' })}
          ${panel(t('Prochains vêlages'), d.due.length ? html`${d.due.slice(0, DUE_MAX).map(r => html`<div class="row-line">${tag(r, { size: 'sm', plain: 1 })}<div class="grow"><b>${fmt.date(r.exp_calving, { day: 'numeric', month: 'long' })}</b><div class="sub">${t(GT.KIND[r.kind])}</div></div><span class="${r.days_to_calving < 0 ? 'pill red' : 'muted'}">${r.days_to_calving < 0 ? fmt.late(r.days_to_calving) : fmt.rel(r.days_to_calving)}</span></div>`)}` : html`<p class="muted">${t('Aucun vêlage prévu : enregistrez les IA fécondantes.')}</p>`,
            { cls: 'fixed-sm', aside: d.due.length ? `${d.due.length}` : '', foot: moreBtn('repro-due', d.due.length, DUE_MAX) })}
        </div>
        ${d.heifers.length ? section(t('Génisses'), panel('', html`<div class="tag-row wide">${d.heifers.slice(0, HEIFER_MAX).map(r => tag(r, { size: 'sm' }))}</div>`, { foot: moreBtn('repro-heifers', d.heifers.length, HEIFER_MAX) }), d.heifers.length) : ''}
        ${section(t('Derniers événements'), d.recent.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Animal')}</th><th>${t('Événement')}</th><th>${t('Détails')}</th></tr></thead><tbody>
          ${d.recent.map(e => html`<tr data-go="#/animal/${e.animal_type}/${e.animal_id}"><td>${fmt.date(e.date)}</td><td>${e.number || '—'}</td><td>${evLabel(e.type)}</td><td>${[e.sire, e.result ? t(e.result) : '', e.details].filter(Boolean).join(' · ')}</td></tr>`)}</tbody></table></div>` : GT.empty(t('Aucun événement'), t('Les inséminations, chaleurs et vêlages apparaîtront ici.')))}`;
    },
    bind(root, d) {
      const cap = r => r.phase === 'pregnant' && r.days_to_calving != null ? `<div style="font-size:12px;color:var(--ink-3);text-align:center">${esc(r.days_to_calving < 0 ? fmt.late(r.days_to_calving) : fmt.rel(r.days_to_calving))}</div>` : '';
      const titles = { open: 'Vides', heat: 'En chaleur', inseminated: 'Inséminées', pregnant: 'Gestantes', dry: 'Taries' };
      root.addEventListener('click', e => {
        const more = e.target.closest('[data-more]');
        if (!more) return;
        const [kind, arg] = more.dataset.more.split(':');
        if (kind === 'repro-pipe') {
          const list = d.pipeline[arg] || [];
          GT.openListModal(`${t(titles[arg] || arg)} (${list.length})`,
            `<div class="tag-row">${list.map(r => `<div>${tag(r, { size: 'sm', plain: 0 }).s}${cap(r)}</div>`).join('')}</div>`, true);
        } else if (kind === 'repro-due') {
          GT.openListModal(t('Liste complète — {t}', { t: t('Prochains vêlages') }),
            d.due.map(r => html`<div class="row-line">${tag(r, { size: 'sm', plain: 1 })}<div class="grow"><b>${fmt.date(r.exp_calving, { day: 'numeric', month: 'long' })}</b><div class="sub">${t(GT.KIND[r.kind])}</div></div><span class="${r.days_to_calving < 0 ? 'pill red' : 'muted'}">${r.days_to_calving < 0 ? fmt.late(r.days_to_calving) : fmt.rel(r.days_to_calving)}</span></div>`.s).join(''), false);
        } else if (kind === 'repro-heifers') {
          GT.openListModal(`${t('Génisses')} (${d.heifers.length})`,
            `<div class="tag-row">${d.heifers.map(r => tag(r, { size: 'sm' }).s).join('')}</div>`, true);
        }
      });
    },
  };

  P.health = {
    title: () => t('Santé'),
    async load(kind) {
      if (kind === 'tasks') return { kind: 'tasks', tasks: await P.tasks.load('cow') };
      const [data, spec] = await Promise.all([call('health'), call('form_spec', 'health_campaigns')]);
      return Object.assign({}, data, { spec, kind: 'health' });
    },
    view(d) {
      if (d.kind === 'tasks') {
        return P.tasks.view(d.tasks, false);
      }
      const scc = d.scc.map(x => ({ x: fmt.parse(x.day).getTime(), y: x.value, tip: `<b>${fmt.int(x.value)}</b> ${esc(t('/ml'))} · ${esc(x.number || '')} · ${esc(fmt.date(x.day))}` }));
      const WD_MAX = 5, EV_MAX = 12, CAMP_MAX = 4, WATCH_MAX = 6;
      const ranking = Array.isArray(d.ranking) ? d.ranking : [];
      return html`${head(t('Santé'), t('Maladies, traitements, vaccinations et délais d\'attente.'), html`${btn('health', t('Enregistrer un événement'), 'primary', 'plus')}<button class="btn" data-campaign-add>${t('Nouvelle campagne')}</button>`)}
        ${globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar ? globalThis.FarmLegoBlocks.renderCowsSectionBar('health') : ''}
        <div id="health-intervention-slot"></div>
        ${section(t("Lait à écarter"), panel('', d.withdrawals.length ? html`${d.withdrawals.slice(0, WD_MAX).map(w => html`<div class="row-line">${tag({ id: w.animal_id, kind: w.animal_type, number: w.animal_number, phase: 'open' }, { size: 'sm', plain: 1 })}<div class="grow"><b>${evLabel(w.event_type)}</b><div class="sub">${w.details || ''}</div></div><span class="pill red">${t("jusqu'au {d}", { d: fmt.date(w.withdrawal_until, { day: 'numeric', month: 'long' }) })}</span></div>`)}` : html`<p class="muted">${t("Aucun délai d'attente en cours : tout le lait peut être livré.")}</p>`,
          { foot: moreBtn('health-wd', d.withdrawals.length, WD_MAX) }), d.withdrawals.length || '')}
        <div class="cols two">
          ${panel(t('Historique'), d.events.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Animal')}</th><th>${t('Type')}</th><th>${t('Détails')}</th></tr></thead><tbody>
            ${d.events.slice(0, EV_MAX).map(e => html`<tr data-go="#/animal/${e.animal_type}/${e.animal_id}"><td>${fmt.date(e.date)}</td><td>${e.number || '—'}</td><td><span class="pill red">${evLabel(e.type)}</span></td><td>${[e.details, e.scc != null ? fmt.int(e.scc) + ' ' + t('/ml') : ''].filter(Boolean).join(' · ')}</td></tr>`)}</tbody></table></div>` : GT.empty(t('Aucun événement sanitaire'), t('Les traitements et vaccinations apparaîtront ici.')),
            { cls: 'fixed-panel', aside: d.events.length ? `${d.events.length}` : '', foot: moreBtn('health-ev', d.events.length, EV_MAX) })}
          <div class="stack">
            ${panel(t('Cellules somatiques'), scc.length ? chartLine({ points: scc, color: COLORS.red, markers: true, w: 480, height: 185, xLabels: scc.length > 1 ? [scc[0], scc[scc.length - 1]].map((p, i) => ({ x: p.x, label: fmt.dayMonth(d.scc[i ? d.scc.length - 1 : 0].day) })) : [], yFmt: v => fmt.int(v / 1000) + 'k', label: t('Cellules somatiques') }) : html`<p class="muted">${t('Aucun comptage enregistré.')}</p>`, { cls: 'fixed-sm' })}
            ${panel(t('Campagnes sanitaires'), html`<div id="campaign-list">${d.campaigns.length ? d.campaigns.slice(0, CAMP_MAX).map(c => html`<div class="row-line"><div class="grow"><b>${c.title}</b><div class="sub">${t(c.campaign_type || '')}${c.notes ? ' · ' + c.notes : ''}</div></div><span class="muted">${fmt.date(c.campaign_date)}</span><button class="btn small" data-campaign-edit="${c.id}">${t('Modifier')}</button><button class="btn small ghost" data-campaign-del="${c.id}">${t('Supprimer')}</button></div>`) : html`<p class="muted">${t('Aucune campagne planifiée.')}</p>`}</div>`,
              { cls: 'fixed-sm', aside: d.campaigns.length ? `${d.campaigns.length}` : '', foot: moreBtn('health-camp', d.campaigns.length, CAMP_MAX) })}
          </div>
        </div>
        <div style="margin-top:20px">
          ${panel(t('Vaches à surveiller'), ranking.length ? html`${ranking.slice(0, WATCH_MAX).map(r => html`<div class="row-line"><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${r.id}">${r.number}</a><div class="grow"><b>${r.avg != null ? t('{v} L/j', { v: fmt.num(r.avg) }) : t('Pas de lait')}</b><div class="sub">${t('{n} IA · {m} problème(s)', { n: r.services, m: r.issues })}</div></div><span class="badge-soft ${r.score > 3 ? 'bad' : r.score ? 'warn' : 'ok'}">${t('Score {n}', { n: r.score })}</span></div>`)}` : html`<p class="muted">${t('Aucune vache.')}</p>`,
            { cls: 'fixed-sm', aside: ranking.length ? `${ranking.length}` : '', foot: moreBtn('health-watch', ranking.length, WATCH_MAX) })}
        </div>`;
    },
    bind(root, d) {
      if (d.kind === 'tasks') { P.tasks.bind(root, d.tasks); return; }
      $('[data-campaign-add]', root).onclick = () => recordForm(d.spec, null, { noun: t('campagne') });
      $('#campaign-list', root).addEventListener('click', async e => {
        const edit = e.target.closest('[data-campaign-edit]');
        if (edit) { const row = d.campaigns.find(x => String(x.id) === edit.dataset.campaignEdit); if (row) recordForm(d.spec, row, { noun: t('campagne') }); return; }
        const del = e.target.closest('[data-campaign-del]');
        if (!del) return;
        if (!await GT.confirm(t('Supprimer cette campagne ?'), { danger: true, ok: t('Supprimer') })) return;
        try { await call('delete_record', 'health_campaigns', +del.dataset.campaignDel); GT.toast(t('Campagne supprimée.'), { undo: true }); GT.refresh(); }
        catch (er) { GT.toast(er.message, { error: true }); }
      });
      root.addEventListener('click', e => {
        const more = e.target.closest('[data-more]');
        if (!more) return;
        const kind = more.dataset.more;
        if (kind === 'health-wd') {
          GT.openListModal(t('Liste complète — {t}', { t: t('Lait à écarter') }),
            d.withdrawals.map(w => html`<div class="row-line">${tag({ id: w.animal_id, kind: w.animal_type, number: w.animal_number, phase: 'open' }, { size: 'sm', plain: 1 })}<div class="grow"><b>${evLabel(w.event_type)}</b><div class="sub">${w.details || ''}</div></div><span class="pill red">${t("jusqu'au {d}", { d: fmt.date(w.withdrawal_until, { day: 'numeric', month: 'long' }) })}</span></div>`.s).join(''), true);
        } else if (kind === 'health-ev') {
          GT.openListModal(t('Liste complète — {t}', { t: t('Historique') }),
            `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Date'))}</th><th>${esc(t('Animal'))}</th><th>${esc(t('Type'))}</th><th>${esc(t('Détails'))}</th></tr></thead><tbody>${d.events.map(ev => html`<tr data-go="#/animal/${ev.animal_type}/${ev.animal_id}"><td>${fmt.date(ev.date)}</td><td>${ev.number || '—'}</td><td><span class="pill red">${evLabel(ev.type)}</span></td><td>${[ev.details, ev.scc != null ? fmt.int(ev.scc) + ' ' + t('/ml') : ''].filter(Boolean).join(' · ')}</td></tr>`.s).join('')}</tbody></table></div>`, true);
        } else if (kind === 'health-camp') {
          GT.openListModal(t('Liste complète — {t}', { t: t('Campagnes sanitaires') }),
            d.campaigns.map(c => html`<div class="row-line"><div class="grow"><b>${c.title}</b><div class="sub">${t(c.campaign_type || '')}${c.notes ? ' · ' + c.notes : ''}</div></div><span class="muted">${fmt.date(c.campaign_date)}</span></div>`.s).join(''), true);
        } else if (kind === 'health-watch') {
          const ranking = Array.isArray(d.ranking) ? d.ranking : [];
          GT.openListModal(t('Liste complète — {t}', { t: t('Vaches à surveiller') }),
            ranking.map(r => html`<div class="row-line"><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${r.id}">${r.number}</a><div class="grow"><b>${r.avg != null ? t('{v} L/j', { v: fmt.num(r.avg) }) : t('Pas de lait')}</b><div class="sub">${t('{n} IA · {m} problème(s)', { n: r.services, m: r.issues })}</div></div><span class="badge-soft ${r.score > 3 ? 'bad' : r.score ? 'warn' : 'ok'}">${t('Score {n}', { n: r.score })}</span></div>`.s).join(''), true);
        }
      });
      if (GT.runInterventions && Array.isArray(d.scc) && d.scc.length) {
        const lastScc = Number(d.scc[d.scc.length - 1].value || 0);
        if (lastScc > 0) GT.runInterventions('health_log', { scc_value: lastScc }, $('#health-intervention-slot', root));
      }
    },
  };

})();
