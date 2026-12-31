'use strict';

// Shows the hospital name in place of "EyeNova" once it is known on this computer.
(() => {
  // Only the name is saved in the browser. The login token is never saved.
  const key = 'eyenova.hospital_name';

  // Writes the name in every brand spot and hides the product tagline.
  function show(name) {
    if (!name) return;
    document.querySelectorAll('[data-hospital-name]').forEach((element) => {
      element.textContent = name;
    });
    document.querySelectorAll('[data-product-tagline]').forEach((element) => {
      element.hidden = true;
    });
  }

  // Saves the name after registration or login, then shows it.
  function remember(name) {
    // Storage can be blocked by browser settings; the name is still shown now.
    try {
      localStorage.setItem(key, name);
    } catch {
      /* not saved */
    }
    show(name);
  }

  try {
    show(localStorage.getItem(key));
  } catch {
    /* keep "EyeNova" */
  }
  window.EyeNovaHospital = { show, remember };
})();
