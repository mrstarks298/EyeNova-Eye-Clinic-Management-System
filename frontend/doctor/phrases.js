'use strict';
// The phrase buttons beside the prescription, and "Edit phrases" to add or remove them.
// The starter phrases are the buttons written in doctor_dashboard.html. A box the doctor has
// changed is saved for the clinic; the others keep the starter list.
(() => {
  const { $, message, toast } = window.EyeNovaUI;
  const PATH = '/api/doctor/phrases';
  // One entry for each group of buttons: its box on the sheet, its place, its starter phrases.
  const groups = new Map(
    [...document.querySelectorAll('.phrases details > div')].map((holder) => {
      const buttons = [...holder.querySelectorAll('[data-phrase]')];
      const field = buttons[0].dataset.phrase;
      const starter = buttons.map((button) => button.textContent.trim());
      return [field, { holder, starter, items: starter }];
    }),
  );
  // api is set at login. session changes at logout, so late answers are ignored.
  let api = null,
    session = 0,
    editing = false;

  function button(text, attributes) {
    const node = document.createElement('button');
    node.type = 'button';
    node.textContent = text;
    Object.assign(node.dataset, attributes);
    return node;
  }

  function draw(field) {
    const { holder, items } = groups.get(field);
    const nodes = items.map((text) => button(text, { phrase: field }));
    if (editing)
      nodes.push(
        button('+ Add', { edit: 'add', field }),
        button('Starter list', { edit: 'reset', field }),
      );
    holder.replaceChildren(...nodes);
  }
  const drawAll = () => groups.forEach((group, field) => draw(field));

  // Saves one box; items null puts the starter list back. The screen changes only if saved.
  async function save(field, items) {
    const current = session;
    message('intake-message');
    try {
      await api(`${PATH}/${field}`, { method: 'PUT', body: { items } });
      if (current !== session) return;
      const group = groups.get(field);
      group.items = items ?? group.starter;
      draw(field);
      toast('Phrases saved.');
    } catch (error) {
      if (current === session) message('intake-message', error.message);
    }
  }

  function add(field) {
    const text = window.prompt('New phrase:')?.trim();
    if (!text) return;
    const { items } = groups.get(field);
    if (items.some((item) => item.toLowerCase() === text.toLowerCase()))
      return toast(`${text} is already in the list.`);
    save(field, [...items, text]);
  }

  // In edit mode a click removes the phrase. Otherwise intake.js writes it on the sheet.
  $('doctor-intake').addEventListener('click', (event) => {
    if (!editing) return;
    const node = event.target.closest('.phrases button');
    if (!node) return;
    const { phrase, edit, field } = node.dataset;
    if (edit === 'add') return add(field);
    if (edit === 'reset') {
      if (window.confirm('Replace these with the starter phrases?')) save(field, null);
      return;
    }
    const { items } = groups.get(phrase);
    save(phrase, items.filter((item) => item !== node.textContent));
  });

  function setEditing(on) {
    editing = on;
    $('doctor-intake').toggleAttribute('data-editing-phrases', on);
    $('btn_edit_phrases').textContent = on ? 'Done editing' : 'Edit phrases';
    $('btn_edit_phrases').setAttribute('aria-pressed', on);
    drawAll();
  }
  $('btn_edit_phrases').addEventListener('click', () => setEditing(!editing));

  window.EyeNovaPhrases = {
    editing: () => editing,
    // Called at login: the clinic's own lists replace the starter lists.
    async openSession(callApi) {
      api = callApi;
      const current = ++session;
      try {
        const { phrases } = await api(PATH);
        if (current !== session) return;
        for (const [field, items] of Object.entries(phrases)) {
          if (groups.has(field)) groups.get(field).items = items;
        }
        drawAll();
      } catch {
        // The starter phrases stay; saving a change will explain what is wrong.
      }
    },
    // Called at logout: another clinic must not see this one's phrases.
    closeSession() {
      api = null;
      session++;
      groups.forEach((group) => (group.items = group.starter));
      setEditing(false);
    },
  };
})();
