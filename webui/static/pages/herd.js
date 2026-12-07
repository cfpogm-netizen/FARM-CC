/* Pages Troupeau & Effectif (comptage du cheptel) — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, tag, phasePill, alertPills, icon, P, call, chartLine, COLORS, num, dateLabels, head, btn, section, panel, recordForm, fdDir, fdCalfPhase, fdParseCSV, fdStageBadge } = PageCommon;

  P.herd = {
    title: d => (d && d.kind === 'tasks' ? t('Tâches') : t('Troupeau')),
    async load(kind, arg) {
      kind = kind || 'cow';
      if (kind === 'tasks') {
        const taskKind = ['cow', 'heifer', 'calf', 'herd'].includes(arg) ? arg : 'cow';
        const tasks = await P.tasks.load(taskKind);
        return { kind: 'tasks', tasks, taskKind };
      }
      if (kind === 'effectif') {
        const [eff, counts] = await Promise.all([P.effectif.load(arg || null), call('dashboard').then(x => x.counts)]);
        return { kind: 'effectif', eff, counts };
      }
      if (kind === 'genealogy') {
        const [gen, counts] = await Promise.all([P.genealogy.load(arg || null), call('dashboard').then(x => x.counts)]);
        return { kind: 'genealogy', gen, counts };
      }
      if (kind === 'plan') {
        const [fd, counts] = await Promise.all([call('fodder_state'), call('dashboard').then(x => x.counts)]);
        return { kind: 'plan', fd, counts };
      }
      const [rows, counts] = await Promise.all([call('herd', kind), call('dashboard').then(x => x.counts)]);
      return { kind, rows, counts };
    },
    view(d) {
      const ui = GT.ui.herd = GT.ui.herd && GT.ui.herd.kind === d.kind ? GT.ui.herd : { kind: d.kind, q: '', filter: 'all', key: 'number', dir: 1 };
      const cowsBar = (tabKey) => (globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar)
        ? globalThis.FarmLegoBlocks.renderCowsSectionBar(tabKey) : '';
      if (d.kind === 'tasks') {
        const taskKinds = [['cow', 'Vaches'], ['heifer', 'Génisses'], ['calf', 'Veaux'], ['herd', 'Troupeau / ferme']];
        const taskTabs = html`<div class="tabs" role="tablist">${taskKinds.map(([k, l]) => html`<button type="button" role="tab" aria-selected="${k === d.taskKind}" data-go="#/herd/tasks/${k}">${t(l)}</button>`)}</div>`;
        return html`${head(t('Tâches'), t('Tâches de suivi des animaux et du troupeau.'), '')}
          ${cowsBar('tasks')}
          <div class="toolbar">${taskTabs}</div>
          ${P.tasks.view(d.tasks, true)}`;
      }
      const kinds = [['cow', 'Vaches', d.counts.cows], ['heifer', 'Génisses', d.counts.heifers], ['calf', 'Veaux', d.counts.calves], ['effectif', 'Effectif', null], ['genealogy', 'Généalogie', null], ['plan', 'Planification', null]];
      const tabs = html`<div class="tabs" role="tablist">${kinds.map(([k, l, n]) => html`<button role="tab" aria-selected="${k === d.kind}" data-go="#/herd/${k}">${t(l)}${n != null ? raw(`<span class="n">${n}</span>`) : ''}</button>`)}</div>`;
      if (d.kind === 'effectif') {
        return html`${head(t('Troupeau'), t('Effectif jour par jour, naissances prévues et phases de lactation.'), '')}
          ${cowsBar('list')}
          <div class="toolbar">${tabs}</div>
          ${P.effectif.view(d.eff, true)}`;
      }
      if (d.kind === 'genealogy') {
        return html`${head(t('Troupeau'), t('Arbre des origines sur trois générations et descendance avec GMQ.'), '')}
          ${cowsBar('genealogy')}
          <div class="toolbar">${tabs}</div>
          ${P.genealogy.view(d.gen, true)}`;
      }
      if (d.kind === 'plan') {
        return html`${head(t('Troupeau'), t('Groupes de vaches, lots de veaux et paramètres de planification : données de la page Fourrages, conservées et modifiables ici.'), '')}
          ${cowsBar('list')}
          <div class="toolbar">${tabs}</div>
          ${this.planSections(d, ui)}`;
      }
      return html`${head(t('Troupeau'), t('Cliquez sur une ligne pour ouvrir la fiche de l\'animal.'), html`${btn('newanimal:' + d.kind, t({ cow: 'Nouvelle vache', heifer: 'Nouvelle génisse', calf: 'Nouveau veau' }[d.kind]), 'primary', 'plus')}<button type="button" class="btn" data-scan-qr>${icon('qrcode')}${t('Scanner QR')}</button><button type="button" class="btn" data-export-herd-pdf>${icon('pdf')}${t('Exporter PDF')}</button>`)}
        ${cowsBar('list')}
        <div class="toolbar">${tabs}
          <input class="field-in" id="hq" type="search" placeholder="${t('Filtrer par numéro')}" value="${ui.q}" aria-label="${t('Filtrer par numéro')}">
          <select class="field-in" id="hf" aria-label="${t('Statut')}">${this.filters(d.kind).map(([v, l]) => html`<option value="${v}" ${ui.filter === v ? raw('selected') : ''}>${t(l)}</option>`)}</select></div>
        <div class="table-wrap" id="htable">${this.table(d, ui)}</div>`;
    },
    filters: kind => kind === 'calf' ? [['all', 'Tous'], ['F', 'Femelles'], ['M', 'Mâles'], ['alert', 'Sevrage proche']]
      : [['all', 'Tous les statuts'], ['alert', 'Avec alerte'], ['pregnant', 'Gestantes'], ['inseminated', 'Inséminées'], ['heat', 'En chaleur'], ['open', 'Vides']].concat(kind === 'cow' ? [['dry', 'Taries']] : []),
    cols(kind) {
      const ds = r => r.exp_calving ? html`${fmt.date(r.exp_calving, { day: 'numeric', month: 'short', year: '2-digit' })} <span class="muted">${r.days_to_calving < 0 ? fmt.late(r.days_to_calving) : fmt.rel(r.days_to_calving)}</span>` : '—';
      const base = [['number', 'Numéro', r => tag(r, { size: 'sm', plain: 1 })]];
      if (kind === 'cow') return base.concat([['race', 'Race', r => r.race || '—'], ['lactation_no', 'Lactation', r => fmt.int(r.lactation_no), 1], ['weight', 'Poids (kg)', r => r.weight == null ? '—' : fmt.num(r.weight) + ' ' + t('kg'), 1], ['days_since_calving', 'Jours depuis vêlage', r => fmt.int(r.days_since_calving), 1],
        ['phase', 'Statut', r => phasePill(r.phase)], ['n_ia', 'IA', r => fmt.int(r.n_ia), 1], ['exp_calving', 'Vêlage prévu', ds], ['alerts', 'Alertes', r => alertPills(r.alerts)]]);
      if (kind === 'heifer') return base.concat([['age_months', 'Âge (mois)', r => fmt.num(r.age_months), 1], ['phase', 'Statut', r => phasePill(r.phase)], ['n_ia', 'IA', r => fmt.int(r.n_ia), 1], ['exp_calving', 'Vêlage prévu', ds], ['alerts', 'Alertes', r => alertPills(r.alerts)]]);
      return base.concat([['sex', 'Sexe', r => r.sex ? t(r.sex) : '—'], ['mother', 'Mère', r => r.mother || '—'], ['birth', 'Naissance', r => fmt.date(r.birth)], ['age_months', 'Âge (mois)', r => fmt.num(r.age_months), 1],
        ['weaning_date', 'Sevrage prévu', r => r.weaning_date ? html`${fmt.date(r.weaning_date, { day: 'numeric', month: 'short' })} <span class="muted">${fmt.rel(r.days_to_weaning)}</span>` : '—'], ['alerts', 'Alertes', r => alertPills(r.alerts)]]);
    },
    table(d, ui) {
      let rows = d.rows.filter(r => !ui.q || String(r.number).toLowerCase().includes(ui.q.toLowerCase()));
      const f = ui.filter;
      if (f !== 'all') rows = rows.filter(r => f === 'alert' ? r.alerts.length : d.kind === 'calf' ? (r.sex || '').toUpperCase().startsWith(f) : r.phase === f);
      const cols = this.cols(d.kind), key = ui.key;
      rows.sort((a, b) => { const x = a[key], y = b[key]; const r = key === 'number' ? num(x, y) : key === 'alerts' ? (x.length - y.length) : (x == null) - (y == null) || (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))); return r * ui.dir; });
      if (!rows.length) return GT.empty(d.rows.length ? t('Aucun résultat') : t("Aucun animal pour l'instant"), d.rows.length ? t('Essayez un autre numéro ou statut.') : t('Ajoutez un animal avec le bouton ci-dessus.'));
      return html`<table class="t"><thead><tr>${cols.map(c => html`<th class="${c[3] ? 'n' : ''}" ${key === c[0] ? raw(`aria-sort="${ui.dir > 0 ? 'ascending' : 'descending'}"`) : ''}><button data-sort="${c[0]}">${t(c[1])}</button></th>`)}</tr></thead>
        <tbody>${rows.map(r => html`<tr data-go="#/animal/${r.kind}/${r.id}">${cols.map(c => html`<td class="${c[3] ? 'n' : ''}">${c[2](r)}</td>`)}</tr>`)}</tbody></table>`;
    },
    bind(root, d) {
      if (d.kind === 'tasks') { P.tasks.bind(root, d.tasks); return; }
      if (d.kind === 'effectif') { P.effectif.bind(root, d.eff); return; }
      if (d.kind === 'genealogy') { P.genealogy.bind(root, d.gen); return; }
      const ui = GT.ui.herd;
      if (d.kind === 'plan') { this.bindPlan(root, d, ui); return; }
      const wrap = $('#htable', root), redraw = () => { wrap.innerHTML = this.table(d, ui).s; };
      $('#hq', root).addEventListener('input', e => { ui.q = e.target.value; redraw(); });
      $('#hf', root).addEventListener('change', e => { ui.filter = e.target.value; redraw(); });
      wrap.addEventListener('click', e => { const b = e.target.closest('[data-sort]'); if (!b) return; e.stopPropagation(); const cols = this.cols(d.kind); const col = cols.find(c => c[0] === b.dataset.sort); ui.dir = ui.key === b.dataset.sort ? -ui.dir : (col && col[3] ? -1 : 1); ui.key = b.dataset.sort; redraw(); });
      const pdfBtn = $('[data-export-herd-pdf]', root);
      if (pdfBtn) pdfBtn.onclick = () => window.PdfExport && GT.withSaving(pdfBtn, () => window.PdfExport.exportHerdList(d, ui), { label: t('Exportation…'), savedLabel: t('Exporté') });
    },
    planSections(d, ui) {
      const p = ui.plan = ui.plan || { cowsPaste: false, calvesPaste: false, showAllCows: false, showAllCalves: false };
      const s = d.fd.state, r = d.fd.results, st = s.settings, dir = fdDir();
      const cowList = r.cows_annotated || [];
      const cowShown = p.showAllCows ? cowList : cowList.slice(0, 40);
      const calfList = r.calves_annotated || [];
      const calfShown = p.showAllCalves ? calfList : calfList.slice(0, 40);
      const bandNames = (I18N.lang === 'ar' ? d.fd.calf_band_labels_ar : d.fd.calf_band_labels_fr) || ['0–3 mois', '3–6 mois', '6–9 mois', '9–14 mois', '14–17 mois', '17–20 mois'];
      const gmqArr = st.calf_gmq_target_g || [750, 800, 850, 900, 900, 900];
      const priceArr = st.calf_sale_price_per_kg || [750, 750, 720, 700, 680, 650];
      const numField = (key, label, val, opts) => {
        const o = opts || {};
        return html`<div class="fld"><label>${label}</label><input class="field-in" type="${o.type || 'number'}" ${o.step != null ? raw(`step="${o.step}"`) : raw('step="any"')} value="${val == null ? '' : val}" data-set="${key}" data-fid="set-${key}"></div>`;
      };
      return html`
        ${section(t('Paramètres du troupeau, reproduction et production'), panel('', html`
          <div class="settings-grid" dir="${dir}">
            ${numField('ref_date', t('Date de référence'), st.ref_date, { type: 'date', step: null })}
            ${numField('horizon_days', t('Horizon de prévision (jours)'), st.horizon_days, { step: 1 })}
            ${numField('gestation', t('Durée de gestation (jours)'), st.gestation, { step: 1 })}
            ${numField('dry_days', t('Durée de tarissement (jours)'), st.dry_days, { step: 1 })}
            ${numField('high_lactation_days', t('Jours de pic de lactation'), st.high_lactation_days, { step: 1 })}
            ${numField('cycle_days', t('Intervalle vêlage-vêlage (j)'), st.cycle_days, { step: 1 })}
            ${numField('forecast_births', t('Naissances prévues/vache (1 oui / 0 non)'), st.forecast_births, { step: 1 })}
            ${numField('calves_kept_pct', t('Part des femelles conservées (%)'), st.calves_kept_pct, { step: 1 })}
            ${numField('alert_days', t('Seuil d’alerte stock (jours)'), st.alert_days, { step: 1 })}
            ${numField('sale_alert_days', t('Seuil d’alerte vente veaux (jours)'), st.sale_alert_days, { step: 1 })}
            ${numField('deviation_threshold_pct', t('Seuil d’écart consommation (%)'), st.deviation_threshold_pct, { step: 1 })}
            ${numField('milk_yield_high', t('Production pic de lactation (L/j)'), st.milk_yield_high, { step: '0.1' })}
            ${numField('milk_yield_decl', t('Production lactation décroissante (L/j)'), st.milk_yield_decl, { step: '0.1' })}
            ${numField('milk_ref_price', t('Prix de référence du lait (DA/L)'), st.milk_ref_price, { step: '0.5' })}
          </div>
        `))}

        ${section(t('Paramètres des veaux et de l’engraissement'), panel('', html`
          <div class="settings-grid" dir="${dir}" style="margin-bottom:14px">
            ${numField('birth_weight', t('Poids de naissance de référence (kg)'), st.birth_weight, { step: '0.5' })}
            ${numField('overhead_per_head_day', t('Charges hors alimentation/tête/jour (DA)'), st.overhead_per_head_day, { step: '1' })}
            ${numField('target_sale_weight', t('Poids cible de vente (kg)'), st.target_sale_weight, { step: '1' })}
            ${numField('birth_sale_price', t('Prix de vente à la naissance (DA)'), st.birth_sale_price, { step: '500' })}
            ${numField('weaning_age_days', t('Âge de sevrage de référence (jours)'), st.weaning_age_days, { step: '1' })}
          </div>
          <div dir="${dir}">
            <div class="lbl" style="font-weight:700;font-size:13.5px;margin-bottom:6px">${t('GMQ cible par tranche d’âge (g/jour)')}</div>
            <div class="fodder-band-grid" style="margin-bottom:12px">
              ${bandNames.map((nm, i) => html`<div class="fld"><label>${nm}</label><input class="field-in" type="number" step="10" value="${gmqArr[i] != null ? gmqArr[i] : 800}" data-band="calf_gmq_target_g:${i}" data-fid="band-gmq-${i}"></div>`)}
            </div>
            <div class="lbl" style="font-weight:700;font-size:13.5px;margin-bottom:6px">${t('Prix de vente au kg vif par tranche (DA/kg)')}</div>
            <div class="fodder-band-grid">
              ${bandNames.map((nm, i) => html`<div class="fld"><label>${nm}</label><input class="field-in" type="number" step="10" value="${priceArr[i] != null ? priceArr[i] : 700}" data-band="calf_sale_price_per_kg:${i}" data-fid="band-pr-${i}"></div>`)}
            </div>
          </div>
        `))}

        ${section(t('Vaches et groupes ({n})', { n: cowList.length }), panel('', html`
          <div class="fodder-inline-bar" dir="${dir}" style="margin-bottom:10px">
            <button type="button" class="btn primary small" data-fodder-act="add-cow">+ ${t('Ajouter vache / groupe')}</button>
            <button type="button" class="btn small" data-fodder-act="toggle-cows-paste">${t('Coller CSV / Excel')}</button>
            ${cowList.length ? html`<button type="button" class="btn small ghost" data-fodder-act="clear-cows">${t('Tout effacer')}</button>` : ''}
          </div>
          ${p.cowsPaste ? html`<div class="panel" style="margin-bottom:12px;background:var(--bg)" dir="${dir}">
            <p class="muted" style="margin:0 0 8px">${t('Collez des lignes au format :')} <code>${t('Nom ; Effectif ; Dernier vêlage (AAAA-MM-JJ) ; Insémination')}</code> (${t('ex. :')} <code>${I18N.lang === 'ar' ? 'ب12 ; 4 ; 2025-11-10 ; 2026-02-01' : 'V12 ; 4 ; 2025-11-10 ; 2026-02-01'}</code>)</p>
            <textarea id="fd-cows-csv" class="field-in" rows="4" placeholder="${I18N.lang === 'ar' ? 'ب1;5;2025-12-01;2026-02-15' : 'V1;5;2025-12-01;2026-02-15'}"></textarea>
            <div class="fodder-inline-bar" style="margin-top:8px">
              <button type="button" class="btn small dark" data-fodder-act="import-cows-add">${t('Ajouter à l’existant')}</button>
              <button type="button" class="btn small danger" data-fodder-act="import-cows-rep">${t('Tout remplacer')}</button>
            </div>
          </div>` : ''}
          <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
            <th>${t('Nom / Numéro')}</th><th class="n">${t('Nombre')}</th><th>${t('Dernier vêlage')}</th><th>${t('Insémination')}</th><th>${t('Phase')}</th><th class="n">${t('Jours depuis vêlage')}</th><th>${t('Vêlage prévu')}</th><th>${t('Début tarissement')}</th><th></th>
          </tr></thead><tbody>
            ${cowShown.length ? cowShown.map(c => {
              const [scls, slab] = fdStageBadge(c.stage, c.stage_label);
              return html`<tr class="static">
                <td><input class="field-in in-md" type="text" value="${c.label || ''}" data-cow="${c.id}:label" data-fid="cow-${c.id}-label"></td>
                <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${c.count}" data-cow="${c.id}:count" data-fid="cow-${c.id}-count"></td>
                <td><input class="field-in in-md" type="date" value="${c.last_calving || ''}" data-cow="${c.id}:last_calving" data-fid="cow-${c.id}-lc"></td>
                <td><input class="field-in in-md" type="date" value="${c.ai_date || ''}" data-cow="${c.id}:ai_date" data-fid="cow-${c.id}-ai"></td>
                <td><span class="badge-soft ${scls}">${slab}</span></td>
                <td class="n">${c.dim == null ? '—' : c.dim}</td>
                <td>${c.expected_calving || '—'}</td>
                <td>${c.dry_start || '—'}</td>
                <td class="n"><button type="button" class="btn small ghost" data-fodder-del="cow:${c.id}">${t('Supprimer')}</button></td>
              </tr>`;
            }) : html`<tr class="static"><td colspan="9"><div class="empty-state">${t('Aucune vache enregistrée — ajoutez un groupe ou importez depuis le troupeau réel.')}</div></td></tr>`}
          </tbody></table></div>
          ${cowList.length > 40 && !p.showAllCows ? html`<div class="panel-foot"><button type="button" class="more-chip" data-fodder-act="show-all-cows">+${cowList.length - 40} · ${t('Voir tout ({n})', { n: cowList.length })}</button></div>` : ''}
        `))}

        ${section(t('Lots de veaux et génisses ({n})', { n: calfList.length }), panel('', html`
          <div class="fodder-inline-bar" dir="${dir}" style="margin-bottom:10px">
            <button type="button" class="btn primary small" data-fodder-act="add-calf">+ ${t('Ajouter un lot de veaux')}</button>
            <button type="button" class="btn small" data-fodder-act="toggle-calves-paste">${t('Coller CSV / Excel')}</button>
            ${calfList.length ? html`<button type="button" class="btn small ghost" data-fodder-act="clear-calves">${t('Tout effacer')}</button>` : ''}
          </div>
          ${p.calvesPaste ? html`<div class="panel" style="margin-bottom:12px;background:var(--bg)" dir="${dir}">
            <p class="muted" style="margin:0 0 8px">${t('Collez des lignes au format :')} <code>${t('Lot ; Date de naissance ; Nombre ; Sexe (M/F) ; Poids mesuré kg')}</code></p>
            <textarea id="fd-calves-csv" class="field-in" rows="4" placeholder="${I18N.lang === 'ar' ? 'دفعة1;2026-01-15;6;M;110' : 'Lot1;2026-01-15;6;M;110'}"></textarea>
            <div class="fodder-inline-bar" style="margin-top:8px">
              <button type="button" class="btn small dark" data-fodder-act="import-calves-add">${t('Ajouter à l’existant')}</button>
              <button type="button" class="btn small danger" data-fodder-act="import-calves-rep">${t('Tout remplacer')}</button>
            </div>
          </div>` : ''}
          <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
            <th>${t('Lot')}</th><th>${t('Date de naissance')}</th><th class="n">${t('Nombre')}</th><th>${t('Sexe')}</th><th class="n">${t('Poids mesuré (kg)')}</th><th class="n">${t('Âge (j)')}</th><th>${t('Tranche actuelle')}</th><th></th>
          </tr></thead><tbody>
            ${calfShown.length ? calfShown.map(c => html`<tr class="static">
              <td><input class="field-in in-md" type="text" value="${c.label || ''}" data-calf="${c.id}:label" data-fid="calf-${c.id}-label"></td>
              <td><input class="field-in in-md" type="date" value="${c.birth_date || ''}" data-calf="${c.id}:birth_date" data-fid="calf-${c.id}-bd"></td>
              <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${c.count}" data-calf="${c.id}:count" data-fid="calf-${c.id}-cnt"></td>
              <td><select class="field-in in-sm" data-calf="${c.id}:sex" data-fid="calf-${c.id}-sex">
                <option value="M" ${c.sex === 'M' ? raw('selected') : ''}>${t('Mâle')} (M)</option>
                <option value="F" ${c.sex === 'F' ? raw('selected') : ''}>${t('Femelle')} (F)</option>
              </select></td>
              <td class="n"><input class="field-in in-sm" type="number" step="0.5" placeholder="${t('Facultatif')}" value="${c.measured_weight == null ? '' : c.measured_weight}" data-calf="${c.id}:measured_weight" data-fid="calf-${c.id}-w"></td>
              <td class="n">${c.age_days == null ? '—' : c.age_days}</td>
              <td><span class="badge-soft">${fdCalfPhase(c)}</span></td>
              <td class="n"><button type="button" class="btn small ghost" data-fodder-del="calf:${c.id}">${t('Supprimer')}</button></td>
            </tr>`) : html`<tr class="static"><td colspan="8"><div class="empty-state">${t('Aucun lot de veaux enregistré.')}</div></td></tr>`}
          </tbody></table></div>
          ${calfList.length > 40 && !p.showAllCalves ? html`<div class="panel-foot"><button type="button" class="more-chip" data-fodder-act="show-all-calves">+${calfList.length - 40} · ${t('Voir tout ({n})', { n: calfList.length })}</button></div>` : ''}
        `))}
      `;
    },
    bindPlan(root, d, ui) {
      const p = ui.plan = ui.plan || { cowsPaste: false, calvesPaste: false, showAllCows: false, showAllCalves: false };
      const applyResult = async promise => {
        GT.saveIndicator('saving');
        try {
          await promise;
          await GT.rerender();
          GT.saveIndicator('saved');
        } catch (er) {
          GT.saveIndicator('error');
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
        }
      };
      root.addEventListener('change', e => {
        const el = e.target;
        if (el.dataset.set) {
          const k = el.dataset.set;
          const v = el.type === 'number' ? Number(el.value || 0) : el.value;
          applyResult(call('fodder_save_settings', { [k]: v }));
          return;
        }
        if (el.dataset.band) {
          const [key, idxStr] = el.dataset.band.split(':');
          const arr = ((d.fd.state.settings[key]) || []).slice();
          arr[Number(idxStr)] = Number(el.value || 0);
          applyResult(call('fodder_save_settings', { [key]: arr }));
          return;
        }
        if (el.dataset.cow) {
          const [id, field] = el.dataset.cow.split(':');
          const row = Object.assign({}, ((d.fd.state.cows) || []).find(x => String(x.id) === id));
          if (!row.id) return;
          row[field] = field === 'count' ? Number(el.value || 0) : (el.value || null);
          applyResult(call('fodder_save_cow_group', row));
          return;
        }
        if (el.dataset.calf) {
          const [id, field] = el.dataset.calf.split(':');
          const row = Object.assign({}, ((d.fd.state.calves) || []).find(x => String(x.id) === id));
          if (!row.id) return;
          if (field === 'count') row[field] = Number(el.value || 0);
          else if (field === 'measured_weight') row[field] = el.value === '' ? null : Number(el.value);
          else row[field] = el.value || null;
          applyResult(call('fodder_save_calf', row));
        }
      });
      root.addEventListener('click', async e => {
        const delBtn = e.target.closest('[data-fodder-del]');
        if (delBtn) {
          const [kind, id] = delBtn.dataset.fodderDel.split(':');
          if (kind !== 'cow' && kind !== 'calf') return;
          const ok = await GT.confirm(t('Supprimer cet enregistrement ?'), { danger: true, ok: t('Supprimer') });
          if (!ok) return;
          if (kind === 'cow') await applyResult(call('fodder_delete_cow_group', Number(id)));
          else await applyResult(call('fodder_delete_calf', Number(id)));
          return;
        }
        const actBtn = e.target.closest('[data-fodder-act]');
        if (!actBtn) return;
        const act = actBtn.dataset.fodderAct;
        if (act === 'add-cow') {
          const n = ((d.fd.state.cows) || []).length + 1;
          await applyResult(call('fodder_save_cow_group', { label: I18N.lang === 'ar' ? `ب${n}` : `V${n}`, count: 1, last_calving: d.fd.state.settings.ref_date, ai_date: null, sort_order: n }));
        } else if (act === 'clear-cows') {
          const ok = await GT.confirm(t('Supprimer toutes les lignes de vaches et groupes ?'), { danger: true });
          if (ok) await applyResult(call('fodder_clear_cows'));
        } else if (act === 'toggle-cows-paste') {
          p.cowsPaste = !p.cowsPaste; GT.rerender();
        } else if (act === 'import-cows-add' || act === 'import-cows-rep') {
          const rawTxt = ($('#fd-cows-csv', root) || {}).value || '';
          const rows = fdParseCSV(rawTxt, 'cows');
          if (!rows.length) { GT.alert(t('Vérification requise'), t('Aucune ligne valide détectée.'), 'warning'); return; }
          p.cowsPaste = false;
          await applyResult(call('fodder_import_cows', rows, act === 'import-cows-rep'));
        } else if (act === 'show-all-cows') {
          p.showAllCows = true; GT.rerender();
        } else if (act === 'add-calf') {
          const n = ((d.fd.state.calves) || []).length + 1;
          await applyResult(call('fodder_save_calf', { label: I18N.lang === 'ar' ? `دفعة ${n}` : `Lot ${n}`, birth_date: d.fd.state.settings.ref_date, count: 1, sex: 'M', measured_weight: null, sort_order: n }));
        } else if (act === 'clear-calves') {
          const ok = await GT.confirm(t('Supprimer tous les lots de veaux ?'), { danger: true });
          if (ok) await applyResult(call('fodder_clear_calves'));
        } else if (act === 'toggle-calves-paste') {
          p.calvesPaste = !p.calvesPaste; GT.rerender();
        } else if (act === 'import-calves-add' || act === 'import-calves-rep') {
          const rawTxt = ($('#fd-calves-csv', root) || {}).value || '';
          const rows = fdParseCSV(rawTxt, 'calves');
          if (!rows.length) { GT.alert(t('Vérification requise'), t('Aucune ligne valide détectée.'), 'warning'); return; }
          p.calvesPaste = false;
          await applyResult(call('fodder_import_calves', rows, act === 'import-calves-rep'));
        } else if (act === 'show-all-calves') {
          p.showAllCalves = true; GT.rerender();
        }
      });
    },
  };

  P.effectif = {
    title: () => t('Effectif'),
    async load(month) {
      const [data, records, effSpec, birthSpec] = await Promise.all([
        call('effectif', month || null), call('records', 'effectif_monthly'),
        call('form_spec', 'effectif_monthly'), call('form_spec', 'expected_births')]);
      const rows = records.rows.filter(r => r.month === data.month);
      return Object.assign({}, data, { records: rows, effSpec, birthSpec });
    },
    view(d, embedded) {
      const sum = d.summary || {}, warnings = d.warnings || [];
      const pts = (d.series || []).map(x => ({ x: fmt.parse(x.date).getTime(), y: x.total, iso: x.date, tip: `<b>${fmt.int(x.total)}</b> · ${esc(fmt.date(x.date))}` }));
      const actions = html`
        <button class="btn primary" data-add-eff>${t('Ajouter un effectif')}</button><button class="btn" data-add-birth>${t('Naissance prévue')}</button>
        <button class="btn" data-seed>${t('Initialiser depuis le troupeau')}</button><button class="btn" data-import>${t('Importer')}</button><button class="btn" data-template>${t('Modèle Excel')}</button>`;
      return html`${embedded === true ? html`<div class="toolbar">${actions}</div>` : head(t('Effectif'), t('Effectif jour par jour, naissances prévues et phases de lactation.'), actions)}
        <div class="toolbar"><label for="emonth"><b>${t('Mois')}</b></label><select class="field-in" id="emonth">${d.months.map(m => html`<option value="${m}" ${m === d.month ? raw('selected') : ''}>${m}</option>`)}</select>
          <span class="muted">${t('Total actuel : {n}', { n: fmt.int(sum.last ? sum.last.total : d.counts.total || 0) })}</span></div>
        <dl class="kpi-strip three"><div><dt>${t('Total du mois')}</dt><dd>${fmt.int(sum.last ? sum.last.total : (d.counts.total || 0))}</dd></div><div><dt>${t('Naissances prévues')}</dt><dd>${fmt.int(d.births_month)}</dd></div><div><dt>${t('Avertissements')}</dt><dd style="color:${warnings.length ? 'var(--red)' : 'inherit'}">${fmt.int(warnings.length)}</dd></div></dl>
        ${warnings.length ? html`<div class="alert-band" role="alert">${icon('warn')}<div><b>${t('Points à vérifier')}</b><ul style="margin:4px 0 0;padding-inline-start:20px">${warnings.map(w => html`<li>${typeof w === 'string' ? t(w) : (t(w.message || '') + (w.detail ? ' (' + w.detail + ')' : ''))}</li>`)}</ul></div></div>` : ''}
        <div class="cols two">
          ${section(t('Répartition par catégorie'), html`<div class="table-wrap" id="eff-table"><table class="t"><thead><tr><th>${t('Mois')}</th><th>${t('Catégorie')}</th><th class="n">${t('Effectif')}</th><th>${t('Observations')}</th><th></th></tr></thead><tbody>
            ${d.records.length ? d.records.map(r => html`<tr class="static"><td>${r.month}</td><td>${t(r.category_label || r.category)}</td><td class="n">${fmt.int(r.head_count)}</td><td>${r.notes || '—'}</td><td class="n"><div class="row-actions"><button class="btn small" data-edit-eff="${r.id}">${t('Modifier')}</button><button class="btn small ghost" data-del-eff="${r.id}">${t('Supprimer')}</button></div></td></tr>`)
              : html`<tr class="static"><td colspan="5"><div class="empty-state">${t('Aucun effectif saisi pour ce mois.')}</div></td></tr>`}</tbody></table></div>`)}
          ${section(t('Évolution quotidienne'), pts.length ? chartLine({ points: pts, area: true, color: COLORS.cow, height: 230, w: 520, xLabels: dateLabels(pts, 5), yFmt: v => fmt.int(v), label: t('Effectif') }) : html`<p class="muted">${t('Aucune donnée.')}</p>`)}
        </div>
        ${section(t('Naissances prévues'), html`<div class="table-wrap" id="birth-table"><table class="t"><thead><tr><th>${t('Date')}</th><th class="n">${t('Naissances prévues')}</th><th>${t('Observations')}</th><th></th></tr></thead><tbody>
          ${d.births.length ? d.births.map(r => html`<tr class="static"><td>${fmt.date(r.date)}</td><td class="n">${fmt.int(r.number_of_births)}</td><td>${r.notes || '—'}</td><td class="n"><div class="row-actions"><button class="btn small" data-edit-birth="${r.id}">${t('Modifier')}</button><button class="btn small ghost" data-del-birth="${r.id}">${t('Supprimer')}</button></div></td></tr>`)
            : html`<tr class="static"><td colspan="4"><div class="empty-state">${t('Aucune naissance prévue.')}</div></td></tr>`}</tbody></table></div>`)}
        ${d.phases.length ? section(t('Phases de lactation'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Vache')}</th><th>${t('Dernier vêlage')}</th><th class="n">${t('Jours en lait')}</th><th>${t('Phase')}</th><th>${t('Vêlage prévu')}</th></tr></thead><tbody>
          ${d.phases.map(p => html`<tr class="static"><td>${p.number}</td><td>${fmt.date(p.last_calving)}</td><td class="n">${fmt.int(p.days_in_milk)}</td><td>${t(p.phase_label)}</td><td>${fmt.date(p.next_calving)}</td></tr>`)}</tbody></table></div>`) : ''}`;
    },
    bind(root, d) {
      $('#emonth', root).addEventListener('change', e => {
        const embedded = GT.route && GT.route.name === 'herd' && GT.route.args[0] === 'effectif';
        location.hash = (embedded ? '#/herd/effectif/' : '#/effectif/') + e.target.value;
      });
      $('[data-add-eff]', root).onclick = () => recordForm(d.effSpec, null, { noun: t('effectif'), values: { month: d.month } });
      $('[data-add-birth]', root).onclick = () => recordForm(d.birthSpec, null, { noun: t('naissance') });
      $('[data-seed]', root).onclick = async e => {
        const btnEl = e.currentTarget;
        if (!await GT.confirm(t('Initialiser l’effectif du mois {m} à partir du troupeau ?', { m: d.month }))) return;
        await GT.withSaving(btnEl, async () => {
          await call('seed_effectif', d.month);
          GT.toast(t('Effectif initialisé.'));
          GT.refresh();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      };
      $('[data-import]', root).onclick = async e => {
        const btnEl = e.currentTarget;
        const file = await GT.pickFile('.csv,.xlsx,.xlsm'); if (!file) return;
        await GT.withSaving(btnEl, async () => {
          const res = await call('import_effectif_file', file.name, file.data);
          GT.toast(t('Fichier importé : {n} ligne(s).', { n: typeof res === 'number' ? res : (res.count || res) }));
          GT.refresh();
        }, { label: t('Importation…'), savedLabel: t('Importé') });
      };
      $('[data-template]', root).onclick = async e => {
        await GT.withSaving(e.currentTarget, async () => {
          const file = await call('effectif_template');
          await GT.saveFile(file.name, file.mime, file.data);
        }, { label: t('Exportation…'), savedLabel: t('Exporté') });
      };
      $('#eff-table', root).addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-eff]');
        if (edit) { const row = d.records.find(x => String(x.id) === edit.dataset.editEff); if (row) recordForm(d.effSpec, row, { noun: t('effectif') }); return; }
        const del = e.target.closest('[data-del-eff]');
        if (del) { if (!await GT.confirm(t('Supprimer cette ligne d’effectif ?'), { danger: true })) return;
          try { await call('delete_record', 'effectif_monthly', +del.dataset.delEff); GT.toast(t('Ligne supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); } }
      });
      $('#birth-table', root).addEventListener('click', async e => {
        const edit = e.target.closest('[data-edit-birth]');
        if (edit) { const row = d.births.find(x => String(x.id) === edit.dataset.editBirth); if (row) recordForm(d.birthSpec, row, { noun: t('naissance') }); return; }
        const del = e.target.closest('[data-del-birth]');
        if (del) { if (!await GT.confirm(t('Supprimer cette naissance prévue ?'), { danger: true })) return;
          try { await call('delete_record', 'expected_births', +del.dataset.delBirth); GT.toast(t('Naissance supprimée.'), { undo: true }); GT.refresh(); } catch (er) { GT.toast(er.message, { error: true }); } }
      });
    },
  };

})();
