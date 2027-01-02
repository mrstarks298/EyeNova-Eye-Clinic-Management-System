'use strict';
// Font and size for the prescription: one pair for the printed headings, one for what the doctor
// writes. Used on the intake sheet and on paper, and remembered on this computer.
(() => {
  const $ = (id) => document.getElementById(id);
  const KEY = 'eyenova.prescription_fonts';
  const FONTS = {
    Arial: 'Arial, Helvetica, sans-serif',
    Verdana: 'Verdana, Geneva, sans-serif',
    'Trebuchet MS': '"Trebuchet MS", Helvetica, sans-serif',
    Georgia: 'Georgia, serif',
    'Times New Roman': '"Times New Roman", Times, serif',
    'Courier New': '"Courier New", monospace',
    Handwriting: '"Bradley Hand", "Segoe Print", "Comic Sans MS", cursive',
  };
  const SIZES = [9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 22, 24];
  // The size of the sheet's text when none is chosen.
  const USUAL = 13;
  const panel = $('font-tools');
  const selects = [...panel.querySelectorAll('select')];
  let chosen = JSON.parse(localStorage.getItem(KEY) || '{}');

  // The CSS in fonts.css does the rest: it looks for these attributes and variables.
  function apply() {
    const root = document.documentElement;
    const head = Number(chosen.head_size) || USUAL;
    const write = Number(chosen.write_size) || USUAL;
    for (const part of ['head', 'write']) {
      const font = FONTS[chosen[`${part}_font`]];
      root.toggleAttribute(`data-${part}-font`, Boolean(font));
      root.style.setProperty(`--${part}-font`, font || '');
    }
    root.toggleAttribute('data-sizes', Boolean(chosen.head_size || chosen.write_size));
    root.style.setProperty('--head-size', head);
    root.style.setProperty('--write-size', write);
    root.style.setProperty('--write-ratio', write / head);
  }

  for (const select of selects) {
    const values = select.name.endsWith('_font') ? Object.keys(FONTS) : SIZES;
    select.replaceChildren(
      new Option('Usual', ''),
      ...values.map((value) => new Option(value, value)),
    );
    select.value = chosen[select.name] ?? '';
    select.addEventListener('change', () => {
      chosen = Object.fromEntries(
        selects.filter((item) => item.value).map((item) => [item.name, item.value]),
      );
      if (Object.keys(chosen).length) localStorage.setItem(KEY, JSON.stringify(chosen));
      else localStorage.removeItem(KEY);
      apply();
    });
  }
  $('btn_fonts').addEventListener('click', () => {
    panel.hidden = !panel.hidden;
    $('btn_fonts').setAttribute('aria-pressed', !panel.hidden);
  });
  apply();

  // The sizes print.js starts from.
  window.EyeNovaFonts = {
    head: () => Number(chosen.head_size) || USUAL,
    write: () => Number(chosen.write_size) || USUAL,
  };
})();
