'use strict';

// Clinic logo: shown on the login pages and to the signed-in doctor and staff.
// The login page cannot know the clinic before sign-in, so this computer remembers the last logo.
(() => {
  const KEY = 'eyenova.clinic_logo';
  // Only a picture stored as text is accepted: at most 1 MB (the registration limit).
  const PICTURE = /^data:image\/(png|jpeg|webp);base64,/;
  const LONGEST = 1400000;
  // Only the answer to the latest request may change the screen.
  let latest = 0;

  // Shows the clinic logo, or hides it when there is none.
  function show(value) {
    const valid = typeof value === 'string' && PICTURE.test(value) && value.length <= LONGEST;
    document.querySelectorAll('[data-clinic-logo]').forEach((image) => {
      image.hidden = !valid;
      if (valid) image.src = value;
      else image.removeAttribute('src');
    });
    document.querySelectorAll('[data-clinic-logo-placeholder]').forEach((el) => {
      el.hidden = valid;
    });
  }

  // Keeps the logo on this computer for the login page. No logo removes the old one.
  function remember(value) {
    // Storage can be blocked by browser settings; the logo is still shown after sign-in.
    try {
      if (value) localStorage.setItem(KEY, value);
      else localStorage.removeItem(KEY);
    } catch {
      /* not saved */
    }
  }

  // Ignores any logo request that is still running.
  function cancel() {
    latest++;
  }

  // Fetches the clinic logo from the backend.
  async function load(api, onError) {
    const request = ++latest;
    try {
      const result = await api('/api/clinic/logo');
      if (request !== latest) return;
      remember(result.logo_base64);
      show(result.logo_base64);
    } catch (error) {
      // A missing logo migration must not prevent ordinary login/account use.
      if (request === latest) onError?.(error.message);
    }
  }

  try {
    show(localStorage.getItem(KEY));
  } catch {
    /* no remembered logo */
  }
  window.EyeNovaLogo = { show, load, cancel, remember };
})();
