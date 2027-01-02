'use strict';
// Dose bar: while a medicine line of the Rx box is being written, choose how often, for how many
// days and (for tablets and syrups) the food timing. It rewrites that one line, for example
// "Ed. Dew Eye - 4 times a day for 7 days". Only the text is kept; the bar is never printed.
//
// Reading order: 1. reading a line  2. showing the bar  3. writing the line  4. keys and clicks
(() => {
  const $ = (id) => document.getElementById(id);
  const box = $('intake-form').elements.rx;
  const bar = $('dose-bar');

  // ---------- 1. Reading a line ----------
  // How the medicine is taken is told by the word it starts with.
  const KINDS = { tab: 'tablet', t: 'tablet', cap: 'tablet', syr: 'syrup', inj: 'injection', ed: 'drop', oc: 'drop' };
  const TABLET = ['OD', 'BD', 'TDS', 'QID', '5X', 'STAT'];
  const FREQUENCIES = {
    tablet: TABLET,
    syrup: TABLET,
    injection: ['OD', 'BD', 'STAT'],
    drop: ['once a day', ...[2, 3, 4, 5, 6, 7, 8].map((n) => `${n} times a day`), 'STAT'],
  };
  // The medicine's name, then any of the parts the bar writes, in this order.
  const LINE = new RegExp(
    '^((?:tab|t|cap|syr|inj|ed|oc)[.,]?\\s+\\S.*?)' +
      '(?:\\s+[-–:])?' +
      '(?:\\s+(\\d+(?:\\.\\d+)?)\\s*ml)?' +
      '(?:\\s+(IM|SC|IV))?' +
      '(?:\\s+(OD|BD|TDS|QID|5X|STAT|once a day|\\d+ times a day))?' +
      '(?:\\s+for\\s+(\\d+)\\s+(day|week|month)s?)?' +
      '(?:\\s+(after food|before food|empty stomach))?\\s*$',
    'i',
  );

  // The parts of one line, or null when it is not a medicine line.
  function read(line) {
    const found = LINE.exec(line.trim());
    if (!found) return null;
    const [, name, qty = '', route = '', freq = '', days = '', unit = 'day', food = ''] = found;
    const kind = KINDS[name.split(/[.,\s]/)[0].toLowerCase()];
    return { name, kind, qty, route: route.toUpperCase(), freq, days, unit: unit.toLowerCase(), food: food.toLowerCase() };
  }

  // ---------- 2. Showing the bar ----------
  // Which line of the box the bar belongs to.
  let line = -1;

  const lines = () => box.value.split('\n');
  const cursorLine = () => box.value.slice(0, box.selectionStart).split('\n').length - 1;

  function close() {
    line = -1;
    bar.hidden = true;
  }

  // The frequency list of this kind; a word the doctor wrote that is not in it is offered too.
  function fillFrequencies(kind, written) {
    const known = FREQUENCIES[kind].find((item) => item.toLowerCase() === written.toLowerCase());
    const list = known || !written ? FREQUENCIES[kind] : [written, ...FREQUENCIES[kind]];
    $('dose_freq').replaceChildren(
      new Option('How often', ''),
      ...list.map((item) => new Option(item, item)),
    );
    $('dose_freq').value = known || written;
  }

  // Only the boxes that make sense for this medicine are shown.
  function showBoxes(kind) {
    const once = $('dose_freq').value === 'STAT';
    $('dose_qty_part').hidden = kind !== 'syrup';
    $('dose_route').hidden = kind !== 'injection';
    $('dose_days_part').hidden = once;
    $('dose_food').hidden = once || (kind !== 'tablet' && kind !== 'syrup');
  }

  // Under the Rx box, or above it when there is no room below.
  function place() {
    if (bar.hidden) return;
    const field = box.getBoundingClientRect();
    const below = field.bottom + 4;
    const fits = below + bar.offsetHeight < window.innerHeight;
    bar.style.top = `${fits ? below : Math.max(4, field.top - bar.offsetHeight - 4)}px`;
    bar.style.left = `${Math.max(4, Math.min(field.left, window.innerWidth - bar.offsetWidth - 8))}px`;
  }

  function show(number) {
    const parts = read(lines()[number] || '');
    if (!parts) return close();
    line = number;
    fillFrequencies(parts.kind, parts.freq);
    $('dose_qty').value = parts.qty;
    $('dose_route').value = parts.route;
    $('dose_days').value = parts.days;
    $('dose_unit').value = parts.unit;
    $('dose_food').value = parts.food;
    showBoxes(parts.kind);
    bar.hidden = false;
    place();
  }

  // ---------- 3. Writing the line ----------
  // True while the bar itself is changing the box.
  let writing = false;

  function write() {
    const all = lines();
    const parts = read(all[line] || '');
    if (!parts) return close();
    showBoxes(parts.kind);
    const freq = $('dose_freq').value;
    const days = $('dose_days').value.replace(/\D/g, '');
    $('dose_days').value = days;
    const once = freq === 'STAT';
    const food = parts.kind === 'tablet' || parts.kind === 'syrup';
    const qty = $('dose_qty').value.trim();
    const dose = [
      parts.kind === 'syrup' && /^\d+(\.\d+)?$/.test(qty) ? `${qty} ml` : '',
      parts.kind === 'injection' ? $('dose_route').value : '',
      freq,
      days && !once ? `for ${days} ${$('dose_unit').value}${days === '1' ? '' : 's'}` : '',
      food && !once ? $('dose_food').value : '',
    ]
      .filter(Boolean)
      .join(' ');
    all[line] = dose ? `${parts.name} - ${dose}` : parts.name;
    writing = true;
    box.value = all.join('\n');
    // Saved like any other typing.
    box.dispatchEvent(new Event('input', { bubbles: true }));
    writing = false;
  }

  // Back to the Rx box, on a new line for the next medicine.
  function nextLine() {
    const all = lines();
    if (line === all.length - 1) all.push('');
    const next = line + 1;
    writing = true;
    box.value = all.join('\n');
    box.dispatchEvent(new Event('input', { bubbles: true }));
    writing = false;
    const end = all.slice(0, next + 1).join('\n').length;
    box.focus();
    box.setSelectionRange(end, end);
    close();
  }

  // ---------- 4. Keys and clicks ----------
  box.addEventListener('input', () => {
    if (writing) return;
    // A phrase button writes a medicine while the cursor is elsewhere: offer its dose.
    show(document.activeElement === box ? cursorLine() : lines().length - 1);
  });
  box.addEventListener('click', () => show(cursorLine()));
  box.addEventListener('keyup', (event) => {
    if (['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) show(cursorLine());
  });
  // Tab goes from the medicine line into the bar.
  box.addEventListener('keydown', (event) => {
    if (event.key !== 'Tab' || event.shiftKey || bar.hidden) return;
    event.preventDefault();
    (bar.querySelector('#dose_qty_part:not([hidden]) input, select:not([hidden])') || $('dose_freq')).focus();
  });
  bar.addEventListener('change', write);
  bar.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      write();
      nextLine();
    } else if (event.key === 'Escape') {
      event.preventDefault();
      box.focus();
      close();
    }
  });
  // A click anywhere else closes the bar. The Rx phrase buttons are part of writing Rx.
  document.addEventListener('mousedown', (event) => {
    if (!bar.contains(event.target) && event.target !== box && !event.target.closest('[data-phrase="rx"]'))
      close();
  });
  window.addEventListener('scroll', place, true);
  window.addEventListener('resize', place);

  window.EyeNovaDoseBar = { close };
})();
