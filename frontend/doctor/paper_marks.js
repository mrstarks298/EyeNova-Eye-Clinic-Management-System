'use strict';
// Paper setup: every item of the template is a box on the paper preview. It can be dragged,
// resized by its round dot, or removed with ×. A removed item is added back from the list.
// Used by prescription_paper.js.
(() => {
  const { $ } = window.EyeNovaUI;
  const { BLOCKS } = window.EyeNovaPaper;
  // Size of a single value when there is nothing better, in percent.
  const SMALL = { w: 18, h: 3 };
  const preview = $('paper-preview');
  // positions: where each item stands now. defaults: where it goes when it is added back.
  let positions = {},
    defaults = {},
    selected = null,
    action = null;

  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const round = (value) => Math.round(value * 10) / 10;
  const chip = (key) => document.querySelector(`[data-pick="${key}"]`);
  const element = (key) => preview.querySelector(`[data-box="${key}"]`);
  const isBlock = (key) => BLOCKS.includes(key);

  // Keeps a box inside the page and not too small.
  function insidePage({ x, y, w, h }) {
    w = clamp(w, 2, 100);
    h = clamp(h, 1.5, 100);
    return {
      x: round(clamp(x, 0, 100 - w)),
      y: round(clamp(y, 0, 100 - h)),
      w: round(w),
      h: round(h),
    };
  }

  // A block shows the same titles and lines as the printed paper; a value shows its name.
  function contentOf(key) {
    if (!isBlock(key)) {
      const name = document.createElement('span');
      name.textContent = chip(key).textContent;
      return name;
    }
    const holder = document.createElement('div');
    holder.className = 'tf';
    holder.append(window.EyeNovaBlocks.preview(key));
    return holder;
  }

  // Makes the draggable box of one item, with its round dot and × button.
  function newBox(key) {
    const box = document.createElement('div');
    box.className = 'paper-box';
    box.dataset.box = key;
    box.toggleAttribute('data-item', isBlock(key));
    const corner = document.createElement('i');
    corner.className = 'paper-corner';
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'paper-remove';
    remove.textContent = '×';
    remove.title = `Remove ${chip(key).textContent}`;
    remove.addEventListener('click', () => {
      delete positions[key];
      draw(key);
    });
    box.append(contentOf(key), corner, remove);
    preview.append(box);
    return box;
  }

  // Shows one item where it stands, or takes it off the paper.
  function draw(key) {
    const spot = positions[key];
    chip(key).toggleAttribute('data-placed', Boolean(spot));
    if (!spot) return element(key)?.remove();
    const box = element(key) || newBox(key);
    Object.assign(box.style, {
      left: `${spot.x}%`,
      top: `${spot.y}%`,
      width: `${spot.w}%`,
      height: `${spot.h}%`,
    });
    box.toggleAttribute('data-selected', key === selected);
  }

  // Highlights the item being worked on.
  function select(key) {
    selected = key;
    preview.querySelectorAll('[data-box]').forEach((box) => {
      box.toggleAttribute('data-selected', box.dataset.box === key);
    });
  }

  // Stores an item's new place and redraws it.
  function write(key, value) {
    positions[key] = insidePage(value);
    draw(key);
  }

  // Puts an item where the doctor dropped it. A single value fits itself to the printed line.
  function place(key, point) {
    select(key);
    if (isBlock(key)) {
      const { w, h } = defaults[key] || { w: 40, h: 6 };
      return write(key, { x: point.x, y: point.y, w, h });
    }
    const line = window.EyeNovaPaperSnap.find($('paper-image'), point);
    write(key, line || { x: point.x, y: point.y - SMALL.h, ...SMALL });
  }

  // Where the pointer is, in percent of the page.
  function pointOf(event) {
    const page = preview.getBoundingClientRect();
    return {
      x: clamp(((event.clientX - page.left) / page.width) * 100, 0, 100),
      y: clamp(((event.clientY - page.top) / page.height) * 100, 0, 100),
    };
  }

  // Press on a box: move it, or resize it by its dot.
  preview.addEventListener('pointerdown', (event) => {
    // The × button works by its own click.
    if (event.target.closest('.paper-remove')) return;
    const box = event.target.closest('[data-box]');
    if (!box) return;
    event.preventDefault();
    const key = box.dataset.box;
    select(key);
    const mode = event.target.closest('.paper-corner') ? 'resize' : 'move';
    action = { mode, key, from: pointOf(event), before: positions[key] };
    preview.setPointerCapture(event.pointerId);
  });
  preview.addEventListener('pointermove', (event) => {
    if (!action) return;
    const { mode, key, from, before } = action;
    const at = pointOf(event);
    const dx = at.x - from.x;
    const dy = at.y - from.y;
    if (mode === 'move') write(key, { ...before, x: before.x + dx, y: before.y + dy });
    else write(key, { ...before, w: before.w + dx, h: before.h + dy });
  });
  preview.addEventListener('pointerup', () => {
    action = null;
  });

  // Click adds a removed item back to its usual place; it can also be dragged onto the paper.
  document.querySelectorAll('[data-pick]').forEach((button) => {
    button.addEventListener('click', () => {
      const key = button.dataset.pick;
      select(key);
      if (!positions[key]) write(key, defaults[key] || { x: 40, y: 45, ...SMALL });
    });
    button.addEventListener('dragstart', (event) => {
      event.dataTransfer.setData('text/plain', button.dataset.pick);
    });
  });
  // Without this the browser does not allow a drop.
  preview.addEventListener('dragover', (event) => event.preventDefault());
  preview.addEventListener('drop', (event) => {
    event.preventDefault();
    const key = event.dataTransfer.getData('text/plain');
    if (key && chip(key)) place(key, pointOf(event));
  });

  // Shows a paper's items. usual: the places used when an item is added back.
  function set(saved = {}, usual = {}) {
    // A paper saved earlier may have an item that is no longer offered; it is left out.
    positions = Object.fromEntries(Object.entries(saved).filter(([key]) => chip(key)));
    defaults = { ...usual };
    selected = null;
    preview.querySelectorAll('.paper-box').forEach((box) => box.remove());
    document.querySelectorAll('[data-pick]').forEach((button) => draw(button.dataset.pick));
  }

  window.EyeNovaPaperMarks = { set, get: () => structuredClone(positions) };
})();
