'use strict';
// Doctor's dashboard: today's OPD counts and patient list, with Call, Complete and Cancel.
// The HTML is in doctor_dashboard.html.
(() => {
  const { $, message, dayPicker } = window.EyeNovaUI;
  const TYPES = { new: 'New', follow_up: 'Follow-up' };
  const STATUS = { waiting: 'Waiting', called: 'Called', completed: 'Completed' };
  // What the doctor can do next with a patient: [button text, new status].
  const ACTIONS = {
    waiting: [
      ['Call', 'called'],
      ['Cancel', 'cancelled'],
    ],
    called: [
      ['Complete', 'completed'],
      ['Back to waiting', 'waiting'],
      ['Cancel', 'cancelled'],
    ],
  };
  // api is set at login. session changes at login and logout, so late answers are ignored.
  let api = null,
    session = 0;

  // Saves the new status, then reads the list again.
  async function change(patient, status) {
    const question = `Cancel ${patient.patient_name}'s visit today? This cannot be undone.`;
    if (status === 'cancelled' && !window.confirm(question)) return;
    const version = session;
    $('opd-rows')
      .querySelectorAll('.opd-actions button')
      .forEach((button) => {
        button.disabled = true;
      });
    try {
      await api(`/api/doctor/queue/${encodeURIComponent(patient.queue_id)}/status`, {
        method: 'PATCH',
        body: { status, expected_version: patient.queue_version },
      });
      if (version === session) await load();
    } catch (error) {
      if (version !== session) return;
      await load();
      message('opd-message', error.message);
    }
  }

  // Makes one of the Call, Complete or Cancel buttons.
  function actionButton(patient, [label, status]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'ghost';
    button.textContent = label;
    button.setAttribute('aria-label', `${label} queue ${patient.queue_number}`);
    button.addEventListener('click', () => change(patient, status));
    return button;
  }

  // Makes one table row from the row template in the page.
  // past: a list of an earlier day is only for reading.
  function row(patient, past) {
    const line = $('opd-row-template').content.cloneNode(true);
    const time = new Date(patient.added_at).toLocaleTimeString('en-IN', {
      timeZone: 'Asia/Kolkata',
      hour: '2-digit',
      minute: '2-digit',
    });
    const values = {
      ...patient,
      visit_type: TYPES[patient.visit_type],
      status: STATUS[patient.status],
      added_at: time,
    };
    line.querySelectorAll('[data-field]').forEach((cell) => {
      // The text sits in a span so that CSS can draw it as a coloured label.
      const text = document.createElement('span');
      text.textContent = values[cell.dataset.field];
      // data-value picks the colour, for example follow_up or waiting.
      text.dataset.value = patient[cell.dataset.field];
      cell.replaceChildren(text);
      // The patient's name is a button that opens the prescription sheet.
      if (cell.dataset.field === 'patient_name' && !past) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'ghost';
        button.textContent = `${values.patient_name} ✎`;
        button.addEventListener('click', () => window.EyeNovaIntake.open(patient.visit_id));
        cell.replaceChildren(button);
      }
    });
    // A click anywhere on the row opens the patient, except on the Call and Cancel buttons.
    const opdRow = line.querySelector('tr');
    opdRow.addEventListener('click', (event) => {
      if (!past && !event.target.closest('button')) window.EyeNovaIntake.open(patient.visit_id);
    });
    // Without a queue ID (SQL 015 not run yet) there is nothing to change.
    const actions = patient.queue_id && !past ? ACTIONS[patient.status] || [] : [];
    line
      .querySelector('.opd-actions')
      .append(...actions.map((item) => actionButton(patient, item)));
    return line;
  }

  // Writes the counts on the dashboard card and on the OPD screen.
  function showCounts(data) {
    document.querySelectorAll('[data-opd]').forEach((box) => {
      box.textContent = data ? data[box.dataset.opd] : '–';
    });
  }

  // Removes the list and counts from the screen.
  function clear() {
    $('opd-rows').replaceChildren();
    showCounts(null);
    $('opd-table').hidden = true;
    $('opd-empty').hidden = true;
  }

  // The day on screen: today unless another one is picked.
  const picker = dayPicker($('ctrl_opd_day'), $('btn_opd_today'), () => load());
  // Counts the requests, so that only the latest answer is shown.
  let latest = 0;

  // Loads the chosen day's list and shows it.
  async function load() {
    if (!api) return;
    const version = session,
      request = ++latest,
      day = picker.chosen();
    // The list on screen stays until the new one has arrived, so that it does not flicker.
    try {
      const data = await api(`/api/doctor/todays-opd${day ? `?day=${day}` : ''}`);
      // An answer for another day or login is ignored.
      if (version !== session || request !== latest) return;
      message('opd-message');
      showCounts(data);
      $('opd-rows').replaceChildren(...data.patients.map((patient) => row(patient, Boolean(day))));
      $('opd-empty').textContent = day ? 'No patients on this day.' : 'No patients yet today.';
      data.patients
        .filter((patient) => patient.status === 'completed')
        .forEach((patient) => window.EyeNovaIntake.finished(patient.visit_id));
      $('opd-table').hidden = data.total === 0;
      $('opd-empty').hidden = data.total !== 0;
    } catch (error) {
      if (version === session) message('opd-message', error.message);
    }
  }

  // Read again every half minute while the list is in sight, and on returning to the tab.
  const inSight = () => !document.hidden && !$('doctor-dashboard').hidden;
  setInterval(() => inSight() && load(), 30_000);
  document.addEventListener('visibilitychange', () => inSight() && load());
  // Read again when the doctor returns to the dashboard or presses Refresh.
  $('btn_doctor_dashboard').addEventListener('click', load);
  $('btn_refresh_opd').addEventListener('click', load);

  window.EyeNovaTodaysOpd = {
    // Called at login.
    openSession(callApi) {
      api = callApi;
      session++;
      load();
    },
    // Called at logout.
    closeSession() {
      api = null;
      session++;
      picker.reset();
      clear();
      message('opd-message');
    },
  };
})();
