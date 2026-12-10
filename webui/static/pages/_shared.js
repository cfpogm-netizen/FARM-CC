/* Helpers communs aux pages — extrait de pages.js (extraction sans changement de comportement).
 * Toutes les déclarations de portée module d'origine ; exposées via globalThis.PageCommon.
 */
(function () {
  'use strict';
  const { html, raw, esc, t, dual, fmt, $, $$, tag, phasePill, alertPills, icon } = GT;
  const P = GT.pages, call = Bridge.call;
  const chartLine = o => raw(Charts.line(o)), chartBars = o => raw(Charts.bars(o)), chartDonut = o => raw(Charts.donut(o));
  const COLORS = { cow: '#4c9a3a', heifer: '#a8cf93', blue: '#2c74a7', hay: '#c6a05a', red: '#c13a29' };

  const num = (a, b) => String(a).localeCompare(String(b), undefined, { numeric: true });
  const sub = (id, n) => n == null ? '—' : fmt.int(n);
  const dateLabels = (pts, n) => { const out = [], step = Math.max(1, Math.floor((pts.length - 1) / (n - 1))); for (let i = 0; i < pts.length; i += step) out.push({ x: pts[i].x, label: fmt.dayMonth(pts[i].iso) }); return out; };
  const monthYearLabel = m => (m && m.y && m.m) ? new Date(m.y, m.m - 1, 1).toLocaleDateString(I18N.lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR', { month: 'short', year: '2-digit' }) : ((m && m.label) || '');
  const seriesPts = (series, key, unit) => series.map(s => { const d = fmt.parse(s.day); return { x: d.getTime(), y: s[key], iso: s.day, tip: `<b>${fmt.num(s[key])} ${esc(t(unit))}</b> · ${esc(fmt.date(s.day))}` }; });
  const head = GT.head;
  const btn = (act, label, cls, ic) => html`<button class="btn ${cls || ''}" data-do="${act}">${ic ? icon(ic) : ''}${label}</button>`;
  const section = GT.section;
  const optList = (arr) => arr.map(([v, l]) => ({ v, l: t(l) }));
  const panel = (title, body, opts) => {
    const o = opts || {};
    return html`<div class="panel ${o.cls || ''}">${title ? html`<div class="panel-head"><h2>${title}</h2>${o.aside ? html`<span class="aside">${o.aside}</span>` : ''}</div>` : ''}<div class="panel-body">${body}</div>${o.foot ? html`<div class="panel-foot">${o.foot}</div>` : ''}</div>`;
  };
  const moreBtn = (act, total, shown) => total > shown
    ? html`<button type="button" class="more-chip" data-more="${act}">+${total - shown} · ${t('Voir tout ({n})', { n: total })}</button>`
    : '';
  const REPRO_TYPES = [['insemination', 'Insémination'], ['heat', 'Chaleur'], ['pregnancy_check', 'Diagnostic de gestation'], ['calving', 'Vêlage'], ['abortion', 'Avortement suspecté']];
  const HEALTH_TYPES = [['disease', 'Maladie'], ['treatment', 'Traitement'], ['vet_visit', 'Visite vétérinaire'], ['vaccination', 'Vaccination'], ['mastitis', 'Mammite'], ['somatic_cell_count', 'Cellules somatiques']];
  const HEALTH_LABEL = Object.fromEntries(HEALTH_TYPES);
  const REPRO_LABEL = Object.fromEntries(REPRO_TYPES);
  const evLabel = k => t(REPRO_LABEL[k] || HEALTH_LABEL[k] || k);
  const histLabel = lbl => {
    const s = String(lbl || '');
    if (!s || I18N.lang !== 'ar') return s;
    const direct = t(s);
    if (direct !== s) return direct;
    return s.split(' — ').map((p, idx) => {
      const m = /^(.+?)\s+cellules\/ml$/.exec(p);
      if (m) return m[1] + ' ' + t('cellules/ml');
      if (idx === 0 || p === 'fécondante (gestation)') return t(p);
      return p;
    }).join(' — ');
  };

  /* ===================================================== CRUD générique (serveur) */
  function cellText(col, row) {
    const v = row[col.key];
    if (v == null || v === '') return '—';
    if (col.type === 'date') return fmt.date(v);
    if (col.type === 'num') return fmt.num(v, Number.isInteger(v) ? 0 : 2);
    if (col.type === 'bool') return v ? t('Oui') : t('Non');
    if (col.key === 'animal_kind' || /_label$/.test(col.key)) return GT.labelText(v);
    if (col.key === 'campaign_type') return t(String(v));
    if (GT.ALERT && GT.ALERT[v]) return t(GT.ALERT[v]);
    return String(v);
  }

  function crudTableHTML(d, options) {
    const o = options || {}, rows = d.rows || [], cols = d.columns || [];
    const showActions = o.actions !== false;
    const toolbar = o.toolbar || '';
    return html`${toolbar}
      <div class="table-wrap" data-crud>
        <table class="t"><thead><tr>${cols.map(c => html`<th class="${c.type === 'num' ? 'n' : ''}">${t(c.label)}</th>`)}${showActions ? html`<th></th>` : ''}</tr></thead>
          <tbody>${rows.length ? rows.map(r => html`<tr class="static">${cols.map(c => html`<td class="${c.type === 'num' ? 'n' : ''}">${cellText(c, r)}</td>`)}
            ${showActions ? html`<td class="n"><div class="row-actions"><button class="btn small" data-edit="${r.id}">${t('Modifier')}</button><button class="btn small ghost" data-del="${r.id}">${t('Supprimer')}</button></div></td>` : ''}</tr>`)
            : html`<tr class="static"><td colspan="${cols.length + (showActions ? 1 : 0)}"><div class="empty-state">${t('Aucun enregistrement.')}</div></td></tr>`}</tbody></table>
      </div>`;
  }

  function recordForm(spec, row, options) {
    const o = options || {}, fields = (spec.fields || []).map(f => Object.assign({}, f));
    const values = row ? Object.assign({}, row) : Object.assign({}, spec.defaults || {}, o.values || {});
    const nounText = o.noun || spec.noun || spec.label || '';
    GT.form({
      title: (row ? t('Modifier') : t('Ajouter')) + (nounText ? ' — ' + t(nounText) : ''),
      wide: fields.length > 6,
      values, fields,
      submit: row ? t('Enregistrer') : t('Ajouter'),
      onSubmit: async data => {
        const payload = Object.assign({}, data);
        if (row && row.id != null) payload.id = row.id;
        await call('save_record', spec.table, payload);
        if ((spec.table === 'transactions' || spec.table === 'milk_center_payments') && GT.pollHeartbeat) {
          setTimeout(() => GT.pollHeartbeat(false), 120);
        }
      },
      done: t('Enregistré.'),
    });
  }

  function bindCrud(host, spec, d, options) {
    const o = options || {};
    host.addEventListener('click', async e => {
      const edit = e.target.closest('[data-edit]');
      if (edit) {
        e.stopPropagation();
        const row = (d.rows || []).find(r => String(r.id) === edit.dataset.edit);
        if (row) recordForm(spec, row, o);
        return;
      }
      const del = e.target.closest('[data-del]');
      if (!del) return;
      e.stopPropagation();
      const row = (d.rows || []).find(r => String(r.id) === del.dataset.del);
      const ok = await GT.confirm(t('Supprimer cet enregistrement ?') + (row ? ' ' + (row.name || row.number || row.code || '') : ''), { danger: true, ok: t('Supprimer') });
      if (!ok) return;
      try {
        await call('delete_record', spec.table, +del.dataset.del);
        GT.toast(t('Enregistrement supprimé.'), { undo: true });
        if (o.reload) o.reload(); else GT.refresh();
      } catch (er) { GT.toast(er.message, { error: true }); }
    });
  }

  function printRecords(d, options) {
    const o = options || {}, cols = d.columns || [];
    const rows = (o.rows || d.rows || []).map(r => cols.map(c => cellText(c, r)));
    return GT.printTable(t(o.title || d.label || ''), o.subtitle || t('{n} ligne(s)', { n: rows.length }),
      cols.map(c => t(c.label)), rows, cols.length > 6);
  }

  function sheetTable(headers, rows) {
    if (!rows.length) return '<p>' + esc(t('Aucune donnée.')) + '</p>';
    const head = headers.map(h => `<th>${esc(h)}</th>`).join('');
    const body = rows.map(r => `<tr class="static">${r.map(c => `<td>${esc(c == null ? '' : c)}</td>`).join('')}</tr>`).join('');
    return `<div class="table-wrap"><table class="t"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function sheetFacts(title, pairs) {
    const rows = pairs.filter(p => p && p[1] != null && p[1] !== '')
      .map(([k, v]) => `<tr class="static"><td style="text-align:start;width:38%">${esc(k)}</td><td style="text-align:start"><b>${esc(v)}</b></td></tr>`).join('');
    return `<h2>${esc(title)}</h2><div class="table-wrap"><table class="t"><tbody>${rows}</tbody></table></div>`;
  }

  async function exportRecords(table, btn) {
    await GT.withSaving(btn, async () => {
      const file = await call('export_csv', table);
      await GT.saveFile(file.name, file.mime, file.data);
    }, { label: t('Exportation…'), savedLabel: t('Exporté') });
  }

  async function exportRecordsXlsx(table, btn) {
    await GT.withSaving(btn, async () => {
      const file = await call('export_xlsx', table);
      await GT.saveFile(file.name, file.mime, file.data);
    }, { label: t('Exportation…'), savedLabel: t('Exporté') });
  }

  async function importCsv(kind, btn) {
    const file = await GT.pickFile('.csv');
    if (!file) return;
    await GT.withSaving(btn, async () => {
      const count = await call('import_csv', kind, file.name, file.data);
      GT.toast(t('{n} ligne(s) importée(s).', { n: count }));
      GT.refresh();
    }, { label: t('Importation…'), savedLabel: t('Importé') });
  }

  /* =============================================================== formulaires */
  const forms = {
    event(values) {
      GT.form({
        title: t('Enregistrer un événement de reproduction'), values: Object.assign({ event_date: GT.today(), animal_type: 'cow', straw_type: 'standard' }, values),
        fields: [
          { name: 'animal', type: 'animal', kinds: ['cow', 'heifer'], required: true, lockAnimal: !!(values && values.animal_id) },
          { name: 'event_type', type: 'select', label: t('Événement'), options: optList(REPRO_TYPES) },
          { name: 'event_date', type: 'date', label: t('Date'), required: true },
          { name: 'straw_serial', label: t('N° série paillette (semence)'), required: true, show: v => v.event_type === 'insemination' },
          { name: 'straw_type', type: 'select', label: t('Type de paillette'), required: true, show: v => v.event_type === 'insemination',
            options: [{ v: 'standard', l: t('Standard') }, { v: 'sexed', l: t('Sélectionnée par sexe') }] },
          { name: 'sire', label: t('Taureau ou semence'), show: v => v.event_type === 'insemination' },
          { name: 'inseminator', label: t('Inséminateur'), show: v => v.event_type === 'insemination' },
          { name: 'result', type: 'select', label: t('Résultat'), show: v => v.event_type === 'pregnancy_check',
            options: [{ v: '', l: '—' }, { v: 'Positive / gestante', l: t('Positive, gestante') }, { v: 'Négative / non gestante', l: t('Négative, non gestante') }, { v: 'Avortement suspecté', l: t('Avortement suspecté') }] },
          { name: 'calf_number', label: t('N° du veau à créer'), required: true, show: v => v.event_type === 'calving', hint: t('Une fiche veau liée à la mère sera créée.') },
          { name: 'calf_sex', type: 'select', label: t('Sexe du veau'), show: v => v.event_type === 'calving', options: [{ v: '', l: '—' }, { v: 'Femelle', l: t('Femelle') }, { v: 'Mâle', l: t('Mâle') }] },
          { name: 'calf_weight', type: 'number', step: '0.1', label: t('Poids du veau (kg)'), show: v => v.event_type === 'calving' },
          { name: 'calving_ease', type: 'select', label: t('Facilité du vêlage'), show: v => v.event_type === 'calving',
            options: [{ v: '', l: '—' }, { v: 'Facile', l: t('Facile') }, { v: 'Assisté', l: t('Assisté') }, { v: 'Difficile', l: t('Difficile') }, { v: 'Césarienne', l: t('Césarienne') }] },
          { name: 'details', type: 'textarea', label: t('Remarques') },
        ],
        onSubmit: d => call('add_repro_event', Object.assign({}, d, { animal_type: d.animal_type, animal_id: +d.animal_id })),
      });
    },
    health(values) {
      GT.form({
        title: t('Enregistrer un événement sanitaire'), values: Object.assign({ event_date: GT.today(), animal_type: 'cow' }, values),
        fields: [
          { name: 'animal', type: 'animal', kinds: ['cow', 'heifer', 'calf'], required: true, lockAnimal: !!(values && values.animal_id) },
          { name: 'event_type', type: 'select', label: t('Type'), options: optList(HEALTH_TYPES) },
          { name: 'event_date', type: 'date', label: t('Date'), required: true },
          { name: 'details', label: t('Diagnostic, produit ou observation') },
          { name: 'somatic_cell_count', type: 'number', label: t('Cellules somatiques (par ml)'), show: v => v.event_type === 'somatic_cell_count' || v.event_type === 'mastitis' },
          { name: 'withdrawal_until', type: 'date', label: t("Fin du délai d'attente du lait"), hint: t("Laissez vide s'il n'y a pas de lait à écarter.") },
        ],
        onSubmit: async d => {
          const res = await call('add_health_event', Object.assign({}, d, { animal_id: +d.animal_id }));
          if (d.somatic_cell_count && GT.runInterventions) {
            setTimeout(() => GT.runInterventions('health_log', { scc_value: Number(d.somatic_cell_count) }, $('#health-intervention-slot')), 140);
          }
          if (GT.pollHeartbeat) setTimeout(() => GT.pollHeartbeat(false), 180);
          return res;
        },
      });
    },
    weight(values) {
      GT.form({
        title: t('Ajouter une pesée'), values: Object.assign({ day: GT.today() }, values),
        fields: [{ name: 'animal', type: 'animal', kinds: ['cow', 'heifer', 'calf'], required: true, lockAnimal: !!(values && values.animal_id) },
          { name: 'day', type: 'date', label: t('Date'), required: true }, { name: 'weight', type: 'number', step: '0.1', label: t('Poids (kg)'), required: true },
          { name: 'details', label: t('Remarque') }],
        onSubmit: d => call('add_weight', { animal_type: d.animal_type, animal_id: +d.animal_id, day: d.day, weight: d.weight, details: d.details }),
      });
    },
    task(values) {
      GT.form({
        title: t('Nouvelle tâche'), values: Object.assign({ due_date: GT.today(), animal_type: 'cow' }, values),
        fields: [{ name: 'animal', type: 'animal', kinds: ['cow', 'heifer', 'calf', 'herd'], required: true, lockAnimal: !!(values && values.animal_id) },
          { name: 'title', label: t('Tâche'), required: true, placeholder: t('Parage, contrôle, traitement…') },
          { name: 'due_date', type: 'date', label: t('Échéance'), required: true }, { name: 'details', type: 'textarea', label: t('Détails') }],
        onSubmit: d => call('add_task', { animal_type: d.animal_type, animal_id: +d.animal_id, title: d.title, due_date: d.due_date, details: d.details }),
      });
    },
    // Tâche destinée à un worker : on choisit d'abord le worker connecté au
    // serveur, puis la tâche part sur sa tablette et revient ici une fois faite.
    async workerTask(values) {
      let workers = [];
      try {
        workers = (await call('worker_devices')) || [];
      } catch (e) {
        GT.toast(e.message, { error: true });
        return;
      }
      if (!workers.length) {
        GT.toast(t('Aucun worker connecté. Appairez la tablette du worker dans Réglages → Connectivité.'), { error: true });
        return;
      }
      /* « — » forces a deliberate choice: the label is translated by GT.form */
      const opts = [{ value: '', label: '—' }].concat(workers.map(w => ({
        value: w.device_id,
        label: (w.name || w.device_name) + ' · ' + w.device_name + ' — ' + (w.online ? 'Connecté' : 'Hors ligne'),
      })));
      /* Le titre s'écrit dans la langue de travail : en arabe le champ arabe est
       * le premier et obligatoire, le français reste facultatif (et l'inverse en
       * français). */
      const ph = t('Parage, contrôle, traitement…');
      const titleFr = { name: 'title_fr', label: t('Titre (français)') };
      const titleAr = { name: 'title_ar', label: t('Titre (arabe)') };
      const titleFields = I18N.lang === 'ar'
        ? [Object.assign({}, titleAr, { required: true, placeholder: ph }),
           Object.assign({}, titleFr, { hint: t('Facultatif.') })]
        : [Object.assign({}, titleFr, { required: true, placeholder: ph }),
           Object.assign({}, titleAr, { hint: t('Facultatif.') })];
      const extraSpecies = (GT.meta && Array.isArray(GT.meta.animal_types) ? GT.meta.animal_types : [])
        .filter(sp => sp && sp.enabled && sp.code && sp.code !== 'cows')
        .map(sp => sp.code);
      const taskKinds = ['herd', 'cow', 'heifer', 'calf'].concat(extraSpecies);
      GT.form({
        title: t('Nouvelle tâche worker'), wide: true,
        values: Object.assign({ worker: '', due_date: GT.today(), animal_type: 'herd', kind: 'vet' }, values),
        fields: [{ name: 'worker', type: 'choice', label: t('Worker'), options: opts, required: true,
            hint: t('La tâche part sur la tablette de ce worker.') }]
          .concat(titleFields, [
          { name: 'kind', type: 'choice', label: t('Type'),
            options: [{ value: 'vet', label: t('Vétérinaire') }, { value: 'care', label: t('Soin') },
              { value: 'feed', label: t('Alimentation') }, { value: 'water', label: t('Eau') },
              { value: 'control', label: t('Contrôle') }, { value: 'other', label: t('Autres') }] },
          { name: 'animal', type: 'animal', label: t('Animal concerné'), kinds: taskKinds },
          { name: 'due_date', type: 'date', label: t('Échéance') },
          { name: 'notes', type: 'textarea', label: t('Notes') }]),
        submit: t('Créer la tâche'),
        onSubmit: d => call('add_special_task', { worker_device_id: d.worker, title_fr: d.title_fr,
          title_ar: d.title_ar, kind: d.kind, animal_type: d.animal_type, animal_id: +d.animal_id,
          due_date: d.due_date, notes: d.notes }),
        done: t('Tâche envoyée au worker.'),
      });
    },
    cowMilk(values) {
      GT.form({
        title: t("Lait d'une vache"), values: Object.assign({ day: GT.today(), animal_type: 'cow' }, values),
        fields: [{ name: 'animal', type: 'animal', kinds: ['cow'], required: true, lockAnimal: !!(values && values.animal_id) },
          { name: 'day', type: 'date', label: t('Date'), required: true }, { name: 'liters', type: 'number', step: '0.1', label: t('Litres'), required: true }],
        onSubmit: async d => {
          const list = await call('herd', 'cow');
          const cow = list.find(c => String(c.id) === String(d.animal_id));
          const res = await call('save_cow_milk', cow.number, d.day, d.liters);
          if (GT.pollHeartbeat) setTimeout(() => GT.pollHeartbeat(false), 150);
          return res;
        },
      });
    },
    herdMilk() {
      GT.form({
        title: t('Lait du troupeau pour une journée'), values: { day: GT.today() },
        fields: [{ name: 'day', type: 'date', label: t('Date'), required: true },
          { name: 'lactating', type: 'number', label: t('Vaches en lactation'), required: true },
          { name: 'delivered', type: 'number', step: '0.1', label: t('Lait livré (L)'), required: true },
          { name: 'calves_count', type: 'number', label: t('Veaux nourris') },
          { name: 'calves_milk', type: 'number', step: '0.1', label: t('Lait donné aux veaux (L)') },
          { name: 'self_milk', type: 'number', step: '0.1', label: t('Lait consommé sur place (L)') }],
        hint: '', onSubmit: async d => {
          const res = await call('save_herd_milk', d.day, d.lactating, d.delivered, d.calves_count, d.calves_milk, d.self_milk);
          if (GT.pollHeartbeat) setTimeout(() => GT.pollHeartbeat(false), 150);
          return res;
        },
      });
    },
    async animal(kind, row) {
      let fields;
      try {
        fields = (await call('animal_form', kind)).fields;
      } catch (e) {
        GT.toast(e.message, { error: true });
        return;
      }
      const editing = !!(row && row.id);
      GT.form({
        title: editing ? t('Modifier — {k} {n}', { k: t(GT.KIND[kind]), n: row.number }) : t({ cow: 'Nouvelle vache', heifer: 'Nouvelle génisse', calf: 'Nouveau veau' }[kind]),
        wide: true, values: row ? Object.assign({}, row) : {},
        fields,
        submit: editing ? t('Enregistrer') : t('Ajouter'),
        onSubmit: d => call('save_animal', kind, Object.assign({}, d, editing ? { id: row.id } : {})),
        done: editing ? t('Fiche mise à jour.') : t('Animal ajouté.'),
      });
    },
  };
  GT.forms = forms;

  async function pickAnimalPhoto(kind, id, btn) {
    const file = await GT.pickFile('image/*');
    if (!file) return;
    await GT.withSaving(btn, async () => {
      await call('upload_photo', kind, id, file.name, file.data);
      GT.toast(t('Photo enregistrée.'));
      GT.refresh();
    }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
  }

  async function removeAnimal(kind, id, number) {
    if (!await GT.confirm(t('Supprimer définitivement la fiche {n} ?', { n: number }), { danger: true, ok: t('Supprimer') })) return;
    try {
      await call('delete_animal', kind, id);
      GT.toast(t('Fiche supprimée.'), { undo: true });
      location.hash = '#/herd/' + kind;
    } catch (e) { GT.toast(e.message, { error: true }); }
  }

  document.addEventListener('click', e => {
    const b = e.target.closest('[data-do]'); if (!b) return;
    const [what, a, b2] = b.dataset.do.split(':');
    const preset = a ? { animal_type: a, animal_id: +b2 } : undefined;
    if (what === 'event') forms.event(preset); else if (what === 'health') forms.health(preset); else if (what === 'weight') forms.weight(preset);
    else if (what === 'task') forms.task(preset); else if (what === 'cowmilk') forms.cowMilk(preset); else if (what === 'herdmilk') forms.herdMilk();
    else if (what === 'workertask') forms.workerTask();
    else if (what === 'newanimal') forms.animal(a);
    else if (what === 'animaledit') { const rec = GT.data && GT.data.record; forms.animal(a, rec && String(rec.id) === String(b2) ? rec : null); }
    else if (what === 'photo') pickAnimalPhoto(a, +b2, b);
    else if (what === 'delanimal') removeAnimal(a, +b2, (GT.data && GT.data.record || {}).number || '');
    else if (what === 'done') call('complete_task', +a).then(() => { GT.toast(t('Tâche terminée.'), { undo: true }); GT.refresh(); GT.loadBadge(); }).catch(er => GT.toast(er.message, { error: true }));
  });

  /* ================================================================= dashboard */
  const AGENDA = { ia_repeat: '4+ IA : véto ou changer paillette', heifer_ia_repeat: 'Génisse 4+ IA : véto ou changer paillette', species_ia_repeat: '4+ IA : véto ou changer paillette', calving: 'Vêlage proche', dry: 'À tarir', dg: 'À diagnostiquer', ia: 'À inséminer' };

  /* ===================================================================== herd */

  /* ================================================================== animal */

  /* ==================================================================== repro */

  /* ===================================================================== milk */

  /* ==================================================================== health */

  /* ==================================================================== alerts */
  const GROUP = { ia_repeat: ['4+ inséminations sans gestation', 'Femelle non gestante après 4+ inséminations : consulter le vétérinaire ou changer la paillette'],
    heifer_ia_repeat: ['Génisses : 4+ inséminations sans gestation', 'Génisse non gestante après 4+ inséminations : consulter le vétérinaire ou changer la paillette'],
    species_ia_repeat: ['Autres espèces : 4+ inséminations sans gestation', 'Femelle non gestante après 4+ inséminations : consulter le vétérinaire ou changer la paillette'],
    calving: ['Vêlages proches', 'Vaches dont le vêlage est attendu ou dépassé'], dry: ['À tarir', 'Tarissement prévu prochainement'], ia: ['À inséminer', 'Longtemps après le vêlage, sans chaleur ni IA'],
    dg: ['À diagnostiquer', 'Dernière IA ancienne, gestation non confirmée'], heifer_dg: ['Génisses à diagnostiquer', 'IA sans confirmation'], weaning: ['Sevrage proche', 'Veaux bientôt à sevrer'] };

  /* ===================================================================== costs */
  const COST_LABEL = { feed: 'Alimentation', vet: 'Vétérinaire', labor: 'Main-d\'œuvre', energy: 'Énergie', bedding: 'Litière', other: 'Autres' };

  /* ===================================================================== tasks */

  /* =================================================================== finance */

  /* ==================================================================== growth */

  /* ===================================================================== audit */

  /* ================================================================== settings */
  /* Onglets de la page Paramètres : un par type de réglages, pour ne plus
     empiler tout sur une seule page. Les règles de ration par phase vivent
     dans leur onglet (section « Règles de ration par phase »). */
  const SETTINGS_TABS = [
    ['farm', 'Ferme & identité'],
    ['animals', 'Catalogue Animaux'],
    ['crops', 'Catalogue Cultures'],
    ['print', 'Impression & rapports'],
    ['notify', 'Notifications & assistant'],
    ['connectivity', 'Connectivité mobile'],
    ['ai_agent', 'AI Agent'],
    ['addons', 'Addons'],
    ['appearance', 'Apparence'],
    ['language', 'Langue & sauvegardes'],
    ['developer', 'Développeur'],
  ];
  const MOVED_TO_SPECIES_TABS = new Set(['general', 'alerts', 'milk', 'ration', 'phase-rules', 'shapes']);

  /* ==================================================================== ration */
  function rationKpisHtml(r, s) {
    const hasMix = r && Array.isArray(r.per_feed) && r.per_feed.length > 0;
    const mixBrut = r && r.total_brut != null ? Number(r.total_brut)
      : (hasMix ? (r.per_feed || []).reduce((acc, item) => acc + Number(item.kg_brut || 0), 0) : Number((s && s.brut) || 0));
    const mixMs = hasMix ? Number(r.total_ms || 0) : Number((s && s.ms) || 0);
    const mixCost = hasMix ? Number(r.cost || 0) : Number((s && s.cost) || 0);
    return html`<dl class="kpi-strip three">
      <div><dt>${t('Ration brute')}</dt><dd>${fmt.num(mixBrut, 2)}<small>${t('kg')}</small></dd></div>
      <div><dt>${t('Matière sèche')}</dt><dd>${fmt.num(mixMs, 2)}<small>${t('kg')}</small></dd></div>
      <div><dt>${t('Coût par vache et par jour')}</dt><dd>${fmt.num(mixCost, 1)}<small>${t('DA')}</small></dd></div>
    </dl>`;
  }

  function rationProposalHtml(prop) {
    if (!prop) return '';
    const changes = prop.changes || [];
    const unmet = prop.unmet_nutrients || [];
    const capped = prop.capped_feeds || [];
    return html`<div class="panel" style="margin-bottom:14px;border:1.5px solid var(--accent);padding:14px">
      <div class="gt-flex-bar" style="margin-bottom:8px">
        <b>${t('Proposition d’ajustement automatique (en attente de confirmation)')}</b>
        <span class="pill ${prop.status === 'optimal' ? 'green' : 'warn'}">${prop.status === 'optimal' ? t('Réalisable') : t('Sous contraintes maximales')}</span>
      </div>
      <p class="muted" style="margin:0 0 10px">${prop.message || ''}</p>
      ${changes.length ? html`<div class="table-wrap" style="margin-bottom:10px"><table class="t"><thead><tr>
        <th>${t('Aliment')}</th><th class="n">${t('Actuel (kg)')}</th><th class="n">${t('Proposé (kg)')}</th><th class="n">${t('Écart')}</th><th>${t('Justification')}</th>
      </tr></thead><tbody>
        ${changes.map(c => html`<tr class="static">
          <td><b>${c.name}</b>${c.at_cap ? html` <span class="pill warn">${t('Plafond atteint')}</span>` : ''}</td>
          <td class="n">${fmt.num(c.before_kg, 2)}</td>
          <td class="n"><b>${fmt.num(c.after_kg, 2)}</b></td>
          <td class="n" style="color:${c.delta_kg > 0 ? 'var(--green)' : c.delta_kg < 0 ? 'var(--red)' : 'inherit'}">${c.delta_kg > 0 ? '+' : ''}${fmt.num(c.delta_kg, 2)}</td>
          <td class="muted">${c.reason || '—'}</td>
        </tr>`)}
      </tbody></table></div>` : html`<p class="muted">${t('Aucune modification supplémentaire proposée par le solveur.')}</p>`}
      ${unmet.length ? html`<p class="muted" style="color:var(--red);margin:6px 0">${t('Nutriments encore déficitaires (limites strictement respectées) : {n}', { n: unmet.map(x => t(String(x).toUpperCase())).join(', ') })}</p>` : ''}
      ${capped.length ? html`<p class="muted" style="margin:4px 0">${t('Aliments plafonnés : {n}', { n: capped.map(c => c.name).join(', ') })}</p>` : ''}
      <div class="form-foot" style="margin-top:10px">
        <button type="button" class="btn primary" data-confirm-adj>${t('Confirmer et appliquer à la grille')}</button>
        <button type="button" class="btn" data-dismiss-adj>${t('Rejeter')}</button>
      </div>
    </div>`;
  }

  function rationReportSectionHtml(r, isNursrie) {
    if (!r) return section(t('Mélange optimal et couverture des besoins'), html`<p class="muted">${t('Sélectionnez un groupe pour calculer le mélange optimal.')}</p>`);
    const hasMix = Array.isArray(r.per_feed) && r.per_feed.length > 0;
    const mixRows = hasMix
      ? r.per_feed.filter(f => Number(f.kg_brut || 0) > 0.005).sort((a, b) => Number(b.kg_brut || 0) - Number(a.kg_brut || 0))
      : [];
    const activeMixRows = mixRows.length ? mixRows : (r.per_feed || []);
    const nutOrder = ['ufl', 'pdin', 'pdie', 'p', 'ca'];
    const svn = r.supply_vs_need || {};
    const workflow = r.adjustment_workflow || {};
    const capViolations = r.cap_violations || [];
    const mandViolations = r.mandatory_violations || [];
    const cappedFeeds = r.capped_feeds || [];
    const showAdjBtn = !!(workflow.needed || (r.coverage_deviations && r.coverage_deviations.length) || (r.unmet_nutrients && r.unmet_nutrients.length) || r.status === 'infeasible');

    const statusPill = (e) => {
      const st = e.status || (e.ok ? 'ok' : 'under');
      if (st === 'over') return html`<span class="pill warn">${t('Sur-couverture')}</span>`;
      if (st === 'ok') return html`<span class="pill green">${t('Suffisant')}</span>`;
      return html`<span class="pill red">${t('Déficit')}</span>`;
    };

    return section(isNursrie ? t('Ration NURSRIE et couverture des besoins') : t('Mélange optimal et couverture des besoins'), html`
      ${r.manual ? html`<div class="pill" style="margin-bottom:10px">${t('Recalcul en direct (saisie manuelle non enregistrée)')}</div>` : ''}
      ${r.status === 'infeasible' ? html`
        <div class="alert-band" role="alert" style="margin-bottom:12px">
          ${icon('warn')}
          <div><b>${r.message || t('Le calcul du mélange optimal n’est pas disponible.')}</b></div>
        </div>` : (r.message ? html`<div class="note" style="margin-bottom:12px">${r.message}</div>` : '')}
      ${(capViolations.length || mandViolations.length) ? html`
        <div class="alert-band" role="alert" style="margin-bottom:12px">
          ${icon('warn')}
          <div>
            <b>${t('Limites ou contraintes obligatoires non respectées')}</b>
            <ul style="margin:4px 0 0;padding-inline-start:18px">
              ${capViolations.map(v => html`<li>${v.message}</li>`)}
              ${mandViolations.map(v => html`<li>${v.message}</li>`)}
            </ul>
          </div>
        </div>` : ''}
      ${cappedFeeds.length ? html`<div class="note" style="margin-bottom:12px"><b>${t('Plafonds alimentaires atteints :')}</b> ${cappedFeeds.map(c => `${c.name} (${fmt.num(c.used_kg, 2)}/${fmt.num(c.max_kg, 2)} kg)`).join(' · ')}</div>` : ''}
      ${showAdjBtn ? html`<div class="toolbar" style="margin-bottom:12px">
        <span class="grow muted">${workflow.summary || t('Des écarts de couverture ont été détectés. Vous pouvez ajuster manuellement ci-dessus ou demander une proposition.')}</span>
        <button type="button" class="btn primary small" data-suggest-adj>${t('Proposer un ajustement')}</button>
      </div>` : ''}
      ${(r.phase_conflicts && r.phase_conflicts.length) ? html`
        <div class="alert-band" role="alert" style="margin-bottom:12px">
          ${icon('warn')}
          <div>
            <b>${t('Conflit avec les règles de phase')}: ${r.phase_conflicts.map(c => t(c.label)).join(' · ')}</b>
            <div class="table-wrap" style="margin-top:8px"><table class="t"><thead><tr>
              <th>${t('Contrainte')}</th><th class="n">${t('Requis')}</th><th class="n">${t('Meilleure valeur atteignable')}</th><th>${t('Explication')}</th>
            </tr></thead><tbody>
              ${r.phase_conflicts.map(c => html`<tr class="static">
                <td><b>${t(c.label)}</b></td>
                <td class="n">${fmt.num(c.required.min, 2)} – ${fmt.num(c.required.max, 2)}${c.unit !== 'ratio' && c.unit !== 'UFL/kg MS' ? ' %' : ''}</td>
                <td class="n">${c.achieved != null ? fmt.num(c.achieved, 2) : '—'}${c.achieved != null && c.unit !== 'ratio' && c.unit !== 'UFL/kg MS' ? ' %' : ''}</td>
                <td class="muted">${t(c.reason)}</td>
              </tr>`)}
            </tbody></table></div>
            ${r.phase_proposal ? html`
              <p style="margin:8px 0 0"><b>${t('Proposition d’ajustement : {a} % concentré, {b} % foin, {c} % reste, PDIN/UFL {d}, UFL/kg MS {e}', {
                a: fmt.num(r.phase_proposal.concentrate_pct, 1), b: fmt.num(r.phase_proposal.hay_pct, 1), c: fmt.num(r.phase_proposal.remainder_pct, 1),
                d: r.phase_proposal.pdin_ufl && r.phase_proposal.pdin_ufl[0] == r.phase_proposal.pdin_ufl[1]
                  ? fmt.num(r.phase_proposal.pdin_ufl[0], 1) : fmt.num(r.phase_proposal.pdin_ufl[0], 1) + '–' + fmt.num(r.phase_proposal.pdin_ufl[1], 1),
                e: fmt.num(r.phase_proposal.ufl_per_kg_dm, 2) })}</b></p>
              <p class="muted" style="margin:4px 0 0">${t('L’ajustement n’est appliqué qu’après votre confirmation. Vous pouvez enregistrer la ration en l’état : votre choix sera consigné dans l’historique.')}</p>` : ''}
          </div>
        </div>` : ''}
      ${hasMix ? html`
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Aliment')}</th><th class="n">${t('kg brut / animal / jour')}</th><th class="n">${t('kg MS')}</th><th class="n">${t('% de la MS')}</th><th class="n">${t('Coût (DA)')}</th>
        </tr></thead><tbody>
          ${activeMixRows.map(f => html`<tr class="static">
            <td><b>${f.name}</b></td>
            <td class="n">${fmt.num(f.kg_brut, 2)}</td>
            <td class="n">${fmt.num(f.kg_ms, 2)}</td>
            <td class="n">${fmt.num(f['%_ms'], 1)}</td>
            <td class="n">${fmt.num(f.cost, 1)}</td>
          </tr>`)}
        </tbody></table></div>` : ''}
      ${Object.keys(svn).length ? html`
        <h3 style="margin:16px 0 8px;font-size:15px">${t('Couverture des besoins nutritionnels')}</h3>
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Nutriment')}</th><th class="n">${t('Besoins')}</th><th class="n">${t('Apport')}</th><th class="n">${t('Couverture %')}</th><th class="n">${t('Statut')}</th>
        </tr></thead><tbody>
          ${nutOrder.filter(k => svn[k]).map(k => {
            const e = svn[k];
            const cov = e.coverage_pct != null ? e.coverage_pct : (e.needed > 0 ? (e.supply / e.needed * 100) : 100);
            return html`<tr class="static">
              <td><b>${t(k)}</b></td>
              <td class="n">${fmt.num(e.needed, 2)}</td>
              <td class="n">${fmt.num(e.supply, 2)}</td>
              <td class="n">${fmt.num(cov, 1)} %</td>
              <td class="n">${statusPill(e)}</td>
            </tr>`;
          })}
        </tbody></table></div>` : ''}
      ${hasMix ? html`
        <div class="table-wrap" style="margin-top:12px"><table class="t"><thead><tr><th>${t('Indicateur')}</th><th class="n">${t('Valeur')}</th></tr></thead><tbody>
          ${!isNursrie ? html`<tr class="static"><td>${t('Lait visé (L/j)')}</td><td class="n">${fmt.num(r.milk_target, 1)} ${t('L')}</td></tr>` : ''}
          ${!isNursrie ? html`<tr class="static"><td>${t('Lait atteint')}</td><td class="n">${fmt.num(r.milk_achieved, 1)} ${t('L')}</td></tr>` : ''}
          ${!isNursrie ? html`<tr class="static"><td>${t('Coût par litre')}</td><td class="n">${fmt.num(r.cost_per_litre, 2)} ${t('DA')}</td></tr>` : ''}
          <tr class="static"><td>${t('Fibre brute')}</td><td class="n">${fmt.num(r.cb_percent, 1)} %</td></tr>
          <tr class="static"><td>${t('PDIN / UFL')}</td><td class="n">${fmt.num(r.pdin_ufl, 1)}</td></tr>
          <tr class="static"><td>${t('Facteur limitant')}</td><td class="n">${r.limiting ? t(String(r.limiting)) : ((r.milk_limits || {}).limiting ? t(String((r.milk_limits || {}).limiting)) : '—')}</td></tr>
        </tbody></table></div>
        ${(r.phase_checks && r.phase_checks.length) ? html`
          <h3 style="margin:16px 0 8px;font-size:15px">${t('Contraintes de phase')}</h3>
          <div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Contrainte')}</th><th class="n">${t('Requis')}</th><th class="n">${t('Atteint')}</th><th class="n">${t('Statut')}</th>
          </tr></thead><tbody>
            ${r.phase_checks.map(c => html`<tr class="static">
              <td><b>${t(c.label)}</b></td>
              <td class="n">${fmt.num(c.required.min, 2)} – ${fmt.num(c.required.max, 2)}${c.unit !== 'ratio' && c.unit !== 'UFL/kg MS' ? ' %' : ''}</td>
              <td class="n">${c.achieved != null ? fmt.num(c.achieved, 2) : '—'}${c.achieved != null && c.unit !== 'ratio' && c.unit !== 'UFL/kg MS' ? ' %' : ''}</td>
              <td class="n"><span class="pill ${c.ok ? 'green' : 'red'}">${c.ok ? t('OK') : t('Écart')}</span></td>
            </tr>`)}
          </tbody></table></div>` : ''}` : ''}`);
  }


  /* ================================================================== effectif */

  /* ===================================================================== pens */

  /* ================================================================ genealogy */

  /* =================================================================== reports */
  const REPORT_SECTION_LABELS = { herd: 'Effectif', production: 'Production laitière', feeding: 'Alimentation', growth: 'Croissance', reproduction: 'Reproduction', costs: 'Coûts', pens: 'Parcs', alerts: 'Alertes' };
  const REPORT_TYPE_LABELS = { monthly: 'Mensuel', semi_annual: 'Semestriel', annual: 'Annuel' };
  const REPORT_KEY_LABELS = {
    head_count: 'Effectif', milk_total: 'Lait total (L)', milk_per_cow_day: 'L / vache / jour', lactating_head_count: 'Vaches en lactation',
    milk_records: 'Jours de traite', feed_cost_total: 'Coût alimentaire (DA)', feed_cost_per_cow_day: 'Coût alimentaire / vache / jour',
    feed_entries: 'Lignes alimentaires', first_service_conception_rate: 'Réussite 1re IA (%)', conception_rate: 'Taux de conception (%)',
    ai_per_conception: 'IA par conception', pregnancy_rate: 'Taux de gestation (%)', total_cost: 'Coût total (DA)', feed_cost: 'Aliment (DA)',
    feed_share: 'Part aliment (%)', feed_per_cow_day: 'Aliment / vache / jour (DA)', total_per_cow_day: 'Coût / vache / jour (DA)',
    per_litre: 'Coût par litre (DA)', revenue: 'Recettes (DA)', margin: 'Marge (DA)', milk_litres_period: 'Litres de la période',
    replacement_cost_head_count: 'Génisses suivies', replacement_cost_avg: 'Coût moyen génisse (DA)', open_count: 'Alertes ouvertes',
    source: 'Source', by_severity: 'Par gravité', by_type: 'Par type', occupied: 'Occupés', capacity: 'Capacité',
    gmq_C1: 'GMQ C1', gmq_C2: 'GMQ C2', gmq_C3: 'GMQ C3', gmq_C4: 'GMQ C4', gmq_C5: 'GMQ C5', gmq_C6: 'GMQ C6', gmq_COW: 'GMQ COW',
  };
  const fmtReportValue = v => {
    if (v == null) return '—';
    if (typeof v === 'number') return fmt.num(v, Number.isInteger(v) ? 0 : 2);
    if (typeof v === 'object') return Object.entries(v).map(([k, x]) => `${t(REPORT_KEY_LABELS[k] || k)} : ${fmtReportValue(x)}`).join(' · ') || '—';
    return t(String(v));
  };
  function reportTables(report) {
    const sections = (report && report.sections) || {};
    return Object.keys(REPORT_SECTION_LABELS).map(key => {
      const sec = sections[key]; if (!sec || !Object.keys(sec).length) return '';
      return section(t(REPORT_SECTION_LABELS[key]), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Indicateur')}</th><th>${t('Valeur')}</th></tr></thead><tbody>
        ${Object.entries(sec).filter(([k]) => k !== 'by_category').map(([k, v]) => html`<tr class="static"><td>${t(REPORT_KEY_LABELS[k] || k.replace(/_/g, ' '))}</td><td class="n">${fmtReportValue(v)}</td></tr>`)}
        ${sec.by_category && Object.keys(sec.by_category).length ? html`<tr class="static"><td>${t('Par catégorie')}</td><td>${Object.entries(sec.by_category).map(([k, v]) => `${t(k)} : ${v}`).join(' · ')}</td></tr>` : ''}</tbody></table></div>`, '');
    });
  }
  function reportSummaryHTML(report, comparison) {
    let body = reportTables(report).join('');
    const rows = (comparison || []).filter(c => typeof c.value !== 'object');
    if (rows.length) {
      body += `<section class="section"><h2>${esc(t('Comparaison avec la période précédente'))}</h2><div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Indicateur'))}</th><th class="n">${esc(t('Valeur'))}</th><th class="n">${esc(t('Précédent'))}</th><th class="n">${esc(t('Écart'))}</th></tr></thead><tbody>${rows.map(c => `<tr class="static"><td>${esc(t(REPORT_KEY_LABELS[c.key] || c.key.replace(/_/g, ' ')))}</td><td class="n">${esc(fmtReportValue(c.value))}</td><td class="n">${esc(fmtReportValue(c.previous))}</td><td class="n" style="color:${c.difference < 0 ? '#b73225' : 'inherit'}">${c.difference == null ? '—' : esc((c.difference > 0 ? '+' : '') + fmtReportValue(c.difference))}</td></tr>`).join('')}</tbody></table></div></section>`;
    }
    return body;
  }

  /* ===================================================================== about */

  /* ===================================================================== tools */

  /* =========================================================== planification fourrages */
  const fdState = () => (GT.ui.fodder = GT.ui.fodder || { tab: 'rations' });
  const fdDir = () => I18N.lang === 'ar' ? 'rtl' : 'ltr';
  const fdNum = (v, d) => {
    if (v == null || v === '' || isNaN(Number(v))) return '—';
    return Number(v).toLocaleString(I18N.lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: 0 });
  };
  const FD_UNIT_AR_TO_FR = { 'بولة': 'Botte', 'حزمة': 'Ballot', 'قنطار': 'Quintal', 'لتر': 'L', 'كغ': 'kg' };
  const FD_UNIT_FR_TO_AR = { botte: 'بولة', ballot: 'حزمة', quintal: 'قنطار', l: 'لتر', litre: 'لتر', kg: 'كغ' };
  const fdFeedName = f => (!f ? '' : (I18N.lang === 'ar' ? (f.name_ar || f.name || '') : (f.name_fr || f.name || '')));
  const fdUnit = u => {
    const s = String(u || '').trim();
    if (!s) return '—';
    return I18N.lang === 'ar' ? (FD_UNIT_FR_TO_AR[s.toLowerCase()] || s) : (FD_UNIT_AR_TO_FR[s] || s);
  };
  const fdCatLabel = c => I18N.lang === 'ar' ? (c.label_ar || c.label || '') : (c.label_fr || c.label || '');
  const fdPlotStatus = p => I18N.lang === 'ar' ? (p.status_ar || p.status_label || '—') : (p.status_fr || p.status_label || '—');
  const fdCalfPhase = c => I18N.lang === 'ar' ? (c.phase_label_ar || c.phase_label || '—') : (c.phase_label_fr || c.phase_label || '—');
  const fdParseCSV = (txt, kind) => {
    const lines = String(txt || '').split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    const out = [];
    for (const line of lines) {
      const parts = line.split(/[;\t,]/).map(s => s.trim());
      if (!parts.length || !parts[0]) continue;
      const head0 = parts[0].toLowerCase();
      if (head0 === 'id' || head0 === 'label' || head0 === 'numero' || head0 === 'nom' || head0 === 'lot' || head0 === 'الاسم' || head0 === 'الدفعة') continue;
      if (kind === 'cows') {
        const count = parts[1] !== undefined && parts[1] !== '' && !isNaN(Number(parts[1])) ? Number(parts[1]) : 1;
        out.push({
          label: parts[0],
          count,
          last_calving: parts[2] || null,
          ai_date: parts[3] || null,
        });
      } else {
        out.push({
          label: parts[0],
          birth_date: parts[1] || null,
          count: parts[2] !== undefined && parts[2] !== '' && !isNaN(Number(parts[2])) ? Number(parts[2]) : 1,
          sex: (parts[3] || 'M').toUpperCase().startsWith('F') ? 'F' : 'M',
          measured_weight: parts[4] !== undefined && parts[4] !== '' && !isNaN(Number(parts[4])) ? Number(parts[4]) : null,
        });
      }
    }
    return out;
  };
  const fdStageBadge = (s, lbl) => {
    if (s === 2 || s === 'جافة') return ['dry', t('Tarie')];
    if (s === 0 || s === 'إنتاج مرتفع') return ['pregnant', t('Pic de lactation')];
    if (s === 1 || s === 'إنتاج متناقص') return ['inseminated', t('Lactation décroissante')];
    if (s == null || s === 'مفتوحة/غير محددة') return ['heat', t('Non définie')];
    return ['', lbl || s || '—'];
  };
  const fdAlertBadge = l => (l === 'ko' ? ['bad', t('Alerte critique')] : l === 'wa' ? ['warn', t('Avertissement')] : ['ok', t('Information')]);
  const fdStatusBadge = st => (st === 'ko' ? ['bad', t('Déficit imminent')] : st === 'wa' ? ['warn', t('Déficit sur l’horizon')] : ['ok', t('Suffisant')]);
  const fdActBadge = st => {
    if (st === 'over') return ['bad', t('Dépassement')];
    if (st === 'under') return ['warn', t('Sous-consommation')];
    if (st === 'not_recorded') return ['', t('Non enregistré')];
    return ['ok', t('Conforme')];
  };

  function fodderReportSections(d) {
    const s = d.state, r = d.results, st = s.settings, k = r.kpis;
    const cows = r.cows_annotated || [], calves = r.calves_annotated || [], cats = r.categories || [];
    const evals = (r.feed_eval || []).filter(x => x.need_kg > 0 || x.stock_units > 0);
    const plots = r.plots_annotated || [], dm = r.dm_table || [];
    const supMap = (r.suppliers_calc && r.suppliers_calc.sup) || {};
    const supRows = Object.values(supMap);
    const actRows = (r.actual && r.actual.rows) || [];
    const m1 = r.milk && r.milk.m1, m2 = r.milk && r.milk.m2;
    const ce = (r.calves_eval && r.calves_eval.ce) || [];
    const scRows = (r.calves_eval && r.calves_eval.sc_rows) || [];
    const bestScAge = r.calves_eval && r.calves_eval.sc_best_age;
    const recs = r.recommendations || [];
    const alerts = r.alerts || [];
    const listSep = I18N.lang === 'ar' ? '، ' : ', ';
    const milkLine = m => t('{p} L · veaux {cvl} L · vendu {sold} L · valeur {v} DA vs alim. {c} DA · solde {b} DA ({m} DA/L)', {
      p: fdNum(m.p), cvl: fdNum(m.cvl), sold: fdNum(m.sold), v: fdNum(m.v), c: fdNum(m.c), b: fdNum(m.b), m: m.m == null ? '—' : m.m.toFixed(1),
    });

    return {
      html: `
        <div class="fodder-report" dir="${fdDir()}">
          <h2>${esc(t('Rapport complet de planification des fourrages et du troupeau'))}</h2>
          <p class="muted">${esc(t('Date de référence :'))} <b>${esc(k.ref_date)}</b> · ${esc(t('Horizon de prévision :'))} <b>${fdNum(k.horizon_days)} ${esc(t('jours'))}</b> (${esc(t('au'))} ${esc(k.end_date)})</p>

          <h3>${esc(t('1. Troupeau et horizon temporel'))}</h3>
          <div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Catégorie'))}</th><th class="n">${esc(t('Effectif aujourd’hui'))}</th><th class="n">${esc(t('Moyenne période'))}</th><th class="n">${esc(t('Coût (DA)'))}</th></tr></thead><tbody>
            ${cats.map(c => `<tr class="static"><td>${esc(fdCatLabel(c))}</td><td class="n">${fdNum(c.heads_today, 1)}</td><td class="n">${fdNum(c.heads_avg, 1)}</td><td class="n">${fdNum(c.cost)}</td></tr>`).join('')}
            <tr class="static" data-no-sort><td><b>${esc(t('Total'))}</b></td><td class="n"><b>${fdNum(k.heads_today, 1)}</b></td><td class="n">—</td><td class="n"><b>${fdNum(k.total_cost)} ${esc(t('DA'))}</b></td></tr>
          </tbody></table></div>
          <p style="margin-top:8px">${esc(t('Groupes de vaches :'))} <b>${cows.length}</b> · ${esc(t('Lots de veaux et génisses :'))} <b>${calves.length}</b></p>

          <h3>${esc(t('2. Résumé des alertes actives ({n})', { n: alerts.length }))}</h3>
          ${alerts.length ? `<ul>${alerts.map(a => `<li><b>${esc(fdAlertBadge(a.l)[1])}:</b> ${esc(a.t)}</li>`).join('')}</ul>` : `<p class="muted">${esc(t('Aucune alerte active.'))}</p>`}

          <h3>${esc(t('3. Rations retenues (kg brut / tête / jour)'))}</h3>
          <p class="muted">${esc(t('Gestation : {g} j · Tarissement : {d} j · Pic de lactation : {h} j · Cycle : {c} j', { g: st.gestation, d: st.dry_days, h: st.high_lactation_days, c: st.cycle_days }))}</p>

          <h3>${esc(t('4. Besoins en fourrages, stock et achats'))}</h3>
          <div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Aliment'))}</th><th>${esc(t('Unité'))}</th><th class="n">${esc(t('Besoin'))}</th><th class="n">${esc(t('Stock'))}</th><th class="n">${esc(t('Autoproduction'))}</th><th class="n">${esc(t('Solde'))}</th><th class="n">${esc(t('Rupture'))}</th><th class="n">${esc(t('À acheter'))}</th><th class="n">${esc(t('Coût d’achat'))}</th></tr></thead><tbody>
            ${evals.filter(x => x.need_kg > 0).map(x => `<tr class="static"><td>${esc(x.name)}</td><td>${esc(x.unit)}</td><td class="n">${fdNum(x.need_units, 1)}</td><td class="n">${fdNum(x.stock_units, 1)}</td><td class="n">${fdNum(x.own_units, 1)}</td><td class="n">${fdNum(x.balance_units, 1)}</td><td class="n">${x.runout_iso ? esc(x.runout_iso) + ' (' + x.runout_day + ' ' + esc(t('j')) + ')' : esc(t('Suffisant'))}</td><td class="n">${fdNum(x.to_buy_units)}</td><td class="n">${fdNum(x.buy_cost)} ${esc(t('DA'))}</td></tr>`).join('')}
          </tbody></table></div>

          <h3>${esc(t('5. Surfaces fourragères et autonomie (matière sèche)'))}</h3>
          ${plots.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Parcelle'))}</th><th>${esc(t('Culture'))}</th><th class="n">${esc(t('Surface (ha)'))}</th><th>${esc(t('Statut'))}</th><th class="n">${esc(t('Production brute nette (t)'))}</th><th class="n">${esc(t('Matière sèche (t)'))}</th></tr></thead><tbody>
            ${plots.map(p => `<tr class="static"><td>${esc(p.label)}</td><td>${esc(p.feed_name)}</td><td class="n">${fdNum(p.area_ha, 2)}</td><td>${esc(fdPlotStatus(p))}</td><td class="n">${fdNum(p.net_fresh_t, 1)}</td><td class="n">${fdNum(p.net_dm_t, 1)}</td></tr>`).join('')}
          </tbody></table></div>` : `<p class="muted">${esc(t('Aucune parcelle enregistrée.'))}</p>`}
          ${dm.length ? `<div class="table-wrap" style="margin-top:8px"><table class="t"><thead><tr><th>${esc(t('Fourrage'))}</th><th class="n">${esc(t('Besoin MS (t)'))}</th><th class="n">${esc(t('Stock + Autoproduction MS (t)'))}</th><th class="n">${esc(t('Couverture %'))}</th><th class="n">${esc(t('Hectares supp.'))}</th></tr></thead><tbody>
            ${dm.map(x => `<tr class="static"><td>${esc(x.name)}</td><td class="n">${fdNum(x.need_dm_t, 1)}</td><td class="n">${fdNum(x.stock_dm_t + x.own_dm_t, 1)}</td><td class="n">${x.coverage_pct == null ? '—' : x.coverage_pct.toFixed(0) + '%'}</td><td class="n">${x.extra_ha == null ? '—' : fdNum(x.extra_ha, 1)}</td></tr>`).join('')}
          </tbody></table></div>` : ''}

          <h3>${esc(t('6. Consommation réelle vs théorique'))}</h3>
          ${actRows.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Aliment'))}</th><th class="n">${esc(t('Théorique (kg)'))}</th><th class="n">${esc(t('Réel (kg)'))}</th><th class="n">${esc(t('Écart %'))}</th><th>${esc(t('Statut'))}</th></tr></thead><tbody>
            ${actRows.map(x => `<tr class="static"><td>${esc(x.name)}</td><td class="n">${fdNum(x.th)}</td><td class="n">${fdNum(x.ac)}</td><td class="n">${x.p == null ? '—' : x.p.toFixed(1) + '%'}</td><td>${esc(fdActBadge(x.status)[1])}</td></tr>`).join('')}
          </tbody></table></div>` : `<p class="muted">${esc(t('Aucune période réelle enregistrée.'))}</p>`}

          <h3>${esc(t('7. Bilan lait théorique et réel'))}</h3>
          <p><b>${esc(t('Théorique :'))}</b> ${m1 ? esc(milkLine(m1)) : '—'}</p>
          ${m2 ? `<p><b>${esc(t('Réel :'))}</b> ${esc(milkLine(m2))}</p>` : ''}

          <h3>${esc(t('8. Veaux, croissance et scénarios de vente'))}</h3>
          ${ce.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Lot'))}</th><th>${esc(t('Sexe'))}</th><th class="n">${esc(t('Nombre'))}</th><th class="n">${esc(t('Âge (j)'))}</th><th class="n">${esc(t('Poids (kg)'))}</th><th class="n">${esc(t('GMQ (g/j)'))}</th><th class="n">${esc(t('Marge actuelle/tête'))}</th><th>${esc(t('Vente optimale'))}</th></tr></thead><tbody>
            ${ce.map(e => `<tr class="static"><td>${esc(e.id)}</td><td>${esc(e.sx === 'F' ? t('Femelle') : t('Mâle'))}</td><td class="n">${fdNum(e.n)}</td><td class="n">${fdNum(e.a)}</td><td class="n">${fdNum(e.w, 1)}</td><td class="n">${e.gmq == null ? '—' : fdNum(e.gmq)}</td><td class="n">${fdNum(e.mNow)} ${esc(t('DA'))}</td><td>${e.sx === 'M' ? esc(e.date) + ' (' + fdNum(e.wS, 0) + ' ' + esc(t('kg')) + ')' : esc(t('Renouvellement'))}</td></tr>`).join('')}
          </tbody></table></div>` : `<p class="muted">${esc(t('Aucun lot de veaux dans le programme.'))}</p>`}
          ${scRows.length ? `<div class="table-wrap" style="margin-top:8px"><table class="t"><thead><tr><th>${esc(t('Stade de vente'))}</th><th class="n">${esc(t('Poids (kg)'))}</th><th class="n">${esc(t('Recette (DA)'))}</th><th class="n">${esc(t('Coût alim.'))}</th><th class="n">${esc(t('Net par tête'))}</th></tr></thead><tbody>
            ${scRows.map(x => `<tr class="static ${x.a === bestScAge ? 'star-row' : ''}"><td>${x.a === bestScAge ? '★ ' : ''}${esc(x.lab)}</td><td class="n">${fdNum(x.w, 0)}</td><td class="n">${fdNum(x.rev)}</td><td class="n">${fdNum(x.feed)}</td><td class="n"><b>${fdNum(x.net)} ${esc(t('DA'))}</b></td></tr>`).join('')}
          </tbody></table></div>` : ''}

          <h3>${esc(t('9. Fournisseurs et échéances'))}</h3>
          ${supRows.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>${esc(t('Fournisseur'))}</th><th>${esc(t('Aliments'))}</th><th class="n">${esc(t('Engagement'))}</th><th class="n">${esc(t('Livré'))}</th><th class="n">${esc(t('Payé'))}</th><th class="n">${esc(t('Solde dû'))}</th><th>${esc(t('Prochaine échéance'))}</th></tr></thead><tbody>
            ${supRows.map(sp => `<tr class="static"><td>${esc(sp.name)}</td><td>${esc((sp.fe || []).join(listSep) || '—')}</td><td class="n">${fdNum(sp.val)}</td><td class="n">${fdNum(sp.dv)}</td><td class="n">${fdNum(sp.paid)}</td><td class="n"><b>${fdNum(sp.bal)} ${esc(t('DA'))}</b></td><td>${esc(sp.due_iso || '—')}</td></tr>`).join('')}
          </tbody></table></div>` : `<p class="muted">${esc(t('Aucun fournisseur enregistré.'))}</p>`}

          <h3>${esc(t('10. Recommandations et pistes d’action'))}</h3>
          ${recs.length ? `<ul>${recs.map(rc => `<li><b>${esc(rc.title)}:</b> ${esc(rc.body)}</li>`).join('')}</ul>` : `<p class="muted">${esc(t('Aucune recommandation supplémentaire.'))}</p>`}
        </div>
      `,
      text: [
        `${t('Rapport complet de planification des fourrages')} — ${t('Référence')} : ${k.ref_date} — ${t('Horizon')} : ${k.horizon_days} ${t('jours')} (${t('au')} ${k.end_date})`,
        ``,
        `${t('1. Troupeau :')} ${fdNum(k.heads_today, 1)} ${t('têtes aujourd’hui')} | ${t('Coût total :')} ${fdNum(k.total_cost)} ${t('DA')}`,
        ...cats.map(c => `   - ${fdCatLabel(c)}: ${fdNum(c.heads_today, 1)} ${t('têtes')} (${fdNum(c.cost)} ${t('DA')})`),
        ``,
        `${t('2. Alertes actives ({n})', { n: alerts.length })}:`,
        ...(alerts.length ? alerts.map(a => `   [${fdAlertBadge(a.l)[1]}] ${a.t}`) : [`   ${t('Aucune alerte active.')}`]),
        ``,
        `3. ${t('Gestation : {g} j · Tarissement : {d} j · Pic de lactation : {h} j · Cycle : {c} j', { g: st.gestation, d: st.dry_days, h: st.high_lactation_days, c: st.cycle_days })}`,
        ``,
        `${t('4. Besoins en fourrages et coût d’achat')} (${fdNum(k.buy_cost)} ${t('DA')}):`,
        ...evals.filter(x => x.need_kg > 0).map(x => `   - ${x.name}: ${t('Besoin')} ${fdNum(x.need_units, 1)} ${x.unit} | ${t('Stock')} ${fdNum(x.stock_units, 1)} | ${t('Autoproduction')} ${fdNum(x.own_units, 1)} | ${t('À acheter')} ${fdNum(x.to_buy_units)} (${fdNum(x.buy_cost)} ${t('DA')})`),
        ``,
        `${t('5. Surfaces fourragères')} (${plots.length}):`,
        ...(plots.length ? plots.map(p => `   - ${p.label} (${p.feed_name}): ${fdNum(p.area_ha, 2)} ${t('ha')} -> ${fdNum(p.net_fresh_t, 1)} ${t('t')} / ${fdNum(p.net_dm_t, 1)} ${t('t MS')}`) : [`   ${t('Aucune parcelle enregistrée.')}`]),
        ``,
        `${t('6. Consommation réelle')} (${r.actual ? r.actual.days : 0} ${t('j')}):`,
        ...(actRows.length ? actRows.map(x => `   - ${x.name}: ${t('Théorique')} ${fdNum(x.th)} ${t('kg')} | ${t('Réel')} ${fdNum(x.ac)} ${t('kg')} | ${fdActBadge(x.status)[1]}`) : [`   ${t('Aucune période réelle enregistrée.')}`]),
        ``,
        `${t('7. Bilan lait')}:`,
        m1 ? `   - ${t('Théorique :')} ${milkLine(m1)}` : `   - ${t('Théorique :')} —`,
        m2 ? `   - ${t('Réel :')} ${milkLine(m2)}` : '',
        ``,
        `${t('8. Veaux et scénarios de vente')} (${ce.length}):`,
        ...ce.map(e => `   - ${e.id} (${e.sx === 'F' ? t('Femelle') : t('Mâle')}, ${fdNum(e.n)}): ${fdNum(e.a)} ${t('j')}, ${fdNum(e.w, 1)} ${t('kg')}, ${t('Marge')} ${fdNum(e.mNow)} ${t('DA')}`),
        ``,
        `${t('9. Fournisseurs')} (${supRows.length}):`,
        ...(supRows.length ? supRows.map(sp => `   - ${sp.name}: ${t('Solde dû')} ${fdNum(sp.bal)} ${t('DA')} (${t('Échéance')} ${sp.due_iso || '—'})`) : [`   ${t('Aucun fournisseur enregistré.')}`]),
        ``,
        `${t('10. Recommandations :')}`,
        ...recs.map(rc => `   * ${rc.title}: ${rc.body}`),
      ].filter(x => x !== '').join('\n'),
    };
  }


  /* ====================================================================== data */

  /* ========================================================= Phase 4 : Studio Développeur */
  const devState = () => (GT.ui.dev = GT.ui.dev || {
    tab: 'knowledge',
    subMode: 'cards', // cards | intents | synonyms
    selectedCardId: null,
    selectedIntentId: null,
    selectedIntvId: null,
    selectedHbId: null,
    query: '',
    queryLang: 'auto',
    lastQueryRes: null,
    simLang: 'fr',
    simTrigger: '',
    simMetrics: {
      milk_drop_pct_vs_7d: 0,
      concentrate_milk_ratio: 0.45,
      scc_max: 120000,
      iofc_margin_da: 12000,
      feed_cost_share_pct: 50,
      max_open_days: 70,
      dry_vl14_missing: 0,
      critical_flags_count: 0,
    },
    lastSimRes: null,
    lastValidation: null,
    lastBuildRes: null,
    showLog: false,
  });

  function renderDevSandbox(st, studio) {
    const qr = st.lastQueryRes;
    const sr = st.lastSimRes;
    const m = st.simMetrics || {};
    return html`
      <div class="stack">
        ${panel(t('Testeur de routage sémantique'), html`
          <div class="fld" style="margin-bottom:10px">
            <label for="dev-test-q">${t('Requête FR ou AR')}</label>
            <div class="gt-dev-form-row" style="grid-template-columns:minmax(0,1fr) 92px;margin-bottom:0">
              <input id="dev-test-q" class="field-in" dir="auto" type="text" value="${st.query || ''}" placeholder="${t('Ex : comment éviter SARA / كيف أتجنب الحماض')}">
              <select id="dev-test-lang" class="field-in">
                <option value="auto" ${st.queryLang === 'auto' ? raw('selected') : ''}>Auto</option>
                <option value="fr" ${st.queryLang === 'fr' ? raw('selected') : ''}>FR</option>
                <option value="ar" ${st.queryLang === 'ar' ? raw('selected') : ''}>AR</option>
              </select>
            </div>
          </div>
          <div class="gt-dev-bar-acts" style="margin-bottom:10px;justify-content:flex-start">
            <button type="button" class="btn small primary" data-dev-test-run style="margin-inline-start:0">${t('Tester la requête')}</button>
            <button type="button" class="btn small" data-dev-qpreset="évalue ma ferme">${t('Audit ferme')}</button>
            <button type="button" class="btn small" data-dev-qpreset="comment éviter l'acidose ruminale SARA">SARA</button>
            <button type="button" class="btn small" data-dev-qpreset="تغذية البقرة الجافة قبل الولادة">AR الجافة</button>
          </div>
          ${qr ? html`
            <div class="gt-dev-box">
              <div class="gt-dev-bar-info" style="margin-bottom:8px">
                <span class="pill green">${qr.response && qr.response.action ? qr.response.action : 'fallback'}</span>
                <span class="pill">${t('Confiance')} : ${Math.round((qr.confidence || 0) * 100)}%</span>
                <span class="pill">OOD : ${Math.round((qr.p_ood || 0) * 100)}%</span>
                <span class="pill">Proto : ${fmt.num(qr.max_proto || 0, 2)}</span>
              </div>
              <div style="margin-bottom:10px">
                ${(qr.top_matches || []).map(tm => html`
                  <div class="gt-dev-score-row">
                    <span><b>${tm.intent}</b></span>
                    <span class="n muted">${Math.round((tm.prob || 0) * 100)}% (${fmt.num(tm.score || 0, 2)})</span>
                  </div>`)}
              </div>
              <div class="sub" style="white-space:pre-line;color:var(--ink)">${(qr.response && qr.response.reply) || t('Aucune réponse.')}</div>
            </div>` : html`<p class="muted">${t('Saisissez une question pour inspecter les scores du routeur et la réponse générée.')}</p>`}
        `)}
        ${panel(t('Simulateur de déclencheurs & audit'), html`
          <div class="gt-dev-bar-acts" style="margin-bottom:10px;justify-content:flex-start">
            <button type="button" class="btn small" data-dev-spreset="milk" style="margin-inline-start:0">${t('Chute lait 22%')}</button>
            <button type="button" class="btn small" data-dev-spreset="sara">${t('Acidose SARA (0.65)')}</button>
            <button type="button" class="btn small" data-dev-spreset="scc">${t('SCC 350k')}</button>
            <button type="button" class="btn small" data-dev-spreset="open135">${t('Jours ouverts 135 j')}</button>
            <button type="button" class="btn small" data-dev-spreset="feed68">${t('Part alim 68%')}</button>
          </div>
          <div class="gt-dev-form-row">
            <div class="fld"><label>${t('Baisse lait 7j (%)')}</label><input class="field-in" data-sim-m="milk_drop_pct_vs_7d" type="number" step="0.1" value="${m.milk_drop_pct_vs_7d ?? 0}"></div>
            <div class="fld"><label>${t('Concentré/Lait')}</label><input class="field-in" data-sim-m="concentrate_milk_ratio" type="number" step="0.01" value="${m.concentrate_milk_ratio ?? 0}"></div>
            <div class="fld"><label>${t('SCC max (/ml)')}</label><input class="field-in" data-sim-m="scc_max" type="number" step="1000" value="${m.scc_max ?? 0}"></div>
            <div class="fld"><label>${t('IOFC (DA)')}</label><input class="field-in" data-sim-m="iofc_margin_da" type="number" step="100" value="${m.iofc_margin_da ?? 0}"></div>
            <div class="fld"><label>${t('Part alim (%)')}</label><input class="field-in" data-sim-m="feed_cost_share_pct" type="number" step="0.1" value="${m.feed_cost_share_pct ?? 0}"></div>
            <div class="fld"><label>${t('Jours ouverts max')}</label><input class="field-in" data-sim-m="max_open_days" type="number" step="1" value="${m.max_open_days ?? 0}"></div>
            <div class="fld"><label>${t('VL14 absent (0/1)')}</label><input class="field-in" data-sim-m="dry_vl14_missing" type="number" min="0" max="1" step="1" value="${m.dry_vl14_missing ?? 0}"></div>
            <div class="fld"><label>${t('Point critique')}</label><select class="field-in" id="dev-sim-tp">
              <option value="" ${!st.simTrigger ? raw('selected') : ''}>${t('Tous')}</option>
              ${((studio.intervention_rules && studio.intervention_rules.trigger_points) || []).map(tp => html`<option value="${tp}" ${st.simTrigger === tp ? raw('selected') : ''}>${tp}</option>`)}
            </select></div>
          </div>
          <div class="gt-dev-bar-acts" style="justify-content:flex-start;margin-bottom:10px">
            <select id="dev-sim-lang" class="field-in" style="width:92px;margin-inline-start:0">
              <option value="fr" ${st.simLang === 'fr' ? raw('selected') : ''}>FR</option>
              <option value="ar" ${st.simLang === 'ar' ? raw('selected') : ''}>AR</option>
            </select>
            <button type="button" class="btn small primary" data-dev-sim-run>${t('Simuler les règles')}</button>
          </div>
          ${sr ? html`
            <div class="gt-dev-box">
              <b>${t('Alertes Heartbeat déclenchées ({n})', { n: (sr.heartbeat_alerts || []).length })}</b>
              ${(sr.heartbeat_alerts || []).length ? html`<div style="margin:6px 0 10px">${sr.heartbeat_alerts.map(al => html`
                <div class="gt-hb-row" style="padding:7px 0">
                  <div class="gt-hb-main" style="padding-inline-end:0">
                    <span class="pill ${al.severity === 'critical' ? 'red' : 'warn'}">${al.severity}</span> <b>${al.title}</b>
                    <div class="sub">${al.body}</div>
                  </div>
                </div>`)}</div>` : html`<p class="muted" style="margin:4px 0 8px">${t('Aucune alerte Heartbeat déclenchée.')}</p>`}
              <b>${t('Interventions UI ({n})', { n: (sr.interventions || []).length })}</b>
              ${(sr.interventions || []).length ? html`<div style="margin-top:6px">${sr.interventions.map(it => html`
                <div class="gt-intv-band ${it.severity === 'critical' ? 'sev-critical' : ''}" style="margin-bottom:6px;padding:8px 10px">
                  <div class="gt-intv-copy"><b>${it.mode} · ${it.trigger_point}</b><span>${it.message}</span></div>
                </div>`)}</div>` : html`<p class="muted" style="margin:4px 0 0">${t('Aucune intervention déclenchée.')}</p>`}
            </div>` : html`<p class="muted">${t('Testez des métriques simulées sans modifier la base réelle.')}</p>`}
        `)}
      </div>`;
  }

  function renderKnowledgeTab(st, studio) {
    const mode = st.subMode || 'cards';
    const cards = studio.knowledge_cards || [];
    const intents = studio.intent_entries || [];
    const synonyms = studio.synonyms || {};
    const cats = studio.knowledge_categories || ['nutrition_rationing', 'milk_quality', 'cattle_management', 'farm_economics', 'algeria_dairy_system'];

    let bodyHtml = '';
    if (mode === 'cards') {
      const sel = st.selectedCardId === '__new__'
        ? { card_id: '', topic_id: '', category: cats[0], locales: { french: {}, arabic: {}, english: {} } }
        : (cards.find(c => c.card_id === st.selectedCardId) || cards[0] || { card_id: '', topic_id: '', category: cats[0], locales: { french: {}, arabic: {}, english: {} } });
      if (st.selectedCardId == null && sel.card_id) st.selectedCardId = sel.card_id;
      const fr = (sel.locales && sel.locales.french) || {};
      const ar = (sel.locales && sel.locales.arabic) || {};
      const en = (sel.locales && sel.locales.english) || {};
      const isNew = st.selectedCardId === '__new__' || !sel.card_id;
      bodyHtml = html`
        <div class="gt-dev-split">
          <div>
            <button type="button" class="btn small primary" style="width:100%;margin-bottom:8px" data-dev-new-card>+ ${t('Nouvelle fiche scientifique')}</button>
            <div class="gt-dev-list">
              ${cards.map(c => html`<button type="button" class="gt-dev-item ${sel.card_id === c.card_id && !isNew ? 'is-selected' : ''}" data-dev-pick-card="${c.card_id}">
                <strong>${(c.locales && c.locales.french && c.locales.french.title) || c.card_id}</strong>
                <span>${c.card_id} · ${c.category}</span>
              </button>`)}
            </div>
          </div>
          <div class="gt-dev-box">
            <h4>${isNew ? t('Nouvelle fiche scientifique') : t('Modifier la fiche') + ' : ' + sel.card_id}</h4>
            <div class="gt-dev-form-row">
              <div class="fld"><label>${t('ID Fiche (card_id)')} *</label><input id="dc-id" class="field-in" value="${sel.card_id || ''}" ${!isNew ? raw('readonly') : ''}></div>
              <div class="fld"><label>${t('Catégorie')}</label><select id="dc-cat" class="field-in">${cats.map(cat => html`<option value="${cat}" ${sel.category === cat ? raw('selected') : ''}>${cat}</option>`)}</select></div>
              <div class="fld"><label>${t('Sujet (topic_id)')}</label><input id="dc-topic" class="field-in" value="${sel.topic_id || sel.card_id || ''}"></div>
            </div>
            <div class="gt-dev-bilingual">
              <div class="stack">
                <b>Français *</b>
                <div class="fld"><label>${t('Titre FR')} *</label><input id="dc-fr-title" class="field-in" value="${fr.title || ''}"></div>
                <div class="fld"><label>${t('Mots-clés FR (virgules)')}</label><input id="dc-fr-kw" class="field-in" value="${Array.isArray(fr.keywords) ? fr.keywords.join(', ') : (fr.keywords || '')}"></div>
                <div class="fld"><label>${t('Principe scientifique FR')} *</label><textarea id="dc-fr-sci" class="field-in" rows="3">${fr.scientific_principle || ''}</textarea></div>
                <div class="fld"><label>${t('Conseil pratique FR')} *</label><textarea id="dc-fr-adv" class="field-in" rows="3">${fr.practical_advice || ''}</textarea></div>
                <div class="fld"><label>${t('Contexte Algérie FR')}</label><textarea id="dc-fr-dz" class="field-in" rows="2">${fr.algeria_context || ''}</textarea></div>
                <div class="fld"><label>${t('Référence scientifique FR')}</label><input id="dc-fr-src" class="field-in" value="${fr.source_reference || 'INRAE / FAO / ITElv'}"></div>
              </div>
              <div class="stack" dir="rtl">
                <b>العربية *</b>
                <div class="fld"><label>${t('Titre AR')} *</label><input id="dc-ar-title" class="field-in" dir="rtl" value="${ar.title || ''}"></div>
                <div class="fld"><label>${t('Mots-clés AR (virgules)')}</label><input id="dc-ar-kw" class="field-in" dir="rtl" value="${Array.isArray(ar.keywords) ? ar.keywords.join(', ') : (ar.keywords || '')}"></div>
                <div class="fld"><label>${t('Principe scientifique AR')} *</label><textarea id="dc-ar-sci" class="field-in" dir="rtl" rows="3">${ar.scientific_principle || ''}</textarea></div>
                <div class="fld"><label>${t('Conseil pratique AR')} *</label><textarea id="dc-ar-adv" class="field-in" dir="rtl" rows="3">${ar.practical_advice || ''}</textarea></div>
                <div class="fld"><label>${t('Contexte Algérie AR')}</label><textarea id="dc-ar-dz" class="field-in" dir="rtl" rows="2">${ar.algeria_context || ''}</textarea></div>
                <div class="fld"><label>${t('Référence scientifique AR')}</label><input id="dc-ar-src" class="field-in" dir="rtl" value="${ar.source_reference || 'INRAE / FAO / ITElv'}"></div>
              </div>
            </div>
            <details style="margin-top:10px">
              <summary style="cursor:pointer;font-size:13px;color:var(--ink-2)">${t('Traduction anglaise (optionnelle — désactivée en production)')}</summary>
              <div class="gt-dev-form-row" style="margin-top:8px">
                <div class="fld"><label>Title (EN)</label><input id="dc-en-title" class="field-in" value="${en.title || ''}"></div>
                <div class="fld"><label>Keywords (EN)</label><input id="dc-en-kw" class="field-in" value="${Array.isArray(en.keywords) ? en.keywords.join(', ') : (en.keywords || '')}"></div>
              </div>
              <div class="gt-dev-form-row">
                <div class="fld"><label>Scientific principle (EN)</label><textarea id="dc-en-sci" class="field-in" rows="2">${en.scientific_principle || ''}</textarea></div>
                <div class="fld"><label>Practical advice (EN)</label><textarea id="dc-en-adv" class="field-in" rows="2">${en.practical_advice || ''}</textarea></div>
              </div>
            </details>
            <div class="gt-dev-bilingual" style="margin-top:10px">
              <div class="fld"><label>${t('Phrases de recherche supplémentaires (FR, 1/ligne)')}</label><textarea id="dc-fr-train" class="field-in" rows="2"></textarea></div>
              <div class="fld" dir="rtl"><label>${t('عبارات بحث إضافية (AR، سطر لكل عبارة)')}</label><textarea id="dc-ar-train" class="field-in" dir="rtl" rows="2"></textarea></div>
            </div>
            <div class="form-foot" style="margin-top:12px">
              <button type="button" class="btn small" data-dev-suggest="card">${t('Suggérer des variantes')}</button>
              <span class="grow"></span>
              ${!isNew ? html`<button type="button" class="btn small danger" data-dev-del-card="${sel.card_id}">${t('Supprimer')}</button>` : ''}
              <button type="button" class="btn small primary" data-dev-save-card>${t('Enregistrer la fiche')}</button>
            </div>
          </div>
        </div>`;
    } else if (mode === 'intents') {
      const sel = st.selectedIntentId === '__new__'
        ? { intent_id: '', file: 'custom_intents.json', type: 'manual_guide', group: 'manual_guides', action_id: 'manual_guide', nav_target: '#/dashboard', training: { french: [], arabic: [], english: [] }, responds: { french: {}, arabic: {}, english: {} } }
        : (intents.find(x => x.intent_id === st.selectedIntentId) || intents[0] || { intent_id: '', file: 'custom_intents.json', type: 'action', group: 'custom', action_id: '', nav_target: '#/dashboard', training: { french: [], arabic: [], english: [] }, responds: { french: {}, arabic: {}, english: {} } });
      if (st.selectedIntentId == null && sel.intent_id) st.selectedIntentId = sel.intent_id;
      const isNew = st.selectedIntentId === '__new__' || !sel.intent_id;
      const trFr = (sel.training && sel.training.french) || [];
      const trAr = (sel.training && sel.training.arabic) || [];
      const rpFr = (sel.responds && sel.responds.french) || {};
      const rpAr = (sel.responds && sel.responds.arabic) || {};
      const respFrText = rpFr.card ? JSON.stringify(rpFr.card, null, 2) : (rpFr.templates ? (rpFr.templates.ok || JSON.stringify(rpFr.templates, null, 2)) : JSON.stringify(rpFr, null, 2));
      const respArText = rpAr.card ? JSON.stringify(rpAr.card, null, 2) : (rpAr.templates ? (rpAr.templates.ok || JSON.stringify(rpAr.templates, null, 2)) : JSON.stringify(rpAr, null, 2));
      bodyHtml = html`
        <div class="gt-dev-split">
          <div>
            <button type="button" class="btn small primary" style="width:100%;margin-bottom:8px" data-dev-new-intent>+ ${t('Nouvelle intention / guide')}</button>
            <div class="gt-dev-list">
              ${intents.map(it => html`<button type="button" class="gt-dev-item ${sel.intent_id === it.intent_id && !isNew ? 'is-selected' : ''}" data-dev-pick-intent="${it.intent_id}">
                <strong>${it.intent_id}</strong>
                <span>${it.type} · ${it.file}</span>
              </button>`)}
            </div>
          </div>
          <div class="gt-dev-box">
            <h4>${isNew ? t('Nouvelle intention / guide') : t('Intention') + ' : ' + sel.intent_id}</h4>
            <div class="gt-dev-form-row">
              <div class="fld"><label>intent_id *</label><input id="di-id" class="field-in" value="${sel.intent_id || ''}" ${!isNew ? raw('readonly') : ''}></div>
              <div class="fld"><label>${t('Type')}</label><select id="di-type" class="field-in">
                <option value="manual_guide" ${sel.type === 'manual_guide' ? raw('selected') : ''}>manual_guide</option>
                <option value="action" ${sel.type === 'action' ? raw('selected') : ''}>action</option>
                <option value="report" ${sel.type === 'report' ? raw('selected') : ''}>report</option>
                <option value="static" ${sel.type === 'static' ? raw('selected') : ''}>static</option>
              </select></div>
              <div class="fld"><label>${t('Action backend')}</label><select id="di-action" class="field-in">
                <option value="">—</option>
                ${(studio.actions || []).map(a => html`<option value="${a}" ${sel.action_id === a ? raw('selected') : ''}>${a}</option>`)}
              </select></div>
              <div class="fld"><label>${t('Route UI (si guide)')}</label><input id="di-nav" class="field-in" value="${sel.nav_target || (rpFr.card && rpFr.card.nav_target) || '#/dashboard'}"></div>
              <div class="fld"><label>${t('Fichier outil')}</label><input id="di-file" class="field-in" value="${sel.file || 'custom_intents.json'}"></div>
              <div class="fld"><label>${t('Groupe')}</label><input id="di-group" class="field-in" value="${sel.group || ''}"></div>
            </div>
            <div class="gt-dev-bilingual">
              <div class="stack">
                <b>Français *</b>
                <div class="fld"><label>${t('Phrases d’entraînement FR (1/ligne)')} *</label><textarea id="di-tr-fr" class="field-in" rows="5">${trFr.join('\n')}</textarea></div>
                <div class="fld"><label>${t('Réponse / Carte JSON (FR)')}</label><textarea id="di-rp-fr" class="field-in" rows="5">${respFrText === '{}' ? '' : respFrText}</textarea></div>
              </div>
              <div class="stack" dir="rtl">
                <b>العربية *</b>
                <div class="fld"><label>${t('عبارات التدريب AR (سطر لكل عبارة)')} *</label><textarea id="di-tr-ar" class="field-in" dir="rtl" rows="5">${trAr.join('\n')}</textarea></div>
                <div class="fld"><label>${t('الرد أو بطاقة JSON (AR)')}</label><textarea id="di-rp-ar" class="field-in" dir="rtl" rows="5">${respArText === '{}' ? '' : respArText}</textarea></div>
              </div>
            </div>
            <div class="form-foot" style="margin-top:12px">
              <button type="button" class="btn small" data-dev-suggest="intent">${t('Suggérer des variantes')}</button>
              <span class="grow"></span>
              ${!isNew ? html`<button type="button" class="btn small danger" data-dev-del-intent="${sel.intent_id}">${t('Supprimer')}</button>` : ''}
              <button type="button" class="btn small primary" data-dev-save-intent>${t('Enregistrer l’intention')}</button>
            </div>
          </div>
        </div>`;
    } else {
      const synRows = Object.entries(synonyms);
      bodyHtml = html`
        <div class="gt-dev-box">
          <h4>${t('Synonymes sémantiques (config.json)')}</h4>
          <p class="muted">${t('Un synonyme remplace une variante ou terme dialectal par son mot-clé canonique avant le classement ML.')}</p>
          <div class="gt-dev-form-row" style="grid-template-columns:1fr 1fr 120px">
            <div class="fld"><label>${t('Terme source')}</label><input id="ds-k" class="field-in" dir="auto" placeholder="${t('Ex : vl14 / كليما')}"></div>
            <div class="fld"><label>${t('Mot canonique')}</label><input id="ds-v" class="field-in" dir="auto" placeholder="${t('Ex : tarissement')}"></div>
            <div class="fld" style="justify-content:flex-end"><button type="button" class="btn small primary" data-dev-add-syn>${t('Ajouter')}</button></div>
          </div>
          <div class="table-wrap" style="max-height:360px;overflow:auto"><table class="t"><thead><tr><th>${t('Source')}</th><th>${t('Cible')}</th><th></th></tr></thead><tbody>
            ${synRows.length ? synRows.map(([k, v]) => html`<tr class="static"><td>${k}</td><td><b>${v}</b></td><td class="n"><button type="button" class="btn small ghost" data-dev-del-syn="${k}">${t('Supprimer')}</button></td></tr>`) : html`<tr><td colspan="3" class="muted">${t('Aucun synonyme.')}</td></tr>`}
          </tbody></table></div>
        </div>`;
    }

    return html`
      <div class="tabs" style="margin-bottom:12px">
        <button type="button" aria-selected="${mode === 'cards' ? 'true' : 'false'}" data-dev-sub="cards">${t('Fiches scientifiques')} (${cards.length})</button>
        <button type="button" aria-selected="${mode === 'intents' ? 'true' : 'false'}" data-dev-sub="intents">${t('Guides & Intentions')} (${intents.length})</button>
        <button type="button" aria-selected="${mode === 'synonyms' ? 'true' : 'false'}" data-dev-sub="synonyms">${t('Synonymes')} (${Object.keys(synonyms).length})</button>
      </div>
      ${bodyHtml}`;
  }

  function renderInterventionsTab(st, studio) {
    const ir = studio.intervention_rules || {};
    const rules = ir.rules || [];
    const tps = ir.trigger_points || ['milk_save', 'ration_edit', 'expense_save', 'health_log', 'dashboard_load'];
    const modes = ir.modes || ['silent_audit', 'inline_banner', 'chat_prompt'];
    const sel = st.selectedIntvId === '__new__'
      ? { id: '', enabled: true, trigger_point: tps[0], mode: 'inline_banner', severity: 'warning', condition: { metric: 'milk_drop_pct_vs_7d', op: '>', value: 15 }, prompt_fr: '', prompt_ar: '', ask_query_fr: '', ask_query_ar: '', navigate_to: '#/alerts', action_id: '' }
      : (rules.find(r => r.id === st.selectedIntvId) || rules[0] || { id: '', enabled: true, trigger_point: tps[0], mode: 'inline_banner', severity: 'warning', condition: { metric: '', op: '>', value: 0 }, prompt_fr: '', prompt_ar: '', ask_query_fr: '', ask_query_ar: '', navigate_to: '#/alerts', action_id: '' });
    if (st.selectedIntvId == null && sel.id) st.selectedIntvId = sel.id;
    const isNew = st.selectedIntvId === '__new__' || !sel.id;
    const cond = sel.condition || {};
    return html`
      <div class="gt-dev-split">
        <div>
          <button type="button" class="btn small primary" style="width:100%;margin-bottom:8px" data-dev-new-intv>+ ${t('Nouvelle intervention')}</button>
          <div class="gt-dev-list">
            ${rules.map(r => html`<button type="button" class="gt-dev-item ${sel.id === r.id && !isNew ? 'is-selected' : ''}" data-dev-pick-intv="${r.id}">
              <strong>${r.id}</strong>
              <span>${r.trigger_point} · ${r.mode} (${condText(r.condition)})</span>
            </button>`)}
          </div>
        </div>
        <div class="gt-dev-box">
          <h4>${isNew ? t('Nouvelle règle d’intervention') : t('Intervention') + ' : ' + sel.id}</h4>
          <div class="gt-dev-form-row">
            <div class="fld"><label>ID *</label><input id="dv-id" class="field-in" value="${sel.id || ''}" ${!isNew ? raw('readonly') : ''}></div>
            <div class="fld"><label>${t('Déclencheur')}</label><select id="dv-tp" class="field-in">${tps.map(x => html`<option value="${x}" ${sel.trigger_point === x ? raw('selected') : ''}>${x}</option>`)}</select></div>
            <div class="fld"><label>${t('Mode UI')}</label><select id="dv-mode" class="field-in">${modes.map(x => html`<option value="${x}" ${sel.mode === x ? raw('selected') : ''}>${x}</option>`)}</select></div>
            <div class="fld"><label>${t('Gravité')}</label><select id="dv-sev" class="field-in">
              ${['info', 'warning', 'critical'].map(x => html`<option value="${x}" ${sel.severity === x ? raw('selected') : ''}>${x}</option>`)}
            </select></div>
          </div>
          <div class="gt-dev-form-row">
            <div class="fld"><label>${t('Métrique')}</label><input id="dv-met" class="field-in" value="${cond.metric || ''}"></div>
            <div class="fld"><label>${t('Opérateur')}</label><select id="dv-op" class="field-in">
              ${['>', '>=', '<', '<=', '=='].map(op => html`<option value="${op}" ${cond.op === op ? raw('selected') : ''}>${op}</option>`)}
            </select></div>
            <div class="fld"><label>${t('Seuil')}</label><input id="dv-val" class="field-in" type="number" step="any" value="${cond.value != null ? cond.value : 0}"></div>
            <div class="fld"><label>${t('Route UI')}</label><input id="dv-nav" class="field-in" value="${sel.navigate_to || ''}"></div>
            <div class="fld"><label>${t('Action liée')}</label><select id="dv-act" class="field-in">
              <option value="">—</option>
              ${(studio.actions || []).map(a => html`<option value="${a}" ${sel.action_id === a ? raw('selected') : ''}>${a}</option>`)}
            </select></div>
            <div class="fld" style="justify-content:flex-end"><label class="switch-line"><input id="dv-en" type="checkbox" ${sel.enabled !== false ? raw('checked') : ''}><span>${t('Active')}</span></label></div>
          </div>
          <div class="gt-dev-bilingual">
            <div class="stack">
              <div class="fld"><label>${t('Message FR')} *</label><textarea id="dv-pfr" class="field-in" rows="3">${sel.prompt_fr || ''}</textarea></div>
              <div class="fld"><label>${t('Requête assistant FR')}</label><input id="dv-qfr" class="field-in" value="${sel.ask_query_fr || ''}"></div>
            </div>
            <div class="stack" dir="rtl">
              <div class="fld"><label>${t('Message AR')} *</label><textarea id="dv-par" class="field-in" dir="rtl" rows="3">${sel.prompt_ar || ''}</textarea></div>
              <div class="fld"><label>${t('Requête assistant AR')}</label><input id="dv-qar" class="field-in" dir="rtl" value="${sel.ask_query_ar || ''}"></div>
            </div>
          </div>
          <div class="form-foot" style="margin-top:12px">
            <span class="grow muted">${t('Utilisez {val} pour insérer la valeur mesurée.')}</span>
            ${!isNew ? html`<button type="button" class="btn small danger" data-dev-del-intv="${sel.id}">${t('Supprimer')}</button>` : ''}
            <button type="button" class="btn small primary" data-dev-save-intv>${t('Enregistrer la règle')}</button>
          </div>
        </div>
      </div>`;
  }

  function condText(c) {
    return c && c.metric ? `${c.metric} ${c.op || '>'} ${c.value}` : '—';
  }

  function renderHeartbeatTab(st, studio) {
    const hb = studio.heartbeat_rules || {};
    const rules = hb.rules || [];
    const sel = st.selectedHbId === '__new__'
      ? { id: '', enabled: true, metric: 'milk_drop_pct_vs_7d', op: '>', threshold: 15, severity: 'warning', scope: 'herd', cooldown_hours: 24, title_fr: '', title_ar: '', body_fr: '', body_ar: '', intent_id: 'evaluate_farm_operations', ask_query_fr: '', ask_query_ar: '' }
      : (rules.find(r => r.id === st.selectedHbId) || rules[0] || { id: '', enabled: true, metric: '', op: '>', threshold: 0, severity: 'warning', scope: 'herd', cooldown_hours: 24, title_fr: '', title_ar: '', body_fr: '', body_ar: '', intent_id: '', ask_query_fr: '', ask_query_ar: '' });
    if (st.selectedHbId == null && sel.id) st.selectedHbId = sel.id;
    const isNew = st.selectedHbId === '__new__' || !sel.id;
    return html`
      <div class="gt-dev-split">
        <div>
          <button type="button" class="btn small primary" style="width:100%;margin-bottom:8px" data-dev-new-hb>+ ${t('Nouveau déclencheur Heartbeat')}</button>
          <div class="gt-dev-list">
            ${rules.map(r => html`<button type="button" class="gt-dev-item ${sel.id === r.id && !isNew ? 'is-selected' : ''}" data-dev-pick-hb="${r.id}">
              <strong>${r.id}</strong>
              <span>${r.metric} ${r.op} ${r.threshold} · ${r.severity}</span>
            </button>`)}
          </div>
        </div>
        <div class="gt-dev-box">
          <h4>${isNew ? t('Nouveau déclencheur Heartbeat') : t('Déclencheur') + ' : ' + sel.id}</h4>
          <div class="gt-dev-form-row">
            <div class="fld"><label>ID *</label><input id="dh-id" class="field-in" value="${sel.id || ''}" ${!isNew ? raw('readonly') : ''}></div>
            <div class="fld"><label>${t('Métrique')}</label><input id="dh-met" class="field-in" value="${sel.metric || ''}"></div>
            <div class="fld"><label>${t('Opérateur')}</label><select id="dh-op" class="field-in">
              ${['>', '>=', '<', '<=', '=='].map(op => html`<option value="${op}" ${sel.op === op ? raw('selected') : ''}>${op}</option>`)}
            </select></div>
            <div class="fld"><label>${t('Seuil')}</label><input id="dh-thr" class="field-in" type="number" step="any" value="${sel.threshold != null ? sel.threshold : 0}"></div>
          </div>
          <div class="gt-dev-form-row">
            <div class="fld"><label>${t('Gravité')}</label><select id="dh-sev" class="field-in">
              ${['info', 'warning', 'critical'].map(x => html`<option value="${x}" ${sel.severity === x ? raw('selected') : ''}>${x}</option>`)}
            </select></div>
            <div class="fld"><label>${t('Portée')}</label><select id="dh-scope" class="field-in">
              ${['herd', 'cow', 'herd_or_cow'].map(x => html`<option value="${x}" ${sel.scope === x ? raw('selected') : ''}>${x}</option>`)}
            </select></div>
            <div class="fld"><label>${t('Cooldown (heures)')}</label><input id="dh-cool" class="field-in" type="number" step="1" value="${sel.cooldown_hours != null ? sel.cooldown_hours : 24}"></div>
            <div class="fld"><label>${t('Intention associée')}</label><input id="dh-int" class="field-in" value="${sel.intent_id || ''}"></div>
            <div class="fld" style="justify-content:flex-end"><label class="switch-line"><input id="dh-en" type="checkbox" ${sel.enabled !== false ? raw('checked') : ''}><span>${t('Active')}</span></label></div>
          </div>
          <div class="gt-dev-bilingual">
            <div class="stack">
              <div class="fld"><label>${t('Titre FR')} *</label><input id="dh-tfr" class="field-in" value="${sel.title_fr || ''}"></div>
              <div class="fld"><label>${t('Corps du message FR')} *</label><textarea id="dh-bfr" class="field-in" rows="3">${sel.body_fr || ''}</textarea></div>
              <div class="fld"><label>${t('Requête assistant FR')}</label><input id="dh-qfr" class="field-in" value="${sel.ask_query_fr || ''}"></div>
            </div>
            <div class="stack" dir="rtl">
              <div class="fld"><label>${t('Titre AR')} *</label><input id="dh-tar" class="field-in" dir="rtl" value="${sel.title_ar || ''}"></div>
              <div class="fld"><label>${t('Corps du message AR')} *</label><textarea id="dh-bar" class="field-in" dir="rtl" rows="3">${sel.body_ar || ''}</textarea></div>
              <div class="fld"><label>${t('Requête assistant AR')}</label><input id="dh-qar" class="field-in" dir="rtl" value="${sel.ask_query_ar || ''}"></div>
            </div>
          </div>
          <div class="form-foot" style="margin-top:12px">
            <span class="grow muted">${t('Les variables {subject}, {val}, etc. doivent être identiques entre FR et AR.')}</span>
            ${!isNew ? html`<button type="button" class="btn small danger" data-dev-del-hb="${sel.id}">${t('Supprimer')}</button>` : ''}
            <button type="button" class="btn small primary" data-dev-save-hb>${t('Enregistrer le déclencheur')}</button>
          </div>
        </div>
      </div>`;
  }

  globalThis.PageCommon = { html, raw, esc, t, dual, fmt, $, $$, tag, phasePill, alertPills, icon, P, call, chartLine, chartBars, chartDonut, COLORS, num, sub, dateLabels, monthYearLabel, seriesPts, head, btn, section, optList, panel, moreBtn, REPRO_TYPES, HEALTH_TYPES, HEALTH_LABEL, REPRO_LABEL, evLabel, histLabel, cellText, crudTableHTML, recordForm, bindCrud, printRecords, sheetTable, sheetFacts, exportRecords, exportRecordsXlsx, importCsv, forms, AGENDA, GROUP, COST_LABEL, SETTINGS_TABS, MOVED_TO_SPECIES_TABS, rationKpisHtml, rationProposalHtml, rationReportSectionHtml, REPORT_SECTION_LABELS, REPORT_TYPE_LABELS, REPORT_KEY_LABELS, fmtReportValue, reportTables, reportSummaryHTML, fdState, fdDir, fdNum, FD_UNIT_AR_TO_FR, FD_UNIT_FR_TO_AR, fdFeedName, fdUnit, fdCatLabel, fdPlotStatus, fdCalfPhase, fdParseCSV, fdStageBadge, fdAlertBadge, fdStatusBadge, fdActBadge, fodderReportSections, devState, renderDevSandbox, renderKnowledgeTab, renderInterventionsTab, condText, renderHeartbeatTab };
})();
