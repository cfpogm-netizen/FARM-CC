/* Page Données — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, t, $, icon, P, call, head, btn, crudTableHTML, recordForm, bindCrud, printRecords, exportRecords, exportRecordsXlsx } = PageCommon;

  P.data = {
    title: (d) => d && d.hub ? t('Toutes les données') : (d && P.data.label(d)) || t('Données'),
    /* Le titre d'une table suit la langue de l'application : « Relevés laitiers »
     * en français, « قراءات الحليب » en arabe. */
    label: (d) => t(d && d.label),
    async load(table) {
      if (!table) return { hub: true, tables: await call('tables') };
      return await call('records', table);
    },
    view(d) {
      if (d.hub) {
        return html`${head(t('Toutes les données'), t('Tables secondaires, avec ajout, modification, suppression, export CSV et impression.'))}
          <div class="tool-list">${d.tables.map(x => html`<div><h3>${t(x.label)}</h3><p>${t(x.intro)}</p><button class="btn dark" data-go="#/data/${x.table}">${t('Ouvrir')}</button></div>`)}</div>`;
      }
      return html`${head(P.data.label(d), t(d.intro) || t('{n} ligne(s).', { n: d.count }), html`
        <button class="btn primary" data-add>${icon('plus')}${t('Ajouter')}</button><button class="btn" data-export>${t('Exporter CSV')}</button><button class="btn" data-export-xlsx>${t('Exporter Excel')}</button><button class="btn" data-print>${t('Imprimer')}</button>`)}
        <div class="toolbar"><input class="field-in" id="dq" type="search" placeholder="${t('Filtrer')}" aria-label="${t('Filtrer')}"><span class="muted">${t('{n} ligne(s)', { n: d.count })}</span></div>
        ${crudTableHTML(d, {})}`;
    },
    bind(root, d, table) {
      if (d.hub) return;
      const spec = { table, label: d.label, noun: d.noun, fields: d.fields, defaults: d.defaults };
      $('[data-add]', root).onclick = () => recordForm(spec, null);
      $('[data-export]', root).onclick = e => exportRecords(table, e.currentTarget);
      $('[data-export-xlsx]', root).onclick = e => exportRecordsXlsx(table, e.currentTarget);
      $('[data-print]', root).onclick = () => printRecords(d);
      const q = $('#dq', root), wrap = $('[data-crud]', root);
      if (q) q.addEventListener('input', () => {
        const term = q.value.toLowerCase();
        const rows = d.rows.filter(r => d.columns.some(c => String(r[c.key] == null ? '' : r[c.key]).toLowerCase().includes(term)));
        wrap.innerHTML = crudTableHTML({ columns: d.columns, rows }, {}).s;
      });
      bindCrud(wrap, spec, d);
    },
  };

})();
