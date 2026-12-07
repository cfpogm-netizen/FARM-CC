/* Pages Animal, Reproduction & Santé — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, tag, phasePill, alertPills, icon, P, call, chartLine, chartBars, COLORS, num, sub, dateLabels, monthYearLabel, seriesPts, head, btn, section, panel, moreBtn, evLabel, histLabel, recordForm, sheetTable, sheetFacts } = PageCommon;

  P.animal = {
    title: d => `${t(GT.KIND[d.kind])} ${d.record.number}`,
    async load(kind, id) {
      const [data, form, photo] = await Promise.all([
        call('animal', kind, +id), call('animal_form', kind),
        call('animal_photo', kind, +id).catch(() => ({ url: null }))]);
      return Object.assign({}, data, { form, photo: photo && photo.url });
    },
    view(d) {
      const r = d.record, s = d.summary, kind = d.kind, id = r.id;
      const fact = (l, v) => html`<div><dt>${l}</dt><dd>${v}</dd></div>`;
      const facts = kind === 'cow' ? [fact(t('Race'), r.race || '—'), fact(t('Lactation'), r.lactation_no ? '#' + r.lactation_no : '—'), fact(t('Poids'), s.weight != null ? fmt.num(s.weight) + ' ' + t('kg') : '—'), fact(t('Dernier vêlage'), fmt.date(r.last_calving)),
        fact(t('Jours en lait'), s.days_since_calving != null ? fmt.int(s.days_since_calving) : '—'), fact(t('Vêlage prévu'), s.exp_calving ? fmt.date(s.exp_calving) : '—'), fact(t('Tarissement prévu'), s.exp_dry ? fmt.date(s.exp_dry) : '—')]
        : kind === 'heifer' ? [fact(t('Naissance'), fmt.date(r.birth)), fact(t('Âge'), s.age_months != null ? t('{n} mois', { n: fmt.num(s.age_months) }) : '—'), fact(t('IA'), fmt.int(s.n_ia)), fact(t('Vêlage prévu'), s.exp_calving ? fmt.date(s.exp_calving) : '—')]
        : [fact(t('Sexe'), r.sex ? t(r.sex) : '—'), fact(t('Mère'), r.mother || '—'), fact(t('Naissance'), fmt.date(r.birth)), fact(t('Âge'), s.age_months != null ? t('{n} mois', { n: fmt.num(s.age_months) }) : '—'), fact(t('Sevrage prévu'), s.weaning_date ? fmt.date(s.weaning_date) : '—')];
      const actions = html`${kind !== 'calf' ? btn(`event:${kind}:${id}`, t('Événement'), 'primary', 'plus') : ''}${kind !== 'calf' ? html`<button type="button" class="btn" data-inseminations="${kind}:${id}">${t('Inséminations')}</button>` : ''}${btn(`health:${kind}:${id}`, t('Santé'))}${btn(`weight:${kind}:${id}`, t('Pesée'))}${btn(`task:${kind}:${id}`, t('Tâche'))}${kind === 'cow' ? btn(`cowmilk:cow:${id}`, t('Lait du jour')) : ''}
        ${btn(`animaledit:${kind}:${id}`, t('Modifier la fiche'))}${btn(`photo:${kind}:${id}`, d.photo ? t('Changer la photo') : t('Ajouter une photo'))}<button type="button" class="btn" data-show-qr>${icon('qrcode')}${t('QR Boucle')}</button><button class="btn" data-print-sheet>${t('Imprimer la fiche')}</button>${btn(`delanimal:${kind}:${id}`, t('Supprimer'), 'ghost')}`;
      return html`<div class="crumb"><a data-go="#/herd/${kind}">← ${t({ cow: 'Vaches', heifer: 'Génisses', calf: 'Veaux' }[kind])}</a></div>
        <div class="profile-head">${d.photo ? html`<img class="profile-photo" src="${d.photo}" alt="${t('Photo de {n}', { n: r.number })}">` : ''}${tag({ id, kind, number: r.number, phase: s.phase, alerts: [] }, { size: 'lg', plain: 1 })}
          <div class="who"><h1>${t(GT.KIND[kind])} ${r.number}</h1><div style="margin-top:8px">${phasePill(s.phase)} ${alertPills(s.alerts)}</div><dl class="facts">${facts}</dl></div>
          <div class="actions">${actions}</div></div>
        ${r.notes ? html`<div class="note">${r.notes}</div>` : ''}
        <div class="cols two">
          ${section(t('Parcours'), this.timeline(d.history))}
          <div>${kind === 'cow' ? this.milkBlock(d.milk) : ''}${this.weightBlock(d.weights)}${this.eventsBlock(d.events)}${kind === 'cow' ? this.offspring(d.offspring) : ''}${this.tasks(d.tasks, kind)}</div>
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
          <td class="n"><button class="btn small ghost" data-del-event="${e.id}">${t('Supprimer')}</button></td></tr>`)}</tbody></table></div>`, t('{n}', { n: rows.length }));
    },
    sheet(d) {
      const r = d.record, s = d.summary, kind = d.kind;
      const info = [[t('Catégorie'), t(GT.KIND[kind])], [t('Numéro'), r.number],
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
      return GT.printDoc(t('Fiche {k} n° {n}', { k: t(GT.KIND[kind]).toLowerCase(), n: r.number }), t('Historique et production'), body, false);
    },
    async openInseminationsModal(kind, id) {
      const dlg = $('#dlg');
      if (!dlg) return;
      let data = await call('animal_inseminations', kind, id);
      let editing = null;
      let dirty = false;
      let pendingDelId = null;

      const strawTypeLabel = v => v === 'sexed' ? t('Sélectionnée par sexe') : t('Standard');
      const render = () => {
        const items = (data && data.items) || [];
        const alertBanner = data && data.alert_repeat
          ? html`<div class="alert-band" role="alert" style="margin-bottom:4px">${icon('warn')}<div><b>${t('ALERTE 4+ INSÉMINATIONS')}</b><div>${t('Cette femelle n’est pas gestante après {n} inséminations. Elle doit être examinée par le vétérinaire ou la paillette (semence) doit être changée.', { n: data.n_ia })}</div></div></div>`
          : '';
        const tableHtml = items.length
          ? html`<div class="table-wrap"><table class="t"><thead><tr><th>#</th><th>${t("Date d'insémination")}</th><th>${t('N° série paillette (semence)')}</th><th>${t('Type de paillette')}</th><th>${t('Statut')}</th><th></th></tr></thead><tbody>
              ${items.map(it => html`<tr class="static">
                <td><b>${it.index}</b></td>
                <td>${fmt.date(it.event_date)}</td>
                <td>${it.straw_serial || '—'}</td>
                <td><span class="badge-soft ${it.straw_type === 'sexed' ? 'warn' : ''}">${strawTypeLabel(it.straw_type)}</span></td>
                <td>${it.is_fertile ? html`<span class="pill pregnant">${t('Fécondante')}</span>` : '—'}</td>
                <td class="n row-actions">
                  <button type="button" class="btn small" data-ia-edit="${it.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ${pendingDelId === it.id ? 'danger' : 'ghost'}" data-ia-del="${it.id}">${pendingDelId === it.id ? t('Confirmer') : t('Supprimer')}</button>
                </td>
              </tr>`)}
            </tbody></table></div>`
          : GT.empty(t('Aucune insémination enregistrée'), t('Ajoutez une insémination avec le formulaire ci-dessous.'));

        const fDate = editing ? editing.event_date : GT.today();
        const fSerial = editing ? (editing.straw_serial || '') : '';
        const fType = editing ? (editing.straw_type || 'standard') : 'standard';
        const fInsem = editing ? (editing.inseminator || '') : '';
        const fDetails = editing ? (editing.details || '') : '';

        dlg.classList.add('wide');
        dlg.innerHTML = html`<div class="dlg-head"><h2>${t('Inséminations — {n}', { n: data.number })}</h2><span class="badge-soft">${t('{n} insémination(s)', { n: items.length })}</span></div>
          <div class="dlg-body">
            ${alertBanner}
            ${tableHtml}
            <form id="ia-modal-form" class="ia-form-box" novalidate>
              <h3>${editing ? t("Modifier l'insémination #{n}", { n: editing.index }) : t('Ajouter une insémination')}</h3>
              <div class="form-error" id="ia-form-err" hidden></div>
              <div class="grid-2">
                <div class="fld">
                  <label for="ia-date">${t("Date d'insémination")} *</label>
                  <input id="ia-date" name="event_date" type="date" value="${fDate}" required>
                </div>
                <div class="fld">
                  <label for="ia-serial">${t('N° série paillette (semence)')} *</label>
                  <input id="ia-serial" name="straw_serial" type="text" value="${fSerial}" placeholder="${t('Ex. FR-2026-00412')}" required>
                </div>
                <div class="fld">
                  <label for="ia-type">${t('Type de paillette')} *</label>
                  <select id="ia-type" name="straw_type" required>
                    <option value="standard" ${fType === 'standard' ? raw('selected') : ''}>${t('Standard')}</option>
                    <option value="sexed" ${fType === 'sexed' ? raw('selected') : ''}>${t('Sélectionnée par sexe')}</option>
                  </select>
                </div>
                <div class="fld">
                  <label for="ia-insem">${t('Inséminateur')}</label>
                  <input id="ia-insem" name="inseminator" type="text" value="${fInsem}">
                </div>
              </div>
              <div class="fld" style="margin-top:10px">
                <label for="ia-details">${t('Remarques')}</label>
                <input id="ia-details" name="details" type="text" value="${fDetails}">
              </div>
              <div class="ia-form-actions">
                ${editing ? html`<button type="button" class="btn" id="ia-cancel-edit">${t('Annuler')}</button>` : ''}
                <button type="submit" class="btn primary">${editing ? t('Enregistrer') : t('Ajouter')}</button>
              </div>
            </form>
          </div>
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
          const eventDate = String(fd.get('event_date') || '').trim();
          const strawSerial = String(fd.get('straw_serial') || '').trim();
          const strawType = String(fd.get('straw_type') || 'standard').trim();
          if (!eventDate) {
            errEl.textContent = t("La date d'insémination est obligatoire.");
            errEl.hidden = false;
            return;
          }
          if (!strawSerial) {
            errEl.textContent = t('Le numéro de série de la paillette est obligatoire.');
            errEl.hidden = false;
            return;
          }
          const payload = {
            event_date: eventDate,
            straw_serial: strawSerial,
            straw_type: strawType,
            inseminator: String(fd.get('inseminator') || '').trim(),
            details: String(fd.get('details') || '').trim(),
          };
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
      const pr = $('[data-print-sheet]', root);
      if (pr) pr.onclick = () => this.sheet(d);
      const qr = $('[data-show-qr]', root);
      if (qr && window.EarTagQR) qr.onclick = () => window.EarTagQR.openTagCard({ id: d.record.id, kind: d.kind, number: d.record.number, phase: d.summary && d.summary.phase, race: d.record.race });
      const iaBtn = $('[data-inseminations]', root);
      if (iaBtn) iaBtn.onclick = () => this.openInseminationsModal(d.kind, d.record.id);
      const host = $('#events-table', root);
      if (!host) return;
      host.addEventListener('click', async e => {
        const b = e.target.closest('[data-del-event]'); if (!b) return;
        e.preventDefault(); e.stopPropagation();
        if (!await GT.confirm(t('Supprimer cet événement ?'), { danger: true, ok: t('Supprimer') })) return;
        try {
          await call('delete_event', +b.dataset.delEvent);
          GT.toast(t('Événement supprimé.'), { undo: true });
          GT.refresh();
        } catch (er) { GT.toast(er.message, { error: true }); }
      });
    },
    offspring(list) {
      if (!list.length) return '';
      return section(t('Descendance'), html`<div class="tag-row">${list.map(c => html`<div style="text-align:center">${tag(c, { size: 'sm', plain: 1 })}<div class="muted" style="font-size:13px">${c.sex ? t(c.sex) : ''}</div></div>`)}</div>`);
    },
    tasks(list, kind) {
      const open = list.filter(x => !x.completed);
      const manage = html`<div class="toolbar" style="margin-bottom:8px"><button type="button" class="btn small" data-go="#/herd/tasks/${kind || 'cow'}">${t('Gérer les tâches')}</button></div>`;
      return section(t('Tâches'), html`${manage}${open.length ? html`${open.map(x => html`<div class="row-line"><button class="tick agenda-tick" style="width:24px;height:24px;border-radius:50%;border:2px solid var(--ink-3);background:none;cursor:pointer" data-do="done:${x.id}" aria-label="${t('Marquer comme terminée')}"></button><div class="grow"><b>${x.title}</b><div class="sub">${fmt.date(x.due_date)}</div></div></div>`)}` : html`<p class="muted">${t('Aucune tâche ouverte.')}</p>`}`);
    },
  };

  P.repro = {
    title: () => t('Reproduction'),
    load: () => call('repro'),
    view(d) {
      const k = d.kpis, pipe = [['open', 'Vides', 'Ni chaleur ni IA enregistrée'], ['heat', 'En chaleur', 'À inséminer'], ['inseminated', 'Inséminées', 'En attente de diagnostic'], ['pregnant', 'Gestantes', 'Triées par date de vêlage'], ['dry', 'Taries', 'En préparation au vêlage']];
      const cap = r => r.phase === 'pregnant' && r.days_to_calving != null ? html`<div class="cap" style="font-size:12.5px;color:var(--ink-3);text-align:center">${r.days_to_calving < 0 ? fmt.late(r.days_to_calving) : fmt.rel(r.days_to_calving)}</div>` : r.phase === 'inseminated' ? html`<div class="cap" style="font-size:12.5px;color:var(--ink-3);text-align:center">${r.alerts.length ? t('à diagnostiquer') : ''}</div>` : '';
      const PIPE_MAX = 6, DUE_MAX = 5, HEIFER_MAX = 12;
      return html`${head(t('Reproduction'), t('Où en est chaque vache dans son cycle.'), btn('event', t('Enregistrer un événement'), 'primary', 'plus'))}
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
      const cowsBar = (tabKey) => (globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar)
        ? globalThis.FarmLegoBlocks.renderCowsSectionBar(tabKey) : '';
      const tabs = html`<div class="tabs" role="tablist" style="margin-bottom:16px">
        <button type="button" role="tab" aria-selected="${d.kind !== 'tasks'}" data-go="#/health">${t('Santé')}</button>
        <button type="button" role="tab" aria-selected="${d.kind === 'tasks'}" data-go="#/health/tasks">${t('Tâches des vaches')}</button>
      </div>`;
      if (d.kind === 'tasks') {
        return html`${head(t('Santé'), t('Soins, contrôles et rappels du troupeau.'), '')}
          ${cowsBar('tasks')}
          <div class="toolbar">${tabs}</div>
          ${P.tasks.view(d.tasks, true)}`;
      }
      const scc = d.scc.map(x => ({ x: fmt.parse(x.day).getTime(), y: x.value, tip: `<b>${fmt.int(x.value)}</b> ${esc(t('/ml'))} · ${esc(x.number || '')} · ${esc(fmt.date(x.day))}` }));
      const WD_MAX = 5, EV_MAX = 12, CAMP_MAX = 4;
      return html`${head(t('Santé'), t('Maladies, traitements, vaccinations et délais d\'attente.'), html`${btn('health', t('Enregistrer un événement'), 'primary', 'plus')}<button class="btn" data-campaign-add>${t('Nouvelle campagne')}</button>`)}
        ${cowsBar('health')}
        <div class="toolbar">${tabs}</div>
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
        }
      });
      if (GT.runInterventions && Array.isArray(d.scc) && d.scc.length) {
        const lastScc = Number(d.scc[d.scc.length - 1].value || 0);
        if (lastScc > 0) GT.runInterventions('health_log', { scc_value: lastScc }, $('#health-intervention-slot', root));
      }
    },
  };

})();
