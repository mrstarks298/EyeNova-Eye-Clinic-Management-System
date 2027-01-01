'use strict';

// Small screen helpers shared by the login, doctor and staff scripts.
(() => {
  const $ = (id) => document.getElementById(id);

  // Shows or hides a notice.
  function message(id, text = '', kind = 'error') {
    const element = $(id);
    element.textContent = text;
    element.className = `notice ${kind}`;
    element.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    element.hidden = !text;
  }

  // A small pop-up that says an action is done, and goes away by itself after 3 seconds.
  // Errors and anything that must be read or copied stay on the page as notices.
  const TOAST_TIME = 3000;
  let toastTimer = null;
  function toast(text) {
    let box = $('toast');
    if (!box) {
      box = document.createElement('div');
      box.id = 'toast';
      box.setAttribute('role', 'status');
      $('auth-portal').append(box);
    }
    box.textContent = text;
    box.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (box.hidden = true), TOAST_TIME);
  }

  // Disables a button and changes its text while work is running.
  function busy(id, active, text) {
    const button = $(id);
    button.disabled = active;
    (button.querySelector('span') || button).textContent = text;
  }

  // Clears a form and hides any shown password.
  function resetForm(form) {
    if (!form) return;
    form.reset();
    form.querySelectorAll('[data-password-toggle]').forEach((button) => {
      $(button.dataset.passwordToggle).type = 'password';
      button.textContent = 'Show';
      button.setAttribute('aria-pressed', 'false');
      button.setAttribute('aria-label', button.getAttribute('aria-label').replace(/^Hide/, 'Show'));
    });
  }

  // Show / Hide buttons on password fields.
  document.querySelectorAll('[data-password-toggle]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = $(button.dataset.passwordToggle);
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      button.textContent = show ? 'Hide' : 'Show';
      button.setAttribute('aria-pressed', String(show));
      const label = button
        .getAttribute('aria-label')
        .replace(/^(Show|Hide)/, show ? 'Hide' : 'Show');
      button.setAttribute('aria-label', label);
    });
  });

  // Lets a file from the computer be dropped on `area`, the same as choosing it in `input`.
  // Anything else that is dragged, such as a label on the paper, is left alone.
  function fileDrop(area, input) {
    for (const name of ['dragover', 'dragleave', 'drop']) {
      area.addEventListener(name, (event) => {
        if (name === 'dragleave') return area.removeAttribute('data-drop-over');
        if (!event.dataTransfer.types.includes('Files')) return;
        // Without this the browser would leave the page and open the file.
        event.preventDefault();
        area.toggleAttribute('data-drop-over', name === 'dragover');
        if (name !== 'drop') return;
        input.files = event.dataTransfer.files;
        input.dispatchEvent(new Event('change'));
      });
    }
  }

  // The date box above a patient list, with a Today button. chosen() is '' for today, else the
  // earlier day picked. changed is called when the user picks another day.
  function dayPicker(input, todayButton, changed) {
    const today = () =>
      new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
    let picked = '';
    // Shows the picked day. Today is worked out each time, so it moves on after midnight.
    function draw() {
      input.max = today();
      input.value = picked || today();
      todayButton.hidden = !picked;
    }
    function pick(value) {
      picked = value && value < today() ? value : '';
      draw();
    }
    input.addEventListener('change', () => {
      pick(input.value);
      changed();
    });
    todayButton.addEventListener('click', () => {
      pick('');
      changed();
    });
    draw();
    return {
      chosen() {
        draw();
        return picked;
      },
      reset: () => pick(''),
    };
  }

  // A saved time as dd-mm-yyyy and hours:minutes.
  function dateTime(value) {
    const moment = new Date(value);
    const day = moment.toLocaleDateString('en-GB').replaceAll('/', '-');
    const time = moment.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
    return `${day} ${time}`;
  }

  window.EyeNovaUI = { $, message, toast, busy, resetForm, fileDrop, dayPicker, dateTime };
})();
