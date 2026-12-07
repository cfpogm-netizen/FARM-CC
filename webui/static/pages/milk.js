/* Pages Lait & Croissance — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, t, fmt, $, tag, icon, P, call, chartBars, COLORS, num, head, btn, section, panel, moreBtn } = PageCommon;

  P.milk = {
    title: (d) => (d && d.kind === 'growth' ? `${t('Production')} — ${t('Croissance')}` : t('Production')),
    async load(kind, arg) {
      if (kind === 'growth') return { kind: 'growth', growth: await P.growth.load(arg) };
      return Object.assign({ kind: 'milk' }, await call('milk'));
    },
    view(d) {
      const cowsBar = (tabKey) => (globalThis.FarmLegoBlocks && globalThis.FarmLegoBlocks.renderCowsSectionBar)
        ? globalThis.FarmLegoBlocks.renderCowsSectionBar(tabKey) : '';
      const tabs = html`<div class="tabs" role="tablist" style="margin-bottom:16px">
        <button type="button" role="tab" aria-selected="${d.kind !== 'growth'}" data-go="#/milk">${t('Lait')}</button>
        <button type="button" role="tab" aria-selected="${d.kind === 'growth'}" data-go="#/milk/growth">${t('Croissance')}</button>
      </div>`;
      if (d.kind === 'growth') {
        return html`${head(t('Production'), t('GMQ par catégorie, pesées et âge à la première IA.'), '')}
          ${cowsBar('growth')}
          <div class="toolbar">${tabs}</div>
          ${P.growth.view(d.growth, true)}`;
      }
      const monthName = i => new Date(2000, i, 1).toLocaleDateString(I18N.lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR', { month: 'long' });
      const m = d.monthly, mx = Math.max(1, ...d.ranking.map(r => r.avg7 || 0));
      const RANK_MAX = 7;
      return html`${head(t('Production'), d.recent_avg != null ? t('Moyenne récente : {v} L par vache et par jour.', { v: fmt.num(d.recent_avg) }) : t("Aucune donnée de lait récente."), html`${btn('herdmilk', t('Lait du jour'), 'primary', 'plus')}${btn('cowmilk', t("Lait d'une vache"))}<button class="btn" data-go="#/data/milk">${t('Gérer les saisies')}</button><button class="btn" data-import-milk>${t('Importer des relevés')}</button><button type="button" class="btn" data-export-milk-pdf>${icon('pdf')}${t('Exporter PDF')}</button>`)}
        ${cowsBar('prod:milk')}
        <div class="toolbar">${tabs}</div>
        <div id="milk-intervention-slot"></div>
        ${section(t('Tendances de production laitière'), html`<div id="milk-trends-root"></div>`)}
        <div class="cols two">
          ${panel(t('Année {y}', { y: d.year }), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Mois')}</th><th class="n">${t('Jours saisis')}</th><th class="n">${t('Vaches en lactation')}</th><th class="n">${t('Lait livré (L)')}</th><th class="n">${t('L par vache et par jour')}</th></tr></thead><tbody>
            ${m.months.map((x, i) => html`<tr style="cursor:default"><td>${monthName(i)}</td><td class="n">${x.days ? x.days : '—'}</td><td class="n">${fmt.int(x.lactating)}</td><td class="n">${fmt.int(x.delivered)}</td><td class="n">${fmt.num(x.avg, 2)}</td></tr>`)}</tbody></table></div>`,
            { cls: 'fixed-panel', foot: m.avg_day ? html`<span class="muted">${t('Moyenne annuelle : {a} L par vache et par jour, soit environ {b} L par lactation.', { a: fmt.num(m.avg_day, 1), b: fmt.int(m.l_per_cow_year) })}</span>` : '' })}
          ${panel(t('Vaches les plus productives'), d.ranking.length ? html`<div class="rank">${d.ranking.slice(0, RANK_MAX).map(r => html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${r.id}">${r.number}</a><div class="bar"><i style="width:${Math.round((r.avg7 || 0) / mx * 100)}%"></i></div><span class="num">${fmt.num(r.avg7)} ${t('L')}</span>`)}</div>` : GT.empty(t('Pas de relevé individuel'), t("Saisissez le lait d'une vache pour voir le classement.")),
            { cls: 'fixed-panel', aside: d.ranking.length ? `${d.ranking.length}` : '', foot: html`<span class="muted">${t('Moyenne des 7 derniers jours, relevés individuels.')}</span>${moreBtn('milk-rank', d.ranking.length, RANK_MAX)}` })}
        </div>`;
    },
    bind(root, d) {
      if (d.kind === 'growth') return;
      const trendsHost = $('#milk-trends-root', root);
      if (trendsHost && window.MilkTrends) {
        window.MilkTrends.mount(trendsHost, {
          trends: d.trends,
          recentAvg: d.recent_avg,
          onLogMilk: () => {
            const btnEl = $('[data-open="herdmilk"]', root);
            if (btnEl) btnEl.click();
          },
        });
      }
      const b = $('[data-import-milk]', root);
      if (b) b.onclick = () => importCsv('milk', b);
      const pdfBtn = $('[data-export-milk-pdf]', root);
      if (pdfBtn) pdfBtn.onclick = () => window.PdfExport && GT.withSaving(pdfBtn, () => window.PdfExport.exportMilkReport(d), { label: t('Exportation…'), savedLabel: t('Exporté') });
      root.addEventListener('click', e => {
        const more = e.target.closest('[data-more="milk-rank"]');
        if (!more) return;
        const mx = Math.max(1, ...d.ranking.map(r => r.avg7 || 0));
        GT.openListModal(t('Liste complète — {t}', { t: t('Vaches les plus productives') }),
          `<div class="rank">${d.ranking.map(r => html`<a class="tag sm p-open" style="pointer-events:auto" href="#/animal/cow/${r.id}">${r.number}</a><div class="bar"><i style="width:${Math.round((r.avg7 || 0) / mx * 100)}%"></i></div><span class="num">${fmt.num(r.avg7)} ${t('L')}</span>`.s).join('')}</div>`, true);
      });
      if (GT.runInterventions && d.trends && Array.isArray(d.trends.daily) && d.trends.daily.length >= 6) {
        const series = d.trends.daily;
        const recent = series.slice(-3).map(x => Number(x.per_cow || x.total || 0)).filter(v => v > 0);
        const base = series.slice(-10, -3).map(x => Number(x.per_cow || x.total || 0)).filter(v => v > 0);
        if (recent.length && base.length) {
          const avgR = recent.reduce((a, b) => a + b, 0) / recent.length;
          const avgB = base.reduce((a, b) => a + b, 0) / base.length;
          const dropPct = avgB > 0 ? Math.max(0, Math.round(((avgB - avgR) / avgB) * 1000) / 10) : 0;
          GT.runInterventions('milk_save', { milk_drop_pct_vs_7d: dropPct }, $('#milk-intervention-slot', root));
        }
      }
    },
    unmount(root) {
      const trendsHost = $('#milk-trends-root', root);
      if (trendsHost && window.MilkTrends) {
        window.MilkTrends.unmount(trendsHost);
      }
    },
  };

  P.growth = {
    title: () => t('Croissance'),
    async load() {
      const [data, spec] = await Promise.all([call('growth'), call('form_spec', 'weights')]);
      return Object.assign({}, data, { spec });
    },
    view(d, embedded) {
      const series = d.series || [], below = series.filter(x => x.status === 'Sous cible').length;
      const avg = series.length ? series.reduce((s, x) => s + x.gmq, 0) / series.length : null;
      const actions = html`${btn('weight', t('Nouvelle pesée'), 'primary', 'plus')}<button class="btn" data-go="#/data/weights">${t('Gérer les pesées')}</button>`;
      return html`${embedded === true ? html`<div class="toolbar">${actions}</div>` : head(t('Croissance'), t('GMQ par catégorie, pesées et âge à la première IA.'), actions)}
        <dl class="kpi-strip three"><div><dt>${t('Animaux suivis')}</dt><dd>${fmt.int(series.length)}</dd></div><div><dt>${t('GMQ moyen')}</dt><dd>${avg == null ? '—' : fmt.int(avg)}<small>${t('g/j')}</small></dd></div><div><dt>${t('Sous la cible')}</dt><dd style="color:${below ? 'var(--red)' : 'inherit'}">${fmt.int(below)}</dd></div></dl>
        <div class="cols two">
          ${section(t('Moyenne par catégorie'), d.groups.length ? html`${chartBars({ items: d.groups.map(g => ({ label: t(g.category), values: [g.gmq, g.target || 0] })), colors: [COLORS.cow, COLORS.hay], height: 220, w: 520, label: t('GMQ par catégorie') })}
            <div class="table-wrap"><table class="t"><thead><tr><th>${t('Catégorie')}</th><th class="n">${t('GMQ (g/j)')}</th><th class="n">${t('Cible')}</th></tr></thead><tbody>${d.groups.map(g => html`<tr class="static"><td>${t(g.category)}</td><td class="n">${fmt.int(g.gmq)}</td><td class="n">${g.target == null ? '—' : fmt.int(g.target)}</td></tr>`)}</tbody></table></div>` : GT.empty(t('Pas assez de pesées'), t('Deux pesées par animal sont nécessaires pour calculer le GMQ.')))}
          ${section(t('Animaux suivis'), series.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Animal')}</th><th>${t('Catégorie')}</th><th class="n">${t('GMQ (g/j)')}</th><th class="n">${t('Cible')}</th><th>${t('Statut')}</th></tr></thead><tbody>
            ${series.slice().sort((a, b) => a.number.localeCompare(b.number)).map(x => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/${x.kind}/${x.id}">${x.number}</a></td><td>${t(x.category)}</td><td class="n">${fmt.int(x.gmq)}</td><td class="n">${x.target == null ? '—' : fmt.int(x.target)}</td><td><span class="badge-soft ${x.status === 'OK' ? 'ok' : 'warn'}">${t(x.status)}</span></td></tr>`)}</tbody></table></div>` : html`<p class="muted">${t('Aucun animal avec deux pesées.')}</p>`)}</div>
        </div>
        ${d.heifers.length ? section(t('Âge à la première IA et coûts des génisses'), html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Génisse')}</th><th>${t('Naissance')}</th><th>${t('Première IA')}</th><th class="n">${t('Âge (jours)')}</th><th class="n">${t('Coûts (DA)')}</th></tr></thead><tbody>
          ${d.heifers.map(h => html`<tr class="static"><td><a class="tag sm p-open" style="pointer-events:auto" href="#/animal/heifer/${h.id}">${h.number}</a></td><td>${fmt.date(h.birth)}</td><td>${fmt.date(h.first_ai)}</td><td class="n">${fmt.int(h.age_days)}</td><td class="n">${fmt.int(h.costs)}</td></tr>`)}</tbody></table></div>`) : ''}`;
    },
  };

})();
