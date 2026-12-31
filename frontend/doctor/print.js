'use strict';
// Print / Save PDF of a prescription on A4, on the clinic's paper.
// The printed layout is the #print-sheet block in doctor_dashboard.html. Used by intake.js.
(() => {
  const { $ } = window.EyeNovaUI;
  const SMALLEST_TEXT = 9;

  // Writes the notes into the template's blocks. A value with a place of its own is left out.
  function fill(notes, positions) {
    document.querySelectorAll('#print-area [data-print]').forEach((box) => {
      const key = box.dataset.print;
      const elsewhere = positions[key] && !window.EyeNovaPaper.BLOCKS.includes(key);
      box.textContent = (!elsewhere && notes[key]) || '';
    });
    // A block without a place was removed from the paper.
    document.querySelectorAll('#print-area [data-block]').forEach((block) => {
      const spot = positions[block.dataset.block];
      block.hidden = !spot;
      if (spot) window.EyeNovaPaper.place(block, spot);
    });
  }

  // Prints every single value (patient details and lone fields) at its place.
  function placeValues(notes, patient, positions) {
    const values = { ...notes };
    for (const key of ['name', 'number', 'age', 'sex', 'village', 'date']) {
      values[key] = window.EyeNovaPaper.detail(key, patient, positions);
    }
    $('print-fields').replaceChildren(
      ...Object.entries(positions)
        .filter(([key]) => !window.EyeNovaPaper.BLOCKS.includes(key) && values[key])
        .map(([key, spot]) => {
          const space = document.createElement('div');
          space.dataset.field = key;
          space.textContent = values[key];
          window.EyeNovaPaper.place(space, spot);
          return space;
        }),
    );
  }

  // Loads the paper in use and puts everything in its place.
  async function placeOnPaper(api, notes, patient, withPaper) {
    const paper = await window.EyeNovaPaper.inUse(api);
    fill(notes, paper.positions);
    placeValues(notes, patient, paper.positions);
    const picture = $('print-paper');
    picture.hidden = !withPaper;
    // Pre-printed paper has its heading already: the names go with the printed design only.
    window.EyeNovaPaper.heading($('print-head'), paper);
    if (!withPaper) $('print-head').hidden = true;
    if (picture.hidden) return;
    picture.src = await window.EyeNovaPaper.picture(api, paper);
    await picture.decode();
  }

  // Makes the writing in one space smaller until it fits. Returns false if it still does not fit.
  function fit(area) {
    for (let size = 13; size >= SMALLEST_TEXT; size -= 0.5) {
      area.style.fontSize = `${size}px`;
      // A block scrolls inside its own box; its content must not be taller than the box.
      const content = area.querySelector('.b-in') || area;
      if (content.scrollHeight <= area.clientHeight + 2) return true;
    }
    return false;
  }

  // Opens the browser's print window, where "Save as PDF" can also be chosen.
  async function print({ api, notes, patient, withPaper }) {
    await placeOnPaper(api, notes, patient, withPaper);
    const spaces = [...$('print-fields').children];
    spaces.push(...document.querySelectorAll('#print-area [data-block]:not([hidden])'));
    const tooLong = spaces.find((space) => !fit(space));
    if (tooLong) {
      const key = tooLong.dataset.field || tooLong.dataset.block;
      const label = document.querySelector(`[data-pick="${key}"]`).textContent;
      throw new Error(
        `The space for ${label} is too small. Make it bigger or shorten the text, then print again.`,
      );
    }
    document.body.classList.add('printing');
    window.addEventListener('afterprint', () => document.body.classList.remove('printing'), {
      once: true,
    });
    window.print();
  }

  // Removes patient data from the printed sheet.
  function clear() {
    document.body.classList.remove('printing');
    fill({}, {});
    $('print-fields').replaceChildren();
    $('print-paper').removeAttribute('src');
  }

  window.EyeNovaPrint = { print, clear };
})();
