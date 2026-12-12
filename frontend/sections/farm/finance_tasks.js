/* Pages Tâches & Journal — P.costs et P.finance déplacés vers
 * frontend/sections/farm/Financial management/. */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, icon, P, call, head, btn, section, recordForm } = PageCommon;

  const TASK_KIND_LABELS = [
    ['cow', 'Vaches'],
    ['heifer', 'Génisses'],
    ['calf', 'Veaux'],
    ['herd', 'Troupeau / ferme'],
  ];

  P.tasks = {
    title: (d) => {
      const kind = d && d.kind && d.kind !== 'stats' ? d.kind : null;
      if (!kind) return t('Rapport des tâches');
      const row = TASK_KIND_LABELS.find(x => x[0] === kind);
      return `${t('Tâches')} — ${t(row ? row[1] : (kind === 'other' ? 'Autres' : kind))}`;
    },
    async load(kind) {
      const [data, spec] = await Promise.all([call('tasks'), call('form_spec', 'care_tasks')]);
      return Object.assign({}, data, { spec, kind: kind || 'stats' });
    },
    _kindLabel(kind) {
      if (kind === 'herd') return t('Troupeau / ferme');
      const row = TASK_KIND_LABELS.find(x => x[0] === kind);
      if (row) return t(row[1]);
      const sp = ((GT.meta && GT.meta.animal_types) || []).find(s => s && s.code === kind);
      if (sp) return I18N.lang === 'ar' ? (sp.name_ar || sp.name_fr || kind) : (sp.name_fr || sp.name_ar || kind);
      return kind === 'other' ? t('Autres') : kind;
    },
    _taskTarget(kind) {
      if (['cow', 'heifer', 'calf'].includes(kind)) return `#/herd/tasks/${kind}`;
      if (kind === 'herd') return '#/herd/tasks/herd';
      const sp = ((GT.meta && GT.meta.animal_types) || []).find(s => s && s.code === kind);
      return sp ? `#/species/${kind}/tasks` : `#/tasks/${kind}`;
    },
    _stats(d) {
      const counts = {};
      d.tasks.forEach(x => {
        const k = x.source === 'special' ? 'herd' : (x.animal_type || 'other');
        const c = counts[k] = counts[k] || { total: 0, open: 0, overdue: 0, done: 0, workers: 0 };
        c.total++;
        if (x.completed) c.done++;
        else { c.open++; if (fmt.days(x.due_date) < 0) c.overdue++; }
        if (x.source === 'special') c.workers++;
      });
      const zero = () => ({ total: 0, open: 0, overdue: 0, done: 0, workers: 0 });
      /* Ne montrer que les catégories réellement présentes sur la ferme
         (`animal_counts` fourni par l'API) plus celles qui ont des tâches.
         Les types d'animaux configurés mais vides sont ignorés. */
      const countsByKind = (d && d.animal_counts && typeof d.animal_counts === 'object') ? d.animal_counts : null;
      const present = k => countsByKind ? Number(countsByKind[k] || 0) > 0 : false;
      const rows = [];
      const push = (k, c) => { if (!rows.some(x => x[0] === k)) rows.push([k, c]); };
      TASK_KIND_LABELS.forEach(([k]) => {
        if (k === 'herd' || counts[k] || present(k)) push(k, counts[k] || zero());
      });
      ((GT.meta && GT.meta.animal_types) || [])
        .filter(s => s && s.code && s.code !== 'cows')
        .forEach(s => { if (counts[s.code] || present(s.code)) push(s.code, counts[s.code] || zero()); });
      /* Catégories hors catalogue (legacy / « other ») uniquement si des tâches existent. */
      Object.keys(counts).forEach(k => push(k, counts[k]));
      const totals = {
        total: d.tasks.length,
        open: d.tasks.filter(x => !x.completed).length,
        overdue: d.tasks.filter(x => !x.completed && fmt.days(x.due_date) < 0).length,
        done: d.tasks.filter(x => x.completed).length,
        workers: d.tasks.filter(x => x.source === 'special').length,
      };
      return { counts, rows, totals };
    },
    view(d, embedded) {
      return d.kind === 'stats' ? this.statsView(d) : this.listView(d, embedded);
    },
    statsView(d) {
      const st = this._stats(d), t0 = st.totals;
      const allRows = d.tasks.slice().sort((a, b) => (a.completed - b.completed) || String(a.due_date || '').localeCompare(String(b.due_date || '')));
      return html`${head(t('Rapport des tâches'), t('Statistiques de toutes les tâches : animaux, troupeau et tâches worker.'), html`${btn('task', t('Nouvelle tâche'), 'primary', 'plus')}${btn('workertask', t('Tâche worker'), '', 'pin')}<button class="btn" data-go="#/herd/tasks">${t('Tâches des animaux')}</button><button class="btn" data-week>${t('Résumé de la semaine')}</button>`)}
        <dl class="kpi-strip four">
          <div><dt>${t('Total des tâches')}</dt><dd>${fmt.int(t0.total)}</dd></div>
          <div><dt>${t('Tâches ouvertes')}</dt><dd>${fmt.int(t0.open)}</dd></div>
          <div><dt>${t('En retard')}</dt><dd style="color:${t0.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(t0.overdue)}</dd></div>
          <div><dt>${t('Terminées')}</dt><dd>${fmt.int(t0.done)}</dd></div>
        </dl>
        ${section(t('Tâches par animal'), html`
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Catégorie')}</th><th class="n">${t('Total')}</th><th class="n">${t('À faire')}</th><th class="n">${t('En retard')}</th><th class="n">${t('Terminées')}</th><th class="n">${t('Worker')}</th><th></th>
          </tr></thead><tbody>
            ${st.rows.map(([k, c]) => html`<tr class="static">
              <td><b>${this._kindLabel(k)}</b></td>
              <td class="n">${fmt.int(c.total)}</td>
              <td class="n">${fmt.int(c.open)}</td>
              <td class="n" style="color:${c.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(c.overdue)}</td>
              <td class="n">${fmt.int(c.done)}</td>
              <td class="n">${fmt.int(c.workers)}</td>
              <td class="n"><button class="btn small primary" data-task-target="${this._taskTarget(k)}">${t('Voir les tâches')}</button></td>
            </tr>`)}
          </tbody></table></div>
        `)}
        ${section(t('Toutes les tâches'), allRows.length ? html`
          <div class="table-wrap"><table class="t"><thead><tr><th>${t('Échéance')}</th><th>${t('Animal')}</th><th>${t('Type')}</th><th>${t('Tâche')}</th><th>${t('Statut')}</th><th></th></tr></thead><tbody>
            ${allRows.slice(0, 80).map(x => {
              const k = x.source === 'special' ? 'herd' : (x.animal_type || 'other');
              const days = fmt.days(x.due_date);
              const isHerd = k === 'herd';
              const number = x.animal_number || x.number || '';
              const animal = isHerd
                ? t('Troupeau')
                : (number ? html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/${x.animal_type}/${x.animal_id}">${number}</a>` : '—');
              return html`<tr class="static">
                <td class="${days < 0 && !x.completed ? 'n' : ''}" style="${days < 0 && !x.completed ? 'color:var(--red)' : ''}">${fmt.date(x.due_date)}</td>
                <td>${animal}</td>
                <td>${this._kindLabel(k)}</td>
                <td><b>${x.title}</b>${x.details ? html` <span class="muted">· ${x.details}</span>` : ''}</td>
                <td><span class="badge-soft ${x.completed ? 'ok' : days < 0 ? 'bad' : 'warn'}">${x.completed ? t('Terminée') : days < 0 ? t('En retard') : t('À faire')}</span></td>
                <td class="n"><button class="btn small primary" data-task-target="${this._taskTarget(k)}">${t('Voir les tâches')}</button></td>
              </tr>`;
            })}
          </tbody></table></div>
        ` : html`<p class="muted">${t('Aucune tâche')}</p>`)}
        ${section(t('Tâches worker'), d.tasks.some(x => x.source === 'special') ? html`
          <div class="table-wrap"><table class="t"><thead><tr><th>${t('Échéance')}</th><th>${t('Tâche')}</th><th>${t('Statut')}</th><th>${t('Worker')}</th></tr></thead><tbody>
            ${d.tasks.filter(x => x.source === 'special').map(x => html`<tr class="static">
              <td>${fmt.date(x.due_date)}</td>
              <td><b>${x.title}</b>${x.details ? html` <span class="muted">· ${x.details}</span>` : ''}</td>
              <td><span class="badge-soft ${x.completed ? 'ok' : 'warn'}">${x.completed ? t('Terminée') : t('En attente du worker')}</span></td>
              <td>${x.completed_by ? html`<b>${x.completed_by}</b>` : (x.worker ? t('Pour {w}', { w: x.worker }) : t('Envoyée aux tablettes'))}</td>
            </tr>`)}
          </tbody></table></div>` : html`<p class="muted">${t('Aucune tâche worker.')}</p>`)}
      `;
    },
    listView(d, embedded) {
      let rows = d.tasks.filter(x => d.kind === 'herd' ? (x.animal_type === 'herd') : x.animal_type === d.kind);
      const open = rows.filter(x => !x.completed).length;
      const overdue = rows.filter(x => !x.completed && fmt.days(x.due_date) < 0).length;
      const weekEndD = new Date(fmt.parse(GT.today()).getTime() + 7 * 86400000);
      const weekEnd = `${weekEndD.getFullYear()}-${String(weekEndD.getMonth() + 1).padStart(2, '0')}-${String(weekEndD.getDate()).padStart(2, '0')}`;
      const week = rows.filter(x => !x.completed && x.due_date && x.due_date >= GT.today() && x.due_date <= weekEnd).length;
      const title = `${t('Tâches')} — ${this._kindLabel(d.kind)}`;
      const actions = html`${embedded === true ? '' : html`<button class="btn" data-task-back>← ${t('Statistiques des tâches')}</button>`}${btn('task', t('Nouvelle tâche'), 'primary', 'plus')}${btn('workertask', t('Tâche worker'), '', 'pin')}<button class="btn" data-week>${t('Résumé de la semaine')}</button>`;
      return html`${embedded === true ? html`<div class="toolbar">${actions}</div>` : head(title, t('Soins, contrôles et rappels du troupeau.'), actions)}
        <dl class="kpi-strip three"><div><dt>${t('Tâches ouvertes')}</dt><dd>${fmt.int(open)}</dd></div><div><dt>${t('En retard')}</dt><dd style="color:${overdue ? 'var(--red)' : 'inherit'}">${fmt.int(overdue)}</dd></div><div><dt>${t('Cette semaine')}</dt><dd>${fmt.int(week)}</dd></div></dl>
        <div class="toolbar"><input class="field-in" id="tq" type="search" placeholder="${t('Filtrer les tâches')}" aria-label="${t('Filtrer les tâches')}">
          <select class="field-in" id="tf" aria-label="${t('Statut')}"><option value="open">${t('À faire')}</option><option value="all">${t('Toutes')}</option><option value="done">${t('Terminées')}</option><option value="overdue">${t('En retard')}</option></select></div>
        <div class="table-wrap" id="ttable">${this.table(rows)}</div>`;
    },
    table(rows) {
      const num = x => x.number || x.animal_number || '';
      if (!rows.length) return GT.empty(t('Aucune tâche'), t('Ajoutez une tâche avec le bouton ci-dessus.'));
      return html`<table class="t"><thead><tr><th>${t('Échéance')}</th><th>${t('Animal')}</th><th>${t('Tâche')}</th><th>${t('Détails')}</th><th>${t('Statut')}</th><th></th></tr></thead><tbody>
        ${rows.map(x => { const days = fmt.days(x.due_date), spec = x.source === 'special', waiting = spec && !x.completed; return html`<tr class="static"><td class="${days < 0 && !x.completed && !waiting ? 'n' : ''}" style="${days < 0 && !x.completed && !waiting ? 'color:var(--red)' : ''}">${fmt.date(x.due_date)}</td>
          <td>${(spec || x.animal_type === 'herd') ? t('Troupeau') : (num(x) ? html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/${x.animal_type}/${x.animal_id}">${num(x)}</a>` : '—')}</td>
          <td><b>${x.title}</b>${spec ? html` <span class="badge-soft ${waiting ? 'warn' : 'ok'}" style="margin-inline-start:6px">${waiting ? t('Worker · en attente') : t('Worker')}</span>` : ''}</td>
          <td>${spec
            ? (x.completed_by
              ? html`<b>${x.completed_by}</b>${x.details ? html` <span class="muted">· ${x.details}</span>` : ''}`
              : html`${x.details ? html`${x.details}<br>` : ''}<span class="muted">${x.worker ? t('Pour {w}', { w: x.worker }) : t('Envoyée aux tablettes')}</span>`)
            : html`${x.details || '—'}${x.completed_by ? html` <span class="muted">· <b>${x.completed_by}</b></span>` : ''}`}</td>
          <td><span class="badge-soft ${x.completed ? 'ok' : days < 0 ? 'bad' : 'warn'}">${waiting ? t('En attente du worker') : x.completed ? t('Terminée') : days < 0 ? t('En retard') : t('À faire')}</span></td>
          <td class="n"><div class="row-actions">${spec ? (waiting ? html`<button class="btn small ghost" data-delspec="${x.id}">${t('Supprimer')}</button>` : '') : html`${x.completed ? '' : html`<button class="btn small" data-done="${x.id}">${t('Terminer')}</button>`}<button class="btn small" data-edit="${x.id}">${t('Modifier')}</button><button class="btn small ghost" data-del="${x.id}">${t('Supprimer')}</button>`}</div></td></tr>`; })}</tbody></table>`;
    },
    bind(root, d) {
      root.querySelectorAll('[data-task-target]').forEach(b => {
        b.onclick = () => { location.hash = b.dataset.taskTarget; };
      });
      root.querySelectorAll('[data-task-kind]').forEach(b => {
        b.onclick = () => { location.hash = '#/tasks/' + b.dataset.taskKind; };
      });
      const back = $('[data-task-back]', root);
      if (back) back.onclick = () => { location.hash = '#/tasks'; };
      const week = $('[data-week]', root);
      if (week) week.onclick = () => {
        const d0 = fmt.parse(GT.today()), d1 = new Date(d0.getFullYear(), d0.getMonth(), d0.getDate() + 7);
        const end = `${d1.getFullYear()}-${String(d1.getMonth() + 1).padStart(2, '0')}-${String(d1.getDate()).padStart(2, '0')}`;
        const rows = d.tasks.filter(x => !x.completed && x.due_date >= GT.today() && x.due_date <= end)
          .filter(x => d.kind === 'stats' || (d.kind === 'herd' ? x.animal_type === 'herd' : x.animal_type === d.kind))
          .sort((a, b) => String(a.due_date).localeCompare(String(b.due_date)))
          .map(x => [fmt.date(x.due_date), x.animal_number || (x.animal_type === 'herd' ? t('Troupeau') : '—'), x.title, x.details || '']);
        GT.printTable(t('Résumé hebdomadaire'), t('{n} tâche(s) cette semaine', { n: rows.length }),
          [t('Date'), t('Animal'), t('Tâche'), t('Détails')], rows, false);
      };
      if (d.kind === 'stats') return;
      const wrap = $('#ttable', root), q = $('#tq', root), f = $('#tf', root);
      const draw = () => {
        const term = (q.value || '').toLowerCase(), mode = f.value;
        let rows = d.tasks.filter(x => d.kind === 'herd' ? (x.animal_type === 'herd') : x.animal_type === d.kind);
        if (term) rows = rows.filter(x => [x.title, x.details, x.animal_number].filter(Boolean).join(' ').toLowerCase().includes(term));
        if (mode === 'open') rows = rows.filter(x => !x.completed);
        else if (mode === 'done') rows = rows.filter(x => x.completed);
        else if (mode === 'overdue') rows = rows.filter(x => !x.completed && fmt.days(x.due_date) < 0);
        rows.sort((a, b) => (a.completed - b.completed) || String(a.due_date || '').localeCompare(String(b.due_date || '')));
        wrap.innerHTML = this.table(rows).s;
      };
      q.addEventListener('input', draw); f.addEventListener('change', draw); draw();
      wrap.addEventListener('click', async e => {
        const done = e.target.closest('[data-done]');
        if (done) { try { await call('complete_task', +done.dataset.done); GT.toast(t('Tâche terminée.'), { undo: true }); GT.refresh(); GT.loadBadge(); } catch (er) { GT.toast(er.message, { error: true }); } return; }
        const delSpec = e.target.closest('[data-delspec]');
        if (delSpec) {
          if (!await GT.confirm(t('Supprimer cette tâche worker ? Elle sera retirée des tablettes.'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_special_task', +delSpec.dataset.delspec); GT.toast(t('Tâche supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }
        const edit = e.target.closest('[data-edit]');
        if (edit) { const row = d.tasks.find(x => String(x.id) === edit.dataset.edit); if (row) recordForm(d.spec, row); return; }
        const del = e.target.closest('[data-del]');
        if (del) {
          if (!await GT.confirm(t('Supprimer cette tâche ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_record', 'care_tasks', +del.dataset.del); GT.toast(t('Tâche supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); }
        }
      });
    },
  };

  P.audit = {
    title: () => t('Journal des modifications'),
    load: () => call('audit', 500),
    view(d) {
      return html`${head(t('Journal des modifications'), t('{n} opération(s) récentes, avec possibilité de revenir en arrière.', { n: d.count }), html`<button class="btn" data-print>${t('Imprimer')}</button>`)}
        <div class="toolbar"><input class="field-in" id="aq" type="search" placeholder="${t('Rechercher')}" aria-label="${t('Rechercher')}">
          <select class="field-in" id="at" aria-label="${t('Table')}"><option value="">${t('Toutes les tables')}</option>${Array.from(new Set(d.rows.map(r => r.table))).sort().map(x => html`<option value="${x}">${x}</option>`)}</select>
          <select class="field-in" id="aa" aria-label="${t('Action')}"><option value="">${t('Toutes les actions')}</option>${Array.from(new Set(d.rows.map(r => r.action))).sort().map(x => html`<option value="${x}">${x}</option>`)}</select></div>
        <div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Table')}</th><th>${t('Action')}</th><th>${t('Avant')}</th><th>${t('Après')}</th><th>${t('Utilisateur')}</th></tr></thead><tbody id="abody">
          ${d.rows.map((r, i) => html`<tr class="audit-row" data-audit="${i}"><td>${r.created}</td><td>${r.table}${r.row_id !== '—' ? html` <span class="muted">#${r.row_id}</span>` : ''}</td><td>${r.action}</td><td><div class="audit-preview">${r.before}</div></td><td><div class="audit-preview">${r.after}</div></td><td>${r.user || '—'}</td></tr>`)}</tbody></table></div>
        <p class="table-note">${t('Cliquez sur une ligne pour voir le détail complet.')}</p>`;
    },
    bind(root, d) {
      const body = $('#abody', root), q = $('#aq', root), tf = $('#at', root), af = $('#aa', root);
      const draw = () => {
        const term = (q.value || '').toLowerCase(), table = tf.value, action = af.value;
        const rows = d.rows.map((r, i) => ({ r, i })).filter(({ r }) => (!table || r.table === table) && (!action || r.action === action)
          && (!term || [r.table, r.action, r.user, r.before, r.after].filter(Boolean).join(' ').toLowerCase().includes(term)));
        body.innerHTML = rows.map(({ r, i }) => `<tr class="audit-row" data-audit="${i}"><td>${esc(r.created)}</td><td>${esc(r.table)}${r.row_id !== '—' ? ` <span class="muted">#${esc(r.row_id)}</span>` : ''}</td><td>${esc(r.action)}</td><td><div class="audit-preview">${esc(r.before)}</div></td><td><div class="audit-preview">${esc(r.after)}</div></td><td>${esc(r.user || '—')}</td></tr>`).join('');
      };
      q.addEventListener('input', draw); tf.addEventListener('change', draw); af.addEventListener('change', draw);
      const show = i => {
        const r = d.rows[i]; if (!r) return;
        const block = (label, text) => text ? `<h3>${esc(label)}</h3><pre>${esc(text)}</pre>` : '';
        GT.infoDialog(`${r.table} — ${r.action}`,
          `<p class="muted">${esc(r.created)}${r.user ? ' · ' + esc(r.user) : ''}</p>${block(t('Avant'), r.before_full)}${block(t('Après'), r.after_full)}`, { wide: true });
      };
      body.addEventListener('click', e => { const tr = e.target.closest('[data-audit]'); if (tr) show(+tr.dataset.audit); });
      $('[data-print]', root).onclick = () => GT.printTable(t('Journal des modifications'), t('{n} opérations', { n: d.count }), [t('Date'), t('Table'), t('Action'), t('Avant'), t('Après'), t('Utilisateur')],
        d.rows.map(r => [r.created, r.table, r.action, r.before, r.after, r.user || '']), true);
    },
  };

})();
