'use strict';
// "Speak" on Patient Intake: the doctor speaks, matching phrases are offered, and a tap adds one.
// Nothing is written without a tap. The panel is in doctor_dashboard.html.
(() => {
  const { $, message } = window.EyeNovaUI;
  const match = window.EyeNovaVoiceMatch;
  const panel = $('voice-panel');
  const button = $('btn_voice');
  // Where the learned words of this doctor are kept, on this computer.
  let store = '',
    // stop: ends the listening that is running. session: late answers are ignored.
    stop = null,
    session = 0,
    heard = '',
    list = [],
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

  // ---------- Learned words ----------
  // { what the computer heard: the phrase the doctor chose instead }.
  const learned = () => JSON.parse(localStorage.getItem(store) || '{}');

  function learn(phrase) {
    if (!heard || !store) return;
    localStorage.setItem(store, JSON.stringify({ ...learned(), [heard]: phrase }));
  }

  // ---------- Screen ----------
  const status = (text) => ($('voice-status').textContent = text);

  // One suggestion: a tap writes it into the chosen box.
  function suggestion(phrase) {
    const choice = document.createElement('button');
    choice.type = 'button';
    choice.className = 'ghost';
    choice.textContent = phrase;
    choice.addEventListener('click', () => {
      window.EyeNovaIntake.add($('ctrl_voice_target').value, phrase);
      choice.disabled = true;
    });
    return choice;
  }

  function showHeard(text) {
    heard = match.clean(text);
    $('voice-heard').textContent = `Heard: ${text}`;
    // What the doctor chose last time for the same words comes first.
    const found = [...new Set([learned()[heard], ...match.find(text, list)].filter(Boolean))];
    $('voice-matches').replaceChildren(...found.map(suggestion));
    $('voice-correct').hidden = false;
    status(found.length ? 'Tap a phrase to write it.' : 'Nothing matched. Choose below.');
  }

  // Every phrase of the box, for when the right one was not offered.
  function fillChoices(texts) {
    const choices = texts.map((text) => new Option(text));
    $('ctrl_voice_other').replaceChildren(new Option('Choose the right phrase…', ''), ...choices);
  }

  function stopListening() {
    stop?.();
    stop = null;
    $('btn_voice_record').textContent = '🎤 Start';
  }

  function clearResults() {
    heard = '';
    $('voice-heard').textContent = '';
    $('voice-matches').replaceChildren();
    $('voice-correct').hidden = true;
  }

  async function startListening() {
    const version = ++session;
    const record = $('btn_voice_record');
    record.disabled = true;
    message('voice-message');
    clearResults();
    status('Getting ready… the first time takes a little while.');
    try {
      const { texts, can, missing } = await vocabulary($('ctrl_voice_target').value);
      list = can;
      fillChoices(texts);
      const end = await window.EyeNovaVoiceEngine.listen(
        [...new Set(list.map((item) => item.say))],
        (text) => version === session && showHeard(text),
      );
      // The panel may have been closed while the model was loading.
      if (version !== session) return end();
      stop = end;
      record.textContent = '■ Stop';
      const cannot = missing
        ? ` ${missing} phrases of this box cannot be heard by the speech model: click those.`
        : '';
      status(`Listening. Speak, then pause.${cannot}`);
    } catch (error) {
      if (version === session) {
        status('');
        message('voice-message', error.message);
      }
    } finally {
      record.disabled = false;
    }
  }

  function show(on) {
    if (on) {
      window.EyeNovaDiagnosis.hide();
      window.EyeNovaHistory.hide();
    } else {
      stopListening();
    }
    panel.hidden = !on;
    button.setAttribute('aria-pressed', on);
    $('doctor-intake').toggleAttribute('data-voice', on);
  }

  // Called when the patient changes or the doctor signs out.
  function close() {
    session++;
    show(false);
    clearResults();
    status('');
    message('voice-message');
  }

  button.addEventListener('click', () => show(panel.hidden));
  $('btn_voice_close').addEventListener('click', () => show(false));
  $('btn_voice_record').addEventListener('click', () => {
    if (!stop) return startListening();
    stopListening();
    status('Stopped.');
  });
  $('ctrl_voice_target').addEventListener('change', () => {
    close();
    show(true);
  });
  $('ctrl_voice_other').addEventListener('change', (event) => {
    const phrase = event.target.value;
    if (!phrase) return;
    window.EyeNovaIntake.add($('ctrl_voice_target').value, phrase);
    learn(phrase);
    event.target.value = '';
  });

  window.EyeNovaVoice = {
    close,
    hide: () => show(false),
    // Called at login: each doctor has their own learned words.
    openSession(account) {
      store = `eyenova.voice.${account.user.id}`;
    },
  };
})();
