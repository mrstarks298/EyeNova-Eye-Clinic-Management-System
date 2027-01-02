'use strict';
// Workspace navigation only. Forms and panels are defined in HTML.
(() => {
  const $ = (id) => document.getElementById(id);
  let selected = 'dashboard',
    patientView = 'search';
  const titles = {
    dashboard: 'Today’s queue',
    register: 'Register patient',
    patients: 'Search patients',
    visit: 'Add to today’s queue',
    account: 'My account',
    dispense: 'Dispense medicine',
    billing: 'Bill patient',
    report: 'Daily report',
  };
  // These screens are opened for one patient, so a refresh cannot return to them.
  const needsPatient = (section) => ['visit', 'dispense', 'billing'].includes(section);
  // Shows the selected panel and updates the title.
  function render() {
    const shown = {
      dashboard: 'dashboard',
      account: 'account',
      visit: 'visits',
      dispense: 'dispense',
      billing: 'billing',
      report: 'report',
    }[selected];
    document.querySelectorAll('[data-staff-section]').forEach((panel) => {
      panel.hidden = panel.dataset.staffSection !== (shown || 'patients');
    });
    // The address remembers the screen, so that a refresh returns to it.
    if (!needsPatient(selected)) window.history.replaceState(null, '', `#${selected}`);
    // Highlights the open screen in the sidebar.
    document.querySelectorAll('.side-item[data-staff-nav]').forEach((button) => {
      button.toggleAttribute('data-open', button.dataset.staffNav === selected);
    });
    const editing = selected === 'patients' && patientView === 'edit';
    $('staff-section-title').textContent = editing ? 'Edit patient' : titles[selected];
  }
  // Switches section and tells the other modules.
  function select(section, focus = true) {
    if (!titles[section]) return;
    selected = section;
    document.dispatchEvent(new CustomEvent('eyenova:staff-section', { detail: { section } }));
    render();
    if (focus)
      (section === 'register' ? $('ctrl_first_name') : $('staff-section-title')).focus({
        preventScroll: true,
      });
  }
  // Dashboard cards and the Dashboard button open their screen.
  document.querySelectorAll('[data-staff-nav]').forEach((button) =>
    button.addEventListener('click', () => {
      // A click is remembered in the browser's history, so that Back returns from it.
      const screen = `#${button.dataset.staffNav}`;
      if (window.location.hash !== screen) window.history.pushState(null, '', screen);
      select(button.dataset.staffNav);
    }),
  );
  // Back and Forward: open the screen that the address now names.
  window.addEventListener('popstate', () => {
    const section = window.location.hash.slice(1) || 'dashboard';
    document.querySelector(`[data-staff-nav="${section}"]`)?.click();
  });
  // Functions other scripts may call.
  window.EyeNovaStaffWorkspace = {
    select,
    // Used by portal.js after a refresh.
    restore(section) {
      if (!needsPatient(section)) select(section, false);
    },
    // Called by patient_form.js when it shows search, register or edit.
    setPatientView(view) {
      patientView = ['create', 'edit'].includes(view) ? view : 'search';
      if (!['dashboard', 'account', 'visit', 'dispense', 'billing', 'report'].includes(selected))
        selected = patientView === 'create' ? 'register' : 'patients';
      render();
    },
    // Returns to the dashboard (login and logout).
    reset() {
      patientView = 'search';
      select('dashboard', false);
    },
  };
})();
