'use strict';
// End of Day, for the doctor: check the day, then download its patients, all patients till that
// day, or a backup of all records. The HTML is in doctor_dashboard.html.
(() => {
  const { $, message, dayPicker, toast } = window.EyeNovaUI;
  const { element, money, billTotals, save, saveExcel } = window.EyeNovaRecords;
  // api is set at login. session changes on each load, so late answers are ignored.
  let api = null,
    session = 0,
    shownDay = '';
  const picker = dayPicker($('ctrl_eod_day'), $('btn_eod_today'), () => load());

  function count(value, label) {
    const box = document.createElement('div');
    box.append(element('strong', value), element('span', label));
    return box;
  }

  // A notice of one line for each item, or nothing when there is none.
  function notice(title, lines, kind = 'error') {
    if (!lines.length) return [];
    const box = element('div', '', `notice ${kind}`);
    box.append(element('strong', title), ...lines.map((line) => element('div', line)));
    return [box];
  }

  function showDay(records) {
    const { patients, visits, bills } = records;
    const totals = billTotals(bills);
    const saved = visits.filter((visit) => visit.notes);
    const newToday = patients.filter((patient) => patient.registered_on === records.date);
    $('eod-counts').replaceChildren(
      count(patients.length, 'Patients of the day'),
      count(newToday.length, 'Newly registered'),
      count(saved.length, 'Workups saved'),
      count(money(totals.total), `${totals.count} bill${totals.count === 1 ? '' : 's'}`),
    );
    const missing = visits
      .filter((visit) => !visit.notes)
      .map((visit) => `${visit.name} (${visit.patient_number})`);
    const changed = (test, word) =>
      bills
        .filter(test)
        .map((bill) => `${bill.bill_number} · ${bill.name} · ${money(bill.total)} · ${word(bill)}`);
    $('eod-notes').replaceChildren(
      ...notice(`No workup saved for ${missing.length} visit(s):`, missing),
      ...(visits.length && !missing.length
        ? notice('Every visit of this day has a saved workup.', [' '], 'success')
        : []),
      ...notice(
        'Bills corrected:',
        changed(
          (bill) => !bill.deleted_at && bill.edits.length,
          (bill) => `by ${bill.edits.at(-1).by}`,
        ),
      ),
      ...notice(
        'Bills deleted, not counted:',
        changed(
          (bill) => bill.deleted_at,
          (bill) => `by ${bill.deleted_by}`,
        ),
      ),
    );
  }

  const buttons = ['btn_eod_day', 'btn_eod_till', 'btn_eod_backup'];

  function clear() {
    shownDay = '';
    $('eod-counts').replaceChildren();
    $('eod-notes').replaceChildren();
    for (const id of buttons) $(id).disabled = true;
    message('eod-message');
  }

  async function load() {
    if (!api) return;
    clear();
    const current = ++session;
    const day = picker.chosen();
    try {
      const records = await api(`/api/records/day${day ? `?day=${day}` : ''}`);
      if (current !== session) return;
      shownDay = records.date;
      showDay(records);
      for (const id of buttons) $(id).disabled = false;
    } catch (error) {
      if (current === session) message('eod-message', error.message);
    }
  }

  // Fetches a file and hands it to the browser; one at a time.
  async function download(id, work) {
    const current = session;
    message('eod-message');
    $(id).disabled = true;
    try {
      await work(current);
    } catch (error) {
      if (current === session) message('eod-message', error.message);
    } finally {
      if (current === session) $(id).disabled = false;
    }
  }

  const excel = (scope) => async (current) => {
    const file = await api(`/api/records/excel?scope=${scope}&day=${shownDay}`);
    if (current !== session) return;
    saveExcel(file);
    toast(`Downloaded ${file.file_name}`);
  };

  async function backup(current) {
    const records = await api('/api/records/backup');
    if (current !== session) return;
    const name = `eyenova_backup_${records.date}.json`;
    save(name, [JSON.stringify(records, null, 2)], 'application/json');
    toast(`Downloaded ${name}`);
  }

  $('btn_eod_day').addEventListener('click', () => download('btn_eod_day', excel('day')));
  $('btn_eod_till').addEventListener('click', () => download('btn_eod_till', excel('till')));
  $('btn_eod_backup').addEventListener('click', () => download('btn_eod_backup', backup));
  document.addEventListener('eyenova:doctor-section', (event) => {
    if (event.detail.section === 'endofday') load();
    else {
      session++;
      clear();
    }
  });

  window.EyeNovaEndOfDay = {
    // Called at login.
    openSession(callApi) {
      api = callApi;
    },
    // Called at logout.
    closeSession() {
      api = null;
      session++;
      picker.reset();
      clear();
    },
  };
})();
