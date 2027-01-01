'use strict';
// "Last visit": what was written at this patient's earlier visits. Nothing is filled in by
// itself; the doctor copies what still applies into today's sheet. The panel is in
// doctor_dashboard.html.
(() => {
  const { $, message, toast } = window.EyeNovaUI;
  const form = $('intake-form');
  const panel = $('history-panel');
  const button = $('btn_history');
  // Title -> the fields written after it. A label of '' shows the value alone.
  const SECTIONS = [
    ['Chief complaints', [['', 'chief_complaints']]],
    ['Systemic illness', [['', 'systemic_history']]],
    ['Ocular surgical history', [['', 'ocular_history']]],
    ...['od', 'os'].map((eye) => [
      `Vision ${eye.toUpperCase()}`,
      [
        ['PVA', `pva_${eye}`],
        ['BCVA', `bcva_${eye}`],
        ['PR', `pr_${eye}`],
        ['Ds', `acc_${eye}_sph`],
        ['Dc', `acc_${eye}_cyl`],
        ['Axis', `acc_${eye}_axis`],
      ],
    ]),
    ['Add', [['', 'acc_add']]],
    ['Anterior segment OD', [['', 'anterior_od']]],
    ['Anterior segment OS', [['', 'anterior_os']]],
    ['Fundus OD', [['', 'fundus_od']]],
    ['Fundus OS', [['', 'fundus_os']]],
    ['Impressions', [['', 'impressions']]],
    ['Rx', [['', 'rx']]],
    ['Advice', [['', 'advice']]],
  ];
  const TYPES = { new: 'New consultation', follow_up: 'Follow-up' };
  // session changes when another patient is opened, so late answers are ignored.
  let session = 0;

  const date = (value) => value.split('-').reverse().join('-');

  function element(tag, text, className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
  }

  // Copies saved values into today's boxes that are still empty (or hold the usual text).
  // What the doctor has already typed is never replaced.
  function copy(notes, names) {
    let copied = 0;
    for (const name of names) {
      const box = form.elements[name];
      if (!box || !notes[name]) continue;
      const usual = box.defaultValue ?? '';
      if (box.value && box.value !== usual) continue;
      if (box.value === notes[name]) continue;
      box.value = notes[name];
      box.dispatchEvent(new Event('input', { bubbles: true }));
      copied++;
    }
    toast(
      copied ? `Copied into ${copied} empty ${copied === 1 ? 'box' : 'boxes'}.` : 'Nothing copied: those boxes are filled.',
    );
  }

  function copyButton(label, notes, names) {
    const node = element('button', label, 'ghost');
    node.type = 'button';
    node.addEventListener('click', () => copy(notes, names));
    return node;
  }

  // One earlier visit, shown when the doctor clicks its date.
  function visitSection({ visit_date: day, visit_type: type, notes }) {
    const section = element('section', '');
    section.append(element('h4', `${date(day)} · ${TYPES[type]}`));
    const actions = element('div', '', 'history-actions');
    const every = SECTIONS.flatMap(([, fields]) => fields.map(([, name]) => name));
    actions.append(
      copyButton('Copy Rx and Advice', notes, ['rx', 'advice']),
      copyButton('Copy everything', notes, every),
    );
    section.append(actions);
    for (const [title, fields] of SECTIONS) {
      const written = fields
        .filter(([, name]) => notes[name])
        .map(([label, name]) => (label ? `${label} ${notes[name]}` : notes[name]));
      if (written.length) {
        section.append(element('h4', title), element('p', written.join(', ')));
      }
    }
    return { date: day, body: section };
  }

  function show(on) {
    if (on) {
      window.EyeNovaDiagnosis.hide();
      window.EyeNovaVoice.hide();
    }
    panel.hidden = !on;
    button.setAttribute('aria-pressed', on);
    $('doctor-intake').toggleAttribute('data-history', on);
  }

  // Removes the earlier patient's history.
  function close() {
    session++;
    show(false);
    button.hidden = true;
    $('history-list').replaceChildren();
  }

  // Called when a patient is opened. The button appears only when there is something to see.
  async function load(api, visitId) {
    close();
    const current = session;
    try {
      const { visits } = await api(`/api/doctor/visits/${encodeURIComponent(visitId)}/history`);
      if (current !== session || !visits.length) return;
      window.EyeNovaVisitTiles.show($('history-list'), visits.map(visitSection));
      button.textContent = `Last visit: ${date(visits[0].visit_date)}`;
      button.hidden = false;
    } catch (error) {
      if (current === session) message('intake-message', error.message);
    }
  }

  button.addEventListener('click', () => show(panel.hidden));
  $('btn_history_close').addEventListener('click', () => show(false));

  window.EyeNovaHistory = { load, close, hide: () => show(false) };
})();
