/* Tri universel des tableaux (GT.enhanceTables) — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, $$, GT, loc, t, val } = AC;

  /* ------------------------------------------------- tri universel des tableaux */
  const tableSortState = new Map();
  let tableObserver = null;
  let tableSorting = false;

  const ARABIC_DIGITS = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4', '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
    '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4', '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
    '٫': '.', '٬': ',',
  };
  function normalizeDigits(s) {
    return String(s == null ? '' : s).replace(/[٠-٩۰-۹٫٬]/g, ch => ARABIC_DIGITS[ch] || ch).replace(/[−–]/g, '-');
  }
  function localeGroupSep() {
    const parts = new Intl.NumberFormat(loc()).formatToParts(12345.67);
    const g = parts.find(p => p.type === 'group');
    return g ? g.value : '';
  }
  let cachedMonths = null;
  function getMonthMap() {
    if (cachedMonths) return cachedMonths;
    const map = {};
    ['fr-FR', 'ar-DZ-u-nu-latn'].forEach(l => {
      for (let m = 0; m < 12; m++) {
        const dt = new Date(2026, m, 1);
        const s1 = dt.toLocaleDateString(l, { month: 'short' }).toLowerCase().replace(/\.$/, '');
        const s2 = dt.toLocaleDateString(l, { month: 'long' }).toLowerCase();
        map[s1] = m;
        map[s2] = m;
      }
    });
    cachedMonths = map;
    return map;
  }
  function parseLocalizedDate(rawText) {
    const s = normalizeDigits(rawText).trim();
    if (!s) return null;
    const iso = /^(\d{4})-(\d{2})-(\d{2})(?:\b|[^0-9])/.exec(s);
    if (iso) return Date.UTC(+iso[1], +iso[2] - 1, +iso[3]);
    const ym = /^(\d{4})-(\d{2})$/.exec(s);
    if (ym) return Date.UTC(+ym[1], +ym[2] - 1, 1);
    const dm = /^(\d{1,2})\s+([^\d\s,،]+)\.?\s+(\d{2,4})(?:\s|$)/.exec(s);
    if (dm) {
      const m = getMonthMap()[dm[2].toLowerCase().replace(/\.$/, '')];
      if (m != null) {
        let y = +dm[3];
        if (y < 100) y += 2000;
        return Date.UTC(y, m, +dm[1]);
      }
    }
    const my = /^([^\d\s,،]+)\.?\s+(\d{2,4})$/.exec(s);
    if (my) {
      const m = getMonthMap()[my[1].toLowerCase().replace(/\.$/, '')];
      if (m != null) {
        let y = +my[2];
        if (y < 100) y += 2000;
        return Date.UTC(y, m, 1);
      }
    }
    return null;
  }
  function parseNumericValue(rawText, isNumericCol) {
    const s0 = normalizeDigits(rawText).trim();
    if (!s0) return null;
    const m = /^([+-]?\s*\d[\d\s\u00a0\u202f.,]*)(.*)$/.exec(s0);
    if (!m) return null;
    const tail = m[2].trim();
    if (tail && !/^(%|da|دج|kg|كغ|l|ل|g|غ|j|ي|mois|شهر|t|ط|ha|هـ)(?=$|\s|[.,/)\u060c])/i.test(tail)) {
      if (!isNumericCol || !/^(\(|\/)/.test(tail)) return null;
    }
    let numStr = m[1].replace(/[\s\u00a0\u202f]+/g, '');
    if (!numStr || numStr === '+' || numStr === '-') return null;
    const hasDot = numStr.indexOf('.') !== -1;
    const hasComma = numStr.indexOf(',') !== -1;
    const group = localeGroupSep();
    if (hasDot && hasComma) {
      if (numStr.lastIndexOf(',') > numStr.lastIndexOf('.')) {
        numStr = numStr.replace(/\./g, '').replace(/,/g, '.');
      } else {
        numStr = numStr.replace(/,/g, '');
      }
    } else if (hasComma) {
      if (group === ',' && /^[+-]?[1-9]\d{0,2}(,\d{3})+$/.test(numStr)) {
        numStr = numStr.replace(/,/g, '');
      } else {
        numStr = numStr.replace(/,/g, '.');
      }
    } else if (hasDot) {
      if (group === '.' && /^[+-]?[1-9]\d{0,2}(\.\d{3})+$/.test(numStr)) {
        numStr = numStr.replace(/\./g, '');
      } else if ((numStr.match(/\./g) || []).length > 1) {
        numStr = numStr.replace(/\./g, '');
      }
    }
    const n = Number(numStr);
    return Number.isFinite(n) ? n : null;
  }
  function cellAtColumn(tr, colIndex) {
    let idx = 0;
    const cells = tr.children;
    for (let i = 0; i < cells.length; i++) {
      const td = cells[i];
      const span = Math.max(1, Number(td.getAttribute('colspan') || 1));
      if (colIndex >= idx && colIndex < idx + span) return { td, spanned: span > 1 };
      idx += span;
    }
    return { td: null, spanned: false };
  }
  function extractCellSortValue(td, isNumericCol) {
    if (!td) return { type: 'empty', val: null };
    if (td.hasAttribute('data-sort-val')) {
      const attr = td.getAttribute('data-sort-val');
      if (attr === '' || attr === '—') return { type: 'empty', val: null };
      const numAttr = Number(attr);
      if (Number.isFinite(numAttr)) return { type: 'num', val: numAttr };
      const dtAttr = parseLocalizedDate(attr);
      if (dtAttr != null) return { type: 'num', val: dtAttr };
      return { type: 'str', val: attr };
    }
    const inp = td.querySelector('input');
    if (inp) {
      if (inp.type === 'checkbox') return { type: 'num', val: inp.checked ? 1 : 0 };
      const iv = String(inp.value == null ? '' : inp.value).trim();
      if (iv === '') return { type: 'empty', val: null };
      if (inp.type === 'number') {
        const n = Number(iv);
        return Number.isFinite(n) ? { type: 'num', val: n } : { type: 'empty', val: null };
      }
      if (inp.type === 'date') {
        const dt = parseLocalizedDate(iv);
        return dt != null ? { type: 'num', val: dt } : { type: 'str', val: iv };
      }
      const n = parseNumericValue(iv, isNumericCol);
      if (n != null) return { type: 'num', val: n };
      return { type: 'str', val: iv };
    }
    const sel = td.querySelector('select');
    if (sel) {
      const opt = sel.options && sel.selectedIndex >= 0 ? sel.options[sel.selectedIndex] : null;
      const sv = opt ? opt.textContent.trim() : '';
      return sv === '' || sv === '—' ? { type: 'empty', val: null } : { type: 'str', val: sv };
    }
    let text = td.textContent.trim();
    if (!text) {
      const bar = td.querySelector('.bar i[style*="width"]');
      if (bar) {
        const w = parseFloat(bar.style.width);
        if (Number.isFinite(w)) return { type: 'num', val: w };
      }
      return { type: 'empty', val: null };
    }
    if (text === '—' || text === '-' || text === '–') return { type: 'empty', val: null };
    const dt = parseLocalizedDate(text);
    if (dt != null) return { type: 'num', val: dt };
    const n = parseNumericValue(text, isNumericCol);
    if (n != null) return { type: 'num', val: n };
    return { type: 'str', val: text };
  }
  function isPinnedBottomRow(tr, headerCols) {
    if (tr.hasAttribute('data-no-sort')) return true;
    if (tr.children.length === 1 && Number(tr.children[0].getAttribute('colspan') || 1) >= headerCols) return true;
    return false;
  }
  function tableSortKey(table, mainRoot) {
    const route = (location.hash || '#/dashboard').split('?')[0];
    const sec = table.closest('section, .panel');
    const headingEl = sec ? sec.querySelector('h2, h3') : null;
    const heading = headingEl ? headingEl.textContent.trim() : '';
    const tab = mainRoot ? mainRoot.querySelector('.tabs button[aria-selected="true"]') : null;
    const tabTxt = tab ? tab.textContent.trim() : '';
    const ths = $$('thead tr:first-child th', table).map(th => th.textContent.replace(/[▲▼⇅]/g, '').trim()).join('|');
    const tables = mainRoot ? $$('table.t', mainRoot) : [];
    const tIdx = tables.indexOf(table);
    return [route, tabTxt, heading, tIdx, ths].join('::');
  }
  function sortTableElement(table, colIndex, dir) {
    const tbody = table.tBodies && table.tBodies[0];
    const headRow = table.tHead && table.tHead.rows && table.tHead.rows[0];
    if (!tbody || !headRow) return;
    const ths = Array.from(headRow.children);
    const th = ths[colIndex];
    if (!th) return;
    const isNumCol = th.classList.contains('n');
    const allRows = Array.from(tbody.rows);
    const sortable = [];
    const pinned = [];
    allRows.forEach((tr, origIdx) => {
      if (isPinnedBottomRow(tr, ths.length)) {
        pinned.push(tr);
      } else {
        const { td } = cellAtColumn(tr, colIndex);
        sortable.push({ tr, origIdx, v: extractCellSortValue(td, isNumCol) });
      }
    });
    if (sortable.length > 1) {
      const currentLocale = loc();
      sortable.sort((a, b) => {
        const va = a.v, vb = b.v;
        if (va.type === 'empty' && vb.type === 'empty') return a.origIdx - b.origIdx;
        if (va.type === 'empty') return 1;
        if (vb.type === 'empty') return -1;
        let cmp = 0;
        if (va.type === 'num' && vb.type === 'num') {
          cmp = va.val - vb.val;
        } else {
          cmp = String(va.val).localeCompare(String(vb.val), currentLocale, { numeric: true, sensitivity: 'base' });
        }
        if (cmp === 0) return a.origIdx - b.origIdx;
        return cmp * dir;
      });
    }
    const ordered = sortable.map(item => item.tr).concat(pinned);
    const alreadyOrdered = ordered.length === allRows.length && ordered.every((tr, i) => tr === allRows[i]);
    tableSorting = true;
    try {
      if (!alreadyOrdered) {
        const frag = document.createDocumentFragment();
        ordered.forEach(tr => frag.appendChild(tr));
        tbody.appendChild(frag);
      }
      ths.forEach((h, idx) => {
        if (idx === colIndex) h.setAttribute('aria-sort', dir > 0 ? 'ascending' : 'descending');
        else h.removeAttribute('aria-sort');
      });
    } finally {
      tableSorting = false;
    }
  }
  function defaultDirForColumn(table, th, colIndex) {
    const label = th.textContent.replace(/[▲▼⇅]/g, '').trim();
    if (label === '#' || label === 'N°') return 1;
    if (th.classList.contains('n')) return -1;
    const tbody = table.tBodies && table.tBodies[0];
    if (tbody) {
      const rows = Array.from(tbody.rows).filter(tr => !isPinnedBottomRow(tr, th.parentElement.children.length));
      let numHits = 0, nonEmpty = 0;
      for (let i = 0; i < Math.min(rows.length, 10); i++) {
        const { td } = cellAtColumn(rows[i], colIndex);
        const v = extractCellSortValue(td, false);
        if (v.type !== 'empty') {
          nonEmpty++;
          if (v.type === 'num') numHits++;
        }
      }
      if (nonEmpty > 0 && numHits === nonEmpty) return -1;
    }
    return 1;
  }
  const TABLE_MAX_VISIBLE_ROWS = 8;
  let tableResizeBound = false;
  let tableResizeRaf = 0;

  function applyTableRowCap(table) {
    const wrap = table && table.closest ? table.closest('.table-wrap') : null;
    if (!wrap) return;
    if (
      table.closest('.gt-print-overlay')
      || table.closest('.gt-print-doc')
      || table.closest('.gt-swal-info')
      || table.hasAttribute('data-no-row-cap')
      || wrap.hasAttribute('data-no-row-cap')
    ) {
      wrap.classList.remove('is-row-capped');
      wrap.classList.add('is-short-table');
      if (wrap.dataset.gtAutoCap === '1') {
        wrap.style.maxHeight = '';
        delete wrap.dataset.gtAutoCap;
      }
      return;
    }

    const tbody = table.tBodies && table.tBodies[0];
    const rows = tbody ? Array.from(tbody.rows) : [];
    const customInline = Boolean(wrap.style.maxHeight) && wrap.dataset.gtAutoCap !== '1';

    if (rows.length <= TABLE_MAX_VISIBLE_ROWS) {
      wrap.classList.add('is-short-table');
      wrap.classList.remove('is-row-capped');
      if (wrap.dataset.gtAutoCap === '1') {
        wrap.style.maxHeight = '';
        delete wrap.dataset.gtAutoCap;
      }
      return;
    }

    wrap.classList.remove('is-short-table');
    wrap.classList.add('is-row-capped');
    if (customInline) return;

    const lastVisible = rows[TABLE_MAX_VISIBLE_ROWS - 1];
    if (lastVisible && lastVisible.offsetHeight > 0) {
      const headEl = table.tHead;
      const headH = headEl ? (headEl.getBoundingClientRect().height || headEl.offsetHeight || 0) : 0;
      let rowsH = 0;
      for (let i = 0; i < TABLE_MAX_VISIBLE_ROWS; i++) {
        const r = rows[i];
        rowsH += (r.getBoundingClientRect ? r.getBoundingClientRect().height : 0) || r.offsetHeight || 0;
      }
      if (rowsH > 0) {
        const exactPx = Math.max(240, Math.ceil(headH + rowsH + 2));
        wrap.style.maxHeight = exactPx + 'px';
        wrap.dataset.gtAutoCap = '1';
      }
    }
  }

  function enhanceTables(root) {
    const scope = root || $('#main');
    if (!scope || tableSorting) return;
    const mainRoot = $('#main');
    $$('table.t', scope).forEach(table => {
      applyTableRowCap(table);
      if (table.closest('.gt-print-overlay') || table.dataset.gtSortIgnore === '1') return;
      const headRow = table.tHead && table.tHead.rows && table.tHead.rows[0];
      const tbody = table.tBodies && table.tBodies[0];
      if (!headRow || !tbody) return;
      // Skip tables already controlled by custom [data-sort] buttons (e.g., Herd page)
      if (headRow.querySelector('[data-sort]')) {
        Array.from(headRow.children).forEach(th => {
          if (th.querySelector('[data-sort]')) th.classList.add('gt-sortable');
        });
        return;
      }
      const ths = Array.from(headRow.children);
      if (ths.some(th => Number(th.getAttribute('colspan') || 1) > 1 || Number(th.getAttribute('rowspan') || 1) > 1)) return;

      if (!table.dataset.gtSortableBound) {
        table.dataset.gtSortableBound = '1';
        tableSorting = true;
        try {
          ths.forEach((th, colIndex) => {
            const label = th.textContent.trim();
            if (!label || th.querySelector('button, input, select, a')) return;
            th.classList.add('gt-sortable');
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.dataset.gtSortCol = String(colIndex);
            while (th.firstChild) btn.appendChild(th.firstChild);
            th.appendChild(btn);
          });
        } finally {
          tableSorting = false;
        }
        headRow.addEventListener('click', ev => {
          const btn = ev.target.closest('button[data-gt-sort-col]');
          if (!btn || !headRow.contains(btn)) return;
          ev.preventDefault();
          ev.stopPropagation();
          const colIndex = Number(btn.dataset.gtSortCol);
          const th = ths[colIndex];
          if (!th) return;
          const key = tableSortKey(table, mainRoot);
          const cur = tableSortState.get(key);
          const dir = (cur && cur.colIndex === colIndex) ? -cur.dir : defaultDirForColumn(table, th, colIndex);
          tableSortState.set(key, { colIndex, dir });
          sortTableElement(table, colIndex, dir);
          applyTableRowCap(table);
        });
      }
      const saved = tableSortState.get(tableSortKey(table, mainRoot));
      if (saved && saved.colIndex < ths.length) {
        sortTableElement(table, saved.colIndex, saved.dir);
        applyTableRowCap(table);
      }
    });
  }
  function ensureTableObserver(main) {
    if (tableObserver || !main || !window.MutationObserver) return;
    tableObserver = new MutationObserver(() => {
      if (tableSorting) return;
      enhanceTables(main);
    });
    tableObserver.observe(main, { childList: true, subtree: true });
    if (!tableResizeBound && typeof window !== 'undefined' && window.addEventListener) {
      tableResizeBound = true;
      window.addEventListener('resize', () => {
        if (tableResizeRaf) return;
        const schedule = typeof requestAnimationFrame === 'function'
          ? requestAnimationFrame
          : (fn => setTimeout(fn, 60));
        tableResizeRaf = schedule(() => {
          tableResizeRaf = 0;
          const curMain = $('#main');
          if (curMain) $$('table.t', curMain).forEach(applyTableRowCap);
        });
      });
    }
  }
  GT.enhanceTables = enhanceTables;
  GT.applyTableRowCap = applyTableRowCap;

  Object.assign(AC, { TABLE_MAX_VISIBLE_ROWS, applyTableRowCap, tableSortState, ARABIC_DIGITS, normalizeDigits, localeGroupSep, getMonthMap, parseLocalizedDate, parseNumericValue, cellAtColumn, extractCellSortValue, isPinnedBottomRow, tableSortKey, sortTableElement, defaultDirForColumn, enhanceTables, ensureTableObserver });
})();
