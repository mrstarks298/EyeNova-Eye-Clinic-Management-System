'use strict';
// Shows the clinic's prescription paper behind the intake sheet, as in the source file.
// Each block and value stands where the paper setup placed it.
// Only the place on screen changes: the form and its saving stay the same.
(() => {
  const { $, message } = window.EyeNovaUI;
  const form = $('intake-form');
  // Items that are patient details, not boxes to type in.
  const DETAILS = ['name', 'age', 'sex', 'date', 'number', 'village'];
  // A single value lower than this (percent of the page) has no room for its name.
  const SMALL = 5;
  let session = 0;
  // Fields moved out of their block, so that they can be put back.
  let moved = [];

  // Makes the box of one value that has its own place.
  function newSpot(spot) {
    const box = document.createElement('div');
    box.className = 'paper-spot';
    box.toggleAttribute('data-small', spot.h < SMALL);
    window.EyeNovaPaper.place(box, spot);
    return box;
  }

  // Puts the sheet back to its plain form.
  function clear() {
    session++;
    $('doctor-intake').removeAttribute('data-name-on-paper');
    loading(false);
    for (const { holder, mark } of moved) mark.replaceWith(holder);
    moved = [];
    form.querySelectorAll('.paper-spot').forEach((box) => box.remove());
    form.querySelectorAll('[data-block]').forEach((block) => {
      block.removeAttribute('style');
      block.hidden = false;
    });
    form.removeAttribute('data-paper');
    form.style.backgroundImage = '';
    $('sheet-head').hidden = true;
  }

  // Each block and value goes to its place; a block without a place was removed.
  function arrange(paper, image, patient) {
    const positions = paper.positions;
    form.querySelectorAll('[data-block]').forEach((block) => {
      const spot = positions[block.dataset.block];
      block.hidden = !spot;
      if (spot) window.EyeNovaPaper.place(block, spot);
    });
    for (const [key, spot] of Object.entries(positions)) {
      if (window.EyeNovaPaper.BLOCKS.includes(key)) continue;
      if (DETAILS.includes(key)) {
        const box = newSpot(spot);
        box.dataset.detail = key;
        box.textContent = window.EyeNovaPaper.detail(key, patient, positions);
        form.append(box);
      } else if (form.elements[key]) {
        // A single field with a place of its own leaves its block.
        const holder = form.elements[key].closest('label');
        const mark = document.createComment(key);
        holder.replaceWith(mark);
        const box = newSpot(spot);
        box.append(holder);
        form.append(box);
        moved.push({ holder, mark });
      }
    }
    form.toggleAttribute('data-paper', true);
    form.style.backgroundImage = `url("${image}")`;
    window.EyeNovaPaper.heading($('sheet-head'), paper);
    // The bar above the sheet does not repeat the name the paper already shows.
    $('doctor-intake').toggleAttribute(
      'data-name-on-paper',
      Boolean(form.querySelector('[data-detail="name"]')),
    );
  }

  // Hides the sheet until the paper is in place, so that the plain form never flashes up.
  const loading = (on) => $('doctor-intake').toggleAttribute('data-loading', on);

  // The paper in use and its picture (kept in memory by paper.js after the first time).
  async function fetchPaper(api) {
    const paper = await window.EyeNovaPaper.inUse(api);
    return { paper, image: await window.EyeNovaPaper.picture(api, paper) };
  }

  // Called at login and when a patient is clicked, so that the paper is ready sooner.
  const preload = (api) => fetchPaper(api).catch(() => {});

  // Called when a patient's sheet is opened. Without a paper the plain sheet stays.
  async function show(api, patient) {
    clear();
    loading(true);
    const current = session;
    try {
      const { paper, image } = await fetchPaper(api);
      if (current === session) arrange(paper, image, patient);
    } catch (error) {
      if (current === session) message('paper-sheet-note', error.message);
    } finally {
      if (current === session) loading(false);
    }
  }

  window.EyeNovaPaperSheet = { show, clear, preload, loading };
})();
