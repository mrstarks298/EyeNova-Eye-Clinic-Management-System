'use strict';
// Clinic settings: the doctor uploads the clinic's prescription paper and marks its empty area.
// The HTML is in doctor_dashboard.html.
//
// Reading order:
//   1. Preview         - shows the paper and the marked area
//   2. Choose a file   - reads the picture and finds the empty area
//   3. Save            - sends the picture and area to the backend
//   4. Saved versions  - list, view and use an earlier one
//   5. window.EyeNovaPrescriptionPaper - used by doctor/workspace.js
(() => {
  const { $, message, busy, toast } = window.EyeNovaUI;
  const PATH = '/api/clinic/paper-formats';
  const SIDES = ['left', 'top', 'width', 'height'];
  // api is set at login. session changes at login and logout, so late answers are ignored.
  // chosen is the picture waiting to be saved, or null.
  // editing is the ID of a saved paper that is open for changes, or null.
  let api = null,
    session = 0,
    chosen = null,
    editing = null;

  // ---------- 1. Preview ----------
  // The empty area of the paper, kept in four hidden fields.
  function area() {
    return Object.fromEntries(SIDES.map((side) => [side, Number($(`ctrl_area_${side}`).value)]));
  }
  // The empty area of a paper, with the names used by those fields.
  const sidesOf = (paper) => Object.fromEntries(SIDES.map((side) => [side, paper[`area_${side}`]]));
  // Marks which template card is the one on screen.
  function markCard(name) {
    document.querySelectorAll('[data-template]').forEach((card) => {
      card.toggleAttribute('data-chosen', card.dataset.template === name);
    });
  }
  // Shows a paper picture with its items. usual: where removed items go when added back.
  function preview(dataUrl, values, positions, usual) {
    window.EyeNovaPaperMarks.set(positions, usual);
    $('paper-image').src = dataUrl;
    for (const side of SIDES) $(`ctrl_area_${side}`).value = values[side];
    $('paper-preview').hidden = false;
  }
  // Removes the picture from the screen.
  function clearPreview() {
    markCard(null);
    chosen = null;
    editing = null;
    $('paper-image').removeAttribute('src');
    $('paper-preview').hidden = true;
    $('btn_save_paper').disabled = true;
  }

  // ---------- 2. Choose a file ----------
  // Reads a file as text that can be sent to the backend.
  function readFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('The file could not be read.'));
      reader.readAsDataURL(file);
    });
  }
  // Loads a picture so that it can be measured.
  function loadImage(dataUrl) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error('This picture could not be opened.'));
      image.src = dataUrl;
    });
  }
  $('ctrl_paper_file').addEventListener('change', async () => {
    const file = $('ctrl_paper_file').files[0];
    clearPreview();
    message('paper-message');
    if (!file) return;
    if (!['image/png', 'image/jpeg'].includes(file.type) || file.size > 8 * 1024 * 1024) {
      message('paper-message', 'Choose a JPG or PNG picture of 8 MB or smaller.');
      return;
    }
    const version = session;
    try {
      const dataUrl = await readFile(file);
      const found = window.EyeNovaBlankArea.find(await loadImage(dataUrl));
      if (version !== session) return;
      // A new paper starts with the Classic items; the doctor drags those that differ.
      const classic = await window.EyeNovaPaper.loadSample();
      const values = found || sidesOf(classic);
      const paperArea = Object.fromEntries(SIDES.map((side) => [`area_${side}`, values[side]]));
      const positions = {
        ...classic.positions,
        ...(await window.EyeNovaPaper.itemsFor(paperArea)),
      };
      if (version !== session) return;
      chosen = { dataUrl, fileName: file.name.slice(-200) };
      preview(dataUrl, values, positions, positions);
      $('btn_save_paper').disabled = false;
      message(
        'paper-message',
        'All items are placed. Drag any that are not on the right place, then save.',
        'success',
      );
    } catch (error) {
      if (version === session) message('paper-message', error.message);
    }
  });
  // A file can also be dragged from the computer and dropped anywhere on this card's form.
  // (A label being dragged carries no file, so paper_marks.js still handles it.)
  const carriesFile = (event) => event.dataTransfer.types.includes('Files');
  const dropZone = document.querySelector('.paper-drop');
  for (const name of ['dragover', 'dragleave', 'drop']) {
    $('paper-form').addEventListener(name, (event) => {
      if (name === 'dragleave') return dropZone.removeAttribute('data-over');
      if (!carriesFile(event)) return;
      // Without this the browser would leave the page and open the picture.
      event.preventDefault();
      dropZone.toggleAttribute('data-over', name === 'dragover');
      if (name !== 'drop') return;
      $('ctrl_paper_file').files = event.dataTransfer.files;
      $('ctrl_paper_file').dispatchEvent(new Event('change'));
    });
  }

  // A ready template in one click. Clicking it again brings the original back.
  async function useTemplate(name) {
    const version = session;
    try {
      const classic = await window.EyeNovaPaper.loadSample();
      const sample = await window.EyeNovaPaper.loadSample(name);
      if (version !== session) return;
      $('paper-form').reset();
      clearPreview();
      chosen = { dataUrl: sample.image, fileName: `template_${name}.png` };
      const usual = { ...classic.positions, ...sample.positions };
      preview(sample.image, sidesOf(sample), sample.positions, usual);
      markCard(name);
      $('btn_save_paper').disabled = false;
      message(
        'paper-message',
        'This is the complete layout. Change it as you like, then press “Save and use this paper”.',
        'success',
      );
    } catch (error) {
      if (version === session) message('paper-message', error.message);
    }
  }
  document.querySelectorAll('[data-template]').forEach((card) => {
    card.addEventListener('click', () => useTemplate(card.dataset.template));
  });

  // ---------- 3. Save ----------
  $('paper-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!api || (!chosen && !editing) || !$('paper-form').reportValidity()) return;
    const values = area();
    if (values.left + values.width > 100 || values.top + values.height > 100) {
      message('paper-message', 'The marked area goes outside the page.');
      return;
    }
    const version = session;
    const details = {
      area_left: values.left,
      area_top: values.top,
      area_width: values.width,
      area_height: values.height,
      positions: window.EyeNovaPaperMarks.get(),
    };
    busy('btn_save_paper', true, 'Saving…');
    try {
      // A saved paper is changed; a new picture is uploaded.
      if (editing)
        await api(`${PATH}/${encodeURIComponent(editing)}`, { method: 'PUT', body: details });
      else {
        const body = { ...details, image_base64: chosen.dataUrl, file_name: chosen.fileName };
        await api(PATH, { method: 'POST', body });
      }
      if (version !== session) return;
      $('paper-form').reset();
      clearPreview();
      message('paper-message');
      toast('Prescription paper saved.');
      // Patient Intake and printing now use the new paper.
      window.EyeNovaPaper.forget();
      window.EyeNovaPaperSheet.preload(api);
      await loadVersions();
    } catch (error) {
      if (version === session) message('paper-message', error.message);
    } finally {
      if (version === session) {
        busy('btn_save_paper', false, 'Save and use this paper');
        $('btn_save_paper').disabled = !chosen && !editing;
      }
    }
  });

  // ---------- 4. Saved versions ----------
  // Shows one saved paper.
  async function view(paper) {
    const version = session;
    try {
      const result = await api(`${PATH}/${encodeURIComponent(paper.id)}/image`);
      const full = await window.EyeNovaPaper.complete(paper);
      const usual = await window.EyeNovaPaper.itemsFor(paper);
      const classic = await window.EyeNovaPaper.loadSample();
      if (version !== session) return;
      clearPreview();
      preview(result.image_base64, sidesOf(paper), full.positions, {
        ...classic.positions,
        ...usual,
      });
      // The open paper can be changed and saved again without uploading.
      editing = paper.id;
      $('btn_save_paper').disabled = false;
    } catch (error) {
      if (version === session) message('paper-message', error.message);
    }
  }
  // Makes an earlier version the one in use.
  async function use(paper) {
    const version = session;
    try {
      await api(`${PATH}/current`, { method: 'PUT', body: { id: paper.id } });
      if (version !== session) return;
      message('paper-message');
      toast(`Version ${paper.version} is now in use.`);
      // Patient Intake and printing now use the new paper.
      window.EyeNovaPaper.forget();
      window.EyeNovaPaperSheet.preload(api);
      await loadVersions();
    } catch (error) {
      if (version === session) message('paper-message', error.message);
    }
  }
  // Makes one button of the versions list.
  function listButton(label, onClick) {
    const button = document.createElement('button');
    button.className = 'ghost';
    button.type = 'button';
    button.textContent = label;
    button.addEventListener('click', onClick);
    return button;
  }
  // Loads and draws the list of saved versions.
  async function loadVersions() {
    const version = session;
    try {
      const result = await api(PATH);
      if (version !== session) return;
      $('paper-versions').replaceChildren();
      for (const paper of result.papers) {
        const item = document.createElement('li');
        const name = document.createElement('span');
        const inUse = paper.is_current ? ' · In use' : '';
        name.textContent = `Version ${paper.version} · ${paper.file_name}${inUse}`;
        item.append(
          name,
          listButton('View / change', () => view(paper)),
        );
        if (!paper.is_current) item.append(listButton('Use', () => use(paper)));
        $('paper-versions').append(item);
      }
      $('paper-none').hidden = result.papers.length > 0;
    } catch (error) {
      if (version === session) message('paper-message', error.message);
    }
  }

  // ---------- 5. Login and logout ----------
  window.EyeNovaPrescriptionPaper = {
    // Called at login.
    openSession(callApi) {
      api = callApi;
      session++;
      loadVersions();
    },
    // Called at logout: removes the paper from the screen.
    closeSession() {
      api = null;
      session++;
      $('paper-form').reset();
      clearPreview();
      message('paper-message');
      $('paper-versions').replaceChildren();
      busy('btn_save_paper', false, 'Save and use this paper');
      $('btn_save_paper').disabled = true;
    },
  };
})();
