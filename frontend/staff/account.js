'use strict';

// Staff name, clinic and the "Refresh account" button.
(() => {
  const { $, message, busy } = window.EyeNovaUI;
  const fields = [
    'staff-name',
    'staff-account-name',
    'staff-account-login-id',
    'staff-account-clinic',
  ];
  // portal holds functions given by portal.js at login.
  let portal = null,
    clinicId = null,
    session = 0;

  // Fills the staff names on screen.
  function show(account) {
    const clinicName = account.clinic.tenant_name;
    $('staff-name').textContent = account.user.full_name;
    $('staff-account-name').textContent = account.user.full_name;
    $('staff-account-login-id').textContent = account.user.login_id;
    $('staff-account-clinic').textContent = clinicName;
    message('staff-workspace-message');
  }

  // Refresh account: checks the staff member still has access.
  $('btn_verify_staff_session').addEventListener('click', async () => {
    const version = session;
    message('staff-workspace-message');
    busy('btn_verify_staff_session', true, 'Refreshing…');
    try {
      const account = await portal.api('/api/auth/me');
      if (version !== session) return;
      if (account.role !== 'staff' || account.clinic?.id !== clinicId) {
        portal.signOut('Your clinic access changed. Please sign in again.');
        return;
      }
      portal.applyAccount(account);
      show(account);
      message(
        'staff-workspace-message',
        'Your account and clinic access are up to date.',
        'success',
      );
    } catch (error) {
      if (version === session) {
        if (error.status === 403)
          portal.signOut('Your clinic access changed. Please sign in again.');
        else message('staff-workspace-message', error.message);
      }
    } finally {
      if (version === session) {
        busy('btn_verify_staff_session', false, 'Refresh account');
      }
    }
  });

  window.EyeNovaStaffAccount = {
    // Called at login: keeps the functions needed later and fills the screen.
    openSession(portalFunctions, account) {
      portal = portalFunctions;
      clinicId = account.clinic.id;
      session++;
      show(account);
    },
    // Called at logout: clears the staff details.
    closeSession() {
      portal = null;
      clinicId = null;
      session++;
      fields.forEach((id) => {
        $(id).textContent = '';
      });
      message('staff-workspace-message');
      busy('btn_verify_staff_session', false, 'Refresh account');
    },
  };
})();
