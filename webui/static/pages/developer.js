/* Page Développeur (dernier fichier chargé : GT.start()) — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, t, $, $$, icon, P, call, sub, head, btn, panel, devState, renderDevSandbox, renderKnowledgeTab, renderInterventionsTab, renderHeartbeatTab } = PageCommon;

  P.developer = {
    title: () => t('Studio Développeur'),
    async load() {
      const status = await call('dev_status');
      let studio = null;
      if (status && status.unlocked) {
        studio = await call('dev_studio_state');
      }
      return { status, studio };
    },
    view(d) {
      const st = devState();
      if (!d.status || !d.status.unlocked) {
        return html`
          ${head(t('Studio Développeur'), t('Accès protégé pour gérer la base scientifique FR/AR, les règles proactives et le routeur sémantique.'))}
          <div class="panel gt-dev-pin-box">
            <div class="panel-head"><h2>${t('Déverrouiller le Mode Développeur')}</h2></div>
            <div class="panel-body">
              <form id="dev-pin-form" class="stack">
                <div class="fld">
                  <label for="dev-pin-input">${t('Code PIN développeur')}</label>
                  <input id="dev-pin-input" class="field-in" type="password" inputmode="numeric" autocomplete="off" placeholder="••••">
                </div>
                <label class="switch-line"><input id="dev-pin-persist" type="checkbox" checked><span>${t('Mémoriser le déverrouillage sur cette base')}</span></label>
                <div class="form-foot"><button type="submit" class="btn primary">${t('Déverrouiller')}</button></div>
              </form>
            </div>
          </div>`;
      }
      const studio = d.studio || {};
      const val = st.lastValidation || studio.validation || { valid: true, errors: [], warnings: [] };
      const bres = st.lastBuildRes;
      const cardsCount = (studio.knowledge_cards || []).length;
      const intentsCount = (studio.intent_entries || []).length;
      const intvCount = ((studio.intervention_rules || {}).rules || []).length;
      const hbCount = ((studio.heartbeat_rules || {}).rules || []).length;

      let tabView;
      if (st.tab === 'interventions') tabView = renderInterventionsTab(st, studio);
      else if (st.tab === 'heartbeat') tabView = renderHeartbeatTab(st, studio);
      else tabView = renderKnowledgeTab(st, studio);

      return html`
        ${head(t('Studio Développeur'), t('Édition bilingue FR/AR, règles proactives Heartbeat, simulateur en direct et compilation JEVBIN01.'), html`
          <button type="button" class="btn" data-dev-lock>${t('Verrouiller')}</button>
        `)}
        <div class="gt-dev-bar">
          <div class="gt-dev-bar-info">
            <span class="pill ${val.valid ? 'green' : 'red'}">${val.valid ? t('Schéma valide') : t('Erreurs : {n}', { n: (val.errors || []).length })}</span>
            <span class="pill">${cardsCount} ${t('fiches')}</span>
            <span class="pill">${intentsCount} ${t('intentions')}</span>
            <span class="pill">${intvCount} ${t('interventions')}</span>
            <span class="pill">${hbCount} ${t('déclencheurs')}</span>
            ${bres && bres.build ? html`<span class="pill ${bres.ok ? 'green' : 'red'}">${bres.ok ? t('assistant.bin chiffré OK') : t('Échec build')} · ${String(bres.build.bundle_sha256 || bres.build.sha256 || '').slice(0, 10)}</span>` : ''}
          </div>
          <div class="gt-dev-bar-acts">
            <button type="button" class="btn small" data-dev-validate>${t('Valider le dataset')}</button>
            <button type="button" class="btn small primary" data-dev-build>${t('Compiler & Recharger assistant.bin')}</button>
            ${bres && bres.log ? html`<button type="button" class="btn small" data-dev-toggle-log>${t('Journal build')}</button>` : ''}
          </div>
        </div>
        ${val.errors && val.errors.length ? html`<div class="alert-band" role="alert">${icon('warn')}<div><b>${t('Erreurs de validation')}</b><div>${val.errors.map(er => html`<div>${er}</div>`)}</div></div></div>` : ''}
        ${st.showLog && bres && bres.log ? html`<pre class="gt-dev-log">${bres.log}</pre>` : ''}
        <div class="tabs" role="tablist" style="margin-bottom:14px">
          <button type="button" role="tab" aria-selected="${st.tab === 'knowledge' ? 'true' : 'false'}" data-dev-tab="knowledge">${t('Connaissances & FAQ')}</button>
          <button type="button" role="tab" aria-selected="${st.tab === 'interventions' ? 'true' : 'false'}" data-dev-tab="interventions">${t('Interventions UI')}</button>
          <button type="button" role="tab" aria-selected="${st.tab === 'heartbeat' ? 'true' : 'false'}" data-dev-tab="heartbeat">${t('Déclencheurs Heartbeat')}</button>
        </div>
        <div class="gt-dev-grid">
          <div>${tabView}</div>
          <div>${renderDevSandbox(st, studio)}</div>
        </div>`;
    },
    bind(root, d) {
      const st = devState();
      const pinForm = $('#dev-pin-form', root);
      if (pinForm) {
        pinForm.onsubmit = async ev => {
          ev.preventDefault();
          const pin = ($('#dev-pin-input', root) || {}).value || '';
          const persist = !!($('#dev-pin-persist', root) || {}).checked;
          try {
            await call('dev_unlock', pin, persist);
            GT.meta = await call('meta');
            GT.buildNav();
            GT.toast(t('Mode Développeur déverrouillé.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
        };
        return;
      }

      const studio = d.studio || {};
      const readSimMetrics = () => {
        $$('[data-sim-m]', root).forEach(el => {
          st.simMetrics[el.dataset.simM] = Number(el.value || 0);
        });
        const lEl = $('#dev-sim-lang', root); if (lEl) st.simLang = lEl.value;
        const tEl = $('#dev-sim-tp', root); if (tEl) st.simTrigger = tEl.value;
      };

      root.addEventListener('click', async e => {
        if (e.target.closest('[data-dev-lock]')) {
          await call('dev_lock');
          GT.meta = await call('meta');
          GT.buildNav();
          GT.toast(t('Mode Développeur verrouillé.'));
          GT.rerender();
          return;
        }
        const tabBtn = e.target.closest('[data-dev-tab]');
        if (tabBtn) { st.tab = tabBtn.dataset.devTab; GT.rerender(); return; }
        const subBtn = e.target.closest('[data-dev-sub]');
        if (subBtn) { st.subMode = subBtn.dataset.devSub; GT.rerender(); return; }
        if (e.target.closest('[data-dev-new-card]')) { st.selectedCardId = '__new__'; GT.rerender(); return; }
        const pickCard = e.target.closest('[data-dev-pick-card]');
        if (pickCard) { st.selectedCardId = pickCard.dataset.devPickCard; GT.rerender(); return; }
        if (e.target.closest('[data-dev-new-intent]')) { st.selectedIntentId = '__new__'; GT.rerender(); return; }
        const pickIntent = e.target.closest('[data-dev-pick-intent]');
        if (pickIntent) { st.selectedIntentId = pickIntent.dataset.devPickIntent; GT.rerender(); return; }
        if (e.target.closest('[data-dev-new-intv]')) { st.selectedIntvId = '__new__'; GT.rerender(); return; }
        const pickIntv = e.target.closest('[data-dev-pick-intv]');
        if (pickIntv) { st.selectedIntvId = pickIntv.dataset.devPickIntv; GT.rerender(); return; }
        if (e.target.closest('[data-dev-new-hb]')) { st.selectedHbId = '__new__'; GT.rerender(); return; }
        const pickHb = e.target.closest('[data-dev-pick-hb]');
        if (pickHb) { st.selectedHbId = pickHb.dataset.devPickHb; GT.rerender(); return; }

        if (e.target.closest('[data-dev-toggle-log]')) { st.showLog = !st.showLog; GT.rerender(); return; }

        if (e.target.closest('[data-dev-validate]')) {
          try {
            const v = await call('dev_validate_dataset');
            st.lastValidation = v;
            GT.toast(v.valid ? t('Validation réussie.') : t('Erreurs détectées.'), { error: !v.valid });
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const buildBtn = e.target.closest('[data-dev-build]');
        if (buildBtn) {
          await GT.withSaving(buildBtn, async () => {
            const res = await call('dev_build_and_reload');
            st.lastBuildRes = res;
            st.lastValidation = res.validation || st.lastValidation;
            st.showLog = true;
            GT.toast(res.ok ? t('assistant.bin compilé et rechargé.') : t('Compilation incomplète.'), { error: !res.ok });
            GT.rerender();
          }, { label: t('Compilation…'), savedLabel: t('Rechargé') });
          return;
        }

        const sugBtn = e.target.closest('[data-dev-suggest]');
        if (sugBtn) {
          const kind = sugBtn.dataset.devSuggest;
          const tFr = ($('#dc-fr-title', root) || $('#di-id', root) || {}).value || '';
          const tAr = ($('#dc-ar-title', root) || {}).value || '';
          const kws = (($('#dc-fr-kw', root) || {}).value || '').split(',').concat((($('#dc-ar-kw', root) || {}).value || '').split(','));
          try {
            const sug = await call('dev_suggest_phrases', tFr, tAr, kws, kind);
            const targetFr = $(kind === 'card' ? '#dc-fr-train' : '#di-tr-fr', root);
            const targetAr = $(kind === 'card' ? '#dc-ar-train' : '#di-tr-ar', root);
            if (targetFr && sug.fr) targetFr.value = (targetFr.value ? targetFr.value.trim() + '\n' : '') + sug.fr.join('\n');
            if (targetAr && sug.ar) targetAr.value = (targetAr.value ? targetAr.value.trim() + '\n' : '') + sug.ar.join('\n');
            GT.toast(t('Variantes suggérées ajoutées.'));
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-save-card]')) {
          const splitLines = el => (el && el.value ? el.value.split('\n').map(x => x.trim()).filter(Boolean) : []);
          const payload = {
            entry_type: 'knowledge_card',
            card_id: ($('#dc-id', root) || {}).value || '',
            category: ($('#dc-cat', root) || {}).value || 'cattle_management',
            topic_id: ($('#dc-topic', root) || {}).value || '',
            locales: {
              french: {
                title: ($('#dc-fr-title', root) || {}).value || '',
                keywords: ($('#dc-fr-kw', root) || {}).value || '',
                scientific_principle: ($('#dc-fr-sci', root) || {}).value || '',
                practical_advice: ($('#dc-fr-adv', root) || {}).value || '',
                algeria_context: ($('#dc-fr-dz', root) || {}).value || '',
                source_reference: ($('#dc-fr-src', root) || {}).value || '',
              },
              arabic: {
                title: ($('#dc-ar-title', root) || {}).value || '',
                keywords: ($('#dc-ar-kw', root) || {}).value || '',
                scientific_principle: ($('#dc-ar-sci', root) || {}).value || '',
                practical_advice: ($('#dc-ar-adv', root) || {}).value || '',
                algeria_context: ($('#dc-ar-dz', root) || {}).value || '',
                source_reference: ($('#dc-ar-src', root) || {}).value || '',
              },
              english: {
                title: ($('#dc-en-title', root) || {}).value || '',
                keywords: ($('#dc-en-kw', root) || {}).value || '',
                scientific_principle: ($('#dc-en-sci', root) || {}).value || '',
                practical_advice: ($('#dc-en-adv', root) || {}).value || '',
              },
            },
            training: {
              french: splitLines($('#dc-fr-train', root)),
              arabic: splitLines($('#dc-ar-train', root)),
            },
          };
          try {
            const res = await call('dev_save_knowledge_entry', payload);
            st.selectedCardId = payload.card_id;
            st.lastValidation = res.validation;
            GT.toast(t('Fiche scientifique enregistrée.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const delCard = e.target.closest('[data-dev-del-card]');
        if (delCard) {
          const cid = delCard.dataset.devDelCard;
          if (!await GT.confirm(t('Supprimer la fiche {id} ?', { id: cid }), { danger: true, ok: t('Supprimer') })) return;
          try {
            const res = await call('dev_delete_knowledge_entry', 'knowledge_card', cid, '');
            st.selectedCardId = null;
            st.lastValidation = res.validation;
            GT.toast(t('Fiche supprimée.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-save-intent]')) {
          const splitLines = el => (el && el.value ? el.value.split('\n').map(x => x.trim()).filter(Boolean) : []);
          const parseResp = (txt, itype, nav) => {
            const s = String(txt || '').trim();
            if (!s) return {};
            try {
              const obj = JSON.parse(s);
              if (obj && typeof obj === 'object') {
                if (itype === 'manual_guide' && !obj.card && (obj.title || obj.summary)) return { card: obj };
                return obj;
              }
            } catch (err) { /* texte brut */ }
            if (itype === 'manual_guide') {
              return { card: { badge: 'Manuel utilisateur', title: s.split('\n')[0], summary: s, steps: [], nav_target: nav || '#/dashboard' } };
            }
            return { templates: { ok: s } };
          };
          const itype = ($('#di-type', root) || {}).value || 'action';
          const nav = ($('#di-nav', root) || {}).value || '#/dashboard';
          const payload = {
            entry_type: itype === 'manual_guide' ? 'manual_guide' : 'action',
            intent_type: itype,
            intent_id: ($('#di-id', root) || {}).value || '',
            group: ($('#di-group', root) || {}).value || '',
            action_id: ($('#di-action', root) || {}).value || '',
            nav_target: nav,
            tool_file: ($('#di-file', root) || {}).value || (itype === 'manual_guide' ? 'manual_guides.json' : 'custom_intents.json'),
            training: {
              french: splitLines($('#di-tr-fr', root)),
              arabic: splitLines($('#di-tr-ar', root)),
            },
            responds: {
              french: parseResp(($('#di-rp-fr', root) || {}).value, itype, nav),
              arabic: parseResp(($('#di-rp-ar', root) || {}).value, itype, nav),
            },
          };
          try {
            const res = await call('dev_save_knowledge_entry', payload);
            st.selectedIntentId = payload.intent_id;
            st.lastValidation = res.validation;
            GT.toast(t('Intention enregistrée.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const delIntent = e.target.closest('[data-dev-del-intent]');
        if (delIntent) {
          const iid = delIntent.dataset.devDelIntent;
          if (!await GT.confirm(t('Supprimer l’intention {id} ?', { id: iid }), { danger: true, ok: t('Supprimer') })) return;
          try {
            const res = await call('dev_delete_knowledge_entry', 'action', iid, '');
            st.selectedIntentId = null;
            st.lastValidation = res.validation;
            GT.toast(t('Intention supprimée.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-add-syn]')) {
          const k = (($('#ds-k', root) || {}).value || '').trim();
          const v = (($('#ds-v', root) || {}).value || '').trim();
          if (!k || !v) { GT.toast(t('Renseignez la source et la cible.'), { error: true }); return; }
          try {
            await call('dev_save_knowledge_entry', { entry_type: 'synonyms', synonyms: { [k]: v } });
            GT.toast(t('Synonyme ajouté.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const delSyn = e.target.closest('[data-dev-del-syn]');
        if (delSyn) {
          try {
            await call('dev_save_knowledge_entry', { entry_type: 'synonyms', synonyms: { [delSyn.dataset.devDelSyn]: '' } });
            GT.toast(t('Synonyme supprimé.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-save-intv]')) {
          const rule = {
            id: ($('#dv-id', root) || {}).value || '',
            enabled: !!($('#dv-en', root) || {}).checked,
            trigger_point: ($('#dv-tp', root) || {}).value || 'milk_save',
            mode: ($('#dv-mode', root) || {}).value || 'inline_banner',
            severity: ($('#dv-sev', root) || {}).value || 'warning',
            condition: {
              metric: ($('#dv-met', root) || {}).value || '',
              op: ($('#dv-op', root) || {}).value || '>',
              value: Number(($('#dv-val', root) || {}).value || 0),
            },
            prompt_fr: ($('#dv-pfr', root) || {}).value || '',
            prompt_ar: ($('#dv-par', root) || {}).value || '',
            ask_query_fr: ($('#dv-qfr', root) || {}).value || '',
            ask_query_ar: ($('#dv-qar', root) || {}).value || '',
            navigate_to: ($('#dv-nav', root) || {}).value || '',
            action_id: ($('#dv-act', root) || {}).value || '',
          };
          try {
            const res = await call('dev_save_intervention_rule', rule);
            st.selectedIntvId = rule.id;
            st.lastValidation = res.validation;
            GT.toast(t('Règle d’intervention enregistrée.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const delIntv = e.target.closest('[data-dev-del-intv]');
        if (delIntv) {
          const rid = delIntv.dataset.devDelIntv;
          if (!await GT.confirm(t('Supprimer la règle {id} ?', { id: rid }), { danger: true, ok: t('Supprimer') })) return;
          try {
            await call('dev_delete_intervention_rule', rid);
            st.selectedIntvId = null;
            GT.toast(t('Règle supprimée.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-save-hb]')) {
          const rule = {
            id: ($('#dh-id', root) || {}).value || '',
            enabled: !!($('#dh-en', root) || {}).checked,
            metric: ($('#dh-met', root) || {}).value || '',
            op: ($('#dh-op', root) || {}).value || '>',
            threshold: Number(($('#dh-thr', root) || {}).value || 0),
            severity: ($('#dh-sev', root) || {}).value || 'warning',
            scope: ($('#dh-scope', root) || {}).value || 'herd',
            cooldown_hours: Number(($('#dh-cool', root) || {}).value || 24),
            intent_id: ($('#dh-int', root) || {}).value || '',
            title_fr: ($('#dh-tfr', root) || {}).value || '',
            title_ar: ($('#dh-tar', root) || {}).value || '',
            body_fr: ($('#dh-bfr', root) || {}).value || '',
            body_ar: ($('#dh-bar', root) || {}).value || '',
            ask_query_fr: ($('#dh-qfr', root) || {}).value || '',
            ask_query_ar: ($('#dh-qar', root) || {}).value || '',
          };
          try {
            const res = await call('dev_save_heartbeat_rule', rule);
            st.selectedHbId = rule.id;
            st.lastValidation = res.validation;
            GT.toast(t('Déclencheur Heartbeat enregistré.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const delHb = e.target.closest('[data-dev-del-hb]');
        if (delHb) {
          const rid = delHb.dataset.devDelHb;
          if (!await GT.confirm(t('Supprimer le déclencheur {id} ?', { id: rid }), { danger: true, ok: t('Supprimer') })) return;
          try {
            await call('dev_delete_heartbeat_rule', rid);
            st.selectedHbId = null;
            GT.toast(t('Déclencheur supprimé.'));
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const qPreset = e.target.closest('[data-dev-qpreset]');
        if (qPreset) {
          st.query = qPreset.dataset.devQpreset;
          const inp = $('#dev-test-q', root);
          if (inp) inp.value = st.query;
          try {
            st.lastQueryRes = await call('dev_test_query', st.query, st.queryLang === 'auto' ? null : st.queryLang);
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-test-run]')) {
          st.query = ($('#dev-test-q', root) || {}).value || '';
          st.queryLang = ($('#dev-test-lang', root) || {}).value || 'auto';
          try {
            st.lastQueryRes = await call('dev_test_query', st.query, st.queryLang === 'auto' ? null : st.queryLang);
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        const sPreset = e.target.closest('[data-dev-spreset]');
        if (sPreset) {
          const k = sPreset.dataset.devSpreset;
          const base = { milk_drop_pct_vs_7d: 0, concentrate_milk_ratio: 0.45, scc_max: 120000, iofc_margin_da: 12000, feed_cost_share_pct: 50, max_open_days: 70, dry_vl14_missing: 0, critical_flags_count: 0 };
          if (k === 'milk') { base.milk_drop_pct_vs_7d = 22; st.simTrigger = 'milk_save'; }
          else if (k === 'sara') { base.concentrate_milk_ratio = 0.65; st.simTrigger = 'ration_edit'; }
          else if (k === 'scc') { base.scc_max = 350000; base.scc_value = 350000; st.simTrigger = 'health_log'; }
          else if (k === 'open135') { base.max_open_days = 135; st.simTrigger = 'dashboard_load'; }
          else if (k === 'feed68') { base.feed_cost_share_pct = 68; base.iofc_margin_da = -5000; st.simTrigger = 'expense_save'; }
          st.simMetrics = base;
          try {
            st.lastSimRes = await call('dev_simulate_trigger', st.simMetrics, st.simLang, null, st.simTrigger || null);
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
          return;
        }

        if (e.target.closest('[data-dev-sim-run]')) {
          readSimMetrics();
          const metricsPayload = Object.assign({}, st.simMetrics, { scc_value: st.simMetrics.scc_max });
          try {
            st.lastSimRes = await call('dev_simulate_trigger', metricsPayload, st.simLang, null, st.simTrigger || null);
            GT.rerender();
          } catch (er) { GT.toast(er.message, { error: true }); }
        }
      });
    },
  };

  GT.start();
})();
