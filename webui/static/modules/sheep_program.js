/* Programme ovin (#/sheep_program[/<tag>]) — 3 agnelages en 2 ans, GMQ & sélection,
 * calendrier de lutte, tâches sanitaires, généalogie & fiche animal, ventes vivantes.
 * Extrait de la référence « Gestion du troupeau ovin.html » (comportement inchangé),
 * branché sur les conventions multi-espèces (species_animals + species_settings.sheep_program).
 */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que les autres modules
  const { GT, html, esc, raw, t, fmt, icon, $, $$, P, call } = FMC;
  const BL = globalThis.FarmLegoBlocks || {};
  const CODE = 'sheep';

  const n1 = (v, k = 1) => (v == null || (typeof v === 'number' && isNaN(v)) ? '—' : (+v).toFixed(k));
  const kpiCell = (v, ref, lowerIsBetter) => {
    if (v == null) return { cls: '', txt: '—' };
    if (ref == null) return { cls: '', txt: n1(v, v < 10 ? 1 : 0) };
    const good = lowerIsBetter ? v <= ref : v >= ref;
    const near = lowerIsBetter ? v <= ref * 1.1 : v >= ref * 0.95;
    return { cls: good ? 'ok' : near ? 'warn' : 'bad', txt: n1(v, v < 10 ? 1 : 0) };
  };

  P.sheep_program = {
    _sel: null,
    title: (d, sel) => t('Programme ovin — 3 agnelages en 2 ans'),
    async load(sel) {
      const [d, spSettings] = await Promise.all([
        call('sheep_program', CODE, sel || ''),
        call('get_species_settings', CODE).catch(() => null),
      ]);
      d.sel = sel || P.sheep_program._sel || (d.animals && d.animals.length ? d.animals[0].tag_or_batch : '');
      P.sheep_program._sel = d.sel;
      d.spSettings = spSettings;
      return d;
    },
    view(d) {
      const prog = d.program || {};
      const k = d.kpis || {};
      const refs = k.refs || {};
      const card = (d.card && d.card.found ? d.card : null);
      const near = (d.health_tasks || []).filter(x => x.days_left >= -30 && x.days_left <= 60);
      const K = (cls, v, l) => html`<div class="kpi kpi--${cls}"><b>${v}</b><small>${l}</small></div>`;
      const fK = kpiCell(k.fertility_pct, refs.fertility_pct);
      const pK = kpiCell(k.prolificacy_pct, refs.prolificacy_pct);
      const vK = kpiCell(k.viability_pct, refs.viability_pct);
      const prK = kpiCell(k.weaned_per_ewe_year, refs.weaned_per_ewe_year);
      const iK = kpiCell(k.interval_days, refs.interval_days, true);
      const sheepSp = ((GT.meta && GT.meta.animal_types) || []).find(s => s && s.code === CODE)
        || { code: CODE, name_fr: 'Ovins', name_ar: 'الأغنام', icon: 'sheep', habitat_type: 'pen' };

      return html`
      ${GT.head(html`<span class="sp-title-ic">${icon('sheep')}</span> ${t('Programme ovin — 3 agnelages en 2 ans')}`,
        t('Calendrier de rotation des 3 lots, alertes sanitaires et sélection sur la descendance.'),
        html`<button type="button" class="btn small" data-go="#/species/sheep/overview">${icon('sheep')}${t('Tableau de bord')}</button>`)}
      ${BL.renderModuleQuickBar ? BL.renderModuleQuickBar(sheepSp, d.spSettings || {}, 'sheep_program') : ''}
      <div class="panel">
        <div class="toolbar"><b>${icon('sheep') || ''}${t('Indicateurs techniques réalisés')}</b>
          <button class="btn small" data-spp-save>${t('Enregistrer les indicateurs')}</button></div>
        <div class="settings-grid">
          <div class="fld"><label>${t('Début de lutte lot A')}</label><input class="field-in" type="date" data-spp="mating_start" value="${prog.mating_start || ''}"></div>
          <div class="fld"><label>${t('Brebis en effectif')}</label><input class="field-in" type="number" step="1" data-spp="ewe_count" value="${prog.ewe_count == null ? 0 : prog.ewe_count}"></div>
          <div class="fld"><label>${t('Brebis mises en lutte')}</label><input class="field-in" type="number" step="1" data-spp-kpi="exp" value="${(k.inputs && k.inputs.exp) || 0}"></div>
          <div class="fld"><label>${t('Brebis ayant mis bas')}</label><input class="field-in" type="number" step="1" data-spp-kpi="lam" value="${(k.inputs && k.inputs.lam) || 0}"></div>
          <div class="fld"><label>${t('Nés')}</label><input class="field-in" type="number" step="1" data-spp-kpi="born" value="${(k.inputs && k.inputs.born) || 0}"></div>
          <div class="fld"><label>${t('Sevrés')}</label><input class="field-in" type="number" step="1" data-spp-kpi="wean" value="${(k.inputs && k.inputs.wean) || 0}"></div>
          <div class="fld"><label>${t('Intervalle agnelages (j)')}</label><input class="field-in" type="number" step="1" data-spp-kpi="interval_days" value="${(k.inputs && k.inputs.inter) || 243}"></div>
        </div>
        <p class="muted" style="margin:8px 0 0">${t('3 lots (A, B, C) décalés de 81 jours ; chaque cycle dure 8 mois (243 j) : lutte 35 j, gestation ~147 j, sevrage 60 j après l’agnelage, flushing 21 j avant la lutte.')}</p>
      </div>
      <div class="panel"><div class="kpi-grid">
        ${K(fK.cls, n1(k.fertility_pct, 0), t('Fertilité % (réf. {v})', { v: refs.fertility_pct || 90 }))}
        ${K(pK.cls, n1(k.prolificacy_pct, 0), t('Prolificité % (nés/basées, réf. {v})', { v: refs.prolificacy_pct || 150 }))}
        ${K(vK.cls, n1(k.viability_pct, 0), t('Viabilité au sevrage % (réf. {v})', { v: refs.viability_pct || 92 }))}
        ${K(prK.cls, n1(k.weaned_per_ewe_year, 2), t('Agneaux sevrés/brebis/an (réf. {v})', { v: refs.weaned_per_ewe_year || 1.5 }))}
        ${K(iK.cls, n1(k.interval_days, 0) + ' ' + t('j'), t('Intervalle agnelages (j) — réf. {v} (plus bas = mieux)', { v: refs.interval_days || 243 }))}
      </div></div>
      <div class="panel"><b>${t('Programmation de la lutte')}</b>
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Lot')}</th><th>${t('Cycle')}</th><th>${t('Flushing')}</th><th>${t('Lutte')}</th><th>${t('Agnelage')}</th><th>${t('Sevrage')}</th><th>${t('Lutte suivante')}</th>
        </tr></thead><tbody>
          ${(d.cycles || []).map(c => html`<tr>
            <td>${esc(c.lot)}</td><td>${esc(c.cycle)}</td><td>${esc(c.flush)}</td><td>${esc(c.mating)}</td>
            <td>${esc(c.lambing)}</td><td>${esc(c.weaning)}</td><td>${esc(c.next_mating)}</td>
          </tr>`)}
        </tbody></table></div>
      </div>
      <div class="panel"><b>${t('Alertes sanitaires (30 j écoulés – 60 j à venir)')}</b>
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('Fait')}</th><th>${t('Échéance')}</th><th>${t('Reste')}</th><th>${t('Opération')}</th>
        </tr></thead><tbody>
          ${near.length ? near.map(x => html`<tr>
            <td><input type="checkbox" data-spt-task="${esc(x.key)}" ${x.done ? raw('checked') : ''}></td>
            <td>${esc(x.date)}</td>
            <td class="${x.done ? 'ok' : x.days_left < 0 ? 'bad' : x.days_left <= 7 ? 'warn' : ''}">${x.done ? t('Fait') : (x.days_left < 0 ? t('En retard de {n} j', { n: -x.days_left }) : x.days_left + ' ' + t('j'))}</td>
            <td>${esc(x.label)}</td>
          </tr>`) : html`<tr><td colspan="4" class="muted">${t('Aucune échéance')}</td></tr>`}
        </tbody></table></div>
        <p class="muted" style="margin:8px 0 0">${t('Programme type, à adapter avec le vétérinaire selon les campagnes nationales de vaccination et les maladies de la région.')}</p>
      </div>
      <div class="panel"><b>${t('Classement à la sélection (indice = 60 % GMQ 30-90 + 40 % lait de la mère)')}</b>
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>#</th><th>${t('N°')}</th><th>${t('Sexe')}</th><th>${t('Père')}</th><th>${t('Mère')}</th>
          <th>${t('GMQ 30-90 (g/j)')}</th><th>${t('Lait de la mère (kg/j)')}</th><th>${t('Indice')}</th>
        </tr></thead><tbody>
          ${d.selection && d.selection.length ? d.selection.map((a, i) => html`<tr>
            <td>${i + 1}</td><td><b>${esc(a.tag)}</b></td><td>${esc(a.sex || '—')}</td><td>${esc(a.sire || '—')}</td><td>${esc(a.dam || '—')}</td>
            <td>${n1(a.gmq_30_90, 0)}</td><td>${n1(a.dam_milk)}</td>
            <td class="${a.index > 0 ? 'ok' : a.index < 0 ? 'bad' : ''}">${n1(a.index, 2)}</td>
          </tr>`) : html`<tr><td colspan="8" class="muted">${t('Aucun animal avec poids 30 j et 90 j enregistrés.')}</td></tr>`}
        </tbody></table></div>
      </div>
      <div class="panel"><b>${t('Évaluation des pères et mères selon la descendance')}</b>
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('N°')}</th><th>${t('Sexe')}</th><th>${t('Descendance')}</th><th>${t('GMQ moyen desc. (g/j)')}</th>
          <th>${t('Lait moyen des filles')}</th><th>${t('Son lait')}</th>
        </tr></thead><tbody>
          ${d.progeny && d.progeny.length ? d.progeny.map(p => html`<tr>
            <td><b>${esc(p.id)}</b></td><td>${esc(p.sex || '—')}</td><td>${p.n}</td>
            <td>${n1(p.avg_gmq_30_90, 0)}</td><td>${n1(p.avg_daughter_milk)}</td><td>${n1(p.own_milk)}</td>
          </tr>`) : html`<tr><td colspan="6" class="muted">${t('Aucune descendance déclarée (père / mère).')}</td></tr>`}
        </tbody></table></div>
      </div>
      <div class="panel"><b>${t('Registre du troupeau ({n})', { n: (d.animals || []).length })}</b>
        <div class="table-wrap"><table class="t"><thead><tr>
          <th>${t('N°')}</th><th>${t('Sexe')}</th><th>${t('Naiss.')}</th><th>${t('Père')}</th><th>${t('Mère')}</th><th>${t('Lot')}</th>
          <th>${t('GMQ 0-30 (g/j)')}</th><th>${t('GMQ 30-90 (g/j)')}</th><th>${t('Lait')}</th><th></th>
        </tr></thead><tbody>
          ${(d.animals && d.animals.length) ? d.animals.map(a => html`<tr>
            <td><b>${esc(a.tag_or_batch)}</b></td><td>${esc(a.sex || '—')}</td><td>${esc(a.birth_or_stock_date || '')}</td>
            <td>${esc(a.sire_ref || '—')}</td><td>${esc(a.dam_ref || '—')}</td>
            <td>${esc((d.lots || {})[a.lot] || t(a.lot) || '—')}</td>
            <td>${n1(a.gmq_0_30, 0)}</td><td>${n1(a.gmq_30_90, 0)}</td><td>${n1(a.milk_yield)}</td>
            <td class="n"><button class="btn small ghost" data-spc-card="${esc(a.tag_or_batch)}">${t('Fiche')}</button>
              <button class="btn small ghost" data-spsell="${esc(a.tag_or_batch)}">${t('Vente au poids vif')}</button></td>
          </tr>`) : html`<tr><td colspan="10" class="muted">${t('Aucun animal enregistré — ajoutez-les depuis la vue d’ensemble de l’espèce ovin.')}</td></tr>`}
        </tbody></table></div>
      </div>
      ${card ? html`<div class="panel"><b>${t('Fiche animal — {tag}', { tag: esc(card.tag) })}</b>
        ${card.inbreeding && card.inbreeding.length ? html`<p class="bad">⚠ ${t('Ancêtres communs entre père et mère (consanguinité) : {v}', { v: esc(card.inbreeding.join(', ')) })}</p>` : ''}
        <div class="table-wrap"><table class="t"><tbody>
          ${[['N°', card.tag], [t('Sexe'), t(card.sex)], [t('Date de naissance'), card.birth],
             [t('Âge'), card.age_months == null ? '—' : card.age_months + ' ' + t('mois')],
             [t('Race'), card.race], [t('Couleur'), card.color], [t('Lot'), t(card.lot)], [t('Statut'), t(card.status)],
             [t('Père'), card.sire], [t('Mère'), card.dam],
             [t('Grands-parents'), card.grandparents.map(x => x || '?').join(' / ')],
             [t('Poids naissance (kg)'), card.bw_kg], [t('Poids 30 j'), card.w30_kg], [t('Poids 90 j'), card.w90_kg],
             [t('GMQ 0-30 (g/j)'), n1(card.gmq_0_30, 0)], [t('GMQ 30-90 (g/j)'), n1(card.gmq_30_90, 0)],
             [t('Lait (kg/j)'), card.milk_yield], [t('Lait de sa mère'), card.dam_milk],
             [t('Descendance'), card.offspring.length ? card.offspring.join(', ') : '—'],
             [t('GMQ moyen descendance (g/j)'), n1(card.avg_offspring_gmq, 0)],
             [t('Remarques'), card.notes]
          ].filter(row => row[1] != null && row[1] !== '').map(row => html`<tr><th>${esc(row[0])}</th><td>${esc(row[1])}</td></tr>`)}
        </tbody></table></div>
        ${card.upcoming_care && card.upcoming_care.length ? html`<p><b>${t('Alertes sanitaires :')}</b><ul>${card.upcoming_care.map(x => html`<li>${esc(x.date)} ${esc(x.label)}</li>`)}</ul>` : ''}
      </div>` : ''}
      `;
    },
    bind(root, d) {
      const selectCard = (tag) => { location.hash = '#/sheep_program/' + encodeURIComponent(tag); };
      $$('[data-spc-card]', root).forEach(b => { b.onclick = () => selectCard(b.dataset.spcCard); });
      $$('[data-spsell]', root).forEach(b => {
        b.onclick = () => {
          const a = (d.animals || []).find(x => x.tag_or_batch === b.dataset.spsell) || {};
          GT.form({
            title: t('Vente agneau vivant (poids vif) — {tag}', { tag: esc(b.dataset.spsell) }),
            values: { log_date: GT.today(), quantity: a.w90_kg || a.avg_weight_kg || '', head_count: '' },
            fields: [
              { name: 'log_date', type: 'date', label: t('Date'), required: true },
              { name: 'quantity', type: 'number', step: '0.1', label: t('Poids vif vendu (kg)'), required: true },
              { name: 'head_count', type: 'number', step: '1', label: t('Nombre de têtes') },
              { name: 'revenue_amount', type: 'number', step: '1', label: t('Recette estimée / reçue (DA)') },
              { name: 'notes', type: 'textarea', label: t('Notes') },
            ],
            onSubmit: v => call('save_species_production', {
              animal_type_code: CODE,
              log_date: v.log_date,
              metric_type: 'live_production',
              quantity: v.quantity,
              unit: 'kg',
              head_count: v.head_count,
              revenue_amount: v.revenue_amount,
              notes: [v.notes, `${t('Agnelleau / agneau')} ${b.dataset.spsell}`].filter(Boolean).join(' — ') || undefined,
            }),
            done: t('Vente au poids vif enregistrée (production live).'),
          });
        };
      });
      $$('[data-spt-task]', root).forEach(cb => {
        cb.onchange = async () => {
          await call('toggle_sheep_task', CODE, cb.dataset.sptTask, !!cb.checked);
          GT.refresh();
        };
      });
      const saveBtn = $('[data-spp-save]', root);
      if (saveBtn) saveBtn.onclick = async () => {
        const payload = {};
        $$('[data-spp]', root).forEach(el => { payload[el.dataset.spp] = el.value; });
        $$('[data-spp-kpi]', root).forEach(el => { (payload.kpis = payload.kpis || {})[el.dataset.sppKpi] = el.value; });
        await call('save_sheep_program', CODE, payload);
        GT.refresh();
      };
    },
    unmount() { /* rien d'état externe */ },
  };
})();
