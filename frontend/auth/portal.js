'use strict';
// Dashboard page (doctor or staff): checks the login, then starts the screens of that role.
(() => {
  const { $, message } = window.EyeNovaUI;
  const session = window.EyeNovaSession;
  const logo = window.EyeNovaLogo;
  const saved = session.read();

  if (!saved) {
    session.end();
    return;
  }

  // Removes patient and account data from the screen, then goes to the login page.
  function signOut(text = '', kind = 'info') {
    window.EyeNovaVisits?.closeSession();
    window.EyeNovaPatients?.closeSession();
    window.EyeNovaDoctorWorkspace?.closeSession();
    window.EyeNovaStaffAccount?.closeSession();
    window.EyeNovaStaffDashboard?.closeSession();
    window.EyeNovaDispense?.closeSession();
    window.EyeNovaBilling?.closeSession();
    window.EyeNovaDailyReport?.closeSession();
    window.EyeNovaPassword?.closeSession();
    logo.cancel();
    logo.show(null);
    session.end(text, kind);
  }

  // Backend call with the token. Signs out when the login or the clinic access has ended.
  async function api(path, options = {}) {
    try {
      return await window.EyeNovaApi.request(path, { ...options, token: saved.token });
    } catch (error) {
      const clinicData = [
        '/api/patients',
        '/api/visits',
        '/api/dispensing',
        '/api/billing',
        '/api/reports',
        '/api/records',
      ].some((start) => path.startsWith(start));
      if (error.status === 401) signOut('Your session ended. Please sign in again.');
      else if (error.status === 403 && clinicData)
        signOut('Your clinic access changed. Please sign in again.', 'error');
      throw error;
    }
  }

  // Shows the clinic name and logo.
  function showClinic(account) {
    $('account-clinic-name').textContent = account.clinic.tenant_name;
    window.EyeNovaHospital.remember(account.clinic.tenant_name);
    // Only the doctor has a place on screen for a logo error.
    logo.load(
      api,
      session.role === 'doctor' ? (text) => message('clinic-logo-message', text) : null,
    );
  }

  // Gives the doctor or staff scripts what they need.
  function openWorkspace(account) {
    showClinic(account);
    if (session.role === 'doctor') {
      window.EyeNovaDoctorWorkspace.openSession(api, account);
      return;
    }
    window.EyeNovaStaffAccount.openSession({ api, signOut, applyAccount: showClinic }, account);
    window.EyeNovaPassword.openSession(api);
    window.EyeNovaPatients?.openSession(api);
    window.EyeNovaVisits?.openSession(api);
    window.EyeNovaStaffDashboard?.openSession(api);
    window.EyeNovaDispense?.openSession(api);
    window.EyeNovaBilling?.openSession(api);
    window.EyeNovaDailyReport?.openSession(api);
  }

  // Checks the account with the backend before anything is shown.
  async function start() {
    // The screen that was open before a refresh, for example #register.
    const screen = window.location.hash.slice(1);
    try {
      const account = await api('/api/auth/me');
      if (account.role !== session.role || !account.clinic?.id) {
        signOut('Your clinic access changed. Please sign in again.', 'error');
        return;
      }
      $(`${session.role}-workspace`).hidden = false;
      openWorkspace(account);
      const workspace =
        session.role === 'doctor' ? window.EyeNovaDoctorWorkspace : window.EyeNovaStaffWorkspace;
      if (screen) workspace.restore(screen);
      setTimeout(
        () => signOut('Your session ended. Please sign in again.'),
        saved.endsAt - Date.now(),
      );
    } catch (error) {
      signOut(error.message, 'error');
    }
  }

  $('btn_logout').addEventListener('click', async () => {
    // The doctor's unsaved notes are saved first; staff have none.
    if (window.EyeNovaIntake && !(await window.EyeNovaIntake.savedFirst('log out'))) return;
    signOut('You have signed out.');
  });
  // The Back button can show an old copy of this page: check the login again.
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) window.location.reload();
  });
  start();
})();
