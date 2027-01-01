'use strict';
// Dispense medicine: the medicine lines of a saved prescription; staff tick what they give.
// Opened from a patient in Search patients, or a completed row of Today's queue. The HTML is in staff_dashboard.html.
(() => {
  const { $, message, busy, toast } = window.EyeNovaUI;
  // api is set at login. session changes when another patient is opened, so late answers are ignored.
  let api = null,
    session = 0,
    patientId = null,
    // The button of the menu screen that Back returns to.
    cameFrom = 'btn_staff_nav_patients',
    prescriptions = [];

  // ---------- Screen helpers ----------
  const date = (value) => new Date(value).toLocaleDateString('en-GB').replaceAll('/', '-');
  const time = (value) =>
    new Date(value).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });

  // A table row from texts or elements.
  function row(...values) {
    const line = document.createElement('tr');
    for (const value of values) {
      const cell = document.createElement('td');
      cell.append(value);
      line.append(cell);
    }
    return line;
  }

  function input(type, label) {
    const element = document.createElement('input');
    element.type = type;
    element.setAttribute('aria-label', label);
    return element;
  }

  // ---------- Prescription ----------
  // One medicine: a tick and a quantity, or what was already given.
  function medicineRow(line) {
    const tick = input('checkbox', `Give ${line.medicine}`);
    if (line.given) {
      tick.checked = tick.disabled = true;
      const done = `Dispensed ${date(line.given.dispensed_at)} by ${line.given.by}`;
      return row(tick, line.medicine, line.dose, String(line.given.quantity), done);
    }
    const quantity = input('number', `Quantity of ${line.medicine}`);
    quantity.min = 1;
    quantity.max = 9999;
    // Typing a quantity means the medicine is being given.
    quantity.addEventListener('input', () => (tick.checked = quantity.value !== ''));
    const result = row(tick, line.medicine, line.dose, quantity, 'Pending');
    result.dataset.medicine = line.medicine;
    result.dataset.dose = line.dose;
    return result;
  }

  // Shows the prescription chosen in the list.
  function showPrescription() {
    const chosen = prescriptions.find((item) => item.visit_id === $('ctrl_dispense_visit').value);
    const lines = chosen?.lines || [];
    $('dispense-rows').replaceChildren(...lines.map(medicineRow));
    $('btn_dispense').hidden = !lines.some((line) => !line.given);
    message('dispense-message');
  }

  function show(record) {
    $('dispense-patient').textContent =
      `${record.patient.name} · ${record.patient.patient_number}`;
    prescriptions = record.prescriptions;
    const options = prescriptions.map((item) => new Option(date(item.visit_date), item.visit_id));
    // Keeps the same prescription open after medicines are recorded.
    const before = $('ctrl_dispense_visit').value;
    $('ctrl_dispense_visit').replaceChildren(...options);
    if (prescriptions.some((item) => item.visit_id === before))
      $('ctrl_dispense_visit').value = before;
    $('dispense-prescription').hidden = !prescriptions.length;
    $('dispense-none').hidden = prescriptions.length > 0;
    showPrescription();
    $('dispense-history').replaceChildren(
      ...record.history.map((item) =>
        row(
          date(item.dispensed_at),
          time(item.dispensed_at),
          item.medicine,
          item.dose,
          String(item.quantity),
          item.by,
        ),
      ),
    );
    $('dispense-history-none').hidden = record.history.length > 0;
  }

  // ---------- Loading and saving ----------
  function clear() {
    session++;
    patientId = null;
    prescriptions = [];
    $('dispense-patient').textContent = '';
    $('ctrl_dispense_visit').replaceChildren();
    $('dispense-rows').replaceChildren();
    $('dispense-history').replaceChildren();
    $('dispense-prescription').hidden = true;
    $('dispense-none').hidden = true;
    message('dispense-message');
  }

  async function load() {
    const version = session;
    try {
      const record = await api(`/api/dispensing/patients/${encodeURIComponent(patientId)}`);
      if (version === session) show(record);
    } catch (error) {
      if (version === session) message('dispense-message', error.message);
    }
  }

  // The ticked lines. Returns null, with a message, when something is missing.
  function tickedItems() {
    const items = [];
    for (const line of $('dispense-rows').querySelectorAll('tr[data-medicine]')) {
      if (!line.querySelector('[type=checkbox]').checked) continue;
      const quantity = Number(line.querySelector('[type=number]').value);
      if (!Number.isInteger(quantity) || quantity < 1 || quantity > 9999) {
        message('dispense-message', `Enter the quantity for ${line.dataset.medicine}.`);
        return null;
      }
      items.push({ medicine: line.dataset.medicine, dose: line.dataset.dose, quantity });
    }
    if (!items.length) {
      message('dispense-message', 'Tick the medicines being given.');
      return null;
    }
    return items;
  }

  async function dispense() {
    message('dispense-message');
    const items = tickedItems();
    if (!items) return;
    const version = session;
    busy('btn_dispense', true, 'Saving…');
    try {
      const body = { visit_id: $('ctrl_dispense_visit').value, items };
      await api('/api/dispensing', { method: 'POST', body });
      if (version !== session) return;
      toast(`Dispensed ${items.length} medicine${items.length === 1 ? '' : 's'}.`);
      await load();
    } catch (error) {
      if (version === session) message('dispense-message', error.message);
    } finally {
      busy('btn_dispense', false, 'Dispense');
    }
  }

  $('btn_dispense').addEventListener('click', dispense);
  $('ctrl_dispense_visit').addEventListener('change', showPrescription);
  $('btn_dispense_back').addEventListener('click', () => $(cameFrom).click());
  // Leaving the screen removes the patient from it.
  document.addEventListener('eyenova:staff-section', (event) => {
    if (event.detail.section !== 'dispense') clear();
  });

  window.EyeNovaDispense = {
    // Used by patient_search.js and, for a completed patient, by dashboard.js.
    openForPatient(id) {
      if (!api) return;
      cameFrom = $('staff-dashboard').hidden ? 'btn_staff_nav_patients' : 'btn_staff_dashboard';
      window.EyeNovaStaffWorkspace.select('dispense');
      clear();
      patientId = id;
      load();
    },
    // Called at login.
    openSession(callApi) {
      api = callApi;
    },
    // Called at logout.
    closeSession() {
      api = null;
      clear();
    },
  };
})();
