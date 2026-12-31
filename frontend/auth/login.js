'use strict';
// Login page: checks User ID, password and role, then opens the dashboard page.
(() => {
  const { $, message, busy } = window.EyeNovaUI;
  const session = window.EyeNovaSession;
  const { request } = window.EyeNovaApi;
  const form = $('login-form');

  // Already signed in: go straight to the dashboard.
  if (session.read()) {
    window.location.replace(session.home);
    return;
  }
  const note = session.takeNote();
  if (note) message('login-message', note.text, note.kind);

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if ($('btn_login').disabled || !form.reportValidity()) return;
    message('login-message');
    busy('btn_login', true, 'Signing in…');
    const body = {
      login_id: form.elements.login_id.value.trim().toLowerCase(),
      password: form.elements.password.value,
    };
    try {
      const result = await request('/api/auth/login', { method: 'POST', body });
      const account = await request('/api/auth/me', { token: result.access_token });
      if (account.role !== session.role) {
        const who = session.role === 'staff' ? 'staff' : 'doctors';
        const own = session.role === 'staff' ? 'staff' : 'doctor';
        throw new Error(`This workspace is for ${who}. Please use your ${own} account.`);
      }
      if (!account.clinic?.id)
        throw new Error('Your account has no clinic. Contact your clinic administrator.');
      session.save(result.access_token, result.expires_in);
      window.location.assign(session.home);
    } catch (error) {
      message('login-message', error.message);
      form.elements.password.value = '';
      busy('btn_login', false, 'Sign in');
    }
  });

  // The Back button can show an old copy of this page: check the login again.
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) window.location.reload();
  });
})();
