'use strict';
// The template's blocks are written once, in the intake form (doctor_dashboard.html).
// This makes their copies for the printed page and for the paper setup preview.
(() => {
  const { $ } = window.EyeNovaUI;
  // The boxes of the form that hold one field each.
  const FIELDS = 'label.b-field, label.b-pick, label.b-num';
  // Taken now, before paper_sheet.js moves any field to its own place.
  const originals = [...$('intake-form').querySelectorAll('[data-block]')].map((block) =>
    block.cloneNode(true),
  );

  // A copy without typing boxes. For print, each field gets a place for its saved text.
  function copyOf(block, forPrint) {
    const copy = block.cloneNode(true);
    copy.querySelectorAll(FIELDS).forEach((field) => {
      const box = document.createElement('div');
      box.className = field.className;
      if (forPrint) {
        const text = document.createElement('span');
        text.dataset.print = field.querySelector('[name]').name;
        box.append(text);
      }
      field.replaceWith(box);
    });
    return copy;
  }

  document
    .querySelector('#print-area .tf')
    .append(...originals.map((block) => copyOf(block, true)));

  // The empty copy of one block, for the paper setup preview.
  const preview = (key) =>
    copyOf(
      originals.find((block) => block.dataset.block === key),
      false,
    );

  window.EyeNovaBlocks = { preview };
})();
