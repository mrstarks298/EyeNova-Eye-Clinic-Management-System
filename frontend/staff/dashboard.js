'use strict';
// Staff home, "Today's queue": who is waiting, in what order. It updates by itself.
// The HTML is in staff_dashboard.html.
(() => {
  const { $, message, toast, dayPicker } = window.EyeNovaUI;
  const TYPES = { new: 'New', follow_up: 'Follow-up' };
  const STATUS = {
    waiting: 'Waiting',
    called: 'With doctor',
    completed: 'Completed',
    cancelled: 'Cancelled',
  };
  // The queue is sent 25 patients at a time; this many pages are read at most.
  const MOST_PAGES = 20;
  // How often the list is read again while it is on screen.
  const REFRESH_EVERY = 30_000;
  // api is set at login. session changes on each load, so late answers are ignored.
  let api = null,
    session = 0,
    patients = [],
    filter = 'all',
    // Queue number to point out, for a few seconds after a patient is added.
    marked = null;
  // The day on screen: today unless another one is picked.
  const picker = dayPicker($('ctrl_home_day'), $('btn_home_today'), () => load());

  async function readQueue() {
    const all = [];
    const day = picker.chosen();
    for (let page = 0; page < MOST_PAGES; page++) {
      const result = await api(`/api/visits/queue?status=all&page=${page}${day ? `&day=${day}` : ''}`);
      all.push(...result.queue);
      if (!result.has_more) break;
    }
    return all;
  }

  function cell(field, label, text, colour) {
    const td = document.createElement('td');
    td.dataset.field = field;
    td.dataset.label = label;
    // The text sits in a span so that CSS can draw it as a coloured label.
    const span = document.createElement('span');
    span.textContent = text;
    if (colour) span.dataset.value = colour;
    td.append(span);
    return td;
  }

  // A small button in a patient's row.
  function rowButton(label, onClick) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'ghost';
    button.textContent = label;
    button.addEventListener('click', onClick);
    return button;
  }

  // For a patient added by mistake. The server refuses if anything was already done today.
  async function remove({ queue_entry: entry, patient }) {
    const who = `${patient.first_name} ${patient.surname || ''}`.trim();
    const question = `Take ${who} (${patient.patient_number}) out of today's queue?`;
    if (!window.confirm(`${question}\n\nThe patient's registration stays.`)) return;
    try {
      await api(`/api/visits/queue/${entry.id}/remove`, {
        method: 'POST',
        body: { expected_version: entry.version },
      });
      toast(`Taken out of the queue: ${who}`);
      await load();
    } catch (error) {
      // The list is read first, because reading it clears the message.
      await load();
      message('home-message', error.message);
    }
  }

  // One patient: queue number, name with ID below it, type and status.
  function row(item) {
    const { queue_entry: entry, visit, patient } = item;
    const name = cell(
      'patient_name',
      'Patient',
      `${patient.first_name} ${patient.surname || ''}`.trim(),
    );
    const number = document.createElement('small');
    number.textContent = patient.patient_number;
    name.append(number);
    const status = cell('status', 'Status', STATUS[entry.status], entry.status);
    // Today only: a waiting patient can be taken out again.
    if (entry.status === 'waiting' && !picker.chosen())
      status.append(rowButton('Remove', () => remove(item)));
    // The doctor has finished: medicines and the bill can be done straight from here.
    if (entry.status === 'completed')
      status.append(
        rowButton('Dispense', () => window.EyeNovaDispense.openForPatient(patient.id)),
        rowButton('Bill', () => window.EyeNovaBilling.openForPatient(patient.id)),
      );
    const line = document.createElement('tr');
    line.dataset.status = entry.status;
    line.toggleAttribute('data-marked', entry.queue_number === marked);
    line.append(
      cell('queue_number', 'No.', entry.queue_number),
      name,
      cell('visit_type', 'Type', TYPES[visit.visit_type], visit.visit_type),
      status,
    );
    return line;
  }

  // "All" means everyone who is still part of today: cancelled ones are left out.
  const inFilter = (item, name) =>
    name === 'all' ? item.queue_entry.status !== 'cancelled' : item.queue_entry.status === name;

  function show() {
    document.querySelectorAll('[data-filter]').forEach((chip) => {
      const count = patients.filter((item) => inFilter(item, chip.dataset.filter)).length;
      chip.querySelector('b').textContent = count;
      chip.setAttribute('aria-pressed', chip.dataset.filter === filter);
      // Cancelled is offered only on a day that has one.
      if (chip.dataset.filter === 'cancelled') chip.hidden = count === 0;
    });
    const shown = patients.filter((item) => inFilter(item, filter));
    $('home-rows').replaceChildren(...shown.map(row));
    $('home-table').hidden = shown.length === 0;
    $('home-rows').querySelector('[data-marked]')?.scrollIntoView({ block: 'nearest' });
    $('home-empty').hidden = shown.length !== 0;
    $('home-empty').textContent =
      filter !== 'all'
        ? 'No patients here now.'
        : picker.chosen()
          ? 'No patients on this day.'
          : 'No patients yet today.';
  }

  async function load() {
    if (!api) return;
    const current = ++session;
    try {
      const all = await readQueue();
      if (current !== session) return;
      message('home-message');
      patients = all;
      show();
    } catch (error) {
      if (current === session) message('home-message', error.message);
    }
  }

  function clear() {
    patients = [];
    filter = 'all';
    $('home-rows').replaceChildren();
    picker.reset();
    $('home-table').hidden = true;
    $('home-empty').hidden = true;
    document.querySelectorAll('[data-filter] b').forEach((count) => (count.textContent = '–'));
    message('home-message');
  }

  // "Find" opens Search patients with the text filled in, and searches.
  $('home-search').addEventListener('submit', (event) => {
    event.preventDefault();
    const text = $('ctrl_home_search').value.trim();
    if (text.length < 2) return;
    $('btn_staff_nav_patients').click();
    $('ctrl_patient_search').value = text;
    $('patient-search-form').requestSubmit();
    $('home-search').reset();
  });
  document.querySelectorAll('[data-filter]').forEach((chip) => {
    chip.addEventListener('click', () => {
      filter = chip.dataset.filter;
      show();
    });
  });
  $('btn_refresh_home').addEventListener('click', load);
  // Read again each time the queue is opened, and every half minute while it is in sight.
  document.addEventListener('eyenova:staff-section', (event) => {
    if (event.detail.section === 'dashboard') load();
  });
  setInterval(() => {
    if (!document.hidden && !$('staff-dashboard').hidden) load();
  }, REFRESH_EVERY);

  // Points out one patient's row the next time the queue is shown.
  function highlight(number) {
    marked = number;
    // A newly added patient is in today's list.
    picker.reset();
    filter = 'all';
    setTimeout(() => {
      marked = null;
      $('home-rows').querySelector('[data-marked]')?.removeAttribute('data-marked');
    }, 5000);
  }

  window.EyeNovaStaffDashboard = {
    highlight,
    // Called at login.
    openSession(callApi) {
      api = callApi;
      load();
    },
    // Called at logout: removes patient data from the screen.
    closeSession() {
      api = null;
      session++;
      clear();
    },
  };
})();
