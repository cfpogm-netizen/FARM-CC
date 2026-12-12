/* Pages Généalogie, Rapports, Outils & À propos — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, tag, icon, P, call, chartLine, COLORS, num, head, btn, section, panel, REPORT_TYPE_LABELS, REPORT_KEY_LABELS, fmtReportValue, reportTables, reportSummaryHTML } = PageCommon;

  P.genealogy = {
    title: () => t('Généalogie'),
    load: id => call('genealogy', id || null),
    view(d, embedded) {
      const node = (n, side) => {
        if (!n) return '';
        const a = n.animal || {}, label = a.number || t('inconnu');
        return html`<ul class="pedigree"><li><span class="ped-card"><b>${label}</b>${a.birth_date ? html` <span class="muted">(${fmt.date(a.birth_date)})</span>` : ''}</span>${(n.dam || n.sire) ? html`<ul>
          ${n.dam ? html`<li class="rel"><span>${t('Mère')}</span>${node(n.dam, 'dam')}</li>` : ''}
          ${n.sire ? html`<li class="rel"><span>${t('Père')}</span>${node(n.sire, 'sire')}</li>` : ''}
        </ul>` : ''}</li></ul>`;
      };
      const actions = html`<button class="btn" data-print>${t('Imprimer')}</button>`;
      return html`${embedded === true ? html`<div class="toolbar">${actions}</div>` : head(t('Généalogie'), t('Arbre des origines sur trois générations et descendance avec GMQ.'), actions)}
        <div class="toolbar"><label for="ganimal"><b>${t('Animal')}</b></label><select class="field-in" id="ganimal">${d.animals.map(a => html`<option value="${a.id}" ${a.id === d.selected ? raw('selected') : ''}>${a.number}</option>`)}</select></div>
        ${section(t('Arbre généalogique (3 générations)'), d.pedigree ? node(d.pedigree) : html`<p class="muted">${t('Aucun animal sélectionné.')}</p>`)}
        ${section(t('Descendance (GMQ par catégorie)'), d.offspring.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Numéro')}</th><th>${t('Sexe')}</th><th>${t('Naissance')}</th><th>${t('Catégorie')}</th><th class="n">${t('GMQ (g/j)')}</th><th>${t('Statut')}</th></tr></thead><tbody>
          ${d.offspring.map(c => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${c.id}">${c.number}</a></td><td>${t(c.sex)}</td><td>${fmt.date(c.birth)}</td><td>${t(c.category)}</td><td class="n">${c.gmq == null ? '—' : fmt.int(c.gmq)}</td><td><span class="badge-soft ${c.status === 'OK' ? 'ok' : 'warn'}">${t(c.status)}</span></td></tr>`)}</tbody></table></div>`
          : html`<p class="muted">${t('Aucune descendance enregistrée.')}</p>`)}`;
    },
    bind(root, d) {
      $('#ganimal', root).addEventListener('change', e => {
        const embedded = GT.route && GT.route.name === 'herd' && GT.route.args[0] === 'genealogy';
        location.hash = (embedded ? '#/herd/genealogy/' : '#/genealogy/') + e.target.value;
      });
      $('[data-print]', root).onclick = () => GT.printTable(t('Généalogie'), '', [t('Animal'), t('Sexe'), t('Naissance'), t('Catégorie'), t('GMQ (g/j)')],
        d.offspring.map(c => [c.number, c.sex ? t(c.sex) : '', fmt.date(c.birth), c.category ? t(c.category) : '', c.gmq == null ? '' : fmt.int(c.gmq)]), false);
    },
  };

  P.reports = {
    title: () => t('Rapports'),
    async load(period, reference) {
      const d = await call('reports', period || 'monthly', reference || null);
      return d;
    },
    view(d) {
      const r = d.report, ind = r.indicators || {}, p = r.period;
      const pts = d.trend.map(x => ({ x: new Date(x.label.split('/').reverse().join('-') + '-01').getTime(), y: x.value || 0, iso: x.label, tip: `<b>${fmt.int(x.value || 0)} ${esc(t('L'))}</b> · ${esc(x.label)}` }));
      return html`${head(t('Rapports'), t('Rapport comparé au mois ou à la période précédente.'), html`
        <button class="btn primary" data-save-report>${t('Enregistrer')}</button><button type="button" class="btn" data-export="pdf">${icon('pdf')}${t('Exporter PDF')}</button><button class="btn" data-export="xlsx">Excel</button><button class="btn" data-print>${t('Imprimer')}</button>`)}
        <div class="toolbar"><select class="field-in" id="rtype">${d.types.map(x => html`<option value="${x.value}" ${x.value === d.period ? raw('selected') : ''}>${t(x.label)}</option>`)}</select>
          <input class="field-in" id="rref" type="date" value="${d.reference}" aria-label="${t('Date de référence')}">
          <span class="muted">${fmt.date(p.start)} → ${fmt.date(p.end)} · ${t('{n} jours', { n: p.days })}</span></div>
        <dl class="kpi-strip"><div><dt>${t('Effectif')}</dt><dd>${fmt.int(ind.head_count)}</dd></div><div><dt>${t('Lait total')}</dt><dd>${fmt.int(ind.milk_total)}<small>${t('L')}</small></dd></div><div><dt>${t('L / vache / jour')}</dt><dd>${fmt.num(ind.milk_per_cow_day, 2)}</dd></div><div><dt>${t('Marge')}</dt><dd style="color:${(ind.margin || 0) < 0 ? 'var(--red)' : 'inherit'}">${fmt.int(ind.margin)}<small>${t('DA')}</small></dd></div></dl>
        ${section(t('Tendance de la production'), html`${pts.length ? chartLine({ points: pts, area: true, color: COLORS.cow, height: 210, w: 620, xLabels: pts.map(p => ({ x: p.x, label: p.iso })), yFmt: v => fmt.int(v), label: t('Lait total') }) : html`<p class="muted">${t('Aucune donnée.')}</p>`}`)}
        ${reportTables(r)}
        ${d.comparison && d.comparison.length ? section(t('Comparaison avec la période précédente'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Indicateur')}</th><th class="n">${t('Valeur')}</th><th class="n">${t('Précédent')}</th><th class="n">${t('Écart')}</th></tr></thead><tbody>
          ${d.comparison.filter(c => typeof c.value !== 'object').map(c => html`<tr class="static"><td>${t(REPORT_KEY_LABELS[c.key] || c.key.replace(/_/g, ' '))}</td><td class="n">${fmtReportValue(c.value)}</td><td class="n">${fmtReportValue(c.previous)}</td><td class="n" style="color:${c.difference < 0 ? 'var(--red)' : 'inherit'}">${c.difference == null ? '—' : (c.difference > 0 ? '+' : '') + fmtReportValue(c.difference)}</td></tr>`)}</tbody></table></div>`) : ''}
        ${d.saved.length ? section(t('Rapports enregistrés'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Date')}</th><th>${t('Type')}</th><th>${t('Période')}</th><th></th></tr></thead><tbody>
          ${d.saved.map(x => html`<tr class="static"><td>${fmt.date(String(x.created_at || x.created || '').slice(0, 10))}</td><td>${t(REPORT_TYPE_LABELS[x.type] || x.type || '—')}</td><td>${x.period_start || ''} → ${x.period_end || ''}</td><td class="n"><button class="btn small" data-open-report="${x.id}">${t('Ouvrir')}</button></td></tr>`)}</tbody></table></div>`) : ''}`;
    },
    bind(root, d) {
      $('#rtype', root).addEventListener('change', e => { location.hash = '#/reports/' + e.target.value; });
      $('#rref', root).addEventListener('change', e => { location.hash = '#/reports/' + d.period + '/' + e.target.value; });
      $('[data-save-report]', root).onclick = async e => {
        await GT.withSaving(e.currentTarget, async () => {
          await call('save_report', d.period, d.reference);
          GT.toast(t('Rapport enregistré.'));
          GT.rerender();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      };
      $$('[data-export]', root).forEach(b => b.onclick = async () => {
        await GT.withSaving(b, async () => {
          if (b.dataset.export === 'pdf' && window.PdfExport) {
            await window.PdfExport.exportHerdReport(d);
            return;
          }
          const file = await call('export_report', d.period, d.reference, b.dataset.export);
          await GT.saveFile(file.name, file.mime, file.data);
        }, { label: t('Exportation…'), savedLabel: t('Exporté') });
      });
      $('[data-print]', root).onclick = () => GT.printDoc(
        t('Rapport {t}', { t: t(d.period_name) }),
        `${fmt.date(d.report.period.start)} → ${fmt.date(d.report.period.end)} · ${t('{n} jours', { n: d.report.period.days })}`,
        reportSummaryHTML(d.report, d.comparison),
        false
      );
      const body = root.querySelector('tbody');
      root.addEventListener('click', async e => {
        const open = e.target.closest('[data-open-report]'); if (!open) return;
        try {
          const res = await call('open_report', +open.dataset.openReport);
          GT.infoDialog(t('Rapport enregistré'), reportSummaryHTML(res.report, res.comparison), { wide: true });
        } catch (er) { GT.toast(er.message, { error: true }); }
      });
    },
  };

  P.tools = {
    title: () => t('Autres outils'),
    load: () => Promise.resolve({}),
    view() {
      const items = [
        ['#/ration', 'Rations', 'Calcul des rations et optimisation nutritionnelle selon les besoins INRA.'],
        ['#/fodder', 'Stock des fourrages', 'Planification des stocks par phase physiologique, cultures fourragères et fournisseurs.'],
        ['#/costs/cows', 'Coûts de production', 'Résultats et analyse par animal : coûts, ventes, marges et besoins.'],
        ['#/effectif', 'Effectif mensuel', 'Comptage par catégorie, naissances prévues, import et export Excel.'],
        ['#/reports', 'Rapports', 'Rapports comparés, export PDF et Excel.'],
        ['#/pens', 'Parcs', 'Occupation des parcs et déplacements des animaux.'],
        ['#/growth', 'Croissance', 'Courbes de croissance et GMQ par catégorie.'],
        ['#/genealogy', 'Généalogie', 'Pedigree et descendance.'],
        ['#/finance', 'Coûts et finances', 'Dépenses, recettes, marges et paiements laitiers.'],
        ['#/data', 'Toutes les données', 'Tables secondaires : aliments, groupes, alertes, campagnes, pesées, transactions.'],
        ['#/settings', 'Paramètres', 'Seuils d’alerte, durée de gestation, sauvegardes, langue.'],
      ];
      return html`${head(t('Autres outils'), t('Tous les outils de gestion, sans quitter l’interface web.'))}
        <div class="tool-list">${items.map(([to, n, d]) => html`<div><h3>${t(n)}</h3><p>${t(d)}</p><button class="btn dark" data-go="${to}">${t('Ouvrir')}</button></div>`)}</div>`;
    },
  };

  P.about = {
    title: () => t('À propos'),
    load: () => call('about'),
    view(d) {
      const features = d.sections.slice(1);
      return html`${head(t('À propos'), t('Version {v} — interface web.', { v: d.version }), html`<button class="btn primary" data-act="backup">${t('Sauvegarder maintenant')}</button>`)}
        <div class="about-hero">
          <img class="about-photo" src="assets/images/developer.jpg" alt="${t('Imad SAADAOUI')}" onerror="this.onerror=null;this.src='assets/images/icon.png';">
          <div class="about-meta">
            <h2>${t('Imad SAADAOUI')}</h2>
            <div class="about-role">${t('Créateur & Développeur')} · 2026</div>
            <p class="about-desc">${t('Animals farm — Application complète de gestion agricole et d’élevage multi-espèces, cultures, entrepôt et finance.')}</p>
            <div class="about-credit">
              <div>${t('Créé par Imad SAADAOUI 2026')}</div>
              <div class="about-contact" dir="ltr">0696398802<br>exaxeeae@gmail.com</div>
            </div>
          </div>
        </div>
        ${section(t('Fonctionnalités principales'), html`<div class="tool-list">${features.map(([title, lines]) => html`<div class="panel">
          <div class="panel-head"><h3>${t(title)}</h3></div>
          <div class="panel-body"><div class="stack">${lines.map(line => html`<p style="margin:0;color:var(--ink-2)">${t(line)}</p>`)}</div></div>
        </div>`)}</div>`)}
        ${section(t('Informations techniques'), panel('', html`<div class="table-wrap"><table class="t"><tbody>
          <tr class="static"><td><b>${t('Version')}</b></td><td>${d.version}</td></tr>
          <tr class="static"><td><b>${t('Version de l’API')}</b></td><td>${d.api_version}</td></tr>
          <tr class="static"><td><b>${t('Interface')}</b></td><td>${d.frontend === 'web' ? t('Interface web') : d.frontend === 'qtwebengine' ? t('Application bureau') : d.frontend}</td></tr>
          <tr class="static"><td><b>${t('Base de données')}</b></td><td>${d.db_path}</td></tr>
          <tr class="static"><td><b>${t('Date du jour')}</b></td><td>${fmt.date(d.today)}</td></tr></tbody></table></div>`))}`;
    },
  };

})();
