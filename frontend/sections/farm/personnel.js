/* Module personnel (#/personnel) — extrait de farm_modules.js (comportement inchangé). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que farm_modules.js
  const { GT, html, t, fmt, icon, $, P, call } = FMC;

  P.personnel = {
    title: () => t('Personnel'),
    load: () => call('personnel_overview'),
    view(d) {
      const staff = d.personnel || d.staff || [];
      const tablets = d.worker_tablets || [];
      const activeStaff = staff.filter(p => p.status === 'active');
      const dailyPayroll = activeStaff.reduce((acc, p) => acc + Number(p.daily_wage || 0), 0);
      const activeTablets = tablets.filter(w => w.status === 'active').length;
      return html`
        ${GT.head(t('Personnel'), t('Annuaire du personnel, salaires journaliers, affectations et tablettes ouvrières.'),
          html`<button type="button" class="btn primary" data-add-staff>${icon('plus')}${t('Ajouter un membre')}</button>`)}
        <dl class="kpi-strip three">
          <div><dt>${t('Personnel actif')}</dt><dd>${fmt.int(activeStaff.length)}<small>/ ${fmt.int(staff.length)}</small></dd></div>
          <div><dt>${t('Masse salariale journalière')}</dt><dd>${fmt.int(dailyPayroll)}<small>${t('DA/j')}</small></dd></div>
          <div><dt>${t('Tablettes ouvrières actives')}</dt><dd>${fmt.int(activeTablets)}</dd></div>
        </dl>
        ${GT.section(t('Équipe de la ferme'), html`<div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Nom complet')}</th><th>${t('Poste')}</th><th>${t('Téléphone')}</th><th>${t('Affectation')}</th><th class="n">${t('Salaire/j (DA)')}</th><th>${t('Statut')}</th><th></th></tr></thead>
          <tbody>
            ${staff.length ? staff.map(p => html`<tr class="static">
              <td><b>${p.full_name}</b></td>
              <td>${p.role || '—'}</td>
              <td>${p.phone || '—'}</td>
              <td>${p.assigned_scope || '—'}</td>
              <td class="n">${fmt.int(p.daily_wage || 0)}</td>
              <td><span class="pill ${p.status === 'active' ? 'green' : ''}">${t(p.status === 'active' ? 'Actif' : 'Inactif')}</span></td>
              <td class="n"><div class="row-actions">
                <button type="button" class="btn small" data-edit-staff="${p.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-staff="${p.id}">${t('Supprimer')}</button>
              </div></td>
            </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucun membre du personnel enregistré'), '')}</td></tr>`}
          </tbody>
        </table></div>`)}
        ${tablets.length ? GT.section(t('Tablettes ouvrières connectées'), html`<div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Appareil')}</th><th>${t('Utilisateur')}</th><th>${t('Dernière activité')}</th><th>${t('Statut')}</th></tr></thead>
          <tbody>
            ${tablets.map(w => html`<tr class="static"><td><b>${w.device_name || w.device_id || '—'}</b></td><td>${w.user_name || '—'}</td><td>${w.last_seen_at ? fmt.date(String(w.last_seen_at).slice(0, 10)) : '—'}</td><td><span class="pill ${w.status === 'active' ? 'green' : 'warn'}">${t(w.status === 'active' ? 'Actif' : 'Inactif')}</span></td></tr>`)}
          </tbody>
        </table></div>`) : ''}
      `;
    },
    bind(root, d) {
      const staff = d.personnel || d.staff || [];
      const openStaffModal = (existing) => {
        const cur = existing || { status: 'active', hire_date: GT.today(), daily_wage: 0, assigned_scope: 'all' };
        GT.form({
          title: existing ? t('Modifier le membre du personnel') : t('Nouveau membre du personnel'),
          wide: true,
          values: cur,
          fields: [
            { name: 'full_name', label: t('Nom complet'), required: true },
            { name: 'role', label: t('Poste / Fonction') },
            { name: 'phone', label: t('Téléphone') },
            { name: 'assigned_scope', label: t('Affectation (espèces, cultures, entrepôt…)') },
            { name: 'daily_wage', type: 'number', step: '100', label: t('Salaire journalier (DA)') },
            { name: 'hire_date', type: 'date', label: t('Date d’embauche') },
            { name: 'status', type: 'choice', label: t('Statut'), choices: [{ value: 'active', label: t('Actif') }, { value: 'inactive', label: t('Inactif') }] },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_personnel', { ...v, id: existing ? existing.id : undefined }),
          done: t('Membre enregistré.'),
        });
      };

      $('[data-add-staff]', root).onclick = () => openStaffModal(null);
      root.addEventListener('click', async (e) => {
        const ed = e.target.closest('[data-edit-staff]');
        if (ed) {
          const row = staff.find(x => String(x.id) === ed.dataset.editStaff);
          if (row) openStaffModal(row);
          return;
        }
        const dl = e.target.closest('[data-del-staff]');
        if (dl) {
          if (!await GT.confirm(t('Supprimer ce membre du personnel ?'), { danger: true })) return;
          try { await call('delete_personnel', +dl.dataset.delStaff); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
        }
      });
    },
  };

})();
