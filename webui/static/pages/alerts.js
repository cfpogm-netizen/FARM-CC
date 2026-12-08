/* Page Alertes — extrait de pages.js.
 * Option B : les alertes quittent la section Vaches et deviennent une vue
 * transversale de « Gestion de la ferme » avec un onglet « Alertes de la
 * ferme » et un onglet par espèce animale activée. La liste des tâches
 * ouvertes n'est plus dupliquée ici : les tâches se gèrent dans #/tasks.
 */
(function () {
  'use strict';
  const { html, esc, t, fmt, $, tag, P, call, num, sub, head, btn, section, panel, moreBtn, GROUP } = PageCommon;

  const COW_KINDS = ['cow', 'heifer', 'calf'];
  const FARM_TAB = 'farm';

  function speciesLabel(s) {
    return I18N.lang === 'ar'
      ? (s.name_ar || s.name_fr || s.code)
      : (s.name_fr || s.name_ar || s.code);
  }

  P.alerts = {
    title: () => t('Alertes'),
    async load(tab) {
      const [data, catalog] = await Promise.all([
        call('alerts'),
        call('catalog_state').catch(() => null),
      ]);
      const types = ((catalog && catalog.animal_types) || []).filter(x => x.enabled);
      const tabs = [{ code: FARM_TAB, label: t('Alertes de la ferme') }]
        .concat(types.map(x => ({ code: x.code, label: speciesLabel(x), species: x })));
      const stored = (GT.ui.alerts && GT.ui.alerts.tab) || FARM_TAB;
      const wanted = tab || stored;
      const active = tabs.some(x => x.code === wanted) ? wanted : FARM_TAB;
      GT.ui.alerts = { tab: active };
      return Object.assign({}, data, { catalog, speciesTabs: types, tabs, activeTab: active });
    },
    _kinds(code) {
      return code === 'cows' ? COW_KINDS : [code];
    },
    _groups(d, code) {
      if (!code || code === FARM_TAB) {
        return (d.groups || []).filter(g => (g.animals || []).length);
      }
      const kinds = this._kinds(code);
      return (d.groups || [])
        .map(g => ({ type: g.type, animals: (g.animals || []).filter(a => kinds.includes(a.kind) || a.species_code === code) }))
        .filter(g => g.animals.length);
    },
    _tasks(d, code) {
      if (!code || code === FARM_TAB) return d.tasks || [];
      const kinds = this._kinds(code);
      return (d.tasks || []).filter(x => kinds.includes(x.animal_type));
    },
    _withdrawals(d, code) {
      if (!code || code === FARM_TAB) return d.withdrawals || [];
      const kinds = this._kinds(code);
      return (d.withdrawals || []).filter(w => kinds.includes(w.animal_type));
    },
    _counts(d, code) {
      const groups = this._groups(d, code);
      const tasks = this._tasks(d, code);
      const withdrawals = this._withdrawals(d, code);
      return {
        alerts: groups.reduce((s, g) => s + g.animals.length, 0),
        groups,
        tasks,
        withdrawals,
        open: tasks.filter(x => !x.completed).length,
        overdue: tasks.filter(x => !x.completed && x.overdue).length,
      };
    },
    view(d) {
      const farm = d.activeTab === FARM_TAB;
      const tabs = html`<div class="tabs" role="tablist" style="margin-bottom:16px">
        ${d.tabs.map(x => html`<button type="button" role="tab" aria-selected="${x.code === d.activeTab}" data-go="#/alerts/${x.code}">${x.label}</button>`)}
      </div>`;
      const notifSec = d.notifications.length ? html`<section class="section"><h2>${t('Notifications récentes')}<span class="aside">${d.notifications.length}</span><button type="button" class="btn small" data-notif-clear>${t('Effacer')}</button></h2>${panel('', html`${d.notifications.slice(0, 6).map(n => html`<div class="row-line${n.is_read ? '' : ' unread'}" data-notif-id="${n.id}" data-notif-log="${n.key && String(n.key).indexOf('milk_') === 0 ? String(n.key).split('_').pop() : ''}" style="cursor:pointer"><span class="pill ${n.severity === 'critical' || n.severity === 'warning' ? 'red' : ''}">${t(n.category || '')}</span><div class="grow"><b>${n.title}${n.is_read ? '' : html` <span class="pill green">${t('Nouveau')}</span>`}</b><div class="sub">${n.message}</div></div><span class="muted">${fmt.date(String(n.created).slice(0, 10))}</span></div>`)}`, { foot: moreBtn('alerts-notifs', d.notifications.length, 6) })}</section>` : '';
      const hb = d.heartbeat_alerts || [];
      const hbSec = section(t('Alertes scientifiques & Heartbeat'), panel('', hb.length ? html`${hb.map((al, idx) => html`
          <div class="gt-hb-row ${al.is_read ? '' : 'is-unread'}">
            <div class="gt-hb-main">
              <div class="gt-hb-meta">
                <span class="pill ${al.severity === 'critical' ? 'red' : al.severity === 'warning' ? 'warn' : ''}">${t(al.severity === 'critical' ? 'Critique' : al.severity === 'warning' ? 'Attention' : 'Info')}</span>
                <b>${al.title}</b>
                ${!al.is_read ? html`<span class="pill green">${t('Nouveau')}</span>` : ''}
                <span class="muted">${fmt.date(String(al.created_at || '').slice(0, 10))}</span>
              </div>
              <div class="sub">${al.body}</div>
            </div>
            <div class="gt-hb-actions">
              ${al.ask_query || al.navigate_to || al.cow_id ? html`<button type="button" class="btn small primary" data-hb-open="${idx}">${t("Ouvrir dans l'assistant")}</button>` : ''}
              ${!al.is_read ? html`<button type="button" class="btn small" data-hb-read="${al.id}">${t('Marquer lu')}</button>` : ''}
            </div>
          </div>`)}` : html`<p class="muted">${t('Aucune alerte scientifique active pour le moment.')}</p>`), hb.length || '');

      const renderAlertTag = a => {
        if (!a.id) return html`<span class="pill">${a.number}</span>`;
        if (COW_KINDS.includes(a.kind)) {
          return tag({ id: a.id, kind: a.kind, number: a.number, phase: 'open' }, { size: 'sm', plain: 1 });
        }
        return html`<button type="button" class="tag sm p-open alert" style="cursor:pointer" data-sp-ia-open="${a.kind}:${a.id}">${a.number}${a.n_ia ? ` (${a.n_ia})` : ''}</button>`;
      };
      const groupsHtml = (groups, title) => groups.length
        ? section(title, html`<div class="tool-list">${groups.map(g => html`<div class="panel">
            <div class="panel-head"><h3>${t(GROUP[g.type][0])}</h3><span class="aside">${g.animals.length}</span></div>
            <div class="panel-body"><p class="muted" style="margin-top:0">${t(GROUP[g.type][1])}</p><div class="tag-row tight">${g.animals.slice(0, 10).map(renderAlertTag)}</div></div>
            ${g.animals.length > 10 ? html`<div class="panel-foot">${moreBtn('alerts-group:' + g.type, g.animals.length, 10)}</div>` : ''}
          </div>`)}</div>`)
        : section(title, GT.empty(t('Aucune alerte'), t('Aucune vache à tarir, inséminer ou diagnostiquer.')));

      const withdrawalsHtml = (withdrawals, title) => section(title, withdrawals.length
        ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Animal')}</th><th>${t('Événement')}</th><th>${t('Date')}</th><th>${t("Jusqu'au")}</th><th>${t('Détails')}</th></tr></thead><tbody>
            ${withdrawals.map(w => html`<tr class="static">
              <td>${w.animal_type !== 'herd' && w.animal_number ? html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/${w.animal_type}/${w.animal_id}">${w.animal_number}</a>` : (w.animal_type === 'herd' ? t('Troupeau') : '—')}</td>
              <td>${t(w.event_type || '')}</td>
              <td>${fmt.date(w.event_date)}</td>
              <td><b style="color:var(--red)">${fmt.date(w.withdrawal_until)}</b></td>
              <td>${w.details || '—'}</td>
            </tr>`)}
          </tbody></table></div>`
        : html`<p class="muted">${t('Aucun délai d’attente en cours.')}</p>`);

      if (farm) {
        const all = this._counts(d, FARM_TAB);
        const speciesRows = d.speciesTabs.map(sp => {
          const c = this._counts(d, sp.code);
          return { code: sp.code, label: speciesLabel(sp), c };
        });
        return html`${head(t('Alertes'), t('Ce qui demande une action, calculé avec les règles de votre configuration.'), html`${btn('task', t('Nouvelle tâche'), 'primary', 'plus')}<button class="btn" data-hb-refresh>${t('Analyser maintenant')}</button>${d.unread_heartbeat ? html`<button class="btn" data-hb-read-all>${t('Tout marquer comme lu')}</button>` : ''}<button class="btn" data-go="#/data/alerts">${t('Gérer les alertes')}</button>`)}
          <div class="toolbar">${tabs}</div>
          <dl class="kpi-strip four">
            <div><dt>${t('Alertes opérationnelles')}</dt><dd>${fmt.int(all.alerts)}</dd></div>
            <div><dt>${t('Tâches en retard')}</dt><dd style="color:${all.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(all.overdue)}</dd></div>
            <div><dt>${t('Notifications non lues')}</dt><dd>${fmt.int(d.unread_notifications || 0)}</dd></div>
            <div><dt>${t('Délais d’attente actifs')}</dt><dd style="color:${all.withdrawals.length ? 'var(--red)' : 'inherit'}">${fmt.int(all.withdrawals.length)}</dd></div>
          </dl>
          ${section(t('Synthèse par espèce'), html`<div class="table-wrap"><table class="t"><thead><tr>
            <th>${t('Espèce')}</th><th class="n">${t('Alertes')}</th><th class="n">${t('Tâches à faire')}</th><th class="n">${t('En retard')}</th><th class="n">${t('Délais d’attente')}</th><th></th>
          </tr></thead><tbody>
            ${speciesRows.map(r => html`<tr class="static">
              <td><b>${r.label}</b></td>
              <td class="n">${fmt.int(r.c.alerts)}</td>
              <td class="n">${fmt.int(r.c.open)}</td>
              <td class="n" style="color:${r.c.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(r.c.overdue)}</td>
              <td class="n">${fmt.int(r.c.withdrawals.length)}</td>
              <td class="n"><button class="btn small primary" data-go="#/alerts/${r.code}">${t('Voir')}</button></td>
            </tr>`)}
          </tbody></table></div>`)}
          ${notifSec}
          ${hbSec}
          ${groupsHtml(all.groups, t('Alertes'))}
          ${withdrawalsHtml(all.withdrawals, t('Délais d’attente'))}
        `;
      }

      const sp = d.speciesTabs.find(x => x.code === d.activeTab);
      const label = sp ? speciesLabel(sp) : d.activeTab;
      const c = this._counts(d, d.activeTab);
      const taskKind = d.activeTab === 'cows' ? 'cow' : d.activeTab;
      const taskHref = ['cow', 'heifer', 'calf', 'herd'].includes(taskKind) ? `#/herd/tasks/${taskKind}` : `#/tasks/${taskKind}`;
      return html`${head(t('Alertes'), t('Alertes, tâches et délais d’attente pour {s}.', { s: label }), html`${btn('task', t('Nouvelle tâche'), 'primary', 'plus')}<button class="btn" data-hb-refresh>${t('Analyser maintenant')}</button>${d.unread_heartbeat ? html`<button class="btn" data-hb-read-all>${t('Tout marquer comme lu')}</button>` : ''}<button class="btn" data-go="${taskHref}">${t('Voir les tâches')}</button>`)}
        <div class="toolbar">${tabs}</div>
        <dl class="kpi-strip four">
          <div><dt>${t('Alertes opérationnelles')}</dt><dd>${fmt.int(c.alerts)}</dd></div>
          <div><dt>${t('Tâches à faire')}</dt><dd>${fmt.int(c.open)}</dd></div>
          <div><dt>${t('En retard')}</dt><dd style="color:${c.overdue ? 'var(--red)' : 'inherit'}">${fmt.int(c.overdue)}</dd></div>
          <div><dt>${t('Délais d’attente actifs')}</dt><dd style="color:${c.withdrawals.length ? 'var(--red)' : 'inherit'}">${fmt.int(c.withdrawals.length)}</dd></div>
        </dl>
        ${d.activeTab === 'cows'
          ? groupsHtml(c.groups, t('Alertes'))
          : (c.groups.length
            ? groupsHtml(c.groups, t('Alertes'))
            : section(t('Alertes'), html`<p class="muted">${t('Aucune alerte active pour cette espèce. Les tâches et délais d’attente sont suivis ci-dessous.')}</p>`))}
        ${section(t('Tâches'), html`<p class="muted">${c.open ? t('{n} tâche(s) ouverte(s) pour cette espèce.', { n: c.open }) : t('Aucune tâche ouverte pour cette espèce.')}</p><button class="btn" data-go="${taskHref}">${t('Gérer les tâches')}</button>`)}
        ${withdrawalsHtml(c.withdrawals, t('Délais d’attente'))}
      `;
    },
    bind(root, d) {
      /* auto-refresh so new worker collections (milk…) pop in without a manual reload */
      if (P.alerts._timer) { clearInterval(P.alerts._timer); P.alerts._timer = null; }
      P.alerts._timer = setInterval(async () => {
        if (!GT.route || GT.route.name !== 'alerts') return;
        try {
          const nd = await call('alerts');
          const a = (nd && nd.notifications || []).length;
          const b = (d.notifications || []).length;
          const ua = (nd && nd.unread_notifications) || 0;
          if (a !== b || ua) GT.rerender();
        } catch { /* offline / transient — try next tick */ }
      }, 5000);
      const hb = d.heartbeat_alerts || [];
      const openMilkDetail = async (logId) => {
        try {
          let det = await call('milk_log_detail', +logId);
          if (det && det.data && !det.entries) { det = det.data; }   // unwrap envelope if any
          const entries = (det && Array.isArray(det.entries)) ? det.entries : [];
          if (entries.length) {
            let rows = '';
            entries.forEach(en => {
              const code = en && en.cow_code != null ? en.cow_code : '';
              const kg = en && en.kg != null ? en.kg : 0;
              rows += `<tr class="static"><td>${esc(code)}</td><td class="n">${fmt.num(kg, 2)}</td></tr>`;
            });
            const total = det && det.total_kg != null ? det.total_kg : entries.reduce((s, en) => s + (Number(en && en.kg) || 0), 0);
            GT.openListModal(t('Détail de la collecte — {t}', { t: t('Collecte du lait') }),
              `<div class="table-wrap"><table class="t"><thead><tr><th>${t('N° vache')}</th><th class="n">${t('Lait (kg)')}</th></tr></thead><tbody>${rows}</tbody><tfoot><tr><td><b>${t('Total')}</b></td><td class="n"><b>${fmt.num(total, 2)} L</b></td></tr></tfoot></table></div>`, true);
            return;
          }
          GT.toast((det && det.message) || t('Collecte du lait'), { type: 'info' });
        } catch (er) { GT.toast(er && er.message || String(er), { error: true }); }
      };
      root.addEventListener('click', async e => {
        const hbRefresh = e.target.closest('[data-hb-refresh]');
        if (hbRefresh) {
          if (GT.pollHeartbeat) await GT.pollHeartbeat(true);
          GT.rerender();
          return;
        }
        const hbReadAll = e.target.closest('[data-hb-read-all]');
        if (hbReadAll) {
          await call('mark_heartbeat_read', null);
          GT.loadBadge();
          GT.rerender();
          return;
        }
        const hbRead = e.target.closest('[data-hb-read]');
        if (hbRead) {
          await call('mark_heartbeat_read', +hbRead.dataset.hbRead);
          GT.loadBadge();
          GT.rerender();
          return;
        }
        const hbOpen = e.target.closest('[data-hb-open]');
        if (hbOpen) {
          const al = hb[+hbOpen.dataset.hbOpen];
          if (al && GT.openHeartbeatAlert) await GT.openHeartbeatAlert(al);
          return;
        }
        const notifRow = e.target.closest('[data-notif-id]');
        if (notifRow) {
          const logId = notifRow.dataset.notifLog;
          try { await call('mark_notifications_read'); await GT.loadBadge(); } catch (er) { /* best-effort */ }
          if (logId) { await openMilkDetail(logId); }
          GT.rerender();
          return;
        }
        const notifClear = e.target.closest('[data-notif-clear]');
        if (notifClear) {
          const ok = await GT.confirm(t('Effacer toutes les notifications ? Cette action est irréversible.'), { danger: true });
          if (!ok) { return; }
          try { await call('clear_notifications'); GT.badge = 0; GT.paintBadge(); GT.toast(t('Notifications effacées.')); GT.rerender(); }
          catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }
        const spIaOpen = e.target.closest('[data-sp-ia-open]');
        if (spIaOpen) {
          const [spKind, spId] = String(spIaOpen.dataset.spIaOpen || '').split(':');
          if (spKind && spId) {
            if (typeof GT.openInseminationsModal === 'function') {
              GT.openInseminationsModal(spKind, +spId);
            } else {
              location.hash = `#/species/${spKind}/list`;
            }
          }
          return;
        }
        const more = e.target.closest('[data-more]');
        if (!more) return;
        const [kind, arg] = more.dataset.more.split(':');
        if (kind === 'alerts-group') {
          const g = d.groups.find(x => x.type === arg);
          if (g) {
            GT.openListModal(`${t(GROUP[g.type][0])} (${g.animals.length})`,
              `<div class="tag-row">${g.animals.map(a => !a.id ? `<span class="pill">${esc(a.number)}</span>` : (COW_KINDS.includes(a.kind) ? tag({ id: a.id, kind: a.kind, number: a.number, phase: 'open' }, { size: 'sm', plain: 1 }).s : `<button type="button" class="tag sm p-open alert" style="cursor:pointer" data-sp-ia-open="${esc(a.kind)}:${esc(a.id)}">${esc(a.number)}${a.n_ia ? ` (${esc(a.n_ia)})` : ''}</button>`)).join('')}</div>`, true);
            setTimeout(() => {
              const pop = window.Swal && Swal.getPopup && Swal.getPopup();
              if (pop) pop.addEventListener('click', ev => {
                const btnEl = ev.target.closest('[data-sp-ia-open]');
                if (!btnEl) return;
                const [spKind, spId] = String(btnEl.dataset.spIaOpen || '').split(':');
                if (window.Swal && Swal.close) Swal.close();
                if (spKind && spId && typeof GT.openInseminationsModal === 'function') {
                  GT.openInseminationsModal(spKind, +spId);
                }
              });
            }, 0);
          }
        } else if (kind === 'alerts-notifs') {
          GT.openListModal(t('Liste complète — {t}', { t: t('Notifications récentes') }),
            d.notifications.map(n => html`<div class="row-line${n.is_read ? '' : ' unread'}" data-notif-id="${n.id}" data-notif-log="${n.key && String(n.key).indexOf('milk_') === 0 ? String(n.key).split('_').pop() : ''}" style="cursor:pointer"><span class="pill ${n.severity === 'critical' || n.severity === 'warning' ? 'red' : ''}">${t(n.category || '')}</span><div class="grow"><b>${n.title}${n.is_read ? '' : html` <span class="pill green">${t('Nouveau')}</span>`}</b><div class="sub">${n.message}</div></div><span class="muted">${fmt.date(String(n.created).slice(0, 10))}</span></div>`.s).join(''), true);
          /* close the list, mark read, refresh badge, and open detail if a milk log is attached */
          setTimeout(() => {
            const pop = window.Swal && Swal.getPopup && Swal.getPopup();
            if (pop) pop.addEventListener('click', async ev => {
              const r = ev.target.closest('[data-notif-id]');
              if (!r) return;
              const logId = r.dataset.notifLog;
              try { await call('mark_notifications_read'); await GT.loadBadge(); } catch (er) { /* best-effort */ }
              if (window.Swal && Swal.close) Swal.close();
              if (logId) await openMilkDetail(logId);
              GT.rerender();
            });
          }, 0);
        }
      });
    },
  };

})();
