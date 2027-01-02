'use strict';
// Bill Patient: three charges, a receipt to print, and the earlier bills, which can be corrected
// or deleted. Opened from a patient in Search patients, or a completed row of Today's queue.
// The HTML is in staff_dashboard.html.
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
    // The earlier bill being corrected, if any.
    correcting = null,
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

  // Bill number, date and patient: each name above its value, two in a row.
  function details(rows) {
    const list = document.createElement('dl');
    for (const [name, value] of rows) {
      const item = document.createElement('div');
      item.append(element('dt', name), element('dd', value));
      list.append(item);
    }
    return list;
  }

  // The three charges, with the total at the foot.
  function charges(bill) {
    const table = document.createElement('table');
    const line = (name, value) => {
      const row = document.createElement('tr');
      row.append(element('th', name), element('td', value));
      return row;
    };
    const body = document.createElement('tbody');
    body.append(...CHARGES.map(([, key, label]) => line(label, money(bill[key]))));
    const foot = document.createElement('tfoot');
    foot.append(line('Total paid', money(bill.total)));
    table.append(body, foot);
    return table;
  }

  function showReceipt(bill) {
    const { clinic, patient } = record;
    const head = document.createElement('header');
    head.append(
      element('h2', clinic.name),
      element('p', [clinic.address, clinic.phone].filter(Boolean).join(' · ')),
    );
    $('bill-receipt').replaceChildren(
      head,
      element('h4', 'Payment receipt'),
      details([
        ['Bill No.', bill.bill_number],
        ['Date', dateTime(bill.created_at)],
        ['Patient', patient.name],
        ['Patient ID', patient.patient_number],
      ]),
      charges(bill),
      element('footer', `Received by ${bill.by}`),
    );
    const last = bill.edits?.at(-1);
    if (last)
      $('bill-receipt').append(
        element('footer', `Corrected by ${last.by}, ${dateTime(last.at)}`),
      );
    $('bill-receipt-card').hidden = false;
  }

  function smallButton(label, onClick) {
    const button = element('button', label);
    button.type = 'button';
    button.className = 'ghost';
    button.addEventListener('click', onClick);
    return button;
  }

  // One line of the earlier bills. A deleted bill stays listed, marked, with nothing to do on it.
  function billRow(bill) {
    const line = document.createElement('tr');
    const actions = document.createElement('div');
    actions.className = 'bill-actions';
    if (bill.deleted_at) {
      line.dataset.deleted = '';
      actions.textContent = `Deleted by ${bill.deleted_by}, ${dateTime(bill.deleted_at)}`;
    } else {
      actions.append(
        smallButton('View receipt', () => showReceipt(bill)),
        smallButton('Edit', () => startCorrection(bill)),
        smallButton('Delete', () => remove(bill)),
      );
    }
    for (const value of [bill.bill_number, dateTime(bill.created_at), money(bill.total), actions]) {
      const cell = document.createElement('td');
      cell.append(value);
      line.append(cell);
    }
    return line;
  }

  // ---------- Correcting and deleting ----------
  // The same three boxes are used, filled with the bill's amounts.
  function startCorrection(bill) {
    correcting = bill;
    message('bill-message');
    for (const [id, key] of CHARGES) $(id).value = Number(bill[key]) || '';
    showTotal();
    $('bill-correcting').textContent = `Correcting ${bill.bill_number}`;
    $('bill-correcting').hidden = false;
    $('btn_bill_generate').textContent = 'Save correction';
    $('btn_bill_cancel_edit').hidden = false;
    $('bill-form').scrollIntoView({ block: 'nearest' });
    $(CHARGES[0][0]).focus();
  }

  // Back to making a new bill.
  function endCorrection() {
    correcting = null;
    requestId = null;
    $('bill-form').reset();
    showTotal();
    $('bill-correcting').hidden = true;
    $('btn_bill_generate').textContent = 'Generate Bill';
    $('btn_bill_cancel_edit').hidden = true;
  }

  async function remove(bill) {
    const question = `Delete ${bill.bill_number}, total ${money(bill.total)}?`;
    if (!window.confirm(`${question}\n\nIt stays on record as deleted. This cannot be undone.`))
      return;
    const version = session;
    message('bill-message');
    try {
      const body = { version: bill.version };
      await api(`/api/billing/${bill.bill_number}/delete`, { method: 'POST', body });
      if (version !== session) return;
      toast(`Bill ${bill.bill_number} deleted.`);
      if (correcting?.bill_number === bill.bill_number) endCorrection();
      // The receipt on screen may be of this bill.
      $('bill-receipt').replaceChildren();
      $('bill-receipt-card').hidden = true;
      await load();
    } catch (error) {
      if (version !== session) return;
      await load();
      message('bill-message', error.message);
    }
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
    record = null;
    endCorrection();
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

  // Makes a new bill, or saves the correction of an earlier one.
  async function save(event) {
    event.preventDefault();
    message('bill-message');
    const values = CHARGES.map(([id, key]) => [key, amount(id)]);
    if (values.some(([, value]) => value === null))
      return message('bill-message', 'Enter amounts in rupees, for example 500 or 250.50.');
    if (!values.some(([, value]) => Number(value) > 0))
      return message('bill-message', 'Enter at least one charge.');
    const version = session,
      old = correcting;
    requestId ||= crypto.randomUUID();
    busy('btn_bill_generate', true, 'Saving…');
    try {
      const amounts = Object.fromEntries(values);
      const bill = old
        ? await api(`/api/billing/${old.bill_number}`, {
            method: 'PUT',
            body: { version: old.version, ...amounts },
          })
        : await api('/api/billing', {
            method: 'POST',
            body: { patient_id: patientId, request_id: requestId, ...amounts },
          });
      if (version !== session) return;
      endCorrection();
      toast(`Bill ${bill.bill_number} ${old ? 'corrected' : 'saved'}.`);
      await load();
      if (version === session) showReceipt(bill);
    } catch (error) {
      if (version !== session) return;
      // Someone else may have changed the bill: read the list again.
      if (old) {
        endCorrection();
        await load();
      }
      message('bill-message', error.message);
    } finally {
      busy('btn_bill_generate', false, correcting ? 'Save correction' : 'Generate Bill');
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

  $('bill-form').addEventListener('submit', save);
  $('btn_bill_cancel_edit').addEventListener('click', () => {
    message('bill-message');
    endCorrection();
  });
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
