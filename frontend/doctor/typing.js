'use strict';
// Suggestions while typing in a box of the prescription: the box's phrases that match the words
// being typed. Click one, or press Tab; the arrows choose, Esc closes.
(() => {
  const { $ } = window.EyeNovaUI;
  const form = $('intake-form');
  const list = $('typing-list');
  const BOXES = [
    'chief_complaints',
    'systemic_history',
    'ocular_history',
    'anterior_od',
    'anterior_os',
    'rx',
    'advice',
  ];
  const MOST = 6;
  // box and phrases of the box being typed in. found: what is offered; chosen: the marked one.
  let box = null,
    phrases = [],
    found = [],
    chosen = 0,
    // True after an arrow key: only then does Enter take a suggestion.
    moved = false;

  function close() {
    found = [];
    list.hidden = true;
  }

  // The words being typed: from the last new line, comma or colon up to the cursor.
  function typed() {
    const before = box.value.slice(0, box.selectionStart);
    return before.slice(Math.max(...['\n', ',', ':'].map((mark) => before.lastIndexOf(mark))) + 1)
      .trimStart();
  }

  // Phrases that begin with it come first, then those with a word that begins with it.
  function matching(text) {
    const wanted = text.toLowerCase();
    const rank = (phrase) => {
      const low = phrase.toLowerCase();
      if (low.startsWith(wanted)) return 0;
      const at = low.indexOf(wanted);
      return at > 0 && /[^a-z0-9]/.test(low[at - 1]) ? 1 : 9;
    };
    return phrases
      .filter((phrase) => rank(phrase) < 9 && phrase.toLowerCase() !== wanted)
      .sort((a, b) => rank(a) - rank(b) || a.length - b.length)
      .slice(0, MOST);
  }

  function draw() {
    list.replaceChildren(
      ...found.map((phrase, number) => {
        const item = document.createElement('button');
        item.type = 'button';
        item.textContent = phrase;
        item.setAttribute('role', 'option');
        item.setAttribute('aria-selected', String(number === chosen));
        item.addEventListener('click', () => take(number));
        return item;
      }),
    );
  }

  // Just under the line being typed, or above it when there is no room.
  function place() {
    if (list.hidden) return;
    const field = box.getBoundingClientRect();
    const line = parseFloat(getComputedStyle(box).lineHeight) || 18;
    const number = box.value.slice(0, box.selectionStart).split('\n').length;
    const under = Math.min(field.bottom, field.top + number * line - box.scrollTop) + 4;
    const fits = under + list.offsetHeight < window.innerHeight;
    list.style.top = `${fits ? under : Math.max(4, under - line - list.offsetHeight - 10)}px`;
    list.style.left = `${Math.max(4, Math.min(field.left, window.innerWidth - list.offsetWidth - 8))}px`;
  }

  function show() {
    const text = typed();
    found = text.length < 2 ? [] : matching(text);
    chosen = 0;
    moved = false;
    list.hidden = !found.length;
    draw();
    place();
  }

  // Replaces the typed words with the phrase.
  function take(number) {
    const phrase = found[number];
    const end = box.selectionStart;
    box.setRangeText(phrase, end - typed().length, end, 'end');
    close();
    box.focus();
    // Saved like any typing, and the dose bar follows a medicine.
    box.dispatchEvent(new Event('input', { bubbles: true }));
  }

  // The box's phrases are read when it is clicked, so that edited phrases are offered at once.
  form.addEventListener('focusin', async (event) => {
    close();
    const { name } = event.target;
    box = BOXES.includes(name) ? event.target : null;
    phrases = [];
    if (!box) return;
    const read = await window.EyeNovaVoice.phrasesOf(name);
    if (box === event.target) phrases = read;
  });
  form.addEventListener('focusout', close);
  // Only real typing: a phrase button or Speak writing into the box opens nothing.
  form.addEventListener('input', (event) => {
    if (event.isTrusted && box && event.target === box) show();
  });
  // Before the box's own keys, so that Tab takes the suggestion while the list is open.
  form.addEventListener(
    'keydown',
    (event) => {
      if (list.hidden) return;
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
      if (step) {
        chosen = (chosen + step + found.length) % found.length;
        moved = true;
        draw();
      } else if ((event.key === 'Tab' && !event.shiftKey) || (event.key === 'Enter' && moved)) {
        take(chosen);
      } else if (event.key === 'Escape') {
        close();
      } else {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
    },
    true,
  );
  // A click on the list must not take the cursor out of the box.
  list.addEventListener('mousedown', (event) => event.preventDefault());
  window.addEventListener('scroll', place, true);
  window.addEventListener('resize', place);

  window.EyeNovaTyping = { close };
})();
