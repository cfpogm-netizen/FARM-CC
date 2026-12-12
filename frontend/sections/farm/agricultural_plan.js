/* Plan agricole administratif (#/agricultural_plan). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return;
  const { GT, html, t, fmt, icon, $, P, call } = FMC;

  const STATUS_LABELS = {
    planned: 'Planifiée',
    in_progress: 'En cours',
    completed: 'Terminée',
    suspended: 'Suspendue',
  };

  function statusLabel(status) {
    return t(STATUS_LABELS[status] || status || '—');
  }

  function parseBoundaryPoints(raw) {
    if (!raw) return [];
    if (Array.isArray(raw)) return raw;
    try {
      const parsed = JSON.parse(String(raw));
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function mapEmbedUrl(coordinates) {
    const parts = String(coordinates || '').split(',').map(v => v.trim());
    if (parts.length !== 2) return '';
    return `https://www.google.com/maps?q=${encodeURIComponent(parts.join(','))}&z=16&output=embed`;
  }

  function reportHTML(plan) {
    const mapUrl = plan.map_url || mapEmbedUrl(plan.coordinates);
    const boundary = parseBoundaryPoints(plan.boundary_coords);
    const boundarySummary = boundary.length >= 3
      ? boundary.map((pt, i) => `#${i + 1}: ${Number(pt.lat).toFixed(6)}, ${Number(pt.lng).toFixed(6)}`).join(' · ')
      : '';
    const rows = [
      [t('Propriétaire de la parcelle'), plan.owner_name],
      [t('N° de parcelle'), plan.plot_number],
      [t('Coordonnées'), plan.coordinates],
      [t('Superficie (ha)'), fmt.num(plan.area_ha, 3)],
      [t('Saison'), plan.season],
      [t('Statut actuel'), statusLabel(plan.current_status)],
      [t('Culture cible'), plan.target_crop],
      [t('Culture précédente'), plan.previous_crop],
    ];
    if (boundarySummary) {
      rows.push([t('Limites de la parcelle ({n} sommets)', { n: boundary.length }), boundarySummary]);
    }
    return html`
      <div class="ag-plan-report">
        <div class="ag-plan-report-note">${t('Rapport administratif — Plan agricole')}</div>
        <table class="t ag-plan-report-table">
          <tbody>${rows.map(([label, value]) => html`<tr class="static"><th>${label}</th><td>${value || '—'}</td></tr>`)}</tbody>
        </table>
        ${mapUrl ? html`<div class="ag-plan-map-reference">
          <b>${t('Plan / carte de la parcelle')}</b>
          <p>${t('Localisation cartographique')} : <a href="${mapUrl}" target="_blank" rel="noopener noreferrer">${mapUrl}</a></p>
        </div>` : ''}
        <div class="ag-plan-signatures">
          <div><b>${t('Responsable agricole')}</b><span>${t('Nom et signature')}</span></div>
          <div><b>${t('Propriétaire')}</b><span>${t('Nom et signature')}</span></div>
        </div>
      </div>`;
  }

  function planForm(plan) {
    const values = plan || {
      owner_name: '',
      plot_number: '',
      coordinates: '',
      boundary_coords: '',
      map_url: '',
      area_ha: '',
      season: '',
      current_status: 'planned',
      target_crop: '',
      previous_crop: '',
    };
    const serializedBoundary = Array.isArray(values.boundary_coords)
      ? JSON.stringify(values.boundary_coords)
      : (values.boundary_coords || '');
    return html`
      <form class="ag-plan-form" data-plan-form>
        <input type="hidden" name="id" value="${values.id || ''}">
        <input type="hidden" name="boundary_coords" value="${serializedBoundary}">
        <div class="settings-grid">
          <div class="fld"><label for="ap-owner">${t('Propriétaire de la parcelle')}</label><input id="ap-owner" name="owner_name" required maxlength="160" value="${values.owner_name || ''}"></div>
          <div class="fld"><label for="ap-plot">${t('N° de parcelle')}</label><input id="ap-plot" name="plot_number" required maxlength="160" value="${values.plot_number || ''}"></div>
          <div class="fld"><label for="ap-coordinates">${t('Coordonnées')}</label><input id="ap-coordinates" name="coordinates" required placeholder="${t('Latitude, longitude au format décimal.')}" title="${t('Latitude, longitude au format décimal.')}" value="${values.coordinates || ''}"></div>
          <div class="fld"><label for="ap-area">${t('Superficie (ha)')}</label><input id="ap-area" name="area_ha" type="number" min="0.001" step="0.001" required value="${values.area_ha || ''}"></div>
          <div class="fld"><label for="ap-season">${t('Saison')}</label><input id="ap-season" name="season" required maxlength="160" placeholder="${t('Automne-Hiver 2026')}" value="${values.season || ''}"></div>
          <div class="fld"><label for="ap-status">${t('Statut actuel')}</label><select id="ap-status" name="current_status" required>
            ${Object.keys(STATUS_LABELS).map(key => html`<option value="${key}" ${values.current_status === key ? 'selected' : ''}>${statusLabel(key)}</option>`)}
          </select></div>
          <div class="fld"><label for="ap-target">${t('Culture cible')}</label><input id="ap-target" name="target_crop" required maxlength="160" value="${values.target_crop || ''}"></div>
          <div class="fld"><label for="ap-previous">${t('Culture précédente')}</label><input id="ap-previous" name="previous_crop" required maxlength="160" value="${values.previous_crop || ''}"></div>
          <div class="fld full"><label for="ap-map">${t('Lien Google Maps / Google Earth')}</label><input id="ap-map" name="map_url" type="url" maxlength="1000" placeholder="https://maps.google.com/…" value="${values.map_url || ''}"><small class="hint">${t('Facultatif. Le plan est également généré à partir des coordonnées.')}</small></div>
        </div>
        <div class="form-foot">
          <button type="button" class="btn" data-plan-reset>${t('Nouveau plan')}</button>
          <button type="submit" class="btn primary">${icon('save')}${t('Enregistrer le plan')}</button>
        </div>
      </form>`;
  }

  function mapPreview(plan) {
    if (!plan) return html`<div class="ag-plan-map-empty">${t('Saisissez des coordonnées pour afficher la carte.')}</div>`;
    const embed = mapEmbedUrl(plan.coordinates);
    const external = plan.map_url || embed;
    return html`
      <div class="ag-plan-map-head">
        <div><b>${t('Plan / carte de la parcelle')}</b><small>${plan.coordinates}</small></div>
        ${external ? html`<a class="btn small" href="${external}" target="_blank" rel="noopener noreferrer">${icon('pin')}${t('Ouvrir dans Google Maps')}</a>` : ''}
      </div>
      ${embed ? html`<iframe class="ag-plan-map" src="${embed}" title="${t('Carte Google Maps')}" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>`
        : html`<div class="ag-plan-map-empty">${t('Coordonnées non disponibles pour la carte.')}</div>`}`;
  }

  function historyHTML(plans) {
    if (!plans.length) return html`<div class="empty-state">${t('Aucun plan agricole enregistré.')}</div>`;
    return html`<div class="table-wrap"><table class="t">
      <thead><tr><th>${t('N° de parcelle')}</th><th>${t('Propriétaire')}</th><th>${t('Saison')}</th><th>${t('Culture cible')}</th><th>${t('Statut')}</th><th></th></tr></thead>
      <tbody>${plans.map(plan => {
        const boundary = parseBoundaryPoints(plan.boundary_coords);
        return html`<tr class="static">
          <td><b>${plan.plot_number}</b><small class="ag-plan-table-meta">${plan.coordinates}${boundary.length >= 3 ? ` · ${boundary.length} pts` : ''}</small></td>
          <td>${plan.owner_name}</td><td>${plan.season}</td><td>${plan.target_crop}</td>
          <td><span class="pill ${plan.current_status === 'completed' ? 'green' : plan.current_status === 'suspended' ? 'red' : ''}">${statusLabel(plan.current_status)}</span></td>
          <td class="n"><div class="row-actions">
            <button type="button" class="btn small" data-edit-plan="${plan.id}">${t('Modifier')}</button>
            <button type="button" class="btn small ghost" data-delete-plan="${plan.id}">${t('Supprimer')}</button>
          </div></td>
        </tr>`;
      })}</tbody>
    </table></div>`;
  }

  function openReport(plan, exportPdf) {
    const title = t('Plan agricole — Parcelle {n}', { n: plan.plot_number });
    const subtitle = t('Rapport administratif · {owner} · {season}', { owner: plan.owner_name, season: plan.season });
    GT.openPrintPreview({ title, subtitle, bodyHTML: reportHTML(plan).s, landscape: false });
    if (exportPdf) setTimeout(() => {
      const button = $('[data-pp-pdf]');
      if (button) button.click();
    }, 80);
  }

  P.agricultural_plan = {
    title: () => t('Plan agricole'),
    load: () => call('agricultural_plans'),
    view(plans) {
      const current = plans[0] || null;
      return html`
        ${GT.head(t('Plan agricole'), t('Rapport administratif organisé des parcelles, de leur localisation et de leur programme agricole.'),
          html`<button type="button" class="btn" data-print-plan ${current ? '' : 'disabled'}>${icon('print')}${t('Imprimer')}</button>
            <button type="button" class="btn" data-export-plan ${current ? '' : 'disabled'}>${icon('pdf')}${t('Exporter PDF')}</button>`)}
        <div class="ag-plan-layout">
          <section class="panel ag-plan-editor">
            <div class="panel-head"><div><h2>${t('Fiche administrative de la parcelle')}</h2><div class="sub">${t('Toutes les informations sont enregistrées dans la base de la ferme.')}</div></div></div>
            <div class="panel-body">${planForm(current)}</div>
          </section>
          <section class="panel ag-plan-map-panel">
            <div class="panel-head"><h2>${t('Localisation')}</h2></div>
            <div class="panel-body" data-plan-map>${globalThis.FarmMapPicker ? '' : mapPreview(current)}</div>
          </section>
        </div>
        ${GT.section(t('Plans agricoles enregistrés'), html`<div data-plan-history>${historyHTML(plans)}</div>`)}
      `;
    },
    bind(root, plans) {
      let current = plans[0] || null;
      let plansState = plans;
      let inputSyncTimer = null;
      const mapHost = $('[data-plan-map]', root);
      const historyHost = $('[data-plan-history]', root);

      const getForm = () => $('[data-plan-form]', root);

      const mountMap = (plan) => {
        if (!mapHost) return;
        if (globalThis.FarmMapPicker && typeof globalThis.FarmMapPicker.mount === 'function') {
          const data = plan || {};
          globalThis.FarmMapPicker.mount(mapHost, {
            coordinates: data.coordinates || '',
            boundaryCoords: data.boundary_coords || null,
            mapUrl: data.map_url || '',
            onCoordinatesChange: (coords) => {
              const form = getForm();
              if (!form) return;
              const coordInput = form.querySelector('[name="coordinates"]');
              if (coordInput) coordInput.value = coords;
            },
            onBoundaryChange: (points) => {
              const form = getForm();
              if (!form) return;
              const boundaryInput = form.querySelector('[name="boundary_coords"]');
              if (boundaryInput) {
                boundaryInput.value = points && points.length >= 3 ? JSON.stringify(points) : '';
              }
            },
            onApplyArea: (areaHa) => {
              const form = getForm();
              if (!form) return;
              const areaInput = form.querySelector('[name="area_ha"]');
              if (areaInput && areaHa != null) {
                areaInput.value = areaHa.toFixed(3);
              }
            },
          });
        } else {
          mapHost.innerHTML = mapPreview(plan).s;
        }
      };

      const renderCurrent = plan => {
        current = plan || null;
        const replacement = document.createElement('div');
        replacement.innerHTML = planForm(plan).s;
        const form = getForm();
        if (form) form.replaceWith(replacement.firstElementChild);
        mountMap(plan);
        const printButton = $('[data-print-plan]', root);
        if (printButton) printButton.disabled = !plan;
        const exportButton = $('[data-export-plan]', root);
        if (exportButton) exportButton.disabled = !plan;
      };

      mountMap(current);

      const refresh = () => GT.refresh();
      root.addEventListener('submit', async event => {
        const submittedForm = event.target.closest('[data-plan-form]');
        if (!submittedForm) return;
        event.preventDefault();
        const submit = submittedForm.querySelector('[type="submit"]');
        const payload = Object.fromEntries(new FormData(submittedForm).entries());
        await GT.withSaving(submit, async () => {
          const id = await call('save_agricultural_plan', payload);
          GT.toast(t('Plan agricole enregistré.'));
          const saved = await call('agricultural_plans');
          const plan = saved.find(item => Number(item.id) === Number(id)) || saved[0];
          plansState = saved;
          renderCurrent(plan);
          historyHost.innerHTML = historyHTML(saved).s;
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      });

      root.addEventListener('click', async event => {
        const reset = event.target.closest('[data-plan-reset]');
        if (reset) {
          renderCurrent(null);
          return;
        }
        const edit = event.target.closest('[data-edit-plan]');
        if (edit) {
          const plan = plansState.find(item => String(item.id) === edit.dataset.editPlan);
          if (plan) {
            renderCurrent(plan);
            root.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
          return;
        }
        const remove = event.target.closest('[data-delete-plan]');
        if (remove) {
          const ok = await GT.confirm(t('Supprimer ce plan agricole ?'), { danger: true, ok: t('Supprimer') });
          if (!ok) return;
          try {
            await call('delete_agricultural_plan', Number(remove.dataset.deletePlan));
            GT.toast(t('Plan agricole supprimé.'));
            refresh();
          } catch (error) {
            GT.toast(error.message, { error: true });
          }
        }
      });

      const printButton = $('[data-print-plan]', root);
      if (printButton) printButton.onclick = () => {
        if (current) openReport(current, false);
      };
      const exportButton = $('[data-export-plan]', root);
      if (exportButton) exportButton.onclick = () => {
        if (current) openReport(current, true);
      };
      root.addEventListener('input', event => {
        const editedForm = event.target.closest('[data-plan-form]');
        if (!editedForm) return;
        const fieldName = event.target.getAttribute('name');
        if (fieldName !== 'coordinates' && fieldName !== 'map_url') return;
        clearTimeout(inputSyncTimer);
        inputSyncTimer = setTimeout(() => {
          const payload = Object.fromEntries(new FormData(editedForm).entries());
          mountMap(payload);
        }, 350);
      });
    },
    unmount(root) {
      const mapHost = $('[data-plan-map]', root);
      if (mapHost && globalThis.FarmMapPicker && typeof globalThis.FarmMapPicker.unmount === 'function') {
        globalThis.FarmMapPicker.unmount(mapHost);
      }
    },
  };
  P['agricultural-plan'] = P.agricultural_plan;
})();
