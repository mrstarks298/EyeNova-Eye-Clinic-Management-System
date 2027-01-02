'use strict';
// Daily report, for staff: the medicines dispensed and the bills of one day, each with Excel.
// The HTML is in staff_dashboard.html.
(() => {
  const { $, message, dayPicker, dateTime } = window.EyeNovaUI;
  const { element, table, money, billNote, billTotals, saveExcel } = window.EyeNovaRecords;
  // api is set at login. session changes on each load, so late answers are ignored.
  let api = null,
    session = 0,
    shownDay = '';
  const picker = dayPicker($('ctrl_report_day'), $('btn_report_today'), () => load());

  // The time of day only: the date is the one picked.
  const time = (value) => dateTime(value).slice(11);

  function showDispensed(rows) {
    $('btn_report_dispensed').disabled = rows.length === 0;
    $('report-dispensed').replaceChildren(
      rows.length
        ? table(
            ['Time', 'Patient ID', 'Patient', 'Medicine', 'Dosage', 'Qty', 'Given by'],
            rows.map((row) => [
              time(row.at),
              row.patient_number,
              row.name,
              row.medicine,
              row.dose,
              row.quantity,
              row.by,
            ]),
          )
        : element('p', 'Nothing was dispensed on this day.', 'hint'),
    );
  }

  function showBills(bills) {
    const totals = billTotals(bills);
    $('btn_report_bills').disabled = bills.length === 0;
    const counts = [
      ['Consulting', totals.consultation],
      ['Procedure', totals.procedure],
      ['Medicine', totals.medicine],
      [`Total of ${totals.count} bill${totals.count === 1 ? '' : 's'}`, totals.total],
    ].map(([label, value]) => {
      const box = document.createElement('div');
      box.append(element('strong', money(value)), element('span', label));
      return box;
    });
    $('report-totals').replaceChildren(...counts);
    $('report-bills').replaceChildren(
      bills.length
        ? table(
            ['Bill No.', 'Time', 'Patient ID', 'Patient', 'Total', 'Billed by', 'Note'],
            bills.map((bill) => [
              bill.bill_number,
              time(bill.created_at),
              bill.patient_number,
              bill.name,
              money(bill.total),
              bill.by,
              billNote(bill),
            ]),
          )
        : element('p', 'No bills on this day.', 'hint'),
    );
  }

  function clear() {
    shownDay = '';
    for (const id of ['report-dispensed', 'report-totals', 'report-bills']) $(id).replaceChildren();
    for (const id of ['btn_report_dispensed', 'btn_report_bills']) $(id).disabled = true;
    message('report-message');
  }

  async function load() {
    if (!api) return;
    clear();
    const current = ++session;
    const day = picker.chosen();
    try {
      const report = await api(`/api/reports/day${day ? `?day=${day}` : ''}`);
      if (current !== session) return;
      shownDay = report.date;
      showDispensed(report.dispensed);
      showBills(report.bills);
    } catch (error) {
      if (current === session) message('report-message', error.message);
    }
  }

  // kind: 'dispensed' or 'bills'.
  async function download(kind) {
    const current = session;
    message('report-message');
    try {
      const file = await api(`/api/reports/day/excel?kind=${kind}&day=${shownDay}`);
      if (current === session) saveExcel(file);
    } catch (error) {
      if (current === session) message('report-message', error.message);
    }
  }

  $('btn_report_dispensed').addEventListener('click', () => download('dispensed'));
  $('btn_report_bills').addEventListener('click', () => download('bills'));
  document.addEventListener('eyenova:staff-section', (event) => {
    if (event.detail.section === 'report') load();
    else {
      session++;
      clear();
    }
  });

  window.EyeNovaDailyReport = {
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
