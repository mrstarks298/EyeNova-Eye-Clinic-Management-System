'use strict';
// Doctor login page: a new password with the recovery code.
(() => {
  const { $, message, busy } = window.EyeNovaUI;
  const form = $('forgot-form');

  function open(show) {
    form.hidden = !show;
    $('login-form').hidden = show;
    $('btn_forgot').hidden = show;
    message('login-message');
    form.reset();
  }

  $('btn_forgot').addEventListener('click', () => open(true));
  $('btn_forgot_back').addEventListener('click', () => open(false));
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if ($('btn_forgot_save').disabled || !form.reportValidity()) return;
    message('login-message');
    busy('btn_forgot_save', true, 'Saving…');
    const body = {
      login_id: form.elements.login_id.value.trim().toLowerCase(),
      recovery_code: form.elements.recovery_code.value,
      new_password: form.elements.new_password.value,
    };
    try {
      const answer = await window.EyeNovaApi.request('/api/auth/forgot', { method: 'POST', body });
      open(false);
      message(
        'login-message',
        `Password changed. Sign in with it. Your new recovery code is ${answer.recovery_code} — ` +
          'write it down now; the old one no longer works.',
        'success',
      );
    } catch (error) {
      message('login-message', error.message);
    } finally {
      busy('btn_forgot_save', false, 'Save new password');
    }
  });
})();
