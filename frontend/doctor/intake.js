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

  // Remembers whether there is unsaved typing, and offers it on the dashboard.
  function setChanged(value) {
    changed = value;
    $('intake-resume').hidden = !value;
    $('resume-name').textContent = value ? details.name : '';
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
    window.EyeNovaPaperSheet.clear();
    visit = null;
    details = null;
    setChanged(false);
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
    if (changed && !window.confirm('The notes on screen are not saved. Open another patient?'))
      return;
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

  document.querySelectorAll('[data-phrase]').forEach((button) => {
    // The typing cursor stays where it is when a phrase button is pressed.
    button.addEventListener('mousedown', (event) => event.preventDefault());
    button.addEventListener('click', () => {
      if (visit) addPhrase(button.dataset.phrase, button.textContent.trim());
    });
  });

  // Back to the dashboard. What is typed stays until another patient is opened.
  $('btn_intake_back').addEventListener('click', () => $('btn_doctor_dashboard').click());

  form.addEventListener('input', () => {
    setChanged(true);
  });

  // What is written on the sheet now.
  function notesOnScreen() {
    return Object.fromEntries(new FormData(form));
  }

  // Saves the notes to the patient record. Returns false when they could not be saved.
  async function save() {
    if (!api || !visit) return false;
    const current = session;
    enableButtons(false);
    message('intake-message');
    try {
      const result = await api(`/api/doctor/visits/${encodeURIComponent(visit)}/consultation`, {
        method: 'PUT',
        body: { version, notes: notesOnScreen() },
      });
      if (current !== session) return false;
      version = result.version;
      setChanged(false);
      toast('Saved to the patient record.');
      return true;
    } catch (error) {
      if (current === session) message('intake-message', error.message);
      return false;
    } finally {
      if (current === session) enableButtons(true);
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    save();
  });

  // Print saves first, so that the record always matches the paper given to the patient.
  $('btn_print_rx').addEventListener('click', async () => {
    const current = session;
    if ((changed || version === 0) && !(await save())) return;
    const withPaper = $('ctrl_print_paper').checked;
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
    // True when there is typing that is not saved.
    unsaved: () => changed,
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
