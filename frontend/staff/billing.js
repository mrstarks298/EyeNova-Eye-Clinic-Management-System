'use strict';
// Bill Patient: three charges, a receipt to print, and the earlier bills. Opened from a patient
// in Search patients, or a completed row of Today's queue. The HTML is in staff_dashboard.html.
(() => {
  const { $, message, busy, toast, dateTime } = window.EyeNovaUI;
  const CHARGES = [
    ['ctrl_bill_consultation', 'consultation', 'Consulting charge'],
    ['ctrl_bill_procedure', 'procedure', 'Procedure charge'],
    ['ctrl_bill_medicine', 'medicine', 'Medicine charge'],
  ];
  // api is set at login. session changes when another patient is opened, so late answers are ignored.
  let api = null,
    session = 0,
    patientId = null,
    // Kept until the bill is saved, so that pressing twice makes one bill.
    requestId = null,
    // The clinic, patient and bills last read.
    record = null,
    // The button of the menu screen that Back returns to.
    cameFrom = 'btn_staff_nav_patients';

  // ---------- Amounts ----------
  const money = (value) =>
    `₹${Number(value).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  // The typed amount as text, '0' when empty, or null when it is not an amount.
  function amount(id) {
    const text = $(id).value.trim().replaceAll(',', '');
    if (!text) return '0';
    return /^\d{1,9}(\.\d{1,2})?$/.test(text) ? text : null;
  }

  function showTotal() {
    const values = CHARGES.map(([id]) => amount(id));
    const total = values.reduce((sum, value) => sum + Number(value), 0);
    $('bill-total').textContent = values.includes(null) ? '—' : money(total);
  }

  // ---------- Receipt and earlier bills ----------
  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  // A table of [name, value] rows.
  function pairs(rows) {
    const table = document.createElement('table');
    for (const [name, value] of rows) {
      const line = document.createElement('tr');
      line.append(element('th', name), element('td', value));
      table.append(line);
    }
    return table;
  }

  function showReceipt(bill) {
    const { clinic, patient } = record;
    $('bill-receipt').replaceChildren(
      element('h2', clinic.name),
      element('p', [clinic.address, clinic.phone].filter(Boolean).join(' · ')),
      pairs([
        ['Bill No.', bill.bill_number],
        ['Date', dateTime(bill.created_at)],
        ['Patient', patient.name],
        ['Patient ID', patient.patient_number],
      ]),
      pairs([
        ...CHARGES.map(([, key, label]) => [label, money(bill[key])]),
        ['Total paid', money(bill.total)],
      ]),
      element('p', `Received by ${bill.by}`),
    );
    $('bill-receipt-card').hidden = false;
  }

  // One line of the earlier bills, with its View receipt button.
  function billRow(bill) {
    const line = document.createElement('tr');
    const view = element('button', 'View receipt');
    view.type = 'button';
    view.className = 'ghost';
    view.addEventListener('click', () => showReceipt(bill));
    for (const value of [bill.bill_number, dateTime(bill.created_at), money(bill.total), view]) {
      const cell = document.createElement('td');
      cell.append(value);
      line.append(cell);
    }
    return line;
  }

  function show(data) {
    record = data;
    $('bill-patient').textContent = `${data.patient.name} · ${data.patient.patient_number}`;
    $('bill-history').replaceChildren(...data.bills.map(billRow));
    $('bill-history-none').hidden = data.bills.length > 0;
    $('bill-form').hidden = false;
  }

  // ---------- Loading and saving ----------
  function clear() {
    session++;
    patientId = null;
    requestId = null;
    record = null;
    $('bill-form').reset();
    $('bill-form').hidden = true;
    $('bill-patient').textContent = '';
    $('bill-receipt').replaceChildren();
    $('bill-receipt-card').hidden = true;
    $('bill-history').replaceChildren();
    $('bill-history-none').hidden = true;
    message('bill-message');
    showTotal();
  }

  async function load() {
    const version = session;
    try {
      const data = await api(`/api/billing/patients/${encodeURIComponent(patientId)}`);
      if (version === session) show(data);
    } catch (error) {
      if (version === session) message('bill-message', error.message);
    }
  }

  async function generate(event) {
    event.preventDefault();
    message('bill-message');
    const values = CHARGES.map(([id, key]) => [key, amount(id)]);
    if (values.some(([, value]) => value === null))
      return message('bill-message', 'Enter amounts in rupees, for example 500 or 250.50.');
    if (!values.some(([, value]) => Number(value) > 0))
      return message('bill-message', 'Enter at least one charge.');
    const version = session;
    requestId ||= crypto.randomUUID();
    busy('btn_bill_generate', true, 'Saving…');
    try {
      const body = { patient_id: patientId, request_id: requestId, ...Object.fromEntries(values) };
      const bill = await api('/api/billing', { method: 'POST', body });
      if (version !== session) return;
      requestId = null;
      $('bill-form').reset();
      showTotal();
      toast(`Bill ${bill.bill_number} saved.`);
      await load();
      if (version === session) showReceipt(bill);
    } catch (error) {
      if (version === session) message('bill-message', error.message);
    } finally {
      busy('btn_bill_generate', false, 'Generate Bill');
    }
  }

  // Prints the receipt alone; billing.css hides the rest of the page.
  function printReceipt() {
    document.body.classList.add('printing-receipt');
    window.addEventListener(
      'afterprint',
      () => document.body.classList.remove('printing-receipt'),
      { once: true },
    );
    window.print();
  }

  $('bill-form').addEventListener('submit', generate);
  $('bill-form').addEventListener('input', () => {
    // A changed amount is a new bill.
    requestId = null;
    showTotal();
  });
  $('btn_bill_print').addEventListener('click', printReceipt);
  $('btn_bill_back').addEventListener('click', () => $(cameFrom).click());
  // Leaving the screen removes the patient from it.
  document.addEventListener('eyenova:staff-section', (event) => {
    if (event.detail.section !== 'billing') clear();
  });

  window.EyeNovaBilling = {
    // Used by patient_search.js and, for a completed patient, by dashboard.js.
    openForPatient(id) {
      if (!api) return;
      cameFrom = $('staff-dashboard').hidden ? 'btn_staff_nav_patients' : 'btn_staff_dashboard';
      window.EyeNovaStaffWorkspace.select('billing');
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
