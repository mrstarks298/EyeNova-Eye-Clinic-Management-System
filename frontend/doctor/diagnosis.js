'use strict';
// The "Possible diagnosis" panel of Patient Intake. The panel is in doctor_dashboard.html.
// It only suggests; the doctor ticks what is right. "Final diagnosis" then shows, in the same
// panel, the usual Rx and Advice lines of each diagnosis. Nothing is written until the doctor
// clicks a line; a second click takes it out again.
// Ranking is in diagnosis_rank.js.
(() => {
  const { $ } = window.EyeNovaUI;
  const HINT = 'Tick one or more diagnoses';
  const form = $('intake-form');
  const panel = $('diagnosis-panel');
  const list = $('diagnosis-list');
  const ticked = new Set();
  let rules = null,
    timer = null;

  // The starter list, with the rows of the clinic's own files in its place where uploaded.
  // Read when the panel is first opened, and again after a file is changed.
  async function load() {
    if (rules) return;
    const response = await fetch('/assets/doctor/diagnosis_rules.json');
    if (!response.ok) throw new Error('The diagnosis list could not be loaded.');
    const data = await response.json();
    try {
      const own = await window.EyeNovaRuleFiles.current();
      Object.assign(data, own.dx || {}, own.rx || {});
    } catch {
      // The starter list still works when the clinic's files cannot be read.
      hint('Your own files could not be read; the starter list is used.');
    }
    rules = window.EyeNovaDiagnosisRank.prepare(data);
  }

  // Shows one line in place of the list.
  function note(text) {
    const item = document.createElement('li');
    item.className = 'diagnosis-none';
    item.textContent = text;
    list.replaceChildren(item);
  }

  // One diagnosis: a tick box, its number and its name.
  function row(name, index) {
    const item = document.createElement('li');
    const label = document.createElement('label');
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.value = name;
    box.checked = ticked.has(name);
    box.addEventListener('change', () => (box.checked ? ticked.add(name) : ticked.delete(name)));
    const number = document.createElement('span');
    number.className = 'diagnosis-rank';
    number.textContent = index + 1;
    const text = document.createElement('span');
    text.textContent = name;
    label.append(box, number, text);
    item.append(label);
    return item;
  }

  // Ranks again from what is written now.
  function refresh() {
    if (panel.hidden || !rules) return;
    const chief = form.elements.chief_complaints.value;
    const history = ['systemic_history', 'ocular_history']
      .map((name) => form.elements[name].value)
      .join('\n');
    const names = window.EyeNovaDiagnosisRank.rank(rules, chief, history);
    if (!names.length) return note('Type the chief complaint in the notes.');
    list.replaceChildren(...names.map(row));
  }

  // Shows or hides the panel; the phrase panels make room for it.
  function show(on) {
    if (on) {
      window.EyeNovaHistory.hide();
      window.EyeNovaVoice.hide();
    }
    showView(false);
    panel.hidden = !on;
    $('doctor-intake').toggleAttribute('data-diagnosis', on);
    $('btn_diagnosis').setAttribute('aria-pressed', on);
  }

  // Opens the panel and lists the suggestions.
  async function open() {
    show(true);
    try {
      await load();
      refresh();
    } catch (error) {
      note(error.message);
    }
  }

  // Closes the panel and forgets the ticks. Also called when another patient is opened.
  function close() {
    show(false);
    ticked.clear();
    $('diagnosis-lines').replaceChildren();
    list.replaceChildren();
  }

  // Shows a short message under the list for a few seconds.
  function hint(text) {
    $('diagnosis-hint').textContent = text;
    setTimeout(() => ($('diagnosis-hint').textContent = HINT), 2500);
  }

  // The diagnoses that are ticked now.
  const chosen = () => [...list.querySelectorAll('input:checked')].map((box) => box.value);

  // Lines such as "Topically" or "Medical management:" are headings, not something to add.
  const isHeading = (line) =>
    line.endsWith(':') || /^(topically|topicaliy|systemically|orally)$/i.test(line);
  const linesIn = (name) => form.elements[name].value.split('\n');

  // Adds the line to Rx or Advice, or takes it out when it is already there.
  function toggleLine(name, line) {
    const box = form.elements[name];
    const written = linesIn(name).filter((text) => text.trim());
    const next = written.includes(line)
      ? written.filter((text) => text !== line)
      : [...written, line];
    box.value = next.join('\n');
    box.dispatchEvent(new Event('input', { bubbles: true }));
  }

  // Ticks the lines that are in the prescription now.
  function markLines() {
    $('diagnosis-lines')
      .querySelectorAll('[data-line]')
      .forEach((button) => {
        const added = linesIn(button.dataset.field).includes(button.dataset.line);
        button.setAttribute('aria-pressed', added);
      });
  }

  function element(tag, text, className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
  }

  // One line of Rx or Advice: a button, or a plain heading.
  function lineRow(field, line) {
    if (isHeading(line)) return element('p', line, 'line-heading');
    const button = element('button', line, 'line');
    button.type = 'button';
    button.dataset.field = field;
    button.dataset.line = line;
    button.addEventListener('click', () => toggleLine(field, line));
    return button;
  }

  // The part of one diagnosis: it opens and closes; the first one starts open.
  function diagnosisSection(name, index) {
    const section = document.createElement('details');
    section.open = index === 0;
    section.append(element('summary', name));
    const lines = window.EyeNovaDiagnosisRank.rxLines(rules, [name]);
    for (const [field, title] of [
      ['rx', 'Rx'],
      ['advice', 'Advice'],
    ]) {
      if (!lines[field].length) continue;
      section.append(element('h4', title), ...lines[field].map((line) => lineRow(field, line)));
    }
    if (!lines.rx.length && !lines.advice.length) {
      section.append(element('p', 'No Rx saved for this diagnosis.', 'line-none'));
    }
    return section;
  }

  // The panel shows either the suggestions or the lines of the chosen diagnoses.
  function showView(lines) {
    list.hidden = lines;
    $('diagnosis-lines').hidden = !lines;
    $('btn_back_diagnosis').hidden = !lines;
    document.querySelector('.diagnosis-actions').hidden = lines;
    $('diagnosis-title').textContent = lines ? 'Rx and Advice' : 'Possible diagnosis';
    $('diagnosis-hint').textContent = lines ? 'Click a line to add it, again to remove it' : HINT;
  }

  // Writes the ticked diagnoses into Impressions, then offers their Rx and Advice.
  function finalDiagnosis() {
    const names = chosen();
    if (!names.length) return hint('Tick a diagnosis first');
    addToImpressions();
    $('diagnosis-lines').replaceChildren(...names.map(diagnosisSection));
    showView(true);
    markLines();
  }

  // Writes the ticked diagnoses into Impressions, without repeating one.
  function addToImpressions() {
    const names = chosen();
    if (!names.length) return hint('Tick a diagnosis first');
    const impressions = form.elements.impressions;
    for (const name of names) {
      const current = impressions.value.trimEnd();
      if (current.toLowerCase().includes(name.toLowerCase())) continue;
      impressions.value = current ? `${current}, ${name}` : name;
    }
    impressions.dispatchEvent(new Event('input', { bubbles: true }));
    hint('Added to Impressions');
  }

  $('btn_diagnosis').addEventListener('click', () => (panel.hidden ? open() : show(false)));
  $('btn_diagnosis_close').addEventListener('click', () => show(false));
  $('btn_add_impressions').addEventListener('click', addToImpressions);
  $('btn_final_diagnosis').addEventListener('click', finalDiagnosis);
  $('btn_back_diagnosis').addEventListener('click', () => showView(false));
  // The list follows the typing.
  form.addEventListener('input', () => {
    markLines();
    clearTimeout(timer);
    timer = setTimeout(refresh, 250);
  });

  // Called after a file is changed, so that the next search uses it.
  const forgetRules = () => (rules = null);

  window.EyeNovaDiagnosis = { close, forgetRules, hide: () => show(false) };
})();
