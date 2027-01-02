'use strict';
// Print / Save PDF of a prescription on A4, on the clinic's paper.
// The printed layout is the #print-sheet block in doctor_dashboard.html. Used by intake.js.
// Rx and Advice that do not fit their space continue on a second page (#print-page2), on the same
// paper, with the same heading and patient details, in the same columns.
(() => {
  const { $ } = window.EyeNovaUI;
  const SMALLEST_TEXT = 9;
  // The blocks that may go on to a second page, and their names there.
  const CONTINUED = { rx: 'Rx', advice: 'Advice' };
  // The patient's details, written again at the top of page 2.
  const PATIENT = ['name', 'number', 'age', 'sex', 'village', 'date', 'referred_by'];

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
    if (!picture.hidden) {
      picture.src = await window.EyeNovaPaper.picture(api, paper);
      await picture.decode();
    }
    return paper;
  }

  // True when what is written in a space is all visible at this text size.
  function fitsAt(area, size) {
    area.style.fontSize = `${size}px`;
    // A block scrolls inside its own box; its content must not be taller than the box.
    const content = area.querySelector('.b-in') || area;
    return content.scrollHeight <= area.clientHeight + 2;
  }

  // Makes the writing in one space smaller until it fits. Returns false if it still does not fit.
  function fit(area, start) {
    for (let size = start; size > SMALLEST_TEXT; size -= 0.5) if (fitsAt(area, size)) return true;
    return fitsAt(area, Math.min(start, SMALLEST_TEXT));
  }

  // Keeps in the block as many words as fit at the chosen size, and gives back the rest.
  function cutToFit(area, size) {
    const box = area.querySelector('[data-print]');
    if (!box || fitsAt(area, size)) return '';
    const text = box.textContent;
    // Words and the spaces between them, so that no line break is lost.
    const pieces = text.split(/(\s+)/);
    let low = 0,
      high = pieces.length;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      box.textContent = pieces.slice(0, middle).join('').trimEnd();
      if (fitsAt(area, size)) low = middle;
      else high = middle - 1;
    }
    const kept = pieces.slice(0, low).join('');
    box.textContent = kept.trimEnd();
    return text.slice(kept.length).trim();
  }

  // Page 2 is the same paper as page 1: its picture, heading and patient details.
  async function copyPaper(paper) {
    const picture = $('page2-paper');
    picture.hidden = $('print-paper').hidden;
    if (!picture.hidden) {
      picture.src = $('print-paper').src;
      await picture.decode();
    }
    window.EyeNovaPaper.heading($('page2-head'), paper);
    $('page2-head').hidden = $('print-head').hidden;
    $('page2-fields').replaceChildren(
      ...[...$('print-fields').children]
        .filter((space) => PATIENT.includes(space.dataset.field))
        .map((space) => space.cloneNode(true)),
    );
  }

  // One continued text, in the column it has on page 1, from where the notes begin to where
  // they end.
  function continuedBox(key, text, positions) {
    const blocks = window.EyeNovaPaper.BLOCKS.map((name) => positions[name]).filter(Boolean);
    const top = Math.min(...blocks.map((spot) => spot.y));
    const bottom = Math.max(...blocks.map((spot) => spot.y + spot.h));
    const box = document.createElement('div');
    box.className = 'page2-box';
    box.dataset.block = key;
    window.EyeNovaPaper.place(box, { ...positions[key], y: top, h: bottom - top });
    const title = document.createElement('b');
    title.textContent = `${CONTINUED[key]} (continued)`;
    const body = document.createElement('p');
    body.textContent = text;
    box.append(title, body);
    return box;
  }

  // Writes the second page, or hides it when there is nothing for it. Nothing is ever cut off.
  async function secondPage(rest, paper) {
    $('print-page2').hidden = rest.length === 0;
    $('page2-text').replaceChildren();
    $('page2-fields').replaceChildren();
    $('page2-paper').removeAttribute('src');
    if (!rest.length) return;
    await copyPaper(paper);
    for (const [key, text] of rest) {
      const box = continuedBox(key, text, paper.positions);
      $('page2-text').append(box);
      if (!fit(box, window.EyeNovaFonts.write()))
        throw new Error(`${CONTINUED[key]} is too long for two pages. Shorten it, then print again.`);
    }
  }

  // Fits every space. Rx and Advice go on to page 2; any other that is too small is refused.
  async function layOut(paper) {
    const rest = [];
    for (const area of document.querySelectorAll('#print-area [data-block]:not([hidden])')) {
      const size = window.EyeNovaFonts.head();
      if (CONTINUED[area.dataset.block]) {
        const left = cutToFit(area, size);
        if (left) rest.push([area.dataset.block, left]);
      } else if (!fit(area, size)) tooSmall(area.dataset.block);
    }
    for (const space of $('print-fields').children)
      if (!fit(space, window.EyeNovaFonts.write())) tooSmall(space.dataset.field);
    await secondPage(rest, paper);
  }

  function tooSmall(key) {
    const label = document.querySelector(`[data-pick="${key}"]`).textContent;
    throw new Error(
      `The space for ${label} is too small. Make it bigger or shorten the text, then print again.`,
    );
  }

  // Opens the browser's print window, where "Save as PDF" can also be chosen.
  async function print({ api, notes, patient, withPaper }) {
    const paper = await placeOnPaper(api, notes, patient, withPaper);
    await layOut(paper);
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
    secondPage([]);
  }

  window.EyeNovaPrint = { print, clear };
})();
