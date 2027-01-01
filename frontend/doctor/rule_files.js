'use strict';
// Clinic settings: the diagnosis file and the Rx file. Download the one in use, upload a new
// one, add or change one entry, or go back to an earlier version. The HTML is in doctor_dashboard.html.
// diagnosis.js asks here for the clinic's rows.
(() => {
  const { $, message, toast } = window.EyeNovaUI;
  const PATH = '/api/doctor/rule-files';
  const BUILT_IN = { dx: 'DDX.xlsx', rx: 'RX.xlsx' };
  const EXCEL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  // api is set at login. session changes at login and logout, so late answers are ignored.
  let api = null,
    session = 0,
    answer = null;

  // The versions and the rows in use, read once until something changes.
  function read() {
    answer ||= api(PATH).catch((error) => {
      answer = null;
      throw error;
    });
    return answer;
  }

  // Saves a file on the computer.
  function save(href, name) {
    const link = document.createElement('a');
    link.href = href;
    link.download = name;
    link.click();
  }

  // Downloads a saved version, or the built-in file when there is no version.
  async function download(kind, file) {
    if (!file) return save(`/assets/doctor/files/${BUILT_IN[kind]}`, BUILT_IN[kind]);
    const data = await api(`${PATH}/${encodeURIComponent(file.id)}/file`);
    save(`data:${EXCEL};base64,${data.file_base64}`, data.file_name);
  }

  function button(label, onClick) {
    const element = document.createElement('button');
    element.type = 'button';
    element.className = 'ghost';
    element.textContent = label;
    element.addEventListener('click', onClick);
    return element;
  }

  const card = (kind) => document.querySelector(`[data-rule-file="${kind}"]`);
  const part = (kind, name) => card(kind).querySelector(`[data-part="${name}"]`);

  // Runs one action and shows its error on that card.
  async function run(kind, action) {
    message(`${kind}-file-message`);
    try {
      await action();
    } catch (error) {
      message(`${kind}-file-message`, error.message);
    }
  }

  // Uses another version (id null = built-in) and draws the card again.
  async function use(kind, id) {
    await api(`${PATH}/current`, { method: 'PUT', body: { kind, id } });
    await changed();
  }

  // One line of the version list. file is null for the built-in file.
  function row(kind, file, inUse) {
    const item = document.createElement('li');
    const name = document.createElement('span');
    const title = file ? `Version ${file.version} · ${file.file_name}` : 'Version 1 · built-in';
    name.textContent = inUse ? `${title} · In use` : title;
    item.append(
      name,
      button('Download', () => run(kind, () => download(kind, file))),
    );
    if (!inUse) item.append(button('Use this', () => run(kind, () => use(kind, file?.id ?? null))));
    return item;
  }

  // Draws both cards from what the backend has.
  async function show() {
    const current = session;
    for (const kind of ['dx', 'rx']) {
      await run(kind, async () => {
        const { files } = await read();
        if (current !== session) return;
        const versions = files.filter((file) => file.kind === kind);
        const used = versions.find((file) => file.is_current) || null;
        part(kind, 'in-use').textContent = used
          ? `In use: version ${used.version} · ${used.file_name}`
          : 'In use: the built-in starter file';
        part(kind, 'download').onclick = () => run(kind, () => download(kind, used));
        part(kind, 'versions').replaceChildren(
          ...versions.map((file) => row(kind, file, file === used)),
          row(kind, null, !used),
        );
      });
    }
  }

  // After a change: read again, and let the diagnosis panel use the new rows.
  async function changed() {
    answer = null;
    window.EyeNovaDiagnosis.forgetRules();
    await show();
  }

  function readAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = () => reject(new Error('The file could not be read.'));
      reader.readAsDataURL(file);
    });
  }

  // Choosing a file adds its new rows; a wrong file is refused with the rows to correct.
  async function upload(kind, input) {
    const file = input.files[0];
    input.value = '';
    if (!file) return;
    await run(kind, async () => {
      if (file.size > 2_000_000) throw new Error('The file must be 2 MB or smaller.');
      const body = {
        kind,
        file_name: file.name.slice(-200),
        file_base64: await readAsBase64(file),
      };
      const { version, added, skipped } = await api(PATH, { method: 'POST', body });
      await changed();
      toast(`Added ${added} new rows. In use now: version ${version}.`);
      // The skipped names stay on the card, so that they can be read.
      if (skipped.length)
        message(
          `${kind}-file-message`,
          `Already in your file, so not added (${skipped.length}): ${skipped.join(', ')}`,
          'success',
        );
    });
  }

  for (const kind of ['dx', 'rx']) {
    const input = part(kind, 'upload');
    input.addEventListener('change', () => upload(kind, input));
    // A file dropped anywhere on this file's card is uploaded.
    window.EyeNovaUI.fileDrop(input.closest('.card'), input);
  }

  // ---------- One entry typed on screen ----------
  // The rows in use: the clinic's own, else the starter list.
  async function rowsInUse(kind) {
    const own = (await read()).current[kind];
    if (own) return own;
    const response = await fetch('/assets/doctor/diagnosis_rules.json');
    return response.json();
  }

  const same = (first, second) => first.trim().toLowerCase() === second.trim().toLowerCase();

  // Offers the names that exist already, so that a row is changed and not typed twice.
  async function offerNames(kind) {
    const rows = await rowsInUse(kind);
    const names = kind === 'rx' ? rows.rx.map((row) => row.dx) : rows.rows.map((row) => row.sym);
    const options = [...new Set(names)].sort().map((name) => new Option(name));
    $(`${kind}-names`).replaceChildren(...options);
  }

  // When the name is already in the file, its present text is filled in, ready to change.
  async function fillEntry(kind, form) {
    const rows = await rowsInUse(kind);
    const fields = form.elements;
    if (kind === 'rx') {
      const row = rows.rx.find((item) => same(item.dx, fields.diagnosis.value));
      if (!row) return;
      fields.medicines.value = row.rx.join('\n');
      fields.advice.value = row.adv.join('\n');
      fields.review.value = row.review || '';
    } else {
      const row = rows.rows.find(
        (item) => same(item.sym, fields.symptom.value) && same(item.when, fields.when.value),
      );
      if (row) fields.diagnoses.value = row.dx.join(', ');
    }
  }

  async function saveEntry(kind, form) {
    const body = Object.fromEntries(new FormData(form));
    await run(kind, async () => {
      const { version } = await api(`${PATH}/${kind}-entry`, { method: 'POST', body });
      form.reset();
      await changed();
      toast(`Saved. Now using version ${version}.`);
    });
  }

  for (const kind of ['dx', 'rx']) {
    const form = $(`${kind}-entry`);
    const key = kind === 'rx' ? 'diagnosis' : 'symptom';
    form.addEventListener('focusin', () => run(kind, () => offerNames(kind)));
    form.elements[key].addEventListener('change', () => run(kind, () => fillEntry(kind, form)));
    if (kind === 'dx') {
      form.elements.when.addEventListener('change', () => run(kind, () => fillEntry(kind, form)));
    }
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      saveEntry(kind, form);
    });
  }

  window.EyeNovaRuleFiles = {
    // The clinic's own rows; null for a kind that uses the built-in file.
    async current() {
      return (await read()).current;
    },
    // Called at login.
    openSession(callApi) {
      api = callApi;
      session++;
      answer = null;
      show();
    },
    // Called at logout.
    closeSession() {
      api = null;
      session++;
      answer = null;
      for (const kind of ['dx', 'rx']) {
        part(kind, 'versions').replaceChildren();
        part(kind, 'in-use').textContent = '';
        message(`${kind}-file-message`);
      }
    },
  };
})();
