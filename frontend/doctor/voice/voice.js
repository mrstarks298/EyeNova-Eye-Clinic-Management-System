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
    list = [];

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

  // Everything that can be said for one box.
  async function vocabulary(target) {
    const data = await rules();
    const buttons = [...document.querySelectorAll(`[data-phrase="${target}"]`)].map(
      (item) => item.textContent,
    );
    if (target === 'advice') return match.phrases(data.rx.flatMap((row) => row.adv));
    const symptoms = data.c.flatMap((item) => [item.name, ...(item.syn || '').split(',')]);
    return [...match.phrases([...buttons, ...symptoms]), ...match.durations()];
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

  // The full list, for when the right phrase was not offered.
  function fillChoices() {
    const choices = list.filter((item) => !item.duration).map((item) => new Option(item.text));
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
      list = await vocabulary($('ctrl_voice_target').value);
      fillChoices();
      const end = await window.EyeNovaVoiceEngine.listen(
        list.map((item) => item.say),
        (text) => version === session && showHeard(text),
      );
      // The panel may have been closed while the model was loading.
      if (version !== session) return end();
      stop = end;
      record.textContent = '■ Stop';
      status('Listening. Speak, then pause.');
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
