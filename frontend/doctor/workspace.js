'use strict';

// Doctor screens: menu, staff accounts and clinic logo upload.
(() => {
  const { $, message, busy, resetForm, toast } = window.EyeNovaUI;
  const logo = window.EyeNovaLogo;
  const staffForm = $('staff-form');
  // api is set at login. session changes at every login and logout, so late answers are ignored.
  let api = null,
    session = 0,
    listVersion = 0;

  const doctorSections = {
    intake: ['Patient Intake', 'Click a phrase to add it, or type on the sheet.'],
    dashboard: ['Dashboard', 'Today’s patients at your clinic.'],
    history: ['Patient history', 'Every visit, medicine and bill of one patient.'],
    endofday: ['End of day', 'Check the day, then download the records.'],
    account: ['My account', 'Your password and recovery code.'],
    list: ['Clinic staff', 'View the people connected to your clinic.'],
    create: ['Create staff account', 'Give each team member their own User ID and password.'],
    settings: ['Clinic settings', 'Prescription paper, diagnosis and medicine files, and logo.'],
  };
  // Shows one doctor screen: dashboard, staff list, create staff or clinic settings.
  function showDoctorSection(section = 'dashboard', focus = false) {
    if (!doctorSections[section]) return;
    document.querySelectorAll('[data-doctor-section]').forEach((panel) => {
      panel.hidden = panel.dataset.doctorSection !== section;
    });
    // Screens that load or clear themselves listen for this.
    document.dispatchEvent(new CustomEvent('eyenova:doctor-section', { detail: { section } }));
    // The address remembers the screen.
    window.history.replaceState(null, '', `#${section}`);
    // Highlights the open screen in the sidebar.
    document.querySelectorAll('.side-item[data-doctor-nav]').forEach((button) => {
      button.toggleAttribute('data-open', button.dataset.doctorNav === section);
    });
    const [title, description] = doctorSections[section];
    $('doctor-section-title').textContent = title;
    $('doctor-section-description').textContent = description;
    $('doctor-breadcrumb').textContent = `Doctor workspace / ${title}`;
    if (focus) $('doctor-section-title').focus({ preventScroll: true });
  }
  // Dashboard cards and the Dashboard button open their screen.
  document.querySelectorAll('[data-doctor-nav]').forEach((button) => {
    button.addEventListener('click', () => {
      // A click is remembered in the browser's history, so that Back returns from it.
      const screen = `#${button.dataset.doctorNav}`;
      if (window.location.hash !== screen) window.history.pushState(null, '', screen);
      showDoctorSection(button.dataset.doctorNav, true);
    });
  });
  // Back and Forward: open the screen that the address now names.
  window.addEventListener('popstate', () => {
    if (!api) return;
    const section = window.location.hash.slice(1) || 'dashboard';
    if (section === 'intake') return window.EyeNovaIntake.resume();
    document.querySelector(`[data-doctor-nav="${section}"]`)?.click();
  });
  // ---------- Resetting and disabling a staff login ----------
  // The staff member whose new password is being typed.
  let resetting = null;

  function askReset(person) {
    resetting = person;
    message('staff-list-error');
    $('staff-reset').reset();
    $('staff-reset-name').textContent = person.full_name;
    $('staff-reset').hidden = false;
    $('ctrl_reset_password').focus();
  }

  function endReset() {
    resetting = null;
    $('staff-reset').reset();
    $('staff-reset').hidden = true;
    $('staff-reset-name').textContent = '';
  }

  async function saveReset(event) {
    event.preventDefault();
    const version = session,
      person = resetting;
    message('staff-list-error');
    busy('btn_reset_save', true, 'Saving…');
    try {
      const body = { new_password: $('ctrl_reset_password').value };
      await api(`/api/staff/${person.id}/password`, { method: 'PUT', body });
      if (version !== session) return;
      endReset();
      toast(`New password saved for ${person.full_name}. Tell it to them privately.`);
    } catch (error) {
      if (version === session) message('staff-list-error', error.message);
    } finally {
      busy('btn_reset_save', false, 'Save password');
    }
  }

  async function setActive(person) {
    const question = `Disable the login of ${person.full_name}? They can no longer sign in.`;
    if (person.is_active && !window.confirm(question)) return;
    const version = session;
    message('staff-list-error');
    try {
      const body = { is_active: !person.is_active };
      await api(`/api/staff/${person.id}/active`, { method: 'PUT', body });
      if (version !== session) return;
      toast(`${person.full_name}: ${person.is_active ? 'disabled' : 'enabled'}.`);
      await loadStaff();
    } catch (error) {
      if (version === session) message('staff-list-error', error.message);
    }
  }

  $('staff-reset').addEventListener('submit', saveReset);
  $('btn_reset_cancel').addEventListener('click', endReset);

  // Loads the staff list and fills the table.
  async function loadStaff() {
    const version = session;
    const request = ++listVersion;
    const current = () => version === session && request === listVersion;
    $('btn_refresh_staff').disabled = true;
    $('staff-loading').hidden = false;
    $('staff-empty').hidden = true;
    $('staff-table-wrap').hidden = true;
    message('staff-list-error');
    try {
      const data = await api('/api/staff');
      if (!current()) return;
      $('staff-rows').replaceChildren();
      for (const person of data.staff) {
        const row = $('staff-row-template').content.cloneNode(true);
        row.querySelector('[data-field="initials"]').textContent = person.full_name
          .trim()
          .split(/\s+/u)
          .slice(0, 2)
          .map((n) => Array.from(n)[0])
          .join('')
          .toUpperCase();
        row.querySelector('[data-field="full_name"]').textContent = person.full_name;
        row.querySelector('[data-field="login_id"]').textContent = person.login_id;
        const status = row.querySelector('[data-field="status"]');
        status.textContent = person.is_active ? 'Active' : 'Inactive';
        status.classList.toggle('inactive', !person.is_active);
        row.querySelector('[data-action="reset"]').addEventListener('click', () => askReset(person));
        const toggle = row.querySelector('[data-action="active"]');
        toggle.textContent = person.is_active ? 'Disable' : 'Enable';
        toggle.addEventListener('click', () => setActive(person));
        $('staff-rows').append(row);
      }
      $('staff-empty').hidden = data.staff.length > 0;
      $('staff-table-wrap').hidden = data.staff.length === 0;
      $('staff-count').textContent =
        `${data.staff.length} staff account${data.staff.length === 1 ? '' : 's'}`;
    } catch (error) {
      if (current()) message('staff-list-error', error.message);
    } finally {
      if (current()) {
        $('staff-loading').hidden = true;
        $('btn_refresh_staff').disabled = false;
      }
    }
  }

  // The logo can be dropped on its form; Save logo then uploads it.
  window.EyeNovaUI.fileDrop($('clinic-logo-form'), $('ctrl_logo_base64'));

  // Save logo: checks the file and uploads it.
  $('clinic-logo-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    if ($('btn_save_clinic_logo').disabled || !form.reportValidity()) return;
    message('clinic-logo-message');
    const file = $('ctrl_logo_base64').files[0];
    if (file.size > 1024 * 1024) {
      message('clinic-logo-message', 'Logo file must be 1 MB or smaller.');
      return;
    }
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      message('clinic-logo-message', 'Choose a PNG, JPEG or WebP image.');
      return;
    }
    const version = session;
    logo.cancel();
    busy('btn_save_clinic_logo', true, 'Saving logo…');
    try {
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error('The logo file could not be read.'));
        reader.readAsDataURL(file);
      });
      if (version !== session) return;
      const result = await api('/api/clinic/logo', {
        method: 'PUT',
        body: { logo_base64: dataUrl },
      });
      if (version !== session) return;
      logo.remember(result.logo_base64);
      logo.show(result.logo_base64);
      form.reset();
      toast(
        'Clinic logo saved. Your staff will see it when they sign in or refresh their account.',
      );
    } catch (error) {
      if (version === session) message('clinic-logo-message', error.message);
    } finally {
      if (version === session) busy('btn_save_clinic_logo', false, 'Save logo');
    }
  });

  // Create staff account form.
  staffForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if ($('btn_create_staff').disabled || !staffForm.reportValidity()) return;
    const version = session;
    message('staff-message');
    const password = staffForm.elements.password.value;
    if (password !== staffForm.elements.password_confirmation.value) {
      message('staff-message', 'The passwords do not match.');
      staffForm.elements.password_confirmation.focus();
      return;
    }
    if (!/[a-z]/i.test(password) || !/[0-9]/.test(password)) {
      message('staff-message', 'Include at least one letter and one number in the password.');
      return;
    }
    busy('btn_create_staff', true, 'Creating account…');
    try {
      const result = await api('/api/staff', {
        method: 'POST',
        body: {
          full_name: staffForm.elements.full_name.value.trim(),
          login_id: staffForm.elements.login_id.value.trim().toLowerCase(),
          password,
        },
      });
      if (version !== session) return;
      resetForm(staffForm);
      message(
        'staff-message',
        `Staff account created. User ID: ${result.user.login_id}. ` +
          'Share the initial password privately with your team member.',
        'success',
      );
      await loadStaff();
    } catch (error) {
      if (version === session) message('staff-message', error.message);
    } finally {
      if (version === session) busy('btn_create_staff', false, 'Create staff account');
    }
  });

  // Refresh button for the staff list.
  $('btn_refresh_staff').addEventListener('click', loadStaff);

  window.EyeNovaDoctorWorkspace = {
    // Used by portal.js after a refresh.
    restore(section) {
      if (section !== 'intake') showDoctorSection(section);
    },
    // Used by intake.js when a patient is opened.
    show: showDoctorSection,
    // Called at login: fills the names and loads the staff list.
    openSession(callApi, account) {
      api = callApi;
      session++;
      $('doctor-name').textContent = account.user.full_name;
      window.EyeNovaPatientHistory.openSession(callApi);
      window.EyeNovaEndOfDay.openSession(callApi);
      window.EyeNovaPassword.openSession(callApi);
      window.EyeNovaPhrases.openSession(callApi);
      showDoctorSection('dashboard');
      resetForm(staffForm);
      message('staff-message');
      loadStaff();
      window.EyeNovaPrescriptionPaper.openSession(callApi);
      window.EyeNovaTodaysOpd.openSession(callApi);
      window.EyeNovaIntake.openSession(callApi);
      window.EyeNovaRuleFiles.openSession(callApi);
    },
    // Called at logout: clears all doctor data.
    closeSession() {
      api = null;
      session++;
      resetForm(staffForm);
      window.EyeNovaPrescriptionPaper.closeSession();
      window.EyeNovaTodaysOpd.closeSession();
      window.EyeNovaIntake.closeSession();
      window.EyeNovaRuleFiles.closeSession();
      window.EyeNovaPatientHistory.closeSession();
      window.EyeNovaEndOfDay.closeSession();
      window.EyeNovaPassword.closeSession();
      window.EyeNovaPhrases.closeSession();
      endReset();
      $('clinic-logo-form').reset();
      message('clinic-logo-message');
      showDoctorSection('dashboard');
      $('staff-rows').replaceChildren();
      $('doctor-name').textContent = '';
      busy('btn_create_staff', false, 'Create staff account');
      busy('btn_save_clinic_logo', false, 'Save logo');
      message('staff-message');
    },
  };
})();
