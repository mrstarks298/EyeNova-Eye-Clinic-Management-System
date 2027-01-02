'use strict';
// Shared by Daily Report, Patient History and End of Day: tables, and saving a file.
(() => {
  const EXCEL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

  // An element with text. The text is never read as HTML.
  function element(tag, text = '', className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  // A table inside a box that scrolls sideways on a narrow screen.
  function table(titles, rows) {
    const head = document.createElement('tr');
    head.append(...titles.map((title) => element('th', title)));
    const body = document.createElement('tbody');
    for (const values of rows) {
      const line = document.createElement('tr');
      line.append(...values.map((value) => element('td', value ?? '')));
      body.append(line);
    }
    const node = document.createElement('table');
    const top = document.createElement('thead');
    top.append(head);
    node.append(top, body);
    const wrap = element('div', '', 'table-wrap');
    wrap.append(node);
    return wrap;
  }

  const money = (value) =>
    `₹${Number(value).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  // What happened to a bill after it was made: nothing, corrected or deleted.
  function billNote(bill) {
    if (bill.deleted_at) return `Deleted by ${bill.deleted_by}, not counted`;
    const last = bill.edits.at(-1);
    return last ? `Corrected by ${last.by}` : '';
  }

  // The totals of the bills that count.
  function billTotals(bills) {
    const counted = bills.filter((bill) => !bill.deleted_at);
    const sum = (key) => counted.reduce((total, bill) => total + Number(bill[key]), 0);
    return {
      count: counted.length,
      consultation: sum('consultation'),
      procedure: sum('procedure'),
      medicine: sum('medicine'),
      total: sum('total'),
    };
  }

  // Lets the browser download a file built from bytes or text.
  function save(name, parts, type) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob(parts, { type }));
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 4000);
  }

  // An Excel file as the server sends it: {file_name, file_base64}.
  function saveExcel({ file_name: name, file_base64: data }) {
    save(name, [Uint8Array.from(atob(data), (char) => char.charCodeAt(0))], EXCEL);
  }

  window.EyeNovaRecords = { element, table, money, billNote, billTotals, save, saveExcel };
})();
