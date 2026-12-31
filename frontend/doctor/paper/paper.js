'use strict';
// The paper in use: the clinic's own saved paper, or else the built-in Classic template.
// A paper is a picture plus "positions": where each item stands, in percent of the page.
// Used by paper_sheet.js, print.js and setup/setup.js.
(() => {
  const PATH = '/api/clinic/paper-formats';
  // The ready templates: name -> its picture and positions files.
  const TEMPLATES = { classic: 'sample_paper', side: 'template_side', simple: 'template_simple' };
  // Items that are a block of the template (the others are a single value).
  const BLOCKS = [
    'chief_complaints',
    'systemic_history',
    'ocular_history',
    'vision',
    'acc',
    'anterior',
    'fundus',
    'impressions',
    'rx',
    'advice',
  ];
  // Patient details that stand on the top lines of the Classic picture.
  const TOP_LINES = ['name', 'age', 'village', 'referred_by', 'date', 'number'];
  const loaded = {};

  // Reads one of the template files.
  async function getFile(name) {
    const response = await fetch(`/assets/doctor/paper/templates/${name}`);
    if (!response.ok) throw new Error('The sample paper could not be loaded.');
    return response;
  }

  // Reads one template's picture and positions, once.
  async function loadSample(name = 'classic') {
    if (loaded[name]) return loaded[name];
    const file = TEMPLATES[name];
    const spaces = await (await getFile(`${file}.json`)).json();
    const picture = await (await getFile(`${file}.png`)).blob();
    const image = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('The sample paper could not be read.'));
      reader.readAsDataURL(picture);
    });
    loaded[name] = { ...spaces, id: `sample-${name}`, image };
    return loaded[name];
  }

  // The Classic items squeezed into the empty area of another paper.
  async function itemsFor(area) {
    const classic = await loadSample();
    const across = area.area_width / classic.area_width;
    const down = area.area_height / classic.area_height;
    const round = (value) => Math.round(value * 10) / 10;
    return Object.fromEntries(
      Object.entries(classic.positions)
        .filter(([key]) => !TOP_LINES.includes(key))
        .map(([key, spot]) => [
          key,
          {
            x: round(area.area_left + (spot.x - classic.area_left) * across),
            y: round(area.area_top + (spot.y - classic.area_top) * down),
            w: round(spot.w * across),
            h: round(spot.h * down),
          },
        ]),
    );
  }

  // A paper saved before the template had blocks gets them inside its empty area.
  async function complete(paper) {
    const own = paper.positions || {};
    const hasBlocks = ['vision', 'acc', 'anterior', 'fundus', 'rx', 'advice'].some((k) => own[k]);
    if (hasBlocks) return paper;
    const kept = Object.entries(own).filter(([key]) => !BLOCKS.includes(key));
    return { ...paper, positions: { ...(await itemsFor(paper)), ...Object.fromEntries(kept) } };
  }

  // Puts an element at a place on the page; the place is in percent.
  function place(element, spot) {
    Object.assign(element.style, {
      left: `${spot.x}%`,
      top: `${spot.y}%`,
      width: `${spot.w}%`,
      height: `${spot.h}%`,
    });
  }

  // A patient detail as it is written on the paper. patient: name, number, age, gender,
  // village and date (yyyy-mm-dd). positions: the places of the paper in use.
  function detail(key, patient, positions) {
    if (key === 'date') return (patient.date || '').split('-').reverse().join('-');
    if (key === 'sex') return capital(patient.gender);
    if (key !== 'age') return patient[key === 'village' ? 'village' : key] ?? '';
    // "31 / Male" when the paper has no separate place for the sex.
    const parts = [patient.age, positions.sex ? '' : capital(patient.gender)];
    return parts.filter((part) => part !== '' && part != null).join(' / ');
  }

  const capital = (text) => (text ? text[0].toUpperCase() + text.slice(1) : '');

  // The ready templates have no heading of their own; an uploaded paper has one printed.
  const isTemplate = (paper) =>
    paper.id.startsWith('sample') || /^template_\w+\.png$/.test(paper.file_name || '');

  // Writes the clinic's logo and name, and the doctor's name, at the top of a template.
  function heading(box, paper) {
    box.hidden = !isTemplate(paper);
    const logo = document.querySelector('img[data-clinic-logo]:not([hidden])');
    box.querySelector('img').hidden = !logo;
    if (logo) box.querySelector('img').src = logo.src;
    box.querySelector('strong').textContent =
      document.querySelector('[data-hospital-name]').textContent;
    box.querySelector('span').textContent = document.getElementById('doctor-name').textContent;
  }

  // The paper and its picture are kept in memory once read, so that opening a patient and
  // printing do not wait for them again. forget() is called when the paper is changed.
  let known = { api: null, paper: null };
  const pictures = new Map();

  function forget() {
    known = { api: null, paper: null };
    pictures.clear();
  }

  async function read(api) {
    const { papers } = await api(PATH);
    const current = papers.find((item) => item.is_current);
    return current ? complete(current) : loadSample();
  }

  // The paper used on screen and in print.
  function inUse(api) {
    if (known.api !== api) {
      const paper = read(api).catch((error) => {
        forget();
        throw error;
      });
      known = { api, paper };
    }
    return known.paper;
  }

  // The picture of a paper returned by inUse.
  function picture(api, paper) {
    if (paper.id.startsWith('sample')) return Promise.resolve(paper.image);
    if (!pictures.has(paper.id)) {
      const image = api(`${PATH}/${paper.id}/image`)
        .then((answer) => answer.image_base64)
        .catch((error) => {
          pictures.delete(paper.id);
          throw error;
        });
      pictures.set(paper.id, image);
    }
    return pictures.get(paper.id);
  }

  window.EyeNovaPaper = {
    BLOCKS,
    inUse,
    picture,
    loadSample,
    itemsFor,
    complete,
    place,
    detail,
    heading,
    forget,
  };
})();
