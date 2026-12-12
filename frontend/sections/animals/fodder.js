/* Page Fourrages (planification alimentaire) — vue principale & liaisons d'événements.
 * Sous-modules : sections/animals/fodder/estimator.js & fodder/analysis_view.js. */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, P, call, head, section, panel, moreBtn, fdState, fdDir, fdNum, fdFeedName, fdUnit, fdAlertBadge, fdActBadge, fodderReportSections } = PageCommon;
  const Animals = (globalThis.FarmSections && globalThis.FarmSections.Animals) || {};
  const FE = Animals.FodderEstimator || {};
  const FA = Animals.FodderAnalysis || {};

  const { EST_STAGES, EST_R0, EST_RA, estWrite, estFromBaseline, estResolve, estRenderTab, handleEstChange } = FE;

  P.fodder = {
    title: () => t('Planification des fourrages'),
    load: () => call('fodder_state'),
    analysisView(d) {
      return FA.renderAnalysisView(d);
    },
    view(d) {
      const ui = fdState(), dir = fdDir();
      const s = d.state, r = d.results, st = s.settings, k = r.kpis;
      const feeds = s.feeds || [], alerts = r.alerts || [], dismissed = s.dismissed_alerts || [];
      const shownAlerts = alerts.slice(0, 6);
      const lim3 = (s.limits && (s.limits['3'] || s.limits[3])) || {};
      const actFeeds = feeds.filter((f, idx) => (r.feed_eval[idx] && r.feed_eval[idx].need_kg > 0) || f.actual_consumed_units > 0 || f.stock_units > 0);

      const TABS = [
        ['rations', t('1. Rations')],
        ['stock', t('2. Stock et prix')],
        ['actual', t('3. Consommation réelle')],
        ['report', t('4. Rapport')],
        ['estimate', t('5. Estimation des besoins du troupeau')],
      ];
      if (!TABS.some(([id]) => id === ui.tab)) ui.tab = 'rations';

      const numField = (key, label, val, opts) => {
        const o = opts || {};
        return html`<div class="fld"><label>${label}</label><input class="field-in" type="${o.type || 'number'}" ${o.step != null ? raw(`step="${o.step}"`) : raw('step="any"')} value="${val == null ? '' : val}" data-set="${key}" data-fid="set-${key}"></div>`;
      };

      const notifBlock = html`
        <div class="fodder-notif" dir="${dir}">
          <div class="fodder-notif-head">
            <h3>${t('Centre de notifications et alertes ({n})', { n: alerts.length })}${r.critical_alerts_count ? ` · ${t('{n} critique(s)', { n: r.critical_alerts_count })}` : ''}</h3>
            <div class="fodder-inline-bar" style="margin:0">
              ${alerts.length > 6 ? moreBtn('fodder-alerts', alerts.length, 6) : ''}
              ${dismissed.length ? html`<button type="button" class="btn small" data-fodder-act="restore-alerts">${t('Restaurer les masquées ({n})', { n: dismissed.length })}</button>` : ''}
            </div>
          </div>
          ${alerts.length
            ? html`<div class="fodder-notif-list">${shownAlerts.map(a => {
                const [bcls, blab] = fdAlertBadge(a.l);
                return html`<div class="fodder-alert">
                  <span class="badge-soft ${bcls}">${blab}</span>
                  <div class="msg">${a.t}</div>
                  <button type="button" class="dismiss" title="${t('Masquer cette alerte')}" data-fodder-dismiss="${a.k}">×</button>
                </div>`;
              })}</div>`
            : html`<p class="muted" style="margin:0">${dismissed.length ? t('Toutes les alertes sont temporairement masquées — vous pouvez les restaurer ci-dessus.') : t('Aucune alerte pour le moment — la situation est stable.')}</p>`}
        </div>
      `;

      let tabBody = '';
      if (ui.tab === 'rations') {
        const phases = (I18N.lang === 'ar' ? d.phase_labels_ar : d.phase_labels_fr) || [];
        const limFeeds = [
          [3, t('Plafond jours ensilage (0–3 mois)')],
          [8, t('Plafond jours paille/mélasse (0–3 mois)')],
          [10, t('Plafond jours luzerne (0–3 mois)')],
          [12, t('Plafond jours aliment démarrage (0–3 mois)')],
          [16, t('Plafond jours lait (0–3 mois)')],
        ];
        const phaseDayCost = phases.map((_, pIdx) => feeds.reduce((acc, f, fIdx) => acc + Number((s.rations[pIdx] && s.rations[pIdx][fIdx]) || 0) * Number(f.price_per_kg || 0), 0));

        tabBody = html`
          <div class="note" dir="${dir}">${t('Les valeurs sont en kg brut / tête / jour sur les 9 phases physiologiques (0 à 8). Modifiez n’importe quelle cellule : les besoins sont recalculés immédiatement.')}</div>
          ${section(t('Limites en jours pour la première phase (veaux 0–3 mois)'), panel('', html`
            <div class="settings-grid" dir="${dir}">
              ${limFeeds.map(([fIdx, lbl]) => {
                const curLim = lim3[String(fIdx)] != null ? lim3[String(fIdx)] : (lim3[fIdx] != null ? lim3[fIdx] : '');
                return html`<div class="fld"><label>${lbl}</label><input class="field-in" type="number" step="1" value="${curLim}" data-limit="3:${fIdx}" data-fid="lim-3-${fIdx}"></div>`;
              })}
            </div>
          `))}
          ${section(t('Grille des rations journalières par catégorie (23 aliments × 9 phases)'), html`
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>#</th><th>${t('Aliment')}</th>${phases.map((p, idx) => html`<th class="n">${idx + 1}. ${p}</th>`)}
            </tr></thead><tbody>
              ${feeds.map((f, fIdx) => html`<tr class="static">
                <td class="n muted">${fIdx + 1}</td>
                <td><b>${fdFeedName(f)}</b> <span class="muted" style="font-size:12px">(${fdUnit(f.unit)})</span></td>
                ${phases.map((_, pIdx) => {
                  const q = (s.rations[pIdx] && s.rations[pIdx][fIdx]) || 0;
                  return html`<td class="n"><input class="field-in in-sm" style="width:74px" type="number" step="0.01" value="${q}" data-ration="${pIdx}:${fIdx}" data-fid="rat-${pIdx}-${fIdx}"></td>`;
                })}
              </tr>`)}
              <tr class="static" data-no-sort style="background:var(--paper-2);font-weight:700">
                <td></td><td>${t('Coût journalier de la ration (DA/tête/jour)')}</td>
                ${phaseDayCost.map(c => html`<td class="n">${fdNum(c, 0)}</td>`)}
              </tr>
            </tbody></table></div>
          `)}
        `;
      } else if (ui.tab === 'stock') {
        const whLinks = (d.warehouse_feed_links && d.warehouse_feed_links.linked_feeds) || [];
        tabBody = html`
          ${section(t('Inventaire des prix et matière sèche des aliments ({n})', { n: feeds.length }), html`
            <div class="fodder-inline-bar" dir="${dir}" style="margin-bottom:10px">
              <span class="muted grow">${t('Le stock des aliments est géré dans l’Entrepôt central. Ajoutez un nouvel aliment dans l’entrepôt, puis liez-le ci-dessous pour suivre sa déduction spécifique aux vaches.')}</span>
              <button type="button" class="btn primary small" data-go="#/warehouse">+ ${t('Ajouter dans l’Entrepôt central')}</button>
            </div>
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>#</th><th>${t('Aliment')}</th><th>${t('Unité')}</th><th class="n">${t('kg / unité')}</th><th class="n">${t('Prix (DA/kg)')}</th><th class="n">${t('Matière sèche (%)')}</th>
            </tr></thead><tbody>
              ${feeds.map(f => html`<tr class="static">
                  <td class="n muted">${f.idx + 1}</td>
                  <td><b>${fdFeedName(f)}</b></td>
                  <td><input class="field-in in-sm" style="width:76px" type="text" value="${fdUnit(f.unit)}" data-feed="${f.idx}:unit" data-fid="fd-${f.idx}-u"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.1" value="${f.kg_per_unit}" data-feed="${f.idx}:kg_per_unit" data-fid="fd-${f.idx}-kgu"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.price_per_kg}" data-feed="${f.idx}:price_per_kg" data-fid="fd-${f.idx}-pr"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.dry_matter_pct}" data-feed="${f.idx}:dry_matter_pct" data-fid="fd-${f.idx}-dm"></td>
                </tr>`)}
            </tbody></table></div>
          `)}
          ${section(t('Aliments de l’Entrepôt central liés aux Vaches'), html`
            <div class="fodder-inline-bar" dir="${dir}" style="margin-bottom:10px">
              <span class="muted grow">${t('Liez des aliments ou récoltes depuis l’Entrepôt central pour suivre et déduire le stock spécifique aux vaches.')}</span>
              <button type="button" class="btn primary small" data-cow-link-wh>+ ${t('Lier un aliment de l’entrepôt')}</button>
            </div>
            <div class="table-wrap" dir="${dir}"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th><th>${t('Catégorie')}</th><th class="n">${t('Stock disponible')}</th><th class="n">${t('Seuil min')}</th><th class="n">${t('Coût unit. (DA)')}</th><th>${t('Emplacement')}</th><th></th>
            </tr></thead><tbody>
              ${whLinks.length ? whLinks.map(lf => html`<tr class="static">
                <td><b>${lf.display_name || lf.name}</b>${lf.batch_id ? html` <small class="muted">(${lf.batch_id})</small>` : ''}${lf.is_low ? html` <span class="pill red">${t('Stock bas')}</span>` : ''}</td>
                <td>${t(lf.category)}</td>
                <td class="n"><b>${fdNum(lf.quantity, 1)}</b> ${lf.unit || 'kg'}</td>
                <td class="n">${fdNum(lf.min_stock_threshold || 0, 1)}</td>
                <td class="n">${fdNum(lf.unit_cost || 0, 2)}</td>
                <td>${lf.location || '—'}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small primary" data-cow-feed-use="${lf.warehouse_item_id}">${t('Distribuer')}</button>
                  <button type="button" class="btn small ghost" data-cow-feed-unlink="${lf.link_id}">${t('Délier')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="7"><div class="empty-state">${t('Aucun aliment lié pour cette espèce')}</div></td></tr>`}
            </tbody></table></div>
          `)}
        `;
      } else if (ui.tab === 'actual') {
        const act = r.actual || { days: 0, rows: [] };
        tabBody = html`
          ${section(t('Période réelle et production laitière réelle'), panel('', html`
            <div class="settings-grid" dir="${dir}">
              ${numField('actual_period_start', t('Début de la période réelle'), st.actual_period_start, { type: 'date', step: null })}
              ${numField('actual_period_end', t('Fin de la période réelle'), st.actual_period_end, { type: 'date', step: null })}
              ${numField('milk_actual_period_l', t('Production laitière réelle sur la période (L)'), st.milk_actual_period_l, { step: '10' })}
              <div class="fld"><label>${t('Durée calculée de la période')}</label><div class="field-in" style="display:flex;align-items:center;font-weight:700">${act.days || 0} ${t('jours')}</div></div>
            </div>
          `))}

          ${section(t('Consommation réelle enregistrée vs théorique sur la période'), html`
            <div class="table-wrap" dir="${dir}" style="margin-bottom:18px"><table class="t"><thead><tr>
              <th>${t('Aliment')}</th><th>${t('Unité')}</th><th class="n">${t('Quantité réelle consommée (unités)')}</th><th class="n">${t('Réel (kg)')}</th><th class="n">${t('Théorique (kg)')}</th><th class="n">${t('Écart (kg)')}</th><th class="n">${t('Écart %')}</th><th>${t('Statut')}</th><th class="n">${t('Projection annuelle réelle (kg)')}</th><th class="n">${t('Projection annuelle théorique (kg)')}</th>
            </tr></thead><tbody>
              ${act.rows && act.rows.length ? act.rows.map(row => {
                const f = feeds[row.i] || {};
                const [acls, alab] = fdActBadge(row.status);
                return html`<tr class="static">
                  <td><b>${row.name}</b></td>
                  <td>${fdUnit(f.unit)}</td>
                  <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.actual_consumed_units || 0}" data-feed="${row.i}:actual_consumed_units" data-fid="act-${row.i}"></td>
                  <td class="n">${fdNum(row.ac)}</td>
                  <td class="n">${fdNum(row.th)}</td>
                  <td class="n" style="color:${row.bad ? 'var(--red)' : 'inherit'}">${row.dv > 0 ? '+' : ''}${fdNum(row.dv)}</td>
                  <td class="n">${row.p == null ? '—' : (row.p > 0 ? '+' : '') + row.p.toFixed(1) + '%'}</td>
                  <td><span class="badge-soft ${acls}">${alab}</span></td>
                  <td class="n">${fdNum(row.annual_actual)}</td>
                  <td class="n">${fdNum(row.annual_theoretical)}</td>
                </tr>`;
              }) : actFeeds.map(f => html`<tr class="static">
                <td><b>${fdFeedName(f)}</b></td><td>${fdUnit(f.unit)}</td>
                <td class="n"><input class="field-in in-sm" type="number" step="0.5" value="${f.actual_consumed_units || 0}" data-feed="${f.idx}:actual_consumed_units" data-fid="act-${f.idx}"></td>
                <td class="n">${fdNum(Number(f.actual_consumed_units || 0) * Number(f.kg_per_unit || 1))}</td>
                <td colspan="6" class="muted">${t('Définissez le début et la fin de la période réelle ci-dessus pour calculer les écarts.')}</td>
              </tr>`)}
            </tbody></table></div>
          `)}
        `;
      } else if (ui.tab === 'report') {
        const rep = fodderReportSections(d);
        tabBody = html`
          <div class="toolbar" dir="${dir}">
            <button type="button" class="btn primary" data-fodder-act="print-report">${t('Imprimer / PDF')}</button>
            <button type="button" class="btn dark" data-fodder-act="copy-report">${t('Copie texte')}</button>
          </div>
          ${raw(rep.html)}
        `;
      } else if (ui.tab === 'estimate') {
        tabBody = estRenderTab(d.estimate, ui);
      }

      return html`
        ${head(t('Planification des fourrages'), ui.tab === 'estimate'
          ? `${t('Estimateur lié à la base')} · ${t('lecture seule')}`
          : `${t('Référence')} ${k.ref_date} → ${k.end_date} · ${k.horizon_days} ${t('jours')}`, html`
          <button type="button" class="btn primary" data-go="#/ration">${t('Optimiser la ration')}</button>
          <button type="button" class="btn" data-fodder-act="seed-herd">${t('Importer du troupeau réel')}</button>
          <button type="button" class="btn" data-fodder-act="seed-demo">${t('Données de démonstration')}</button>
          <button type="button" class="btn ghost" data-fodder-act="reset-defaults">${t('Valeurs par défaut')}</button>
        `)}
        ${globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar ? globalThis.FarmLegoBlocks.renderCowsSectionBar('nutrition') : ''}
        ${ui.tab === 'estimate' ? '' : notifBlock}
        ${ui.tab === 'estimate' ? '' : html`
          <dl class="kpi-strip" dir="${dir}" style="margin-bottom:20px">
            <div><dt>${t('Effectif aujourd’hui')}</dt><dd>${fdNum(k.heads_today, 1)}<small>${t('têtes')}</small></dd></div>
            <div><dt>${t('Coût alimentaire sur l’horizon')}</dt><dd>${fdNum(k.total_cost)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Aliments en déficit')}</dt><dd style="color:${k.deficit_count > 0 ? 'var(--red)' : 'var(--green)'}">${fdNum(k.deficit_count)}</dd></div>
            <div><dt>${t('Coût d’achat requis')}</dt><dd>${fdNum(k.buy_cost)}<small>${t('DA')}</small></dd></div>
          </dl>
        `}
        ${ui.tab === 'estimate' ? '' : html`
          <div class="fodder-inline-bar" dir="${dir}">
            <span class="muted grow">${t('Les parcelles fourragères et l’autonomie en matière sèche sont désormais dans Cultures fourragères. Les récoltes qui y sont exportées alimentent l’Entrepôt central et le stock pris en compte dans cette planification.')}</span>
            <button type="button" class="btn primary small" data-go="#/forage">${t('Ouvrir les cultures fourragères')}</button>
          </div>
          <div class="note" dir="${dir}">
            <span class="grow">${t('Les résultats et l’analyse financière (coûts, ventes et marges) ont été déplacés vers Coûts de production → Animaux → Vaches.')}</span>
            <button type="button" class="btn small" data-go="#/costs/cows">${t('Ouvrir l’analyse des coûts')}</button>
          </div>
        `}
        <div class="tabs" dir="${dir}" style="margin-bottom:18px" role="tablist">
          ${TABS.map(([id, lbl]) => html`<button type="button" role="tab" aria-selected="${ui.tab === id ? 'true' : 'false'}" data-fodder-tab="${id}">${lbl}</button>`)}
        </div>
        ${tabBody}
      `;
    },
    bind(root, d) {
      const ui = fdState();
      const estModel = () => (d.estimate ? estResolve(d.estimate, ui) : null);
      const estRefresh = async focusId => {
        GT.saveIndicator('saving');
        try {
          await GT.rerender();
          if (focusId) {
            const el = document.querySelector(`[data-fid="${focusId}"]`);
            if (el) el.focus();
          }
          GT.saveIndicator('saved');
        } catch (error) {
          GT.saveIndicator('error');
          GT.error((error && error.message) || t('Erreur lors de l’opération'));
        }
      };
      const applyResult = async promise => {
        const active = document.activeElement && document.activeElement.getAttribute('data-fid');
        GT.saveIndicator('saving');
        try {
          GT.data = await promise;
          await GT.rerender();
          if (active) {
            const el = document.querySelector(`[data-fid="${active}"]`);
            if (el) el.focus();
          }
          GT.saveIndicator('saved');
        } catch (er) {
          GT.saveIndicator('error');
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
        }
      };

      root.addEventListener('change', e => {
        const el = e.target;
        if (el.matches && el.matches('[data-est-cfg], [data-est-herd], [data-est-ration], [data-est-price], [data-est-kg]')) {
          if (handleEstChange(el, estModel())) estRefresh(el.dataset.fid);
          return;
        }
        if (el.dataset.set) {
          const k = el.dataset.set;
          const v = el.type === 'number' ? Number(el.value || 0) : el.value;
          applyResult(call('fodder_save_settings', { [k]: v }));
          return;
        }
        if (el.dataset.ration) {
          const [pIdx, fIdx] = el.dataset.ration.split(':').map(Number);
          applyResult(call('fodder_save_ration', pIdx, fIdx, Number(el.value || 0), null, false));
          return;
        }
        if (el.dataset.limit) {
          const [pIdx, fIdx] = el.dataset.limit.split(':').map(Number);
          const q = (d.state.rations[pIdx] && d.state.rations[pIdx][fIdx]) || 0;
          const lim = el.value === '' ? null : Number(el.value);
          applyResult(call('fodder_save_ration', pIdx, fIdx, q, lim, true));
          return;
        }
        if (el.dataset.feed) {
          const [idx, field] = el.dataset.feed.split(':');
          const row = Object.assign({}, (d.state.feeds || [])[Number(idx)]);
          row[field] = field === 'unit' ? el.value : Number(el.value || 0);
          applyResult(call('fodder_save_feed', row));
          return;
        }
      });

      root.addEventListener('click', async e => {
        const tabBtn = e.target.closest('[data-fodder-tab]');
        if (tabBtn) {
          ui.tab = tabBtn.dataset.fodderTab;
          GT.rerender();
          return;
        }
        const estTabBtn = e.target.closest('[data-est-tab]');
        if (estTabBtn) {
          ui.estTab = estTabBtn.dataset.estTab;
          GT.rerender();
          return;
        }
        const estDaysBtn = e.target.closest('[data-est-days]');
        if (estDaysBtn) {
          const model = estModel();
          if (model) {
            model.cfg.days = Number(estDaysBtn.dataset.estDays);
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estAddBtn = e.target.closest('[data-est-add]');
        if (estAddBtn) {
          const model = estModel();
          if (model) {
            model.herd.unshift({ id: '', t: estAddBtn.dataset.estAdd, b: '', d: GT.today(), n: '', m: '', kind: 'local' });
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estDelBtn = e.target.closest('[data-est-del]');
        if (estDelBtn) {
          const model = estModel();
          if (model) {
            model.herd.splice(Number(estDelBtn.dataset.estDel), 1);
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estPresetBtn = e.target.closest('[data-est-preset]');
        if (estPresetBtn) {
          const model = estModel();
          if (model) {
            const kind = estPresetBtn.dataset.estPreset;
            const source = kind === 'actual' ? EST_RA : kind === 'excel' ? EST_R0 : ((d.estimate && d.estimate.rations) || {});
            model.rations = {};
            EST_STAGES.forEach(([stage]) => { model.rations[stage] = Object.assign({}, source[stage] || {}); });
            model.dirty = true;
            estWrite(model);
            await estRefresh(null);
          }
          return;
        }
        const estSyncBtn = e.target.closest('[data-est-sync]');
        if (estSyncBtn) {
          if (!d.estimate) return;
          const model = estModel();
          if (model && model.dirty) {
            const ok = await GT.confirm(t('Remplacer les modifications locales par les données de la base ?'), { ok: t('Synchroniser') });
            if (!ok) return;
          }
          const fresh = estFromBaseline(d.estimate);
          ui.estModel = fresh;
          ui.estBaseSig = d.estimate.signature;
          estWrite(fresh);
          await estRefresh(null);
          GT.toast(t('Estimateur synchronisé avec la base.'));
          return;
        }
        const disBtn = e.target.closest('[data-fodder-dismiss]');
        if (disBtn) {
          await applyResult(call('fodder_dismiss_alert', disBtn.dataset.fodderDismiss));
          return;
        }
        const more = e.target.closest('[data-more="fodder-alerts"]');
        if (more) {
          const alerts = (d.results && d.results.alerts) || [];
          const listHtml = `<div class="fodder-notif-list" dir="${fdDir()}">${alerts.map(a => {
            const [bcls, blab] = fdAlertBadge(a.l);
            return `<div class="fodder-alert"><span class="badge-soft ${bcls}">${esc(blab)}</span><div class="msg">${esc(a.t)}</div></div>`;
          }).join('')}</div>`;
          GT.openListModal(t('Centre d’alertes ({n})', { n: alerts.length }), listHtml, true);
          return;
        }
        const cowLinkBtn = e.target.closest('[data-cow-link-wh]');
        if (cowLinkBtn) {
          const avail = (d.warehouse_feed_links && d.warehouse_feed_links.available_warehouse_feeds) || [];
          if (!avail.length) {
            GT.alert(t('Aucun aliment disponible'), t('Tous les aliments disponibles de l’entrepôt sont déjà liés, ou ajoutez d’abord un aliment dans Entrepôt & Stocks.'), 'info');
            return;
          }
          GT.form({
            title: t('Lier un aliment de l’entrepôt'),
            values: { warehouse_item_id: avail[0].id, custom_name: '', ration_share_note: '' },
            fields: [
              {
                name: 'warehouse_item_id',
                type: 'choice',
                label: t('Aliment de l’entrepôt central'),
                required: true,
                choices: avail.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit || 'kg'})` })),
              },
              { name: 'custom_name', label: t('Libellé local pour cette espèce (optionnel)') },
              { name: 'ration_share_note', label: t('Note ration / dosage (optionnel)') },
            ],
            onSubmit: v => call('link_species_feed', 'cows', Number(v.warehouse_item_id), v.custom_name || '', v.ration_share_note || ''),
            done: t('Aliment lié à cette espèce.'),
          });
          return;
        }
        const cowUseBtn = e.target.closest('[data-cow-feed-use]');
        if (cowUseBtn) {
          const whId = Number(cowUseBtn.dataset.cowFeedUse);
          const linkedList = (d.warehouse_feed_links && d.warehouse_feed_links.linked_feeds) || [];
          const chosen = linkedList.find(x => Number(x.warehouse_item_id) === whId);
          GT.form({
            title: t('Nouvelle distribution alimentaire'),
            values: {
              log_date: GT.today(),
              quantity: '',
              unit: (chosen && chosen.unit) || 'kg',
              notes: '',
            },
            fields: [
              { name: 'log_date', type: 'date', label: t('Date'), required: true },
              { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité') + (chosen ? ` (${chosen.display_name || chosen.name})` : ''), required: true },
              { name: 'unit', label: t('Unité') },
              { name: 'notes', type: 'textarea', label: t('Notes') },
            ],
            onSubmit: v => call('save_species_nutrition', {
              animal_type_code: 'cows',
              log_date: v.log_date || GT.today(),
              warehouse_item_id: whId,
              quantity: Number(v.quantity || 0),
              unit: v.unit || 'kg',
              deduct_stock: true,
              notes: v.notes || '',
            }),
            done: t('Distribution enregistrée.'),
          });
          return;
        }
        const cowUnlinkBtn = e.target.closest('[data-cow-feed-unlink]');
        if (cowUnlinkBtn) {
          const linkId = Number(cowUnlinkBtn.dataset.cowFeedUnlink);
          const ok = await GT.confirm(t('Délier cet aliment de cette espèce ? (Le stock central reste intact)'), { ok: t('Délier') });
          if (!ok) return;
          await applyResult(call('unlink_species_feed', 'cows', linkId).then(() => call('fodder_state')));
          GT.toast(t('Aliment délié.'));
          return;
        }
        const actBtn = e.target.closest('[data-fodder-act]');
        if (!actBtn) return;
        const act = actBtn.dataset.fodderAct;
        if (act === 'seed-herd') {
          await applyResult(call('fodder_seed_from_herd'));
          GT.toast(t('Importé depuis le troupeau réel.'));
        } else if (act === 'seed-demo') {
          await applyResult(call('fodder_seed_demo'));
          GT.toast(t('Données de démonstration chargées.'));
        } else if (act === 'reset-defaults') {
          const ok = await GT.confirm(t('Réinitialiser tous les paramètres, rations et stocks fourragers aux valeurs par défaut ?'), { danger: true, ok: t('Réinitialiser') });
          if (!ok) return;
          await applyResult(call('fodder_reset_defaults'));
          GT.toast(t('Réinitialisé aux valeurs par défaut.'));
        } else if (act === 'restore-alerts') {
          await applyResult(call('fodder_restore_alerts'));
          GT.toast(t('Toutes les alertes restaurées.'));
        } else if (act === 'print-report') {
          const rep = fodderReportSections(d);
          const k = (d.results && d.results.kpis) || {};
          const sub = `${t('Date de référence :')} ${k.ref_date || ''} · ${t('Horizon de prévision :')} ${fdNum(k.horizon_days)} ${t('jours')} (${t('au')} ${k.end_date || ''})`;
          const bodyHtml = String(rep.html || '').replace(/<h2>[\s\S]*?<\/h2>\s*<p class="muted">[\s\S]*?<\/p>/i, '');
          GT.printDoc(t('Rapport complet de planification des fourrages et du troupeau'), sub, bodyHtml, true);
        } else if (act === 'copy-report') {
          const rep = fodderReportSections(d);
          try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
              await navigator.clipboard.writeText(rep.text);
            } else {
              const ta = document.createElement('textarea');
              ta.value = rep.text; ta.style.position = 'fixed'; ta.style.opacity = '0';
              document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
            }
            GT.toast(t('Copié dans le presse-papiers.'));
          } catch (er) { GT.toast(er.message || t('Impossible de copier'), { error: true }); }
        }
      });
    },
  };

})();
