'use strict';
// Earlier visits of a patient, for staff: a date square for each visit; a click shows that visit.
// Shown under the patient's details (View / edit). The HTML is in staff_dashboard.html.
// Staff see the medicines of a visit, not the doctor's other notes.
(() => {
  const { $, message } = window.EyeNovaUI;
  const TYPES = { new: 'New consultation', follow_up: 'Follow-up' };
  const STATUS = {
    registered: 'Waiting',
    in_consultation: 'With doctor',
    completed: 'Completed',
  };
  // session changes when another patient is opened, so late answers are ignored.
  let session = 0;

  const date = (value) => value.split('-').reverse().join('-');

  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  // One medicine with its dosage and how many were given.
  function medicine({ medicine: name, dose, given }) {
    const parts = [name, dose, given ? `given: ${given.quantity}` : 'not given'];
    return element('li', parts.filter(Boolean).join(' · '));
  }

  function visitSection(visit, prescriptions) {
    const section = document.createElement('section');
    const title = `${date(visit.visit_date)} · ${TYPES[visit.visit_type]} · ${STATUS[visit.status]}`;
    section.append(element('h4', title));
    const prescription = prescriptions.find((item) => item.visit_id === visit.id);
    if (!prescription) {
      section.append(element('p', 'No medicines were prescribed.'));
      return { date: visit.visit_date, body: section };
    }
    const list = document.createElement('ul');
    list.append(...prescription.lines.map(medicine));
    section.append(list);
    return { date: visit.visit_date, body: section };
  }

  function clear() {
    session++;
    $('patient-visits').hidden = true;
    $('patient-visit-list').replaceChildren();
    message('patient-visits-message');
  }

  async function show(api, patientId) {
    clear();
    const current = session;
    try {
      const record = await api(`/api/visits/patients/${encodeURIComponent(patientId)}/history`);
      if (current !== session) return;
      const sections = record.visits.map((visit) => visitSection(visit, record.prescriptions));
      if (sections.length) window.EyeNovaVisitTiles.show($('patient-visit-list'), sections);
      else $('patient-visit-list').replaceChildren(element('p', 'No visits yet.'));
    } catch (error) {
      if (current !== session) return;
      message('patient-visits-message', error.message);
    }
    $('patient-visits').hidden = false;
  }

  window.EyeNovaVisitHistory = { show, clear };
})();
