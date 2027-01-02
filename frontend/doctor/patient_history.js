'use strict';
// Patient History, for the doctor: find a patient, then every visit with its notes, the
// medicines dispensed and the bills, on one screen. The HTML is in doctor_dashboard.html.
(() => {
  const { $, message, dateTime } = window.EyeNovaUI;
  const { element, table, money, billNote, saveExcel } = window.EyeNovaRecords;
  const TYPES = { new: 'New', follow_up: 'Follow-up' };
  const TYPING_PAUSE = 350;
  // The doctor's boxes in the order of the screen: database name and title.
  const NOTES = [
    ['referred_by', 'Referred by'],
    ['chief_complaints', 'Chief complaints'],
    ['systemic_history', 'Systemic illness history'],
    ['ocular_history', 'Ocular surgical history'],
    ['pva_od', 'PVA OD'],
    ['bcva_od', 'BCVA OD'],
    ['pr_od', 'PR OD'],
    ['pva_os', 'PVA OS'],
    ['bcva_os', 'BCVA OS'],
    ['pr_os', 'PR OS'],
    ['acc_od_sph', 'OD sphere'],
    ['acc_od_cyl', 'OD cylinder'],
    ['acc_od_axis', 'OD axis'],
    ['acc_os_sph', 'OS sphere'],
    ['acc_os_cyl', 'OS cylinder'],
    ['acc_os_axis', 'OS axis'],
    ['acc_add', 'Add'],
    ['anterior_od', 'Anterior segment OD'],
    ['anterior_os', 'Anterior segment OS'],
    ['fundus_od', 'Fundus OD'],
    ['fundus_os', 'Fundus OS'],
    ['impressions', 'Impressions'],
    ['rx', 'Rx'],
    ['advice', 'Advice'],
  ];
  // api is set at login. session changes on each request, so late answers are ignored.
  let api = null,
    session = 0,
    typing = null,
    patientId = null;

  const date = (value) => value.split('-').reverse().join('-');

  function clearRecord() {
    patientId = null;
    $('history-record').replaceChildren();
    $('btn_history_excel').hidden = true;
  }

  // ---------- Finding the patient ----------
  function foundButton(patient) {
    const parts = [patient.name, patient.patient_number, patient.village, patient.phone_number];
    const button = element('button', parts.filter(Boolean).join(' · '), 'ghost');
    button.type = 'button';
    button.addEventListener('click', () => open(patient.id));
    return button;
  }

  async function find() {
    const text = $('ctrl_history_search').value.trim();
    const current = ++session;
    message('history-message');
    clearRecord();
    $('history-found').replaceChildren();
    if (text.length < 2) return;
    try {
      const { patients } = await api(`/api/records/patients?q=${encodeURIComponent(text)}`);
      if (current !== session) return;
      $('history-found').replaceChildren(
        ...(patients.length
          ? patients.map(foundButton)
          : [element('p', 'No patient found.', 'hint')]),
      );
    } catch (error) {
      if (current === session) message('history-message', error.message);
    }
  }

  // ---------- The record of one patient ----------
  function card(title, ...content) {
    const box = element('div', '', 'card');
    const body = element('div', '', 'card-body');
    body.append(element('h3', title), ...content);
    box.append(body);
    return box;
  }

  function notesList(notes) {
    const written = NOTES.filter(([key]) => notes?.[key]?.trim());
    if (!written.length) return element('p', 'No workup was saved for this visit.', 'hint');
    const list = element('dl', '', 'records-notes');
    for (const [key, title] of written)
      list.append(element('dt', title), element('dd', notes[key]));
    return list;
  }

  function visitCard(visit, dispensed) {
    const by = visit.doctor ? ` · ${visit.doctor}` : '';
    const title = `${date(visit.visit_date)} · ${TYPES[visit.visit_type]}${by}`;
    const given = dispensed.filter((row) => row.visit_id === visit.visit_id);
    const medicines = given.length
      ? table(
          ['Dispensed', 'Medicine', 'Dosage', 'Qty', 'Given by'],
          given.map((row) => [dateTime(row.at), row.medicine, row.dose, row.quantity, row.by]),
        )
      : element('p', 'No medicine was dispensed.', 'hint');
    return card(title, notesList(visit.notes), medicines);
  }

  function billsCard(bills) {
    const content = bills.length
      ? table(
          ['Bill No.', 'Date', 'Consulting', 'Procedure', 'Medicine', 'Total', 'Note'],
          bills.map((bill) => [
            bill.bill_number,
            dateTime(bill.created_at),
            money(bill.consultation),
            money(bill.procedure),
            money(bill.medicine),
            money(bill.total),
            billNote(bill),
          ]),
        )
      : element('p', 'No bills.', 'hint');
    return card('Bills', content);
  }

  async function open(id) {
    const current = ++session;
    message('history-message');
    clearRecord();
    try {
      const record = await api(`/api/records/patients/${encodeURIComponent(id)}`);
      if (current !== session) return;
      patientId = id;
      $('history-found').replaceChildren();
      const [patient] = record.patients;
      // Newest visit first.
      const visits = [...record.visits].reverse();
      $('history-record').replaceChildren(
        element('h2', `${patient.name} · ${patient.patient_number}`),
        ...(visits.length
          ? visits.map((visit) => visitCard(visit, record.dispensed))
          : [element('p', 'No visits yet.', 'hint')]),
        billsCard(record.bills),
      );
      $('btn_history_excel').hidden = false;
    } catch (error) {
      if (current === session) message('history-message', error.message);
    }
  }

  // ---------- Excel ----------
  async function download(path) {
    const current = session;
    message('history-message');
    try {
      const file = await api(path);
      if (current === session) saveExcel(file);
    } catch (error) {
      if (current === session) message('history-message', error.message);
    }
  }

  function clear() {
    clearTimeout(typing);
    session++;
    $('ctrl_history_search').value = '';
    $('history-found').replaceChildren();
    clearRecord();
    message('history-message');
  }

  $('ctrl_history_search').addEventListener('input', () => {
    clearTimeout(typing);
    typing = setTimeout(find, TYPING_PAUSE);
  });
  $('btn_history_excel').addEventListener('click', () =>
    download(`/api/records/patients/${encodeURIComponent(patientId)}/excel`),
  );
  $('btn_history_all').addEventListener('click', () => download('/api/records/excel?scope=all'));
  // Leaving the screen removes the patient from it.
  document.addEventListener('eyenova:doctor-section', (event) => {
    if (event.detail.section !== 'history') clear();
  });

  window.EyeNovaPatientHistory = {
    // Called at login.
    openSession(callApi) {
      api = callApi;
    },
    // Called at logout.
    closeSession() {
      clear();
      api = null;
    },
  };
})();
