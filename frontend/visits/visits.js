'use strict';
// Staff: add a registered patient to today's queue. The HTML is in staff_dashboard.html.
// The queue itself is shown by staff/dashboard.js.
(() => {
  const $ = (id) => document.getElementById(id);
  // session changes at login and logout; operation changes when another patient is opened.
  let api = null,
    session = 0,
    operation = 0;
  // patient: whose visit is being created. retry: ID reused if the request is repeated.
  // sending: stops a second click.
  let patient = null,
    retry = null,
    sending = false;
  // Words shown on screen for the values stored in the database.
  const labels = {
    new: 'New consultation',
    follow_up: 'Follow-up',
    waiting: 'Waiting',
    called: 'With doctor',
    completed: 'Completed',
    cancelled: 'Cancelled',
  };

  // Shows or hides a notice.
  function message(text = '', error = false) {
    const el = $('visit-message');
    el.textContent = text;
    el.hidden = !text;
    el.className = `notice ${error ? 'error' : 'success'}`;
    el.setAttribute('role', error ? 'alert' : 'status');
  }

  function forget() {
    patient = null;
    retry = null;
    sending = false;
  }

  // Opens the screen for one patient found in search.
  async function openForPatient(id) {
    if (!api) return;
    window.EyeNovaStaffWorkspace.select('visit');
    const epoch = session,
      load = ++operation;
    forget();
    $('visit-form').hidden = true;
    $('visit-patient-summary').textContent = '';
    $('visit-history').textContent = '';
    message('Loading patient visit details…');
    try {
      const result = await api(`/api/visits/patients/${encodeURIComponent(id)}/context`);
      if (epoch !== session || load !== operation) return;
      patient = result.patient;
      $('visit-patient-summary').textContent =
        `${patient.first_name} ${patient.surname || ''} · ${patient.patient_number}`;
      $('visit-history').textContent = result.last_completed_visit
        ? `Last visit: ${result.last_completed_visit.visit_date}`
        : '';
      $('ctrl_visit_type').value = result.default_visit_type;
      $('btn_create_visit').disabled = false;
      message();
      if (result.today_visit) {
        // One place per patient per day: go to the queue and point at the row.
        const { queue_number: number, status } = result.today_visit.queue_entry;
        const name = `${patient.first_name} ${patient.surname || ''}`.trim();
        window.EyeNovaStaffDashboard.highlight(number);
        $('btn_staff_dashboard').click();
        window.EyeNovaUI.toast(
          `${name} is already in today’s queue: number ${number}, ${labels[status].toLowerCase()}.`,
        );
      } else {
        retry = { id: crypto.randomUUID(), type: null };
        $('visit-form').hidden = false;
      }
    } catch (error) {
      if (epoch === session && load === operation) message(error.message, true);
    }
  }

  // "Add to today's queue".
  $('visit-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!api || !patient || !retry || sending || !$('visit-form').reportValidity()) return;
    // Freeze the original payload after a timeout. Reload patient context to make a different request.
    if (retry.type && retry.type !== $('ctrl_visit_type').value) {
      message(
        'This request was already sent with a different visit type. ' +
          'Open the patient again to check the saved visit.',
        true,
      );
      return;
    }
    retry.type = $('ctrl_visit_type').value;
    const epoch = session,
      load = operation;
    sending = true;
    $('btn_create_visit').disabled = true;
    try {
      const result = await api('/api/visits', {
        method: 'POST',
        body: { patient_id: patient.id, visit_type: retry.type, creation_request_id: retry.id },
      });
      if (epoch !== session || load !== operation) return;
      $('visit-form').hidden = true;
      retry = null;
      // Back to the queue, where the patient now stands.
      window.EyeNovaStaffDashboard.highlight(result.queue_entry.queue_number);
      $('btn_staff_dashboard').click();
      const done = result.created ? 'Added to the queue' : 'Already in the queue';
      window.EyeNovaUI.toast(`${done}: number ${result.queue_entry.queue_number}.`);
    } catch (error) {
      if (epoch === session && load === operation) message(error.message, true);
    } finally {
      if (epoch === session && load === operation) {
        sending = false;
        $('btn_create_visit').disabled = false;
      }
    }
  });

  // Leaving the screen forgets the patient.
  document.addEventListener('eyenova:staff-section', (event) => {
    if (event.detail.section === 'visit') return;
    operation++;
    forget();
  });
  $('btn_visit_patient_search').addEventListener('click', () =>
    $('btn_staff_nav_patients').click(),
  );

  window.EyeNovaVisits = {
    openForPatient,
    // Called at login: gives this module the backend call function.
    openSession(callApi) {
      api = callApi;
    },
    // Called at logout: clears the patient from the screen.
    closeSession() {
      session++;
      operation++;
      api = null;
      forget();
      $('visit-form').reset();
      $('visit-form').hidden = true;
      $('visit-patient-summary').textContent = '';
      $('visit-history').textContent = '';
      message();
    },
  };
})();
