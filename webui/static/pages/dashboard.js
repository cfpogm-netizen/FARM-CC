/* Page Tableau de bord — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  let firstBoard = true;
  const { html, raw, esc, t, fmt, $, $$, tag, icon, P, call, chartLine, chartBars, COLORS, num, sub, dateLabels, monthYearLabel, seriesPts, head, btn, section, panel, moreBtn, AGENDA } = PageCommon;

  P.dashboard = {
    title: () => t('Tableau de bord'),
    _dateFrom: '',
    _dateTo: '',
    _scope: 'all',
    async load() {
      const df = P.dashboard._dateFrom || null;
      const dt = P.dashboard._dateTo || null;
      const sc = P.dashboard._scope || 'all';
      const [cowDash, farmDash, cat] = await Promise.all([
        call('dashboard'),
        call('farm_dashboard', df, dt, sc).catch(() => null),
        call('catalog_state').catch(() => null),
      ]);
      return Object.assign({}, cowDash, { farm: farmDash, catalog: cat });
    },
    view(d) {
      const c = d.counts, items = d.agenda, tasks = d.tasks, total = items.length + tasks.length;
      const order = ['ia_repeat', 'heifer_ia_repeat', 'calving', 'dry', 'dg', 'ia'], rank = x => { const i = order.indexOf(x.type); return i < 0 ? 99 : i; };
      const rows = items.slice().sort((a, b) => rank(a) - rank(b) || (a.days_to_calving ?? a.days_to_dry ?? 0) - (b.days_to_calving ?? b.days_to_dry ?? 0));
      const when = it => {
        if (it.type === 'ia_repeat' || it.type === 'heifer_ia_repeat') return [t('{n} IA · véto / paillette', { n: it.n_ia || 4 }), true];
        if (it.type === 'calving') { const n = it.days_to_calving; return n < 0 ? [fmt.late(n), true] : [fmt.rel(n), false]; }
        if (it.type === 'dry') return [fmt.rel(it.days_to_dry), false];
        if (it.type === 'ia') return [t('vêlée il y a {n} j', { n: it.days_since_calving }), false];
        return [t('IA à contrôler'), false];
      };
      const board = d.board, phases = ['pregnant', 'inseminated', 'heat', 'open', 'dry'];
      const count = p => board.filter(b => b.phase === p).length;
      const pts = seriesPts(d.milk_series, 'liters', 'L');
      const withdrawals = d.withdrawals;
      const k = d.kpis;
      const MAX_BOARD = 18;
      const visibleBoard = board.slice(0, MAX_BOARD);
      const maxRows = Math.min(4, rows.length), maxTasks = Math.max(0, 6 - maxRows);
      const combinedShown = rows.slice(0, maxRows).length + tasks.slice(0, maxTasks).length;
      const extraSignals = d.heifer_dg.length + d.weaning.length;
      const agendaFoot = (total > combinedShown || extraSignals > 0)
        ? html`<button type="button" class="more-chip" data-more="dash-agenda">${total > combinedShown ? `+${total - combinedShown} · ` : ''}${t('Voir tout ({n})', { n: total + extraSignals })}</button>`
        : '';

      const farm = d.farm || null;
      const fk = (farm && farm.kpis) || {};
      const spCards = (farm && farm.species_cards) || [];
      const crops = (farm && farm.enabled_crops) || [];
      const plots = (farm && farm.cultivations) || [];
      const farmAlerts = (farm && farm.alerts) || [];
      const finMonths = (farm && farm.finance && farm.finance.months) || [];
      const catSp = (d.catalog && d.catalog.animal_types) || [];
      const catCr = (d.catalog && d.catalog.crop_types) || [];
      const spLabel = s => I18N.lang === 'ar' ? (s.name_ar || s.name_fr || s.code) : (s.name_fr || s.name_ar || s.code);
      const scopeCur = P.dashboard._scope || 'all';

      return html`
        ${head(fmt.long(GT.meta.today).replace(/^./, s => s.toUpperCase()),
          t('{a} espèce(s) · {n} sujets · {h} ha cultivés.', { a: fk.active_species || 1, n: fk.total_animals || (c.cows + c.heifers + c.calves), h: fmt.num(fk.total_crop_ha || 0, 1) }),
          html`${btn('event', t('Événement'), 'primary', 'plus')}${btn('herdmilk', t('Lait du jour'), '', 'plus')}<button type="button" class="btn" data-scan-qr>${icon('qrcode')}${t('Scanner QR')}</button>`)}

        <div id="gt-intervention-slot"></div>
        <div id="gt-addons-dashboard-slot"></div>

        ${farm ? html`
          <div class="dash-filter-bar">
            <div class="fld-inline">
              <label for="df-scope">${t('Périmètre')}</label>
              <select id="df-scope" class="field-in">
                <option value="all" ${scopeCur === 'all' ? raw('selected') : ''}>${t('Toute la ferme')}</option>
                <option value="species" ${scopeCur === 'species' ? raw('selected') : ''}>${t('Tous les animaux')}</option>
                <option value="crop" ${scopeCur === 'crop' ? raw('selected') : ''}>${t('Toutes les cultures')}</option>
                <option value="overhead" ${scopeCur === 'overhead' ? raw('selected') : ''}>${t('Frais généraux')}</option>
                ${catSp.filter(s => s.enabled).map(s => html`<option value="species:${s.code}" ${scopeCur === ('species:' + s.code) ? raw('selected') : ''}>${spLabel(s)}</option>`)}
                ${catCr.filter(cr => cr.enabled).map(cr => html`<option value="crop:${cr.code}" ${scopeCur === ('crop:' + cr.code) ? raw('selected') : ''}>${spLabel(cr)}</option>`)}
              </select>
            </div>
            <div class="fld-inline">
              <label for="df-from">${t('Du')}</label>
              <input id="df-from" type="date" class="field-in" value="${P.dashboard._dateFrom || ''}">
            </div>
            <div class="fld-inline">
              <label for="df-to">${t('Au')}</label>
              <input id="df-to" type="date" class="field-in" value="${P.dashboard._dateTo || ''}">
            </div>
            <button type="button" class="btn small" data-df-apply>${t('Appliquer')}</button>
            ${(P.dashboard._dateFrom || P.dashboard._dateTo || scopeCur !== 'all') ? html`<button type="button" class="btn small ghost" data-df-reset>${t('Réinitialiser')}</button>` : ''}
          </div>

          <dl class="kpi-strip">
            <div><dt>${t('Total animaux')}</dt><dd>${fmt.int(fk.total_animals || 0)}<small>${t('{n} esp.', { n: fk.active_species || 1 })}</small></dd></div>
            <div><dt>${t('Occupation enclos / bassins')}</dt><dd>${fmt.num(fk.occupancy_pct || 0, 1)} %<small>${t('{n} hab.', { n: fk.total_habitats || 0 })}</small></dd></div>
            <div><dt>${t('Parcelles actives')}</dt><dd>${fmt.int(fk.active_plots_count || 0)}<small>${fmt.num(fk.total_crop_ha || 0, 1)} ${t('ha')}</small></dd></div>
            <div><dt>${t('Stocks faibles entrepôt')}</dt><dd style="color:${fk.low_stock_count ? 'var(--red)' : 'inherit'}">${fmt.int(fk.low_stock_count || 0)}<small>${fmt.int(fk.warehouse_value || 0)} ${t('DA')}</small></dd></div>
            <div><dt>${t('Recettes / Dépenses')}</dt><dd style="color:${(fk.profit || 0) < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(fk.profit || 0)}<small>${t('DA')}</small></dd></div>
          </dl>
        ` : ''}

        ${withdrawals.length ? html`<div class="alert-band" role="alert">${icon('warn')}<div><b>${t('Lait à écarter')}</b><div>${withdrawals.slice(0, 5).map(w => html`${tag({ id: w.animal_id, kind: w.animal_type, number: w.animal_number, phase: 'open' }, { size: 'sm', plain: 1 })} ${t("jusqu'au {d}", { d: fmt.date(w.withdrawal_until, { day: 'numeric', month: 'long' }) })} `)}${withdrawals.length > 5 ? html`<button type="button" class="btn small" style="margin-inline-start:8px" data-more="dash-wd">+${withdrawals.length - 5} · ${t('Voir tout')}</button>` : ''}</div></div></div>` : ''}

        ${farmAlerts.length ? html`
          <div class="panel" style="margin-top:16px">
            <div class="panel-head"><h2>${t('Alertes opérationnelles de la ferme')}</h2><span class="aside">${fmt.int(farmAlerts.length)}</span></div>
            <div class="panel-body">
              ${farmAlerts.slice(0, 5).map(al => html`<div class="row-line go" data-go="${al.route || '#/dashboard'}">
                <span class="badge-soft ${al.severity === 'critical' ? 'bad' : al.severity === 'warning' ? 'warn' : 'ok'}">${al.kind === 'low_stock' ? t('Stock') : al.kind === 'upcoming_harvest' ? t('Récolte') : al.kind === 'characteristics_season' ? t('Saison') : al.kind === 'species_task' ? t('Tâche') : t('Alerte')}</span>
                <div class="grow"><b>${al.title}</b>${al.detail ? html` <span class="muted">· ${al.detail}</span>` : ''}</div>
              </div>`)}
            </div>
          </div>
        ` : ''}

        ${spCards.length ? section(t('Élevages actifs'), html`
          <div class="species-cards-grid">
            ${spCards.map(s => {
              const ch = s.characteristics || {};
              const pills = []
                .concat((ch.badges || []).slice(0, 2).map(b => ({ label: I18N.lang === 'ar' ? (b.label_ar || b.label_fr) : (b.label_fr || b.label_ar), cls: b.active_now ? 'green' : 'dry' })))
                .concat((ch.traits || []).slice(0, 2).map(tr => ({ label: I18N.lang === 'ar' ? (tr.label_ar || tr.label_fr) : (tr.label_fr || tr.label_ar), cls: 'blue' })))
                .filter(p => p.label)
                .slice(0, 3);
              return html`<button type="button" class="species-card" data-go="${s.code === 'cows' ? '#/herd' : ('#/species/' + s.code)}">
                <div class="sp-card-top">
                  <span class="sp-title-ic">${icon(s.icon || 'paw')}</span>
                  <b>${spLabel(s)}</b>
                  <span class="pill ${s.habitat_type === 'pond' ? 'blue' : 'green'}">${fmt.int(s.headcount || 0)}</span>
                </div>
                <div class="sp-card-meta">
                  <span>${s.habitat_type === 'pond' ? t('Bassins') : t('Enclos')}: <b>${fmt.int(s.habitats_count || 0)}</b></span>
                  <span>${t('Occ.')}: <b>${fmt.num(s.occupancy_pct || 0, 0)} %</b></span>
                </div>
                ${pills.length ? html`<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:6px">
                  ${pills.map(p => html`<span class="pill ${p.cls}" style="font-size:11px">${p.label}</span>`)}
                </div>` : ''}
              </button>`;
            })}
          </div>
        `) : ''}

        ${(crops.length || plots.length) ? section(t('Cultures fourragères & céréalières'), html`
          <div class="crop-strip-grid">
            ${crops.map(cr => {
              const pList = plots.filter(p => p.crop_type_code === cr.code);
              const ha = pList.reduce((acc, p) => acc + Number(p.area_ha || 0), 0);
              return html`<button type="button" class="species-card is-crop" data-go="#/crop/${cr.code}">
                <div class="sp-card-top">
                  <span class="sp-title-ic">${icon(cr.icon || 'sprout')}</span>
                  <b>${spLabel(cr)}</b>
                  <span class="pill green">${fmt.int(pList.length)}</span>
                </div>
                <div class="sp-card-meta">
                  <span>${t('Surface')}: <b>${fmt.num(ha, 1)} ${t('ha')}</b></span>
                  <span>${t('Cycle')}: <b>${fmt.int(cr.growth_days || 90)} ${t('j')}</b></span>
                </div>
              </button>`;
            })}
          </div>
        `, html`<a href="#/warehouse" class="muted">${t('Entrepôt')} →</a>`) : ''}

        ${finMonths.length ? section(t('Recettes vs Dépenses mensuelles'), panel('', html`
          <div class="legend-inline"><span><i style="background:${COLORS.cow}"></i>${t('Recettes (DA)')}</span><span><i style="background:${COLORS.red}"></i>${t('Dépenses (DA)')}</span></div>
          ${chartBars({ items: finMonths.map(m => ({ label: m.month, values: [m.revenue, m.expenses] })), colors: [COLORS.cow, COLORS.red], height: 190, w: 720, label: t('Recettes vs Dépenses') })}
        `, { cls: 'fixed-sm', aside: `${fmt.int(fk.revenue || 0)} / ${fmt.int(fk.expenses || 0)} ${t('DA')}` })) : ''}

        <div class="cols two">
          <div class="board fixed-panel" id="board">
            <div class="board-head"><h2>${t('Le troupeau bovin')}</h2>
              <div class="legend" role="group" aria-label="${t('Filtrer le troupeau')}">
                ${phases.map(p => html`<button class="chip" data-f="${p}" aria-pressed="false" style="--c:${{ pregnant: 'var(--green)', inseminated: 'var(--blue)', heat: 'var(--orange)', open: 'var(--tag-y)', dry: 'var(--hay)' }[p]}"><i></i>${t(GT.PHASE[p])} <span class="n">${count(p)}</span></button>`)}
                <button class="chip" data-f="alert" aria-pressed="false" style="--c:var(--red)"><i></i>${t('Avec alerte')} <span class="n">${board.filter(b => b.alerts.length).length}</span></button>
              </div></div>
            <div class="board-grid" id="board-grid">${visibleBoard.length ? visibleBoard.map((b, i) => tag(b, { cls: firstBoard ? 'drop' : '', attrs: `data-phase="${b.phase}" data-alert="${b.alerts.length ? 1 : 0}"`, style: `--i:${i}` })) : html`<div class="none">${t('Aucune vache enregistrée.')}</div>`}</div>
            <div class="panel-foot" id="board-foot"><span class="muted" style="color:var(--mist);font-size:13px">${t('Total actuel : {n}', { n: board.length })}</span>${moreBtn('dash-board', board.length, MAX_BOARD)}</div>
          </div>
          ${panel(total ? t("{n} actions attendent aujourd'hui.", { n: total }) : t("Rien d'urgent aujourd'hui."),
            rows.length || tasks.length
              ? html`<ul class="agenda">
                  ${rows.slice(0, maxRows).map(it => { const [w, late] = when(it); return html`<li class="go" data-go="#/animal/${it.kind}/${it.id}">${tag({ id: it.id, kind: it.kind, number: it.number, phase: 'open' }, { size: 'sm', plain: 1 })}<div class="what"><b>${t(AGENDA[it.type])}</b></div><span class="when ${late ? 'late' : ''}">${w}</span></li>`; })}
                  ${tasks.slice(0, maxTasks).map(x => html`<li><button class="tick" data-do="done:${x.id}" aria-label="${t('Marquer comme terminée')}"></button><div class="what"><b>${x.title}</b><span class="muted">${x.animal_type === 'herd' ? t('Troupeau') : (x.number ? t(x.number) : '')}</span></div><span class="when ${fmt.days(x.due_date) < 0 ? 'late' : ''}">${fmt.days(x.due_date) < 0 ? fmt.late(fmt.days(x.due_date)) : fmt.rel(fmt.days(x.due_date))}</span></li>`)}
                </ul>`
              : GT.empty(t('Tout est à jour'), t('Aucune alerte de reproduction ni tâche en retard.')),
            { cls: 'fixed-panel', aside: total ? `${total}` : '', foot: agendaFoot })}
        </div>
        ${section(t('Vêlages attendus'), panel('', html`<div class="legend-inline"><span><i style="background:${COLORS.cow}"></i>${t('Vaches')}</span><span><i style="background:${COLORS.heifer}"></i>${t('Génisses')}</span></div>
          ${chartBars({ items: d.upcoming_calvings.map(m => ({ label: monthYearLabel(m), values: [m.cows, m.heifers] })), colors: [COLORS.cow, COLORS.heifer], height: 195, w: 720, label: t('Vêlages attendus') })}`, { cls: 'fixed-sm' }))}
        <div class="cols two">
          ${panel(t('Lait livré, 30 derniers jours'), html`${chartLine({ points: pts, area: true, color: COLORS.blue, height: 215, xLabels: dateLabels(pts, 5), yFmt: v => fmt.int(v), label: t('Lait livré'), empty: t('Pas encore de lait saisi.') })}`,
            { cls: 'fixed-sm', foot: html`<span class="muted">${d.recent_avg != null ? t('Moyenne récente : {v} L par vache et par jour.', { v: fmt.num(d.recent_avg) }) : t('Saisissez le lait du jour pour suivre la moyenne par vache.')}</span>` })}
          ${panel(t('Reproduction du troupeau'), html`<dl class="kpi-strip stack">
            <div><dt>${t('Vêlage à première chaleur')}</dt><dd>${sub('', k.avg_ivc1)}<small>${t('jours')}</small></dd></div>
            <div><dt>${t('Vêlage à première IA')}</dt><dd>${sub('', k.avg_vi1)}<small>${t('jours')}</small></dd></div>
            <div><dt>${t('Vêlage à IA fécondante')}</dt><dd>${sub('', k.avg_vif)}<small>${t('jours')}</small></dd></div>
            <div><dt>${t('Entre deux vêlages')}</dt><dd>${sub('', k.avg_ivv)}<small>${t('jours')}</small></dd></div></dl>`,
            { cls: 'fixed-sm', aside: t('moyennes') })}
        </div>`;
    },
    bind(root, d) {
      firstBoard = false;
      const applyBtn = $('[data-df-apply]', root);
      if (applyBtn) {
        applyBtn.onclick = () => {
          P.dashboard._scope = ($('#df-scope', root) || {}).value || 'all';
          P.dashboard._dateFrom = ($('#df-from', root) || {}).value || '';
          P.dashboard._dateTo = ($('#df-to', root) || {}).value || '';
          GT.refresh();
        };
      }
      const resetBtn = $('[data-df-reset]', root);
      if (resetBtn) {
        resetBtn.onclick = () => {
          P.dashboard._scope = 'all';
          P.dashboard._dateFrom = '';
          P.dashboard._dateTo = '';
          GT.refresh();
        };
      }
      const MAX_BOARD = 18;
      let activeFilter = null;
      const chips = $$('.chip[data-f]', root), grid = $('#board-grid', root), foot = $('#board-foot', root);
      const getFiltered = () => !activeFilter ? d.board : d.board.filter(b => activeFilter === 'alert' ? (b.alerts && b.alerts.length) : b.phase === activeFilter);
      const redrawBoard = () => {
        const list = getFiltered();
        const shown = list.slice(0, MAX_BOARD);
        grid.innerHTML = shown.length ? shown.map((b, i) => tag(b, { cls: '', attrs: `data-phase="${b.phase}" data-alert="${b.alerts.length ? 1 : 0}"`, style: `--i:${i}` }).s).join('')
          : `<div class="none">${esc(t('Aucun résultat'))}</div>`;
        const mb = moreBtn('dash-board', list.length, MAX_BOARD).s;
        foot.innerHTML = `<span class="muted" style="color:var(--mist);font-size:13px">${esc(t('Total actuel : {n}', { n: list.length }))}</span>${mb}`;
      };
      chips.forEach(ch => ch.addEventListener('click', () => {
        const on = ch.getAttribute('aria-pressed') !== 'true';
        chips.forEach(c => c.setAttribute('aria-pressed', 'false'));
        ch.setAttribute('aria-pressed', String(on));
        activeFilter = on ? ch.dataset.f : null;
        redrawBoard();
      }));
      root.addEventListener('click', e => {
        const more = e.target.closest('[data-more]');
        if (!more) return;
        const kind = more.dataset.more;
        if (kind === 'dash-board') {
          const list = getFiltered();
          GT.openListModal(t('Tous les animaux ({n})', { n: list.length }),
            `<div class="tag-row">${list.map(b => tag(b, { plain: 0 }).s).join('')}</div>`, true);
        } else if (kind === 'dash-wd') {
          GT.openListModal(t('Lait à écarter'),
            d.withdrawals.map(w => html`<div class="row-line">${tag({ id: w.animal_id, kind: w.animal_type, number: w.animal_number, phase: 'open' }, { size: 'sm', plain: 1 })}<div class="grow"><b>${w.animal_number}</b></div><span class="pill red">${t("jusqu'au {d}", { d: fmt.date(w.withdrawal_until, { day: 'numeric', month: 'long' }) })}</span></div>`.s).join(''), false);
        } else if (kind === 'dash-agenda') {
          const order = ['ia_repeat', 'heifer_ia_repeat', 'calving', 'dry', 'dg', 'ia'], rank = x => { const i = order.indexOf(x.type); return i < 0 ? 99 : i; };
          const rows = d.agenda.slice().sort((a, b) => rank(a) - rank(b) || (a.days_to_calving ?? a.days_to_dry ?? 0) - (b.days_to_calving ?? b.days_to_dry ?? 0));
          const when = it => {
            if (it.type === 'ia_repeat' || it.type === 'heifer_ia_repeat') return [t('{n} IA · véto / paillette', { n: it.n_ia || 4 }), true];
            if (it.type === 'calving') { const n = it.days_to_calving; return n < 0 ? [fmt.late(n), true] : [fmt.rel(n), false]; }
            if (it.type === 'dry') return [fmt.rel(it.days_to_dry), false];
            if (it.type === 'ia') return [t('vêlée il y a {n} j', { n: it.days_since_calving }), false];
            return [t('IA à contrôler'), false];
          };
          let body = '';
          if (rows.length || d.tasks.length) {
            body += '<ul class="agenda">' +
              rows.map(it => { const [w, late] = when(it); return html`<li class="go" data-go="#/animal/${it.kind}/${it.id}">${tag({ id: it.id, kind: it.kind, number: it.number, phase: 'open' }, { size: 'sm', plain: 1 })}<div class="what"><b>${t(AGENDA[it.type])}</b></div><span class="when ${late ? 'late' : ''}">${w}</span></li>`.s; }).join('') +
              d.tasks.map(x => html`<li><button class="tick" data-do="done:${x.id}" aria-label="${t('Marquer comme terminée')}"></button><div class="what"><b>${x.title}</b><span class="muted">${x.animal_type === 'herd' ? t('Troupeau') : (x.number ? t(x.number) : '')}</span></div><span class="when ${fmt.days(x.due_date) < 0 ? 'late' : ''}">${fmt.days(x.due_date) < 0 ? fmt.late(fmt.days(x.due_date)) : fmt.rel(fmt.days(x.due_date))}</span></li>`.s).join('') +
              '</ul>';
          }
          if (d.heifer_dg.length) body += `<p class="muted">${esc(t('Génisses à diagnostiquer : {l}', { l: d.heifer_dg.join(', ') }))}</p>`;
          if (d.weaning.length) body += `<p class="muted">${esc(t('Veaux proches du sevrage : {l}', { l: d.weaning.join(', ') }))}</p>`;
          GT.openListModal(t('Toutes les actions ({n})', { n: rows.length + d.tasks.length + d.heifer_dg.length + d.weaning.length }), body, true);
        }
      });
      const intvSlot = $('#gt-intervention-slot', root);
      if (GT.runInterventions) {
        const critCount = (d.board || []).filter(b => b.alerts && b.alerts.length).length + (d.withdrawals || []).length + (d.tasks || []).filter(x => x.overdue).length;
        GT.runInterventions('dashboard_load', { critical_flags_count: critCount }, intvSlot);
      }
      const addonSlot = $('#gt-addons-dashboard-slot', root);
      if (addonSlot && GT.addons && GT.addons.mountDashboard) {
        GT.addons.mountDashboard(addonSlot, root);
      }
      GT.loadBadge();
    },
  };

})();
