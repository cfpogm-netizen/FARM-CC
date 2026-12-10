/* Page Réglages — Entraînement assistant / Développeur (extrait de pages/settings.js). */
(function () {
  'use strict';
  const { html, raw, t, $, P, call, section, icon } = PageCommon;

  Object.assign(P.settings, {
    _defaultDevDraft() {
      return {
        id: null,
        entry_type: 'fact',
        lang: I18N.lang === 'ar' ? 'ar' : 'fr',
        title: '',
        triggers: '',
        content: '',
        else_content: '',
        condition_expr: '',
        formula_expr: '',
        unit: '',
        enabled: true,
      };
    },
    _developerView(training) {
      const tr = training || {};
      const entries = tr.entries || [];
      const counts = tr.counts || { all: entries.length, ar: 0, fr: 0, en: 0 };
      const vars = tr.variables || [];
      const ops = tr.operators || ['>', '>=', '<', '<=', '==', '!='];
      const filter = P.settings._devLangFilter || 'all';
      let draft = P.settings._devDraft;
      if (!draft) {
        if (P.settings._devSelectedId === '__new__' || !entries.length) {
          draft = P.settings._defaultDevDraft();
        } else {
          const picked = entries.find(x => x.id === P.settings._devSelectedId) || entries[0];
          P.settings._devSelectedId = picked.id;
          draft = {
            ...picked,
            triggers: Array.isArray(picked.triggers) ? picked.triggers.join('\n') : (picked.triggers || ''),
          };
        }
        P.settings._devDraft = draft;
      }
      const isNew = !draft.id;
      const entryDir = draft.lang === 'ar' ? 'rtl' : 'ltr';
      const typeLabel = (tp) => tp === 'condition' ? t('Condition') : tp === 'calculation' ? t('Calcul') : t('Fait');
      const langBadge = (lg) => lg === 'ar' ? 'العربية' : lg === 'en' ? 'EN' : 'FR';
      const testRes = P.settings._devTestRes;
      const testResp = testRes && testRes.response ? testRes.response : null;
      const testRespDir = (testResp && testResp.data && testResp.data.lang === 'ar') ? 'rtl' : 'ltr';

      return html`
        ${section(t('Entraînement & connaissances de l’assistant'), html`
          <p class="muted" style="margin-bottom:12px">${t('Ajoutez des faits, des conditions ou des calculs pour entraîner l’assistant. Chaque élément est enregistré individuellement dans sa langue (si vous l’ajoutez en arabe, il reste en arabe sans traduction).')}</p>
          <div class="gt-dev-bar" style="margin-bottom:14px">
            <div class="tabs" role="tablist">
              ${[['all', t('Tous')], ['ar', 'العربية'], ['fr', 'Français'], ['en', 'English']].map(([lg, lbl]) => html`
                <button type="button" role="tab" aria-selected="${filter === lg ? 'true' : 'false'}" data-tr-filter="${lg}">${lbl} (${counts[lg] || 0})</button>
              `)}
            </div>
            <div class="gt-dev-bar-acts">
              <button type="button" class="btn small primary" data-tr-new>+ ${t('Nouvel entraînement')}</button>
              <button type="button" class="btn small" data-go="#/developer">${icon('developer')}${t('Studio Développeur avancé')}</button>
            </div>
          </div>

          <div class="gt-dev-split">
            <div>
              <div class="gt-dev-list">
                ${entries.length ? entries.map(item => html`
                  <button type="button" class="gt-dev-item ${!isNew && draft.id === item.id ? 'is-selected' : ''}" data-tr-pick="${item.id}" dir="${item.lang === 'ar' ? 'rtl' : 'ltr'}">
                    <div class="gt-train-item-top">
                      <span class="pill ${item.entry_type === 'calculation' ? 'green' : item.entry_type === 'condition' ? 'warn' : ''}">${typeLabel(item.entry_type)}</span>
                      <span class="pill">${langBadge(item.lang)}</span>
                      ${!item.enabled ? html`<span class="pill">${t('Inactif')}</span>` : ''}
                    </div>
                    <strong>${item.title}</strong>
                    <span>${(item.triggers || []).slice(0, 2).join(' · ')}</span>
                  </button>
                `) : html`<div class="gt-dev-box"><p class="muted" style="margin:0">${t('Aucun élément d’entraînement pour cette langue. Créez-en un avec le bouton ci-dessus.')}</p></div>`}
              </div>
            </div>

            <div class="stack">
              <div class="gt-dev-box">
                <div class="gt-train-head">
                  <h4>${isNew ? t('Nouvel élément d’entraînement') : t('Modifier : {name}', { name: draft.title || ('#' + draft.id) })}</h4>
                  <label class="switch-line"><input id="tr-enabled" type="checkbox" ${draft.enabled !== false ? raw('checked') : ''}><span>${t('Actif')}</span></label>
                </div>

                <div class="gt-dev-form-row">
                  <div class="fld">
                    <label>${t('Langue de cet élément (individuelle)')}</label>
                    <div class="tabs" role="group" aria-label="${t('Langue')}">
                      <button type="button" aria-selected="${draft.lang === 'ar' ? 'true' : 'false'}" data-tr-lang="ar">العربية (AR)</button>
                      <button type="button" aria-selected="${draft.lang === 'fr' ? 'true' : 'false'}" data-tr-lang="fr">Français (FR)</button>
                      <button type="button" aria-selected="${draft.lang === 'en' ? 'true' : 'false'}" data-tr-lang="en">English (EN)</button>
                    </div>
                  </div>
                  <div class="fld">
                    <label>${t('Type d’entraînement')}</label>
                    <div class="tabs" role="group" aria-label="${t('Type d’entraînement')}">
                      <button type="button" aria-selected="${draft.entry_type === 'fact' ? 'true' : 'false'}" data-tr-type="fact">${t('Fait / Connaissance')}</button>
                      <button type="button" aria-selected="${draft.entry_type === 'condition' ? 'true' : 'false'}" data-tr-type="condition">${t('Condition')}</button>
                      <button type="button" aria-selected="${draft.entry_type === 'calculation' ? 'true' : 'false'}" data-tr-type="calculation">${t('Calcul')}</button>
                    </div>
                  </div>
                </div>

                <div class="stack" dir="${entryDir}">
                  <div class="fld">
                    <label for="tr-title">${t('Titre / Sujet')} *</label>
                    <input id="tr-title" class="field-in" dir="${entryDir}" value="${draft.title || ''}" placeholder="${draft.lang === 'ar' ? 'مثال: حساب مدخول الحليب اليومي' : draft.lang === 'en' ? 'Example: Daily milk revenue' : 'Ex : Revenu laitier du jour'}">
                  </div>

                  <div class="fld">
                    <label for="tr-triggers">${t('Questions ou mots-clés déclencheurs (1 par ligne)')}</label>
                    <textarea id="tr-triggers" class="field-in" dir="${entryDir}" rows="3" placeholder="${draft.lang === 'ar' ? 'كم مدخول الحليب اليوم؟\nمدخول الحليب اليومي\nاحسب عائد الحليب' : draft.lang === 'en' ? 'what is today milk revenue\ncalculate daily milk income' : 'quel est le revenu du lait aujourd’hui\ncalculer la recette lait'}">${draft.triggers || ''}</textarea>
                  </div>

                  ${draft.entry_type === 'condition' ? html`
                    <div class="gt-train-subbox" dir="ltr">
                      <div class="lbl" style="margin-bottom:6px">${t('Constructeur rapide de condition')}</div>
                      <div class="gt-dev-form-row" style="grid-template-columns:1.4fr 80px 1fr auto;margin-bottom:8px">
                        <select id="tr-cond-var" class="field-in">
                          ${vars.map(v => html`<option value="${v.name}">${v.name} (${I18N.lang === 'ar' ? v.label_ar : v.label_fr} = ${v.current})</option>`)}
                        </select>
                        <select id="tr-cond-op" class="field-in">
                          ${ops.map(op => html`<option value="${op}">${op}</option>`)}
                        </select>
                        <input id="tr-cond-val" class="field-in" type="number" step="any" placeholder="0">
                        <button type="button" class="btn small" data-tr-cond-apply>${t('Insérer')}</button>
                      </div>
                      <div class="fld">
                        <label for="tr-cond">${t('Condition à évaluer')} *</label>
                        <input id="tr-cond" class="field-in" dir="ltr" data-tr-focus="cond" value="${draft.condition_expr || ''}" placeholder="milk_avg_7d < 15 or scc_max > 250000">
                      </div>
                    </div>
                    <div class="fld">
                      <label for="tr-content">${t('Réponse si la condition est VRAIE')} *</label>
                      <textarea id="tr-content" class="field-in" dir="${entryDir}" data-tr-focus="content" rows="3" placeholder="${draft.lang === 'ar' ? 'تنبيه: متوسط الحليب منخفض ({milk_avg_7d} ل/يوم).' : 'Alerte : la moyenne de lait est basse ({milk_avg_7d} L/j).'}">${draft.content || ''}</textarea>
                    </div>
                    <div class="fld">
                      <label for="tr-else">${t('Réponse si la condition est FAUSSE (optionnel)')}</label>
                      <textarea id="tr-else" class="field-in" dir="${entryDir}" data-tr-focus="else" rows="2" placeholder="${draft.lang === 'ar' ? 'الإنتاج طبيعي ({milk_avg_7d} ل/يوم).' : 'Production normale ({milk_avg_7d} L/j).'}">${draft.else_content || ''}</textarea>
                    </div>
                  ` : draft.entry_type === 'calculation' ? html`
                    <div class="gt-train-subbox" dir="ltr">
                      <div class="gt-dev-form-row" style="grid-template-columns:2fr 1fr;margin-bottom:0">
                        <div class="fld">
                          <label for="tr-formula">${t('Formule de calcul')} *</label>
                          <input id="tr-formula" class="field-in" dir="ltr" data-tr-focus="formula" value="${draft.formula_expr || ''}" placeholder="milk_today * milk_price">
                        </div>
                        <div class="fld">
                          <label for="tr-unit">${t('Unité (optionnelle)')}</label>
                          <input id="tr-unit" class="field-in" dir="auto" value="${draft.unit || ''}" placeholder="${draft.lang === 'ar' ? 'دج / لتر' : 'DA / L'}">
                        </div>
                      </div>
                    </div>
                    <div class="fld">
                      <label for="tr-content">${t('Modèle de réponse (optionnel — {result} et {unit})')}</label>
                      <textarea id="tr-content" class="field-in" dir="${entryDir}" data-tr-focus="content" rows="3" placeholder="${draft.lang === 'ar' ? 'النتيجة المحسوبة هي {result} {unit} (بناءً على {milk_today} لتر).' : 'Le résultat calculé est {result} {unit} (pour {milk_today} L).'}">${draft.content || ''}</textarea>
                    </div>
                  ` : html`
                    <div class="fld">
                      <label for="tr-content">${t('Fait / Réponse de l’assistant')} *</label>
                      <textarea id="tr-content" class="field-in" dir="${entryDir}" data-tr-focus="content" rows="4" placeholder="${draft.lang === 'ar' ? 'اكتب المعلومة أو القاعدة هنا كما تريد أن يجيب بها المساعد…' : 'Écrivez le fait ou la consigne que l’assistant doit donner…'}">${draft.content || ''}</textarea>
                    </div>
                  `}

                  <details class="gt-conn-manual" style="margin-top:4px">
                    <summary>${t('Variables en direct de la ferme (cliquez pour insérer)')}</summary>
                    <div class="gt-train-vars">
                      ${vars.map(v => html`
                        <button type="button" class="gt-train-var" data-tr-var="${v.name}" title="${(I18N.lang === 'ar' ? v.label_ar : v.label_fr)} (${v.current})">
                          <code>${v.name}</code>
                          <span>${I18N.lang === 'ar' ? v.label_ar : v.label_fr}: <b>${v.current}</b></span>
                        </button>
                      `)}
                    </div>
                  </details>
                </div>

                <div class="form-foot" style="margin-top:12px">
                  ${!isNew ? html`<button type="button" class="btn small danger" data-tr-del="${draft.id}">${t('Supprimer')}</button>` : ''}
                  ${!isNew ? html`<button type="button" class="btn small" data-tr-test-entry="${draft.id}">${t('Tester cet élément')}</button>` : ''}
                  <span class="grow"></span>
                  <button type="button" class="btn small primary" data-tr-save>${t('Enregistrer l’entraînement')}</button>
                </div>
              </div>

              <div class="gt-dev-box">
                <h4>${t('Testeur en direct de l’assistant')}</h4>
                <div class="gt-dev-form-row" style="grid-template-columns:minmax(0,1fr) auto;margin-bottom:8px">
                  <input id="tr-test-q" class="field-in" dir="auto" type="text" value="${P.settings._devTestQuery || ''}" placeholder="${t('Posez une question dans la langue entraînée…')}">
                  <button type="button" class="btn small primary" data-tr-test-run>${t('Tester')}</button>
                </div>
                ${testResp ? html`
                  <div class="gt-train-test-out" dir="${testRespDir}">
                    <div class="gt-dev-bar-info" style="margin-bottom:6px">
                      <span class="pill ${testRes.matched ? 'green' : 'warn'}">${testResp.action || 'fallback'}</span>
                      <span class="pill">${t('Langue')} : ${langBadge((testResp.data && testResp.data.lang) || testRes.lang)}</span>
                      <span class="pill">${t('Confiance')} : ${Math.round((testResp.confidence || 0) * 100)}%</span>
                    </div>
                    <div style="white-space:pre-line">${testResp.reply}</div>
                  </div>
                ` : html`<p class="muted" style="margin:0">${t('Enregistrez un fait, une condition ou un calcul puis testez-le ici ou directement dans le chat de l’assistant.')}</p>`}
              </div>
            </div>
          </div>
        `)}`;
    },
    _bindDeveloper(root, d) {
      const syncDevDraft = () => {
        const cur = P.settings._devDraft || P.settings._defaultDevDraft();
        const titleEl = $('#tr-title', root);
        const trigEl = $('#tr-triggers', root);
        const contEl = $('#tr-content', root);
        const elseEl = $('#tr-else', root);
        const condEl = $('#tr-cond', root);
        const formEl = $('#tr-formula', root);
        const unitEl = $('#tr-unit', root);
        const enEl = $('#tr-enabled', root);
        const testQEl = $('#tr-test-q', root);
        if (titleEl) cur.title = titleEl.value;
        if (trigEl) cur.triggers = trigEl.value;
        if (contEl) cur.content = contEl.value;
        if (elseEl) cur.else_content = elseEl.value;
        if (condEl) cur.condition_expr = condEl.value;
        if (formEl) cur.formula_expr = formEl.value;
        if (unitEl) cur.unit = unitEl.value;
        if (enEl) cur.enabled = !!enEl.checked;
        if (testQEl) P.settings._devTestQuery = testQEl.value;
        P.settings._devDraft = cur;
        return cur;
      };
      root.addEventListener('click', async e => {
        const trFilter = e.target.closest('[data-tr-filter]');
        if (trFilter) {
          P.settings._devLangFilter = trFilter.dataset.trFilter;
          P.settings._devSelectedId = null;
          P.settings._devDraft = null;
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-tr-new]')) {
          const f = P.settings._devLangFilter;
          const draft = P.settings._defaultDevDraft();
          if (f && f !== 'all') draft.lang = f;
          P.settings._devSelectedId = '__new__';
          P.settings._devDraft = draft;
          GT.rerender();
          return;
        }
        const trPick = e.target.closest('[data-tr-pick]');
        if (trPick) {
          const id = Number(trPick.dataset.trPick);
          const entries = (d.training && d.training.entries) || [];
          const found = entries.find(x => x.id === id);
          if (found) {
            P.settings._devSelectedId = found.id;
            P.settings._devDraft = {
              ...found,
              triggers: Array.isArray(found.triggers) ? found.triggers.join('\n') : (found.triggers || ''),
            };
            GT.rerender();
          }
          return;
        }
        const trLang = e.target.closest('[data-tr-lang]');
        if (trLang) {
          const cur = syncDevDraft();
          cur.lang = trLang.dataset.trLang;
          GT.rerender();
          return;
        }
        const trType = e.target.closest('[data-tr-type]');
        if (trType) {
          const cur = syncDevDraft();
          cur.entry_type = trType.dataset.trType;
          P.settings._devFocusField = cur.entry_type === 'calculation' ? 'formula' : (cur.entry_type === 'condition' ? 'cond' : 'content');
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-tr-cond-apply]')) {
          const cur = syncDevDraft();
          const v = ($('#tr-cond-var', root) || {}).value || 'milk_avg_7d';
          const op = ($('#tr-cond-op', root) || {}).value || '>';
          const rawVal = ($('#tr-cond-val', root) || {}).value;
          const val = (rawVal === '' || rawVal == null) ? '0' : rawVal;
          const clause = `${v} ${op} ${val}`;
          const condInput = $('#tr-cond', root);
          const prev = (condInput ? condInput.value : cur.condition_expr || '').trim();
          const next = prev ? `${prev} and ${clause}` : clause;
          cur.condition_expr = next;
          if (condInput) condInput.value = next;
          return;
        }
        const trVar = e.target.closest('[data-tr-var]');
        if (trVar) {
          const vname = trVar.dataset.trVar;
          const focusKey = P.settings._devFocusField || 'content';
          const targetMap = {
            cond: $('#tr-cond', root),
            formula: $('#tr-formula', root),
            else: $('#tr-else', root),
            content: $('#tr-content', root),
          };
          const el = targetMap[focusKey] || $('#tr-formula', root) || $('#tr-cond', root) || $('#tr-content', root);
          if (el) {
            const isExpr = el.id === 'tr-cond' || el.id === 'tr-formula';
            const snippet = isExpr ? vname : `{${vname}}`;
            const start = el.selectionStart != null ? el.selectionStart : el.value.length;
            const end = el.selectionEnd != null ? el.selectionEnd : el.value.length;
            el.value = el.value.slice(0, start) + snippet + el.value.slice(end);
            el.focus();
            const pos = start + snippet.length;
            el.setSelectionRange(pos, pos);
            syncDevDraft();
          }
          return;
        }
        const trSave = e.target.closest('[data-tr-save]');
        if (trSave) {
          const cur = syncDevDraft();
          await GT.withSaving(trSave, async () => {
            const res = await call('assistant_training_save', cur);
            const saved = res && res.entry ? res.entry : null;
            if (saved) {
              P.settings._devSelectedId = saved.id;
              P.settings._devDraft = {
                ...saved,
                triggers: Array.isArray(saved.triggers) ? saved.triggers.join('\n') : (saved.triggers || ''),
              };
            }
            GT.toast(t('Entraînement enregistré.'));
            GT.rerender();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const trDel = e.target.closest('[data-tr-del]');
        if (trDel) {
          const id = Number(trDel.dataset.trDel);
          if (!await GT.confirm(t('Supprimer cet élément d’entraînement ?'), { danger: true })) return;
          try {
            await call('assistant_training_delete', id);
            P.settings._devSelectedId = null;
            P.settings._devDraft = null;
            GT.toast(t('Élément supprimé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const trTestEntry = e.target.closest('[data-tr-test-entry]');
        if (trTestEntry) {
          syncDevDraft();
          try {
            const id = Number(trTestEntry.dataset.trTestEntry);
            const res = await call('assistant_training_test', '', id);
            P.settings._devTestQuery = res.query || '';
            P.settings._devTestRes = res;
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (e.target.closest('[data-tr-test-run]')) {
          syncDevDraft();
          const q = String(P.settings._devTestQuery || '').trim();
          try {
            const res = await call('assistant_training_test', q, null);
            P.settings._devTestRes = res;
            GT.rerender();
          } catch (err) { GT.error(err.message); }
        }
      });
      root.addEventListener('focusin', e => {
        const f = e.target && e.target.dataset && e.target.dataset.trFocus;
        if (f) P.settings._devFocusField = f;
      });
      const trTestInput = $('#tr-test-q', root);
      if (trTestInput) {
        trTestInput.onkeydown = async ev => {
          if (ev.key === 'Enter') {
            ev.preventDefault();
            P.settings._devTestQuery = trTestInput.value;
            try {
              P.settings._devTestRes = await call('assistant_training_test', trTestInput.value, null);
              GT.rerender();
            } catch (err) { GT.error(err.message); }
          }
        };
      }
    },
  });
})();
