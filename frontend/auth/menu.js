'use strict';
// The « button on the corner of the left menu folds it to a thin strip; » opens it again.
// The choice is remembered on this computer.
(() => {
  const KEY = 'eyenova.menu_hidden';
  const root = document.getElementById('auth-portal');
  const button = document.getElementById('btn_menu');

  function show(hidden) {
    root.toggleAttribute('data-menu-hidden', hidden);
    button.setAttribute('aria-expanded', !hidden);
    button.title = hidden ? 'Show the menu' : 'Hide the menu';
    button.textContent = hidden ? '»' : '«';
  }

  button.addEventListener('click', () => {
    const hidden = !root.hasAttribute('data-menu-hidden');
    localStorage.setItem(KEY, hidden ? '1' : '');
    show(hidden);
  });
  show(localStorage.getItem(KEY) === '1');
})();
