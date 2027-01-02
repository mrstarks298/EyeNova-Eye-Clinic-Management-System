'use strict';
// Patient Intake: the doctor's prescription sheet for one visit.
// The sheet and the phrase buttons are in doctor_dashboard.html. Each field's name is
// the database column, so the form is read and filled without listing the fields here.
(() => {
  const { $, message, toast } = window.EyeNovaUI;
  const form = $('intake-form');
  const EYE_WORDS = /(right|left|both) eyes?$/i;
  // visit and version describe the notes on screen; changed means there is unsaved typing.
  let api = null,
    session = 0,
    visit = null,
    version = 0,
    changed = false,
    details = null;
  // The notes are saved this long after the typing stops (milliseconds).
  const SAVE_AFTER = 2000;
  // edits counts the typing; timer waits for a pause; saving is the save that is running.
  let edits = 0,
    timer = null,
    saving = Promise.resolve();

  // Remembers whether there is unsaved typing. The dashboard offers to go back to the patient
  // that was last written for.
  function setChanged(value) {
    changed = value;
    if (value) {
      $('intake-resume').hidden = false;
      $('resume-name').textContent = details.name;
    }
  }

  // Save and Print work only while a patient's sheet is open.
  function enableButtons(on) {
    $('btn_save_intake').disabled = !on;
    $('btn_print_rx').disabled = !on;
  }

  // Empties the sheet.
  function clear() {
    form.reset();
    window.EyeNovaDiagnosis.close();
    window.EyeNovaHistory.close();
    window.EyeNovaVoice.close();
    window.EyeNovaDoseBar.close();
    window.EyeNovaTyping.close();
    window.EyeNovaPaperSheet.clear();
    visit = null;
    details = null;
    clearTimeout(timer);
    setChanged(false);
    $('intake-resume').hidden = true;
    saveStatus('');
    $('intake-name').textContent = '';
    $('intake-details').textContent = '';
    enableButtons(false);
    window.EyeNovaPrint.clear();
    message('intake-message');
  }

  // Puts the saved notes and the patient's details on the sheet.
  function fill(data) {
    const patient = data.patient;
    // Kept for printing.
    details = {
      name: patient.name,
      number: patient.patient_number,
      age: patient.age,
      gender: patient.gender,
      village: patient.village,
      date: data.visit_date,
    };
    $('intake-name').textContent = patient.name;
    $('intake-details').textContent = [
      patient.patient_number,
      patient.age === null ? '' : `${patient.age} years`,
      patient.gender,
      patient.village,
      data.visit_date,
    ]
      .filter(Boolean)
      .join(' · ');
    version = data.notes ? data.notes.version : 0;
    for (const field of form.elements) {
      if (data.notes && field.name) field.value = data.notes[field.name] ?? '';
    }
    enableButtons(true);
    window.EyeNovaPaperSheet.show(api, details);
  }

  // Opens the sheet of one visit. Called when the doctor clicks a patient.
  // Records the sheet in the browser's history, so that Back and Forward include it.
  function remember() {
    if (window.location.hash !== '#intake') window.history.pushState(null, '', '#intake');
  }

  // Back to the sheet that is open, if there is one.
  function resume() {
    if (visit) return open(visit);
    window.EyeNovaDoctorWorkspace.show('dashboard');
  }

  async function open(visitId) {
    // Back to the patient already on screen: the typed notes stay. The paper is placed again,
    // in case it was changed in the meantime.
    if (visitId && visitId === visit) {
      remember();
      window.EyeNovaDoctorWorkspace.show('intake');
      return window.EyeNovaPaperSheet.show(api, details);
    }
    if (!(await savedFirst('open the next patient'))) return;
    clear();
    remember();
    window.EyeNovaDoctorWorkspace.show('intake');
    // The list has no visit ID until SQL 012 has been run.
    if (!visitId) {
      message('intake-message', 'Prescription storage is not ready. Apply SQL migration 012.');
      return;
    }
    const current = ++session;
    // The paper is fetched while the patient's notes are read.
    window.EyeNovaPaperSheet.loading(true);
    window.EyeNovaPaperSheet.preload(api);
    try {
      const data = await api(`/api/doctor/visits/${encodeURIComponent(visitId)}/consultation`);
      if (current !== session) return;
      visit = visitId;
      fill(data);
      window.EyeNovaHistory.load(api, visitId);
    } catch (error) {
      if (current !== session) return;
      window.EyeNovaPaperSheet.loading(false);
      message('intake-message', error.message);
    }
  }

  // True when the phrase is in the box already. In chief complaints each eye has its own list,
  // so "Right Eye: Watering, Left Eye: Watering" is allowed.
  function alreadyWritten(name, text, phrase) {
    let items = text.split(/\n|, |: /).map((item) => item.trim());
    if (name === 'chief_complaints' && !EYE_WORDS.test(phrase)) {
      const lastEye = items.findLastIndex((item) => EYE_WORDS.test(item));
      items = items.slice(lastEye + 1);
    }
    return items.includes(phrase);
  }

  // Adds a phrase to its box: a new line for medicines and advice, a colon after "Right Eye",
  // else a comma.
  function addPhrase(name, phrase) {
    const box = form.elements[name];
    // The item was removed from this paper in Prescription paper: nothing would be seen.
    if (box.offsetParent === null) {
      return message(
        'intake-message',
        'That item is not on your paper. Add it in Prescription paper.',
      );
    }
    const text = box.value.trimEnd();
    // Nothing is written twice.
    if (alreadyWritten(name, text, phrase)) {
      return toast(`${phrase} is already added.`);
    }
    message('intake-message');
    // "Right Eye: Redness", but "Right Eye: Redness, Left Eye".
    const afterEye = EYE_WORDS.test(text) && !EYE_WORDS.test(phrase);
    const joiner = name === 'rx' || name === 'advice' ? '\n' : afterEye ? ': ' : ', ';
    box.value = text ? text + joiner + phrase : phrase;
    // Marks the sheet as changed and lets the diagnosis list follow.
    box.dispatchEvent(new Event('input', { bubbles: true }));
  }

  // The phrase buttons change when the doctor edits them, so the whole screen listens.
  // The typing cursor stays where it is when one is pressed.
  $('doctor-intake').addEventListener('mousedown', (event) => {
    if (event.target.closest('[data-phrase]')) event.preventDefault();
  });
  $('doctor-intake').addEventListener('click', (event) => {
    const button = event.target.closest('[data-phrase]');
    if (button && visit && !window.EyeNovaPhrases.editing())
      addPhrase(button.dataset.phrase, button.textContent.trim());
  });

  // Back to the dashboard. What is typed stays until another patient is opened.
  $('btn_intake_back').addEventListener('click', () => $('btn_doctor_dashboard').click());

  form.addEventListener('input', () => {
    edits++;
    setChanged(true);
    saveSoon();
  });

  // What is written on the sheet now.
  function notesOnScreen() {
    return Object.fromEntries(new FormData(form));
  }

  // Shows "Saving…" or when the notes were last saved, beside the patient's name.
  const saveStatus = (text) => ($('intake-status').textContent = text);

  // Sends the notes on screen. Returns false when they could not be saved.
  async function send() {
    if (!api || !visit) return false;
    const current = session,
      sent = edits;
    saveStatus('Saving…');
    try {
      const result = await api(`/api/doctor/visits/${encodeURIComponent(visit)}/consultation`, {
        method: 'PUT',
        body: { version, notes: notesOnScreen() },
      });
      if (current !== session) return false;
      version = result.version;
      message('intake-message');
      // Anything typed while this was being sent is still to be saved.
      if (edits === sent) setChanged(false);
      const time = new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
      saveStatus(`Saved ${time}`);
      return true;
    } catch (error) {
      if (current === session) {
        saveStatus('Not saved');
        message('intake-message', error.message);
      }
      return false;
    }
  }

  // One save at a time, so that a later one always has the version of the earlier one.
  function save() {
    saving = saving.then(send, send);
    return saving;
  }

  // Saves a little after the typing stops.
  function saveSoon() {
    clearTimeout(timer);
    timer = setTimeout(() => changed && save(), SAVE_AFTER);
  }

  // The Save button: the same save, with a pop-up to say it is done.
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    clearTimeout(timer);
    if (await save()) toast('Saved to the patient record.');
  });
  // Leaving the tab saves at once.
  document.addEventListener('visibilitychange', () => document.hidden && changed && save());

  // The rule of the hospital: notes are saved before the doctor moves on. Resolves to true when
  // it is fine to go on. They can be left unsaved only when saving fails, such as with no network.
  async function savedFirst(next) {
    clearTimeout(timer);
    if (!changed || (await save())) return true;
    return window.confirm(
      `The notes of ${details.name} could not be saved. Lose them and ${next}?`,
    );
  }

  // Print saves first, so that the record always matches the paper given to the patient.
  $('btn_print_rx').addEventListener('click', async () => {
    const current = session;
    if ((changed || version === 0) && !(await save())) return;
    const withPaper = $('ctrl_print_paper').checked;
    message('intake-message');
    try {
      await window.EyeNovaPrint.print({
        api,
        notes: notesOnScreen(),
        patient: details,
        withPaper,
      });
    } catch (error) {
      if (current === session) message('intake-message', error.message);
    }
  });

  // Warns before the page is closed or refreshed with unsaved typing.
  window.addEventListener('beforeunload', (event) => {
    if (changed) event.preventDefault();
  });

  $('btn_resume').addEventListener('click', resume);

  window.EyeNovaIntake = {
    // Used by voice.js when a suggestion is tapped.
    add(name, phrase) {
      if (visit) addPhrase(name, phrase);
    },
    open,
    resume,
    // Used by portal.js before signing out.
    savedFirst,
    // Used by todays_opd.js: a completed patient is not offered to go back to.
    finished(visitId) {
      if (visitId === visit && !changed) $('intake-resume').hidden = true;
    },
    // Called at login.
    openSession(callApi) {
      api = callApi;
      window.EyeNovaPaper.forget();
      window.EyeNovaPaperSheet.preload(api);
    },
    // Called at logout: removes patient data from the screen.
    closeSession() {
      api = null;
      window.EyeNovaPaper.forget();
      session++;
      clear();
    },
  };
})();
