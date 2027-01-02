'use strict';
// "Speak" on Patient Intake: click a box on the paper, press Speak, and say the words. The
// matching phrases are written into that box. The patient bar says what was written, with Undo.
// A phrase the doctor denied ("no watering") is not written; an unclear one is marked to check.
(() => {
  const { $, message } = window.EyeNovaUI;
  const match = window.EyeNovaVoiceMatch;
  const note = $('voice-note');
  const button = $('btn_voice');
  const form = $('intake-form');
  // The boxes that have a list of phrases to listen for, and their names.
  const BOXES = {
    chief_complaints: 'Chief complaints',
    systemic_history: 'Systemic illness',
    ocular_history: 'Ocular surgical history',
    anterior_od: 'Anterior segment, right eye',
    anterior_os: 'Anterior segment, left eye',
    rx: 'Rx',
    advice: 'Advice',
  };
  // The box last clicked on the paper, and so the one spoken into.
  let target = '',
    // stop: ends the listening that is running. session: late answers are ignored.
    stop = null,
    session = 0,
    list = [],
    // For Undo: each box and its text before a sentence was written into it.
    history = [],
    // The words the speech model knows, read once.
    words = null;

  // ---------- The limited list ----------
  // The starter diagnosis and Rx rows, with the clinic's own files where uploaded.
  async function rules() {
    const data = await (await fetch('/assets/doctor/diagnosis_rules.json')).json();
    try {
      const own = await window.EyeNovaRuleFiles.current();
      Object.assign(data, own.dx || {}, own.rx || {});
    } catch {
      // The starter list still works when the clinic's files cannot be read.
    }
    return data;
  }

  async function modelWords() {
    if (words) return words;
    const answer = await fetch('/assets/vendor/vosk/words-en-in.txt');
    if (!answer.ok) throw new Error('The speech model is not on the server yet.');
    words = new Set((await answer.text()).split('\n'));
    return words;
  }

  // Every phrase that belongs to one box: its buttons, and the rows of the files.
  async function boxPhrases(target) {
    const data = await rules();
    const buttons = [...document.querySelectorAll(`[data-phrase="${target}"]`)].map((item) =>
      item.textContent.trim().replace(/\s+/g, ' '),
    );
    const extra = {
      chief_complaints: data.c.flatMap((item) => [item.name, ...(item.syn || '').split(',')]),
      advice: data.rx.flatMap((row) => row.adv),
      // Medicines of the Rx file; headings such as "Topically:" are not medicines.
      rx: data.rx.flatMap((row) => row.rx).filter((line) => !/:$|ly$/.test(line.trim())),
    };
    // "Watering" on a button and "watering" in a file are one phrase; the button's writing is kept.
    const once = new Map();
    for (const text of [...buttons, ...(extra[target] || [])]) {
      const key = text.trim().toLowerCase();
      if (key && !once.has(key)) once.set(key, text.trim());
    }
    return [...once.values()];
  }

  // For one box: all its phrases, those that can be heard, and how many cannot.
  async function vocabulary(target) {
    const texts = await boxPhrases(target);
    const known = await modelWords();
    const can = match.phrases(texts, (word) => known.has(word));
    const missing = texts.length - can.length;
    if (target === 'chief_complaints') can.push(...match.durations());
    return { texts, can, missing };
  }

  // ---------- The line in the patient bar ----------
  // check: something the doctor should look at.
  function status(text, check = false) {
    $('voice-status').textContent = text;
    note.hidden = !text;
    note.toggleAttribute('data-check', check);
    $('btn_voice_undo').hidden = !history.length;
  }

  function listening(on) {
    button.textContent = on ? '■ Stop' : '🎤 Speak';
    button.setAttribute('aria-pressed', String(on));
    form.querySelector('[data-listening]')?.removeAttribute('data-listening');
    if (on) form.elements[target].setAttribute('data-listening', '');
  }

  // ---------- Writing what was heard ----------
  function showHeard(text, words) {
    const doubtful = words.filter((item) => item.conf < match.SURE).map((item) => item.word);
    const { found, refused } = match.find(text, list, doubtful);
    const box = form.elements[target];
    const old = box.value;
    for (const item of found) window.EyeNovaIntake.add(target, item.text);
    if (box.value !== old) history.push({ box, text: old });

    const parts = [];
    if (found.length) parts.push(`Written: ${found.map((item) => item.text).join(', ')}.`);
    const unclear = found.filter((item) => item.check).map((item) => item.text);
    if (unclear.length) parts.push(`Please check: ${unclear.join(', ')}.`);
    for (const phrase of refused)
      parts.push(`Not written, you said NO ${phrase.toLowerCase()}.`);
    if (!parts.length) {
      // A cough or talk in the room must not wipe the message about what was written.
      if (history.length) return;
      parts.push(`Heard “${text}”: nothing to write.`);
    }
    status(parts.join(' '), unclear.length > 0 || refused.length > 0);
  }

  function undo() {
    const last = history.pop();
    if (!last) return;
    const { box, text } = last;
    box.value = text;
    // Saved like any other typing.
    box.dispatchEvent(new Event('input', { bubbles: true }));
    status(stop ? `Removed. ${BOXES[target]}: speak again.` : 'Removed.');
  }

  function stopListening() {
    session++;
    stop?.();
    stop = null;
    listening(false);
  }

  // Listens for the phrases of the chosen box.
  async function startListening() {
    stopListening();
    const version = session;
    if (!target) return status('Click a space on the paper, such as Rx, then press Speak.', true);
    listening(true);
    status(`${BOXES[target]}: getting ready…`);
    try {
      const { can, missing } = await vocabulary(target);
      list = can;
      const end = await window.EyeNovaVoiceEngine.listen(
        [...new Set([...list.map((item) => item.say), ...match.alsoListenFor])],
        (text, words) => version === session && showHeard(text, words),
      );
      // Stopped, or another box clicked, while the model was loading.
      if (version !== session) return end();
      stop = end;
      const cannot = missing ? ` (${missing} phrases cannot be heard)` : '';
      status(`${BOXES[target]}: speak, then pause.${cannot}`);
    } catch (error) {
      if (version !== session) return;
      listening(false);
      status(error.message, true);
    }
  }

  // Stops listening; what was written and its Undo stay in the bar.
  function hide() {
    if (button.getAttribute('aria-pressed') !== 'true') return;
    stopListening();
    if (!history.length) status('');
  }

  // Called when the patient changes or the doctor signs out.
  function close() {
    stopListening();
    history = [];
    target = '';
    status('');
  }

  // Clicking a box on the paper chooses it; while listening, the listening moves there.
  form.addEventListener('focusin', (event) => {
    const { name } = event.target;
    if (!BOXES[name] || name === target) return;
    target = name;
    if (button.getAttribute('aria-pressed') === 'true') startListening();
  });
  // Pressing Speak must not take the cursor out of the box.
  button.addEventListener('mousedown', (event) => event.preventDefault());
  button.addEventListener('click', () =>
    button.getAttribute('aria-pressed') === 'true' ? hide() : startListening(),
  );
  $('btn_voice_undo').addEventListener('click', undo);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') hide();
  });

  // phrasesOf: also used by typing.js for the suggestions while typing.
  window.EyeNovaVoice = { close, hide, phrasesOf: boxPhrases };
})();
