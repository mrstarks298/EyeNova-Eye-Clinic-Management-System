'use strict';
// Search patients screen: search box, results table and page buttons.
// The form for one patient is in patient_form.js. The HTML is in staff_dashboard.html.
//
// Reading order:
//   1. message()  - shows a notice above the search box
//   2. render()   - draws the results table
//   3. search()   - asks the backend for one page
//   4. Buttons
//   5. window.EyeNovaPatientSearch - used by patient_form.js
(() => {
  const $ = (id) => document.getElementById(id);
  // Results appear while typing, after this short pause.
  const TYPING_PAUSE = 350;
  let typing = null;
  // api: function that calls the backend (set at login).
  // generation and searchVersion: a late answer is ignored if these have changed.
  // page and lastSearch: remember the current search for Previous and More.
  let api = null,
    generation = 0,
    searchVersion = 0,
    page = 0,
    lastSearch = null;

  // ---------- 1. Notice ----------
  // Shows or hides the notice on the search screen.
  function message(text = '', ok = false) {
    const el = $('patient-search-message');
    el.textContent = text;
    el.hidden = !text;
    el.className = `notice ${ok ? 'success' : 'error'}`;
    el.setAttribute('role', ok ? 'status' : 'alert');
  }

  // ---------- 2. Results table ----------
  // Makes one small button for a result row.
  function rowButton(label, onClick) {
    const button = document.createElement('button');
    button.className = 'ghost';
    button.type = 'button';
    button.textContent = label;
    button.addEventListener('click', onClick);
    return button;
  }
  // Draws the search results table.
  function render(rows) {
    $('patient-results').replaceChildren();
    for (const patient of rows) {
      const row = document.createElement('tr');
      const columns = [
        patient.patient_number,
        `${patient.first_name} ${patient.surname || ''}`.trim(),
        patient.village || '—',
        patient.date_of_birth || `Estimated birth year: ${patient.estimated_birth_year}`,
        patient.phone_number || '—',
      ];
      for (const text of columns) {
        const cell = document.createElement('td');
        cell.textContent = text;
        row.append(cell);
      }
      // Last column: the buttons for this patient.
      const actions = document.createElement('td');
      actions.append(
        rowButton('View / edit', () => window.EyeNovaPatientForm.edit(patient.id)),
        rowButton('Add to queue', () => window.EyeNovaVisits.openForPatient(patient.id)),
        rowButton('Dispense', () => window.EyeNovaDispense.openForPatient(patient.id)),
        rowButton('Bill', () => window.EyeNovaBilling.openForPatient(patient.id)),
      );
      row.append(actions);
      $('patient-results').append(row);
    }
    $('patient-results-wrap').hidden = rows.length === 0;
  }

  // ---------- 3. Search ----------
  // Searches patients and shows one page. fresh = true reads the search box again.
  async function search(targetPage = 0, fresh = false) {
    if (!api || !$('patient-search-form').reportValidity()) return;
    if (fresh) {
      clearTimeout(typing);
      lastSearch = { q: $('ctrl_patient_search').value.trim() };
    }
    if (!lastSearch || lastSearch.q.length < 2) return;
    const epoch = generation,
      version = ++searchVersion;
    $('btn_search_patients').disabled = true;
    $('btn_patient_previous').hidden = true;
    $('btn_patient_next').hidden = true;
    message();
    try {
      const query = new URLSearchParams({ ...lastSearch, page: String(targetPage) });
      const result = await api(`/api/patients?${query}`);
      if (epoch !== generation || version !== searchVersion) return;
      page = result.page;
      render(result.patients);
      $('btn_new_patient').hidden = false;
      $('btn_patient_previous').hidden = page === 0;
      $('btn_patient_next').hidden = !result.has_more || page >= 400;
      const count = result.patients.length;
      message(
        count
          ? `${count} matching patient${count === 1 ? '' : 's'} on this page.`
          : 'No matching patients. Check the spelling or register a new patient.',
        true,
      );
    } catch (error) {
      if (epoch === generation && version === searchVersion) {
        render([]);
        message(error.message);
      }
    } finally {
      if (epoch === generation && version === searchVersion)
        $('btn_search_patients').disabled = false;
    }
  }

  // ---------- 4. Buttons ----------
  $('patient-search-form').addEventListener('submit', (event) => {
    event.preventDefault();
    search(0, true);
  });
  $('ctrl_patient_search').addEventListener('input', () => {
    clearTimeout(typing);
    // An answer still on its way belongs to older text.
    searchVersion++;
    $('btn_search_patients').disabled = false;
    if ($('ctrl_patient_search').value.trim().length >= 2) {
      typing = setTimeout(() => search(0, true), TYPING_PAUSE);
      return;
    }
    lastSearch = null;
    render([]);
    message();
    for (const id of ['btn_patient_previous', 'btn_patient_next']) $(id).hidden = true;
  });
  $('btn_patient_previous').addEventListener('click', () => search(page - 1));
  $('btn_patient_next').addEventListener('click', () => search(page + 1));

  // ---------- 5. Used by patient_form.js ----------
  window.EyeNovaPatientSearch = {
    message,
    // Shows the patient that was just saved, with a success message.
    showSaved(patient, text) {
      render([patient]);
      $('btn_patient_previous').hidden = true;
      $('btn_patient_next').hidden = true;
      message();
      window.EyeNovaUI.toast(text);
    },
    // Called at login.
    openSession(callApi) {
      api = callApi;
    },
    // Called at logout: clears the search and its results.
    closeSession() {
      clearTimeout(typing);
      generation++;
      searchVersion++;
      api = null;
      page = 0;
      lastSearch = null;
      $('patient-search-form').reset();
      $('patient-results').replaceChildren();
      $('patient-results-wrap').hidden = true;
      for (const id of ['btn_patient_previous', 'btn_patient_next']) $(id).hidden = true;
      $('btn_search_patients').disabled = false;
      message();
    },
  };
})();
