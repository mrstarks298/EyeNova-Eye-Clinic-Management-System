'use strict';
// Patient form: register a new patient, or edit a saved one. The HTML is in staff_dashboard.html.
// Search and the results table are in patient_search.js.
//
// Reading order:
//   1. Small helpers   - date, notice, birth details, "different person" box
//   2. Open the form   - empty (create) or with a saved patient (edit)
//   3. Menu, buttons   - which function runs on each click
//   4. Save            - the form "submit" handler
//   5. Login / logout  - window.EyeNovaPatients, used by portal.js
(() => {
  const $ = (id) => document.getElementById(id);
  const form = $('patient-form');
  const search = window.EyeNovaPatientSearch;
  // api: function that calls the backend (set at login).
  // generation and editorVersion: a late answer is ignored if these have changed.
  // editing: the saved patient being changed, or null for a new one.
  // requestId: stays the same if Save is repeated, so only one patient is created.
  let api = null,
    generation = 0,
    editorVersion = 0,
    editing = null,
    requestId = null;

  // ---------- 1. Small helpers ----------
  // Today's date in India (yyyy-mm-dd).
  function today() {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Kolkata',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(new Date());
  }
  // Current year in India.
  function year() {
    return Number(today().slice(0, 4));
  }
  // Shows or hides the notice above the form.
  function message(text = '') {
    const el = $('patient-form-message');
    el.textContent = text;
    el.hidden = !text;
    el.className = 'notice error';
    el.setAttribute('role', 'alert');
  }
  // Switches between date of birth and approximate age.
  function birthMode() {
    const age = $('ctrl_birth_details_type').value === 'age';
    $('patient-age-field').hidden = !age;
    $('patient-dob-field').hidden = age;
    $('ctrl_age').required = age;
    $('ctrl_date_of_birth').required = !age;
    $('ctrl_age').disabled = !age;
    $('ctrl_date_of_birth').disabled = age;
  }
  // Hides the "different person" box and unticks it.
  function clearDuplicateChoice() {
    $('ctrl_allow_possible_duplicate').checked = false;
    $('patient-duplicate-confirmation').hidden = true;
  }

  // ---------- 2. Open the form ----------
  // Empties the patient form and returns to search.
  function clearEditor() {
    clearDuplicateChoice();
    editorVersion++;
    form.reset();
    editing = null;
    requestId = null;
    birthMode();
    $('patient-editor').hidden = true;
    $('scr_clinic_patients_list').hidden = false;
    window.EyeNovaStaffWorkspace.setPatientView('search');
    window.EyeNovaVisitHistory.clear();
    $('patient-number-display').textContent = '';
    $('btn_patient_create_visit').hidden = true;
    message();
    $('btn_save_patient').disabled = false;
  }
  // Shows the form in place of the search screen. view is 'create' or 'edit'.
  function showForm(view) {
    $('scr_clinic_patients_list').hidden = true;
    window.EyeNovaStaffWorkspace.setPatientView(view);
    $('patient-editor').hidden = false;
  }
  // Opens a blank registration form with a new retry ID.
  function create() {
    clearEditor();
    requestId = crypto.randomUUID();
    $('patient-form-title').textContent = 'Register patient';
    $('scr_clinic_patients_edit').hidden = true;
    showForm('create');
    $('ctrl_first_name').focus();
  }
  // Puts a saved patient's details into the form fields.
  function fillForm(patient) {
    const textFields = [
      'first_name',
      'surname',
      'gender',
      'village',
      'aadhaar_last4',
      'phone_number',
      'address',
    ];
    for (const key of textFields) $(`ctrl_${key}`).value = patient[key] || '';
    $('ctrl_birth_details_type').value = patient.date_of_birth ? 'dob' : 'age';
    $('ctrl_date_of_birth').value = patient.date_of_birth || '';
    $('ctrl_age').value =
      patient.estimated_birth_year == null ? '' : year() - patient.estimated_birth_year;
    birthMode();
  }
  // Loads one patient into the form for editing.
  async function edit(id) {
    clearEditor();
    const epoch = generation,
      load = ++editorVersion;
    try {
      const result = await api(`/api/patients/${encodeURIComponent(id)}`);
      if (epoch !== generation || load !== editorVersion) return;
      clearEditor();
      editing = result.patient;
      fillForm(editing);
      $('patient-form-title').textContent = 'Edit patient';
      $('scr_clinic_patients_edit').hidden = false;
      $('patient-number-display').textContent = `Patient number: ${editing.patient_number}`;
      $('btn_patient_create_visit').hidden = false;
      showForm('edit');
      $('ctrl_first_name').focus();
      window.EyeNovaVisitHistory.show(api, editing.id);
    } catch (error) {
      if (epoch === generation && load === editorVersion) search.message(error.message);
    }
  }

  // ---------- 3. Menu and buttons ----------
  // Reacts when the staff menu section changes.
  document.addEventListener('eyenova:staff-section', (event) => {
    if (event.detail.section === 'register') {
      // Keep a half-filled new patient; otherwise start a blank form.
      if (!requestId || editing) create();
      else showForm('create');
    } else if (event.detail.section === 'patients') {
      editorVersion++;
      $('btn_save_patient').disabled = false;
      $('patient-editor').hidden = true;
      $('scr_clinic_patients_list').hidden = false;
      window.EyeNovaStaffWorkspace.setPatientView('search');
    }
  });
  // A confirmation belongs to the details it was given for, so changing them clears it.
  const identityFields = [
    'ctrl_first_name',
    'ctrl_surname',
    'ctrl_date_of_birth',
    'ctrl_age',
    'ctrl_phone_number',
  ];
  for (const id of identityFields) $(id).addEventListener('input', clearDuplicateChoice);
  $('ctrl_birth_details_type').addEventListener('change', clearDuplicateChoice);
  $('ctrl_birth_details_type').addEventListener('change', birthMode);
  $('btn_new_patient').addEventListener('click', create);
  $('btn_cancel_patient').addEventListener('click', clearEditor);
  $('btn_patient_back_search').addEventListener('click', clearEditor);
  $('btn_patient_create_visit').addEventListener('click', () => {
    if (editing) window.EyeNovaVisits.openForPatient(editing.id);
  });

  // ---------- 4. Save ----------
  // Reads the form into the details sent to the backend. The backend checks them again.
  function formDetails() {
    const ageMode = $('ctrl_birth_details_type').value === 'age';
    return {
      first_name: $('ctrl_first_name').value.trim(),
      surname: $('ctrl_surname').value.trim(),
      date_of_birth: ageMode ? null : $('ctrl_date_of_birth').value,
      estimated_birth_year: ageMode ? year() - Number($('ctrl_age').value) : null,
      phone_number: $('ctrl_phone_number').value.trim(),
      address: $('ctrl_address').value.trim() || null,
      gender: $('ctrl_gender').value || null,
      village: $('ctrl_village').value.trim(),
      aadhaar_last4: $('ctrl_aadhaar_last4').value.trim() || null,
    };
  }
  // The message shown after a successful save.
  function savedText(result, wasEdit) {
    const action = wasEdit ? 'updated' : 'registered';
    const queued = result.queue_number
      ? ` Added to today’s queue as number ${result.queue_number}.`
      : '';
    return `Patient ${action}. Patient number: ${result.patient.patient_number}.${queued}`;
  }
  // Save patient: creates a new record or updates an existing one.
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!api || $('btn_save_patient').disabled || !form.reportValidity()) return;
    // Remember what is on screen now, to check it again when the answer arrives.
    const epoch = generation,
      operation = editorVersion,
      existing = editing;
    const body = formDetails();
    // Edit: send the version that was read, so another person's change is not overwritten.
    // New: send the retry ID and whether staff confirmed a different person.
    if (existing) body.expected_version = existing.version;
    else {
      body.registration_request_id = requestId;
      body.allow_possible_duplicate = $('ctrl_allow_possible_duplicate').checked;
    }
    $('btn_save_patient').disabled = true;
    message();
    search.message();
    try {
      // PUT changes a saved patient; POST registers a new one.
      const path = existing ? `/api/patients/${encodeURIComponent(existing.id)}` : '/api/patients';
      const result = await api(path, { method: existing ? 'PUT' : 'POST', body });
      if (epoch !== generation || operation !== editorVersion) return;
      clearEditor();
      search.showSaved(result.patient, savedText(result, Boolean(existing)));
    } catch (error) {
      if (epoch !== generation || operation !== editorVersion) return;
      if (error.status === 409 && !existing) $('patient-duplicate-confirmation').hidden = false;
      message(error.message);
    } finally {
      if (epoch === generation && operation === editorVersion)
        $('btn_save_patient').disabled = false;
    }
  });

  // ---------- 5. Login and logout ----------
  window.EyeNovaPatientForm = { edit };
  window.EyeNovaPatients = {
    // Called at login: gives both patient files the backend call function.
    openSession(callApi) {
      api = callApi;
      search.openSession(callApi);
      $('ctrl_date_of_birth').max = today();
      window.EyeNovaStaffWorkspace.reset();
    },
    // Called at logout: clears all patient data.
    closeSession() {
      generation++;
      api = null;
      clearEditor();
      search.closeSession();
      window.EyeNovaStaffWorkspace.reset();
    },
  };
})();
