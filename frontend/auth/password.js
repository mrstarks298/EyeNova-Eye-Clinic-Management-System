'use strict';
// My account: change your own password; the doctor can also make a recovery code.
// The HTML is in the two dashboard pages.
(() => {
  const { $, message, busy, resetForm } = window.EyeNovaUI;
  const form = $('password-form');
  // api is set at login. session changes at logout, so late answers are ignored.
  let api = null,
    session = 0;

  function showCode(code = '') {
    const box = $('recovery-code');
    if (!box) return;
    box.textContent = code;
    box.hidden = !code;
    $('recovery-code-help').hidden = !code;
  }

  async function run(button, label, work) {
    const current = session;
    message('password-message');
    busy(button, true, 'Please wait…');
    try {
      await work(() => current === session);
    } catch (error) {
      if (current === session) message('password-message', error.message);
    } finally {
      if (current === session) busy(button, false, label);
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const fresh = form.elements.new_password.value;
    if (fresh !== form.elements.password_confirmation.value)
      return message('password-message', 'The new passwords do not match.');
    run('btn_change_password', 'Change password', async (current) => {
      const body = {
        current_password: form.elements.current_password.value,
        new_password: fresh,
      };
      await api('/api/account/password', { method: 'POST', body });
      if (!current()) return;
      resetForm(form);
      message('password-message', 'Your password is changed.', 'success');
    });
  });

  // Only the doctor's page has this button. It uses the current password box above.
  $('btn_recovery_code')?.addEventListener('click', () => {
    if (!form.elements.current_password.value)
      return message('password-message', 'Type your current password first.');
    run('btn_recovery_code', 'Make a recovery code', async (current) => {
      const body = { current_password: form.elements.current_password.value };
      const answer = await api('/api/account/recovery-code', { method: 'POST', body });
      if (!current()) return;
      resetForm(form);
      showCode(answer.recovery_code);
    });
  });

  function clear() {
    session++;
    resetForm(form);
    showCode();
    message('password-message');
    busy('btn_change_password', false, 'Change password');
  }

  // A recovery code must not stay on the screen after leaving it.
  for (const name of ['eyenova:doctor-section', 'eyenova:staff-section'])
    document.addEventListener(name, (event) => {
      if (event.detail.section !== 'account') clear();
    });

  window.EyeNovaPassword = {
    // Called at login.
    openSession(callApi) {
      api = callApi;
    },
    // Called at logout.
    closeSession() {
      clear();
      api = null;
    },
  };
})();
