'use strict';
// Remembers the login while this browser tab is open, so that a refresh stays signed in.
// Closing the tab signs out. Only the token and its end time are kept, never the password.
(() => {
  const role = document.body.dataset.portalRole || 'doctor';
  const PAGES = {
    doctor: { login: '/login', home: '/doctor' },
    staff: { login: '/staff/login', home: '/staff' },
  };
  const KEY = `eyenova.session.${role}`;
  const NOTE = 'eyenova.note';

  // Stores a new login. expiresIn is in seconds.
  function save(token, expiresIn) {
    const endsAt = Date.now() + Math.max(0, expiresIn - 10) * 1000;
    sessionStorage.setItem(KEY, JSON.stringify({ token, endsAt }));
  }

  // The stored login, or null when there is none or it is too old.
  function read() {
    const saved = JSON.parse(sessionStorage.getItem(KEY) || 'null');
    return saved && saved.endsAt > Date.now() ? saved : null;
  }

  // Forgets the login and goes to the login page, which shows the message.
  function end(text = '', kind = 'info') {
    sessionStorage.removeItem(KEY);
    if (text) sessionStorage.setItem(NOTE, JSON.stringify({ text, kind }));
    window.location.replace(PAGES[role].login);
  }

  // The message left by end(), read once.
  function takeNote() {
    const note = JSON.parse(sessionStorage.getItem(NOTE) || 'null');
    sessionStorage.removeItem(NOTE);
    return note;
  }

  window.EyeNovaSession = { role, home: PAGES[role].home, save, read, end, takeNote };
})();
