/* Page AI Office (.md) — espace comptable, analyses et guides pilotes rédigés par l'IA ou l'utilisateur. */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, icon, P, call, head, panel } = PageCommon;

  const CAT_LABELS = {
    all: 'Tous',
    daily_briefings: 'Bilans quotidiens',
    accounting_notes: 'Notes comptables',
    hardware_guides: 'Guides matériel',
    analysis: 'Analyses',
  };

  function renderInlineMd(src) {
    let s = esc(src);
    s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
    return s;
  }

  function renderMarkdownSafe(md) {
    const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
    const out = [];
    let inCode = false;
    let codeBuf = [];
    let inList = false;
    let tableRows = [];

    function flushList() {
      if (inList) { out.push('</ul>'); inList = false; }
    }
    function flushTable() {
      if (!tableRows.length) return;
      const body = tableRows.map((row, idx) => {
        if (idx === 1 && row.every(c => /^[-:\s]+$/.test(c))) return '';
        const tag = idx === 0 ? 'th' : 'td';
        return '<tr>' + row.map(c => `<${tag}>${renderInlineMd(c)}</${tag}>`).join('') + '</tr>';
      }).filter(Boolean).join('');
      out.push(`<div class="table-wrap"><table class="gt-md-table">${body}</table></div>`);
      tableRows = [];
    }

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (line.trim().indexOf('```') === 0) {
        flushList(); flushTable();
        if (inCode) {
          out.push(`<pre class="gt-md-pre"><code>${esc(codeBuf.join('\n'))}</code></pre>`);
          codeBuf = []; inCode = false;
        } else {
          inCode = true;
        }
        continue;
      }
      if (inCode) { codeBuf.push(line); continue; }

      const trimmed = line.trim();
      if (trimmed.indexOf('|') === 0 && trimmed.lastIndexOf('|') > 0) {
        flushList();
        const cells = trimmed.slice(1, -1).split('|').map(c => c.trim());
        tableRows.push(cells);
        continue;
      }
      flushTable();

      if (!trimmed) {
        flushList();
        continue;
      }
      if (/^#{1,4}\s+/.test(trimmed)) {
        flushList();
        const m = trimmed.match(/^(#{1,4})\s+(.*)$/);
        const lvl = m[1].length + 1;
        out.push(`<h${Math.min(lvl, 5)} class="gt-md-h">${renderInlineMd(m[2])}</h${Math.min(lvl, 5)}>`);
      } else if (/^[-*]\s+/.test(trimmed)) {
        if (!inList) { out.push('<ul class="gt-md-ul">'); inList = true; }
        out.push(`<li>${renderInlineMd(trimmed.replace(/^[-*]\s+/, ''))}</li>`);
      } else if (/^>\s+/.test(trimmed)) {
        flushList();
        out.push(`<blockquote class="gt-md-quote">${renderInlineMd(trimmed.replace(/^>\s+/, ''))}</blockquote>`);
      } else {
        flushList();
        out.push(`<p>${renderInlineMd(trimmed)}</p>`);
      }
    }
    flushList();
    flushTable();
    if (inCode && codeBuf.length) {
      out.push(`<pre class="gt-md-pre"><code>${esc(codeBuf.join('\n'))}</code></pre>`);
    }
    return out.join('') || `<p class="muted">${esc(t('Document vide.'))}</p>`;
  }

  P.office = {
    title: () => t('AI Office (.md)'),
    _category: 'all',
    _selected: null,
    _editing: false,
    async load() {
      const cat = P.office._category && P.office._category !== 'all' ? P.office._category : null;
      const listRes = await call('office_list', cat);
      const files = (listRes && listRes.files) || [];
      let selectedPath = P.office._selected;
      if (!selectedPath || !files.some(f => f.path === selectedPath)) {
        selectedPath = files.length ? files[0].path : null;
        P.office._selected = selectedPath;
      }
      let activeDoc = null;
      if (selectedPath) {
        try { activeDoc = await call('office_read', selectedPath); } catch (e) { activeDoc = null; }
      }
      return { files: files, categories: (listRes && listRes.categories) || [], activeDoc: activeDoc };
    },
    view(d) {
      const cat = P.office._category || 'all';
      const files = d.files || [];
      const doc = d.activeDoc;
      const cats = ['all'].concat(d.categories || ['daily_briefings', 'accounting_notes', 'hardware_guides', 'analysis']);

      return html`
        ${head(t('AI Office (.md)'),
          t('Notes comptables, bilans de ferme et guides matériel rédigés en Markdown par l’agent ou par vous.'),
          html`<button type="button" class="btn primary" data-off-new>${icon('plus')}${t('Nouvelle note (.md)')}</button><button type="button" class="btn" data-off-refresh>${t('Actualiser')}</button>`)}

        <div class="gt-office-tabs" role="tablist">
          ${cats.map(c => html`<button type="button" class="gt-ai-ptab ${cat === c ? 'is-active' : ''}" data-off-cat="${c}">${t(CAT_LABELS[c] || c)}</button>`)}
        </div>

        <div class="gt-dev-split gt-office-split">
          <div class="panel">
            <div class="panel-head"><h2>${t('Documents ({n})', { n: files.length })}</h2></div>
            <div class="panel-body">
              ${files.length ? html`<div class="gt-dev-list">
                ${files.map(f => html`<button type="button" class="gt-dev-item ${doc && doc.path === f.path ? 'is-selected' : ''}" data-off-open="${f.path}">
                  <strong>${f.name}</strong>
                  <span>${t(CAT_LABELS[f.category] || f.category)} · ${fmt.int(Math.max(1, Math.round((f.size_bytes || 0) / 1024)))} Ko</span>
                </button>`)}
              </div>` : html`<p class="muted">${t('Aucune note Markdown dans cette catégorie.')}</p>`}
            </div>
          </div>

          <div class="panel">
            ${doc ? html`
              <div class="panel-head">
                <h2>${doc.path}</h2>
                <div class="gt-office-acts">
                  <button type="button" class="btn small" data-off-copy>${t('Copier')}</button>
                  <button type="button" class="btn small" data-off-toggle-edit>${P.office._editing ? t('Aperçu') : t('Modifier')}</button>
                  <button type="button" class="btn small danger" data-off-del="${doc.path}">${icon('trash')}</button>
                </div>
              </div>
              <div class="panel-body">
                ${P.office._editing ? html`
                  <textarea id="gt-off-editor" class="gt-office-editor" rows="18">${doc.content || ''}</textarea>
                  <div class="gt-ai-actions">
                    <button type="button" class="btn primary" data-off-save="${doc.path}">${t('Enregistrer')}</button>
                    <button type="button" class="btn" data-off-cancel>${t('Annuler')}</button>
                  </div>
                ` : html`<article class="gt-md-view" dir="auto">${raw(renderMarkdownSafe(doc.content || ''))}</article>`}
              </div>
            ` : html`<div class="panel-body"><p class="muted">${t('Sélectionnez une note à gauche ou créez-en une nouvelle.')}</p></div>`}
          </div>
        </div>`;
    },
    bind(root, d) {
      const refBtn = $('[data-off-refresh]', root);
      if (refBtn) refBtn.onclick = () => GT.refresh();

      $$('[data-off-cat]', root).forEach(b => {
        b.onclick = () => { P.office._category = b.dataset.offCat; P.office._editing = false; GT.refresh(); };
      });

      $$('[data-off-open]', root).forEach(b => {
        b.onclick = () => { P.office._selected = b.dataset.offOpen; P.office._editing = false; GT.refresh(); };
      });

      const togEdit = $('[data-off-toggle-edit]', root);
      if (togEdit) togEdit.onclick = () => { P.office._editing = !P.office._editing; GT.rerender(); };

      const cancelBtn = $('[data-off-cancel]', root);
      if (cancelBtn) cancelBtn.onclick = () => { P.office._editing = false; GT.rerender(); };

      const copyBtn = $('[data-off-copy]', root);
      if (copyBtn && d.activeDoc) {
        copyBtn.onclick = async () => {
          try { await navigator.clipboard.writeText(d.activeDoc.content || ''); GT.toast(t('Copié.'), { type: 'info' }); }
          catch (e) { GT.toast(t('Copie impossible.'), { type: 'warning' }); }
        };
      }

      const saveBtn = $('[data-off-save]', root);
      if (saveBtn) {
        saveBtn.onclick = async () => {
          const ed = $('#gt-off-editor', root);
          if (!ed) return;
          try {
            await call('office_save', saveBtn.dataset.offSave, ed.value, null);
            P.office._editing = false;
            GT.toast(t('Enregistré.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      }

      const delBtn = $('[data-off-del]', root);
      if (delBtn) {
        delBtn.onclick = async () => {
          const ok = await GT.confirm(t('Supprimer cette note Markdown ?'), { danger: true, ok: t('Supprimer') });
          if (!ok) return;
          try {
            await call('office_delete', delBtn.dataset.offDel);
            P.office._selected = null;
            P.office._editing = false;
            GT.toast(t('Supprimé.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      }

      const newBtn = $('[data-off-new]', root);
      if (newBtn) {
        newBtn.onclick = () => {
          const defName = 'note_' + new Date().toISOString().slice(0, 10) + '.md';
          GT.form({
            title: t('Nouvelle note (.md)'),
            submit: t('Confirmer'),
            values: { filename: defName },
            fields: [{ name: 'filename', label: t('Nom du fichier (.md) :'), required: true }],
            refresh: false,
            done: false,
            onSubmit: async v => {
              const name = String(v.filename || '').trim();
              if (!name) return;
              const cat = P.office._category && P.office._category !== 'all' ? P.office._category : 'analysis';
              const res = await call('office_save', name, '# ' + name.replace(/\.md$/i, '') + '\n\n', cat);
              P.office._selected = res.path;
              P.office._editing = true;
              GT.refresh();
            },
          });
        };
      }
    },
  };
})();
