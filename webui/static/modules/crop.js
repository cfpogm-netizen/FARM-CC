/* Module cultures (#/crop) — extrait de farm_modules.js (comportement inchangé). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que farm_modules.js
  const { GT, html, raw, t, fmt, icon, $, P, call, GROWTH_STAGES, STAGE_LABEL, CARE_LABELS, spName, isCheckedVal } = FMC;

  P.crop = {
    title: (d) => (d && d.crop ? spName(d.crop) : t('Culture')),
    async load(code) {
      const c = String(code || 'alfalfa');
      const [overview, wh] = await Promise.all([
        call('crop_overview', c),
        call('warehouse_overview', '', false).catch(() => ({ items: [] })),
      ]);
      return Object.assign({}, overview, { warehouseItems: (wh && wh.items) || [] });
    },
    view(d) {
      if (!d || !d.crop) return GT.empty(t('Culture introuvable'), '');
      const crop = d.crop;
      const sum = d.kpis || {};
      const cultivations = d.cultivations || [];
      const careLogs = d.care_logs || [];
      const harvests = d.harvests || [];
      const name = spName(crop);

      return html`
        ${GT.head(html`<span class="sp-title-ic">${icon(crop.icon || 'sprout')}</span> ${name}`,
          t('Gestion des parcelles, calendrier cultural, calculateur de rendement et export vers l’entrepôt.'),
          html`<button type="button" class="btn primary" data-add-plot>${icon('plus')}${t('Nouvelle parcelle')}</button><button type="button" class="btn" data-add-care>${icon('plus')}${t('Intervention / Arrosage')}</button>`)}
        <dl class="kpi-strip">
          <div><dt>${t('Parcelles actives')}</dt><dd>${fmt.int(sum.active_plots || 0)}</dd></div>
          <div><dt>${t('Surface cultivée')}</dt><dd>${fmt.num(sum.total_area_ha || 0, 2)}<small>${t('ha')}</small></dd></div>
          <div><dt>${t('Coût cultural total')}</dt><dd>${fmt.int(sum.total_cost || 0)}<small>${t('DA')}</small></dd></div>
          <div><dt>${t('Production nette récoltée')}</dt><dd style="color:var(--green)">${fmt.num(sum.total_net_yield_kg || 0, 1)}<small>${t('kg')}</small></dd></div>
        </dl>

        ${GT.section(t('Parcelles cultivées'), html`
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Parcelle')}</th><th class="n">${t('Surface (ha)')}</th><th>${t('Semis')}</th><th>${t('Récolte prévue')}</th><th>${t('Stade')}</th><th class="n">${t('Rendement attendu (kg/ha)')}</th><th></th></tr></thead>
            <tbody>
              ${cultivations.length ? cultivations.map(c => html`<tr class="static">
                <td><b>${c.field_name}</b></td>
                <td class="n">${fmt.num(c.area_ha, 2)}</td>
                <td>${fmt.date(c.planting_date)}</td>
                <td>${c.expected_harvest_date ? fmt.date(c.expected_harvest_date) : '—'}</td>
                <td><span class="stage-pill stage-${c.growth_stage}">${t(STAGE_LABEL[c.growth_stage] || c.growth_stage)}</span></td>
                <td class="n">${fmt.num(c.expected_yield_rate || 0, 0)}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small" data-edit-plot="${c.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ghost" data-del-plot="${c.id}">${t('Supprimer')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune parcelle enregistrée'), t('Ajoutez une parcelle pour planifier le semis et la récolte.'))}</td></tr>`}
            </tbody>
          </table></div>
        `)}

        ${GT.section(t('Calculateur de rendement & Enregistrement de récolte'), html`
          <div class="panel">
            <div class="calc-grid">
              <div class="fld"><label for="hc-plot">${t('Parcelle')}</label>
                <select id="hc-plot" class="field-in">
                  ${cultivations.length
                    ? cultivations.map(c => html`<option value="${c.id}" data-area="${c.area_ha}" data-rate="${c.expected_yield_rate || crop.expected_yield_per_ha || 0}">${c.field_name} (${fmt.num(c.area_ha, 2)} ha)</option>`)
                    : html`<option value="">${t('Aucune parcelle (ajoutez une parcelle d’abord)')}</option>`}
                </select>
              </div>
              <div class="fld"><label for="hc-date">${t('Date de récolte')}</label><input id="hc-date" type="date" class="field-in" value="${GT.today()}"></div>
              <div class="fld"><label for="hc-area">${t('Surface récoltée (ha)')}</label><input id="hc-area" type="number" step="0.01" class="field-in" value="${cultivations[0] ? cultivations[0].area_ha : 1}"></div>
              <div class="fld"><label for="hc-rate">${t('Rendement estimé (kg/ha)')}</label><input id="hc-rate" type="number" step="10" class="field-in" value="${cultivations[0] ? (cultivations[0].expected_yield_rate || crop.expected_yield_per_ha || 5000) : (crop.expected_yield_per_ha || 5000)}"></div>
              <div class="fld"><label for="hc-gross">${t('Poids brut récolté (kg)')}</label><input id="hc-gross" type="number" step="1" class="field-in" placeholder="${t('Auto = surface × taux')}"></div>
              <div class="fld"><label for="hc-bales">${t('Nombre de bottes / balles')}</label><input id="hc-bales" type="number" step="1" class="field-in" value="0"></div>
              <div class="fld"><label for="hc-moisture">${t('Humidité (%)')}</label><input id="hc-moisture" type="number" step="0.1" class="field-in" value="14"></div>
              <div class="fld"><label for="hc-loss">${t('Pertes (%)')}</label><input id="hc-loss" type="number" step="0.1" class="field-in" value="2"></div>
              <div class="fld"><label for="hc-cost">${t('Coût récolte additionnel (DA)')}</label><input id="hc-cost" type="number" step="10" class="field-in" value="0"></div>
            </div>
            <div class="calc-result-bar" id="hc-preview">
              <div><small>${t('Attendu')}</small><b id="hcp-exp">—</b></div>
              <div><small>${t('Brut')}</small><b id="hcp-gross">—</b></div>
              <div><small>${t('Rendement net')}</small><b id="hcp-net" style="color:var(--green)">—</b></div>
              <div><small>${t('Écart')}</small><b id="hcp-var">—</b></div>
              <div><small>${t('Coût / kg')}</small><b id="hcp-cpkg">—</b></div>
            </div>
            <div class="form-foot" style="margin-top:12px">
              <button type="button" class="btn primary" data-record-harvest ${!cultivations.length ? raw('disabled') : ''}>${icon('save')}${t('Enregistrer la récolte')}</button>
            </div>
          </div>
        `)}

        ${GT.section(t('Récoltes & Export vers l’entrepôt'), html`
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Date')}</th><th>${t('Parcelle')}</th><th class="n">${t('Brut (kg)')}</th><th class="n">${t('Net (kg)')}</th><th class="n">${t('Humidité')}</th><th class="n">${t('Bottes')}</th><th>${t('Entrepôt')}</th><th></th></tr></thead>
            <tbody>
              ${harvests.length ? harvests.map(h => html`<tr class="static">
                <td>${fmt.date(h.harvest_date)}</td>
                <td>${h.field_name || '—'}</td>
                <td class="n">${fmt.num(h.gross_harvested_kg, 1)}</td>
                <td class="n"><b>${fmt.num(h.net_yield_kg, 1)}</b></td>
                <td class="n">${fmt.num(h.moisture_pct, 1)} %</td>
                <td class="n">${fmt.int(h.bales_count || 0)}</td>
                <td>${h.exported_to_storage
                  ? html`<span class="pill green">${t('Exportée en stock')}</span>`
                  : html`<button type="button" class="btn small primary" data-export-wh="${h.id}">${icon('upload')}${t('Exporter vers l’entrepôt')}</button>`}</td>
                <td class="n">${h.exported_to_storage ? '' : html`<button type="button" class="btn small ghost" data-del-harvest="${h.id}">${t('Supprimer')}</button>`}</td>
              </tr>`) : html`<tr class="static"><td colspan="8">${GT.empty(t('Aucune récolte enregistrée'), t('Utilisez le calculateur ci-dessus pour enregistrer une récolte puis exportez-la vers l’entrepôt.'))}</td></tr>`}
            </tbody>
          </table></div>
        `)}

        ${GT.section(t('Interventions culturales (arrosage, fertilisation, soins)'), html`
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Date')}</th><th>${t('Parcelle')}</th><th>${t('Type')}</th><th>${t('Produit')}</th><th class="n">${t('Quantité')}</th><th class="n">${t('Coût (DA)')}</th><th></th></tr></thead>
            <tbody>
              ${careLogs.length ? careLogs.map(l => html`<tr class="static">
                <td>${fmt.date(l.log_date)}</td>
                <td>${l.field_name || '—'}</td>
                <td><b>${t(CARE_LABELS[l.log_type] || l.log_type)}</b></td>
                <td>${l.product_used || '—'}</td>
                <td class="n">${l.quantity != null ? `${fmt.num(l.quantity, 1)} ${l.unit || ''}` : '—'}</td>
                <td class="n">${fmt.int(l.cost || 0)}</td>
                <td class="n"><button type="button" class="btn small ghost" data-del-care="${l.id}">${t('Supprimer')}</button></td>
              </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune intervention enregistrée'), '')}</td></tr>`}
            </tbody>
          </table></div>
        `)}
      `;
    },
    bind(root, d) {
      if (!d || !d.crop) return;
      const crop = d.crop;
      const cultivations = d.cultivations || [];
      const whItems = d.warehouseItems || [];

      const updateCalc = () => {
        const area = Math.max(0, Number($('#hc-area', root).value) || 0);
        const rate = Math.max(0, Number($('#hc-rate', root).value) || 0);
        const grossRaw = $('#hc-gross', root).value;
        const exp = Math.round(area * rate * 100) / 100;
        const gross = grossRaw !== '' ? Math.max(0, Number(grossRaw) || 0) : exp;
        const moist = Math.max(0, Math.min(90, Number($('#hc-moisture', root).value) || 0));
        const loss = Math.max(0, Math.min(95, Number($('#hc-loss', root).value) || 0));
        const extraCost = Math.max(0, Number($('#hc-cost', root).value) || 0);
        const moistLoss = moist > 15 ? gross * ((moist - 15) / 100) : 0;
        const afterMoist = Math.max(0, gross - moistLoss);
        const net = Math.round(Math.max(0, afterMoist * (1 - loss / 100)) * 100) / 100;
        const vari = Math.round((net - exp) * 100) / 100;
        const cpkg = net > 0 && extraCost > 0 ? Math.round((extraCost / net) * 100) / 100 : 0;
        $('#hcp-exp', root).textContent = `${fmt.num(exp, 1)} kg`;
        $('#hcp-gross', root).textContent = `${fmt.num(gross, 1)} kg`;
        $('#hcp-net', root).textContent = `${fmt.num(net, 1)} kg`;
        $('#hcp-var', root).textContent = `${vari >= 0 ? '+' : ''}${fmt.num(vari, 1)} kg`;
        $('#hcp-cpkg', root).textContent = `${fmt.num(cpkg, 2)} DA/kg`;
      };
      const plotSel = $('#hc-plot', root);
      if (plotSel) {
        plotSel.onchange = () => {
          const opt = plotSel.options[plotSel.selectedIndex];
          if (opt && opt.value) {
            $('#hc-area', root).value = opt.dataset.area || '1';
            $('#hc-rate', root).value = opt.dataset.rate || '0';
          }
          updateCalc();
        };
      }
      ['#hc-area', '#hc-rate', '#hc-gross', '#hc-bales', '#hc-moisture', '#hc-loss', '#hc-cost'].forEach(sel => {
        const el = $(sel, root);
        if (el) el.addEventListener('input', updateCalc);
      });
      updateCalc();

      const openPlotModal = (existing) => {
        const cur = existing || {
          planting_date: GT.today(),
          area_ha: 1,
          growth_stage: 'seeded',
          expected_yield_rate: crop.expected_yield_per_ha || 0,
          status: 'active',
        };
        GT.form({
          title: existing ? t('Modifier la parcelle') : t('Nouvelle parcelle'),
          wide: true,
          values: cur,
          fields: [
            { name: 'field_name', label: t('Nom / Code de la parcelle'), required: true },
            { name: 'area_ha', type: 'number', step: '0.01', label: t('Surface (ha)'), required: true },
            { name: 'planting_date', type: 'date', label: t('Date de semis'), required: true },
            { name: 'expected_harvest_date', type: 'date', label: t('Date de récolte prévue') },
            { name: 'growth_stage', type: 'choice', label: t('Stade de croissance'), choices: GROWTH_STAGES.map(([v, l]) => ({ value: v, label: t(l) })) },
            { name: 'expected_yield_rate', type: 'number', step: '10', label: t('Rendement attendu (kg/ha)') },
            { name: 'production_cost', type: 'number', step: '10', label: t('Coût initial (DA)') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_crop_cultivation', { ...v, id: existing ? existing.id : undefined, crop_type_code: crop.code }),
          done: t('Parcelle enregistrée.'),
        });
      };

      const openCareModal = () => {
        if (!cultivations.length) {
          GT.alert(t('Parcelle requise'), t('Ajoutez d’abord une parcelle avant d’enregistrer une intervention.'), 'warning');
          return;
        }
        GT.form({
          title: t('Nouvelle intervention culturale'),
          wide: true,
          values: { log_date: GT.today(), log_type: 'irrigation', cultivation_id: cultivations[0].id, unit: 'kg', deduct_stock: 0 },
          fields: [
            { name: 'cultivation_id', type: 'choice', label: t('Parcelle'), required: true, choices: cultivations.map(c => ({ value: c.id, label: c.field_name })) },
            { name: 'log_date', type: 'date', label: t('Date'), required: true },
            { name: 'log_type', type: 'choice', label: t('Type d’intervention'), choices: Object.entries(CARE_LABELS).map(([value, lbl]) => ({ value, label: t(lbl) })) },
            { name: 'warehouse_item_id', type: 'choice', label: t('Produit en stock Entrepôt (optionnel)'), choices: [{ value: '', label: '—' }].concat(whItems.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit})` }))) },
            { name: 'product_used', label: t('Produit utilisé (si hors stock)') },
            { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité') },
            { name: 'unit', label: t('Unité') },
            { name: 'cost', type: 'number', step: '1', label: t('Coût (DA)') },
            { name: 'deduct_stock', type: 'bool', label: t('Déduire du stock Entrepôt') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_crop_care', { ...v, deduct_stock: isCheckedVal(v.deduct_stock) }),
          done: t('Intervention culturale enregistrée.'),
        });
      };

      $('[data-add-plot]', root).onclick = () => openPlotModal(null);
      $('[data-add-care]', root).onclick = openCareModal;

      const recBtn = $('[data-record-harvest]', root);
      if (recBtn) {
        recBtn.onclick = async (e) => {
          const cid = $('#hc-plot', root).value;
          if (!cid) {
            GT.alert(t('Parcelle requise'), t('Ajoutez d’abord une parcelle pour enregistrer une récolte.'), 'warning');
            return;
          }
          await GT.withSaving(e.currentTarget, async () => {
            const payload = {
              crop_type_code: crop.code,
              cultivation_id: +cid,
              harvest_date: $('#hc-date', root).value || GT.today(),
              area_harvested_ha: $('#hc-area', root).value || 0,
              yield_rate: $('#hc-rate', root).value || 0,
              gross_harvested_kg: $('#hc-gross', root).value !== '' ? $('#hc-gross', root).value : null,
              bales_count: $('#hc-bales', root).value || 0,
              moisture_pct: $('#hc-moisture', root).value || 0,
              loss_pct: $('#hc-loss', root).value || 0,
              production_cost: $('#hc-cost', root).value || 0,
            };
            await call('record_crop_harvest', payload);
            GT.toast(t('Récolte enregistrée.'));
            GT.refresh();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
        };
      }

      root.addEventListener('click', async (e) => {
        const ep = e.target.closest('[data-edit-plot]');
        if (ep) {
          const row = cultivations.find(x => String(x.id) === ep.dataset.editPlot);
          if (row) openPlotModal(row);
          return;
        }
        const dp = e.target.closest('[data-del-plot]');
        if (dp) {
          if (!await GT.confirm(t('Supprimer cette parcelle ?'), { danger: true })) return;
          try { await call('delete_crop_cultivation', +dp.dataset.delPlot); GT.toast(t('Parcelle supprimée.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const ew = e.target.closest('[data-export-wh]');
        if (ew) {
          const hid = +ew.dataset.exportWh;
          GT.form({
            title: t('Exporter la récolte vers l’entrepôt'),
            values: { location: 'Magasin principal', min_stock_threshold: 0 },
            fields: [
              { name: 'location', label: t('Emplacement de stockage') },
              { name: 'min_stock_threshold', type: 'number', step: '1', label: t('Seuil d’alerte stock bas (kg)') },
            ],
            onSubmit: v => call('export_harvest_to_storage', hid, v.location || '', Number(v.min_stock_threshold || 0)),
            done: t('Récolte transférée vers l’entrepôt.'),
          });
          return;
        }
        const dh = e.target.closest('[data-del-harvest]');
        if (dh) {
          if (!await GT.confirm(t('Supprimer cette récolte ?'), { danger: true })) return;
          try { await call('delete_crop_harvest', +dh.dataset.delHarvest); GT.toast(t('Récolte supprimée.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const dc = e.target.closest('[data-del-care]');
        if (dc) {
          if (!await GT.confirm(t('Supprimer cette intervention ?'), { danger: true })) return;
          try { await call('delete_crop_care', +dc.dataset.delCare); GT.toast(t('Intervention supprimée.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        }
      });
    },
  };

})();
