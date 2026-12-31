'use strict';
// The complete form lives in HTML; JavaScript validates confirmation and calls the API.
(() => {
  const form = document.getElementById('register-form');
  const button = document.getElementById('btn_register');
  const notice = document.getElementById('register-message');
  // Shows a success or error notice.
  function message(text, success = false) {
    notice.textContent = text;
    notice.className = `notice ${success ? 'success' : 'error'}`;
    notice.setAttribute('role', success ? 'status' : 'alert');
    notice.hidden = !text;
  }
  // Signup: checks passwords and logo, then creates the doctor account.
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (button.disabled || !form.reportValidity()) return;
    message('');
    const values = Object.fromEntries(new FormData(form));
    if (values.password !== document.getElementById('ctrl_password_confirmation').value) {
      message('Passwords do not match.');
      return;
    }
    if (!/[a-z]/i.test(values.password) || !/[0-9]/.test(values.password)) {
      message('Password must include a letter and a number.');
      return;
    }
    const file = document.getElementById('ctrl_logo_base64').files[0];
    if (
      file &&
      (file.size > 1024 * 1024 || !['image/png', 'image/jpeg', 'image/webp'].includes(file.type))
    ) {
      message('Choose a PNG, JPEG or WebP logo no larger than 1 MB.');
      return;
    }
    button.disabled = true;
    button.textContent = 'Creating account…';
    let controller, timer;
    try {
      if (file)
        values.logo_base64 = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () =>
            reject(new Error('Could not read the logo. Please choose it again.'));
          reader.readAsDataURL(file);
        });
      controller = new AbortController();
      timer = setTimeout(() => controller.abort(), 30000);
      const response = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(values),
        credentials: 'omit',
        cache: 'no-store',
        signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok)
        throw new Error(
          typeof data.detail === 'string' ? data.detail : 'Check your details and try again.',
        );
      window.EyeNovaLogo.remember(values.logo_base64);
      window.EyeNovaHospital.remember(values.clinic_name.trim());
      form.reset();
      form.hidden = true;
      document.getElementById('lnk_login').textContent = 'Sign in to your new doctor account';
      message(data.message, true);
      notice.scrollIntoView({ block: 'center', behavior: 'smooth' });
    } catch (error) {
      message(
        error.name === 'AbortError' || error instanceof TypeError
          ? 'Could not confirm registration. Try signing in with your chosen User ID before registering again.'
          : error.message,
      );
    } finally {
      clearTimeout(timer);
      button.disabled = false;
      button.textContent = 'Create doctor account';
    }
  });
})();
