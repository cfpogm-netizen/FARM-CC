(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, icon, P, call, head } = PageCommon;

  const SERVICE_LABELS = {
    all: 'Tous les services',
    soil: 'Analyses de sol',
    daily: 'Bilans quotidiens',
    accounting: 'Comptabilité & marges',
    equipment: 'Équipements & capteurs',
    technician: 'Notes du technicien',
    general: 'Suivi général',
  };

  const NOTE_SERVICES = [
    { value: 'soil', label: 'Analyses de sol' },
    { value: 'daily', label: 'Bilans quotidiens' },
    { value: 'accounting', label: 'Comptabilité & marges' },
    { value: 'equipment', label: 'Équipements & capteurs' },
    { value: 'general', label: 'Suivi général' },
  ];

  const PRIORITY_OPTIONS = [
    { value: 'normal', label: 'Normale' },
    { value: 'urgent', label: 'Prioritaire' },
  ];

  function serviceLabel(key) {
    const k = String(key || 'general').toLowerCase();
    return t(SERVICE_LABELS[k] || SERVICE_LABELS.general);
  }

  function formatDocDate(doc) {
    const iso = (doc && (doc.date_iso || String(doc.updated_at || '').slice(0, 10))) || '';
    if (!iso) return '';
    try {
      const formatted = fmt && fmt.date ? fmt.date(iso) : iso;
      return formatted || iso;
    } catch (e) {
      return iso;
    }
  }

  function humanTitle(doc) {
    if (!doc) return '';
    let ttl = String(doc.title || '').trim();
    if (!ttl) {
      const rawName = String(doc.name || doc.path || '').split('/').pop() || '';
      ttl = rawName.replace(/\.md$/i, '').replace(/[_-]+/g, ' ').trim();
    }
    ttl = ttl.replace(/\.md\b/gi, '').replace(/\b(Addons|asstant\/ai_office)\/[^\s]+/gi, '').trim();
    return ttl || t('Rapport sans titre');
  }

  function cleanTechnicalLine(src) {
    let s = String(src || '');
    s = s.replace(/\b(?:Addons|asstant\/ai_office|downloads)\/[^\s,;)\]]+/gi, '');
    s = s.replace(/\b(?:daily_briefings|accounting_notes|hardware_guides|history_agent|technician_notes|analysis)\//gi, '');
    s = s.replace(/\b([a-z0-9_.-]+)\.md\b/gi, (_, base) => base.replace(/[_-]+/g, ' '));
    return s.replace(/\s{2,}/g, ' ').trim();
  }

  function stripFrontmatterAndTitle(md, titleToSkip) {
    let text = String(md || '').replace(/\r\n/g, '\n');
    if (text.indexOf('---\n') === 0) {
      const end = text.indexOf('\n---\n', 4);
      if (end !== -1) text = text.slice(end + 5);
    }
    const lines = text.split('\n');
    const normTitle = String(titleToSkip || '').trim().toLowerCase();
    let skippedTitle = false;
    const kept = [];
    for (let i = 0; i < lines.length; i++) {
      const s = lines[i].trim();
      if (!skippedTitle && s.indexOf('# ') === 0) {
        const hText = cleanTechnicalLine(s.slice(2).replace(/[`*_]/g, '')).toLowerCase();
        if (!normTitle || hText === normTitle) {
          skippedTitle = true;
          continue;
        }
      }
      kept.push(lines[i]);
    }
    return kept.join('\n').trim();
  }

  function renderInlineSafe(src) {
    let s = esc(cleanTechnicalLine(src));
    s = s.replace(/`([^`]+)`/g, '<span class="gt-office-tag">$1</span>');
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
    s = s.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');
    return s;
  }

  function renderReportSafe(rawText, titleToSkip) {
    const body = stripFrontmatterAndTitle(rawText, titleToSkip);
    const lines = body.split('\n');
    const out = [];
    let inCode = false;
    let codeBuf = [];
    let inList = false;
    let listTag = 'ul';
    let tableRows = [];

    function flushList() {
      if (inList) {
        out.push(`</${listTag}>`);
        inList = false;
      }
    }

    function flushTable() {
      if (!tableRows.length) return;
      const bodyHtml = tableRows.map((row, idx) => {
        if (idx === 1 && row.every(c => /^[-:\s]+$/.test(c))) return '';
        const tag = idx === 0 ? 'th' : 'td';
        return '<tr>' + row.map(c => `<${tag}>${renderInlineSafe(c)}</${tag}>`).join('') + '</tr>';
      }).filter(Boolean).join('');
      if (bodyHtml) {
        out.push(`<div class="table-wrap"><table class="gt-md-table">${bodyHtml}</table></div>`);
      }
      tableRows = [];
    }

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const trimmed = line.trim();

      if (trimmed.indexOf('```') === 0) {
        flushList();
        flushTable();
        if (inCode) {
          const block = codeBuf.join('\n');
          const isDevBlock = /diff --git|@@|Addons\/|asstant\/|\bdef\s+|\bSELECT\s+|\bimport\s+/i.test(block);
          if (!isDevBlock && block.trim()) {
            out.push(`<div class="gt-office-callout"><p>${esc(cleanTechnicalLine(block))}</p></div>`);
          }
          codeBuf = [];
          inCode = false;
        } else {
          inCode = true;
        }
        continue;
      }
      if (inCode) {
        codeBuf.push(line);
        continue;
      }

      if (trimmed.indexOf('|') === 0 && trimmed.lastIndexOf('|') > 0) {
        flushList();
        const cells = trimmed.slice(1, -1).split('|').map(c => c.trim());
        tableRows.push(cells);
        continue;
      }
      flushTable();

      if (!trimmed || trimmed === '---' || trimmed === '***') {
        flushList();
        continue;
      }

      if (/^#{1,4}\s+/.test(trimmed)) {
        flushList();
        const m = trimmed.match(/^(#{1,4})\s+(.*)$/);
        const lvl = Math.min(m[1].length + 2, 5);
        const hTxt = cleanTechnicalLine(m[2]);
        if (hTxt) {
          out.push(`<h${lvl} class="gt-md-h">${renderInlineSafe(hTxt)}</h${lvl}>`);
        }
      } else if (/^[-*+]\s+/.test(trimmed)) {
        if (inList && listTag !== 'ul') flushList();
        if (!inList) { out.push('<ul class="gt-md-ul">'); inList = true; listTag = 'ul'; }
        const itemTxt = cleanTechnicalLine(trimmed.replace(/^[-*+]\s+/, ''));
        if (itemTxt) out.push(`<li>${renderInlineSafe(itemTxt)}</li>`);
      } else if (/^\d+\.\s+/.test(trimmed)) {
        if (inList && listTag !== 'ol') flushList();
        if (!inList) { out.push('<ol class="gt-md-ul gt-md-ol">'); inList = true; listTag = 'ol'; }
        const itemTxt = cleanTechnicalLine(trimmed.replace(/^\d+\.\s+/, ''));
        if (itemTxt) out.push(`<li>${renderInlineSafe(itemTxt)}</li>`);
      } else if (/^>\s+/.test(trimmed)) {
        flushList();
        const qTxt = cleanTechnicalLine(trimmed.replace(/^>\s+/, ''));
        if (qTxt) out.push(`<div class="gt-office-callout">${renderInlineSafe(qTxt)}</div>`);
      } else {
        flushList();
        const pTxt = cleanTechnicalLine(trimmed);
        if (pTxt) out.push(`<p>${renderInlineSafe(pTxt)}</p>`);
      }
    }
    flushList();
    flushTable();
    if (inCode && codeBuf.length) {
      const rem = cleanTechnicalLine(codeBuf.join(' '));
      if (rem) out.push(`<p>${esc(rem)}</p>`);
    }
    return out.join('') || `<p class="muted">${esc(t('Ce document ne contient aucun texte pour le moment.'))}</p>`;
  }

  function plainReadableText(doc) {
    const title = humanTitle(doc);
    const body = stripFrontmatterAndTitle(doc && (doc.clean_content || doc.content || ''), title);
    const cleaned = body
      .replace(/```[\s\S]*?```/g, '')
      .replace(/^#{1,4}\s+/gm, '')
      .replace(/\*\*([^*]+)\*\*/g, '$1')
      .replace(/\*([^*]+)\*/g, '$1')
      .replace(/`([^`]+)`/g, '$1')
      .replace(/^>\s+/gm, '');
    return (title ? title + '\n\n' : '') + cleanTechnicalLine(cleaned);
  }

  P.office = {
    title: () => t('Bureau IA'),
    _service: 'all',
    _search: '',
    _selected: null,
    _editing: false,
    async load() {
      const svc = P.office._service && P.office._service !== 'all' ? P.office._service : null;
      const listRes = await call('office_list', null, svc, false);
      const files = (listRes && listRes.files) || [];
      let selectedPath = P.office._selected;
      if (!selectedPath || !files.some(f => f.path === selectedPath)) {
        selectedPath = files.length ? files[0].path : null;
        P.office._selected = selectedPath;
      }
      let activeDoc = null;
      if (selectedPath) {
        try {
          activeDoc = await call('office_read', selectedPath);
        } catch (e) {
          activeDoc = null;
        }
      }
      return {
        files: files,
        services: (listRes && listRes.services) || ['soil', 'daily', 'accounting', 'equipment', 'technician', 'general'],
        activeDoc: activeDoc,
      };
    },
    view(d) {
      const svc = P.office._service || 'all';
      const query = String(P.office._search || '').trim().toLowerCase();
      const allFiles = d.files || [];
      const files = query
        ? allFiles.filter(f => {
            const hay = `${humanTitle(f)} ${f.preview || ''} ${serviceLabel(f.service)}`.toLowerCase();
            return hay.indexOf(query) >= 0;
          })
        : allFiles;
      const doc = d.activeDoc;
      const docTitle = doc ? humanTitle(doc) : '';
      const docService = doc ? serviceLabel(doc.service) : '';
      const docDate = doc ? formatDocDate(doc) : '';
      const docAuthor = doc && doc.author_role === 'technician' ? t('Note technicien') : t('Rapport IA');
      const tabs = ['all'].concat(d.services || ['soil', 'daily', 'accounting', 'equipment', 'technician', 'general']);

      return html`
        ${head(t('Bureau IA'),
          t('Rapports de ferme, bilans d’analyses et notes d’instructions pour votre assistant IA.'),
          html`<button type="button" class="btn primary whitespace-nowrap shrink-0" data-off-new>${icon('plus')}${t('Laisser une note à l’IA')}</button><button type="button" class="btn whitespace-nowrap shrink-0" data-off-refresh>${t('Actualiser')}</button>`)}

        <div class="gt-office-toolbar">
          <div class="gt-office-tabs" role="tablist">
            ${tabs.map(k => html`<button type="button" class="gt-ai-ptab ${svc === k ? 'is-active' : ''}" data-off-svc="${k}">${serviceLabel(k)}</button>`)}
          </div>
          <div class="gt-office-search-wrap">
            <input type="search" id="gt-office-search" class="gt-office-search" value="${P.office._search || ''}" placeholder="${t('Rechercher un rapport ou une note…')}" aria-label="${t('Rechercher un rapport ou une note…')}">
          </div>
        </div>

        <div class="gt-dev-split gt-office-split">
          <div class="panel gt-office-list-panel">
            <div class="panel-head">
              <h2>${t('Rapports & notes ({n})', { n: files.length })}</h2>
            </div>
            <div class="panel-body">
              ${files.length ? html`<div class="gt-office-cards">
                ${files.map(f => {
                  const fTitle = humanTitle(f);
                  const fSvc = serviceLabel(f.service);
                  const fDate = formatDocDate(f);
                  const isTech = f.author_role === 'technician';
                  const isUrgent = f.priority === 'urgent';
                  const metaParts = [fSvc, fDate].filter(Boolean);
                  if (isTech) metaParts.push(t('Note technicien'));
                  if (isUrgent) metaParts.push(t('Prioritaire'));
                  return html`<button type="button" class="gt-office-card ${doc && doc.path === f.path ? 'is-selected' : ''}" data-off-open="${f.path}">
                    <span class="gt-office-card-meta">${metaParts.join(' · ')}</span>
                    <strong class="gt-office-card-title">${fTitle}</strong>
                    ${f.preview ? html`<span class="gt-office-card-preview">${f.preview}</span>` : ''}
                  </button>`;
                })}
              </div>` : html`
                <div class="gt-office-empty">
                  <div class="gt-office-empty-icon">${icon('office')}</div>
                  <strong>${t('Aucun rapport ni note dans cette rubrique pour le moment.')}</strong>
                  <p class="muted">${t('Demandez une analyse à l’assistant ou laissez-lui une note de terrain.')}</p>
                  <button type="button" class="btn primary small" data-off-new>${icon('plus')}${t('Laisser une note à l’IA')}</button>
                </div>`}
            </div>
          </div>

          <div class="panel gt-office-reader-panel">
            ${doc ? html`
              <div class="panel-head gt-office-doc-head">
                <div class="gt-office-doc-heading">
                  <div class="gt-office-doc-meta">${[docService, docDate, docAuthor].filter(Boolean).join(' · ')}</div>
                  <h2>${docTitle}</h2>
                </div>
                <div class="gt-office-acts">
                  <button type="button" class="btn small" data-off-copy>${t('Copier')}</button>
                  <button type="button" class="btn small" data-off-print>${icon('print')}${t('Imprimer / PDF')}</button>
                  <button type="button" class="btn small" data-off-toggle-edit>${P.office._editing ? t('Aperçu') : t('Modifier')}</button>
                  <button type="button" class="btn small danger" data-off-del="${doc.path}" aria-label="${t('Supprimer')}">${icon('trash')}</button>
                </div>
              </div>
              <div class="panel-body">
                ${P.office._editing ? html`
                  <div class="gt-office-edit-form">
                    <div class="fld">
                      <label for="gt-off-edit-title">${t('Objet / Titre')}</label>
                      <input type="text" id="gt-off-edit-title" value="${docTitle}">
                    </div>
                    <div class="fld">
                      <label for="gt-off-edit-service">${t('Service concerné')}</label>
                      <select id="gt-off-edit-service">
                        ${NOTE_SERVICES.concat([{ value: 'technician', label: 'Notes du technicien' }]).map(opt => html`<option value="${opt.value}" ${(doc.service || 'general') === opt.value ? raw('selected') : ''}>${t(opt.label)}</option>`)}
                      </select>
                    </div>
                    <div class="fld">
                      <label for="gt-off-editor">${t('Contenu de la note ou du rapport')}</label>
                      <textarea id="gt-off-editor" class="gt-office-editor" rows="16">${stripFrontmatterAndTitle(doc.clean_content || doc.content || '', docTitle)}</textarea>
                    </div>
                    <div class="gt-ai-actions">
                      <button type="button" class="btn primary" data-off-save="${doc.path}">${t('Enregistrer')}</button>
                      <button type="button" class="btn" data-off-cancel>${t('Annuler')}</button>
                    </div>
                  </div>
                ` : html`<article class="gt-md-view gt-office-article" dir="auto">${raw(renderReportSafe(doc.clean_content || doc.content || '', docTitle))}</article>`}
              </div>
            ` : html`
              <div class="panel-body">
                <div class="gt-office-empty">
                  <div class="gt-office-empty-icon">${icon('office')}</div>
                  <strong>${t('Sélectionnez un rapport dans la liste.')}</strong>
                  <p class="muted">${t('Vous pouvez aussi laisser une note ou une instruction directe pour votre assistant IA.')}</p>
                  <button type="button" class="btn primary" data-off-new>${icon('plus')}${t('Laisser une note à l’IA')}</button>
                </div>
              </div>`}
          </div>
        </div>`;
    },
    bind(root, d) {
      const refBtn = $('[data-off-refresh]', root);
      if (refBtn) refBtn.onclick = () => GT.refresh();

      $$('[data-off-svc]', root).forEach(b => {
        b.onclick = () => {
          P.office._service = b.dataset.offSvc || 'all';
          P.office._editing = false;
          GT.refresh();
        };
      });

      const searchInput = $('#gt-office-search', root);
      if (searchInput) {
        searchInput.oninput = () => {
          P.office._search = searchInput.value || '';
          const pos = searchInput.selectionStart;
          GT.rerender();
          const nextInput = document.getElementById('gt-office-search');
          if (nextInput) {
            nextInput.focus();
            if (pos != null && typeof nextInput.setSelectionRange === 'function') {
              try { nextInput.setSelectionRange(pos, pos); } catch (e) { /* ignore */ }
            }
          }
        };
      }

      $$('[data-off-open]', root).forEach(b => {
        b.onclick = () => {
          P.office._selected = b.dataset.offOpen;
          P.office._editing = false;
          GT.refresh();
        };
      });

      const togEdit = $('[data-off-toggle-edit]', root);
      if (togEdit) {
        togEdit.onclick = () => {
          P.office._editing = !P.office._editing;
          GT.rerender();
        };
      }

      const cancelBtn = $('[data-off-cancel]', root);
      if (cancelBtn) {
        cancelBtn.onclick = () => {
          P.office._editing = false;
          GT.rerender();
        };
      }

      const copyBtn = $('[data-off-copy]', root);
      if (copyBtn && d.activeDoc) {
        copyBtn.onclick = async () => {
          try {
            await navigator.clipboard.writeText(plainReadableText(d.activeDoc));
            GT.toast(t('Copié.'), { type: 'info' });
          } catch (e) {
            GT.toast(t('Copie impossible.'), { type: 'warning' });
          }
        };
      }

      const printBtn = $('[data-off-print]', root);
      if (printBtn && d.activeDoc) {
        printBtn.onclick = () => {
          const doc = d.activeDoc;
          const docTitle = humanTitle(doc);
          const subtitle = [serviceLabel(doc.service), formatDocDate(doc)].filter(Boolean).join(' · ');
          const renderedHtml = renderReportSafe(doc.clean_content || doc.content || '', docTitle);
          if (GT.openPrintPreview) {
            GT.openPrintPreview({
              title: docTitle,
              subtitle: subtitle,
              bodyHTML: `<article class="gt-md-view gt-office-article" dir="auto">${renderedHtml}</article>`,
              dir: (typeof I18N !== 'undefined' && I18N.lang === 'ar') ? 'rtl' : 'ltr',
              lang: (typeof I18N !== 'undefined' && I18N.lang) || 'fr',
            });
          } else if (typeof window.print === 'function') {
            window.print();
          }
        };
      }

      const saveBtn = $('[data-off-save]', root);
      if (saveBtn) {
        saveBtn.onclick = async () => {
          const titleEl = $('#gt-off-edit-title', root);
          const svcEl = $('#gt-off-edit-service', root);
          const edEl = $('#gt-off-editor', root);
          if (!edEl) return;
          const newTitle = (titleEl && titleEl.value.trim()) || (d.activeDoc && humanTitle(d.activeDoc)) || t('Note');
          const newSvc = (svcEl && svcEl.value) || (d.activeDoc && d.activeDoc.service) || 'general';
          const newBody = edEl.value || '';
          try {
            await call(
              'office_create_note',
              newTitle,
              newBody,
              newSvc,
              (d.activeDoc && d.activeDoc.priority) || 'normal',
              saveBtn.dataset.offSave
            );
            P.office._editing = false;
            GT.toast(t('Enregistré.'), { type: 'info' });
            GT.refresh();
          } catch (err) {
            GT.error((err && err.message) || t('Erreur lors de l’opération'));
          }
        };
      }

      const delBtn = $('[data-off-del]', root);
      if (delBtn) {
        delBtn.onclick = async () => {
          const ok = await GT.confirm(t('Supprimer ce document ?'), { danger: true, ok: t('Supprimer') });
          if (!ok) return;
          try {
            await call('office_delete', delBtn.dataset.offDel);
            P.office._selected = null;
            P.office._editing = false;
            GT.toast(t('Supprimé.'), { type: 'info' });
            GT.refresh();
          } catch (err) {
            GT.error((err && err.message) || t('Erreur lors de l’opération'));
          }
        };
      }

      $$('[data-off-new]', root).forEach(newBtn => {
        newBtn.onclick = () => {
          const defSvc = P.office._service && P.office._service !== 'all' && P.office._service !== 'technician'
            ? P.office._service
            : 'soil';
          GT.form({
            title: t('Laisser une note à l’IA'),
            submit: t('Envoyer la note'),
            wide: true,
            values: { title: '', service: defSvc, priority: 'normal', content: '' },
            fields: [
              {
                name: 'title',
                label: 'Objet / Titre',
                required: true,
                placeholder: 'Ex. : Contrôle salinité parcelle Nord',
              },
              {
                name: 'service',
                type: 'select',
                label: 'Service concerné',
                options: NOTE_SERVICES,
              },
              {
                name: 'priority',
                type: 'select',
                label: 'Priorité',
                options: PRIORITY_OPTIONS,
              },
              {
                name: 'content',
                type: 'textarea',
                rows: 6,
                label: 'Votre note ou instruction pour l’IA',
                required: true,
                hint: 'Décrivez simplement votre observation ou ce que l’assistant doit préparer.',
              },
            ],
            refresh: false,
            done: false,
            onSubmit: async v => {
              const title = String(v.title || '').trim();
              const content = String(v.content || '').trim();
              if (!title || !content) return;
              const res = await call(
                'office_create_note',
                title,
                content,
                String(v.service || 'general'),
                String(v.priority || 'normal')
              );
              P.office._selected = res && res.path ? res.path : null;
              P.office._editing = false;
              GT.toast(t('Note enregistrée pour l’assistant IA.'), { type: 'info' });
              GT.refresh();
            },
          });
        };
      });
    },
  };
})();
