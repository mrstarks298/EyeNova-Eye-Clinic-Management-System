'use strict';
// Turns the words heard into phrases of the limited list. No screen and no microphone here.
(() => {
  const NUMBERS = { 1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven',
    8: 'eight', 9: 'nine', 10: 'ten', 12: 'twelve', 15: 'fifteen', 20: 'twenty' };
  const UNITS = ['day', 'week', 'month', 'year'];
  // Lower-case words only, as the model writes them: "Floaters (new)" -> "floaters".
  const clean = (text) =>
    text
      .toLowerCase()
      .replace(/\(.*?\)/g, ' ')
      .replace(/\b\d+\b/g, (digits) => NUMBERS[digits] || ' ')
      .replace(/[^a-z]+/g, ' ')
      .trim();

  // "since two days" is written as "since 2 days".
  function durations() {
    return Object.entries(NUMBERS).flatMap(([digits, word]) =>
      UNITS.map((unit) => {
        const units = digits === '1' ? unit : `${unit}s`;
        return { text: `since ${digits} ${units}`, say: `since ${word} ${units}`, duration: true };
      }),
    );
  }

  // What is said for a written phrase: "Tab. Aspirin 75 mg" -> "aspirin", "... RE" -> "... right eye".
  const spoken = (text) =>
    clean(
      text
        .trim()
        .replace(/^(tab|ed|cap|inj|oc|syr)\.\s*/i, '')
        .replace(/\s+[\d.]+\s*(%|mg|gm|g)\b.*$/i, '')
        .replace(/\bRE\b/g, 'right eye')
        .replace(/\bLE\b/g, 'left eye'),
    );

  // The list to listen for: [{ text: what is written, say: what is spoken }]. knows(word) tells
  // whether the speech model has the word. A phrase whose first word it lacks cannot be heard.
  function phrases(texts, knows) {
    const list = new Map();
    for (const text of texts) {
      const words = spoken(text).split(' ');
      if (words[0].length < 2 || !knows(words[0])) continue;
      list.set(text.trim(), { text: text.trim(), say: words.filter(knows).join(' ') });
    }
    return [...list.values()];
  }

  // The phrases found in what was heard, in the order spoken; the longest phrase wins.
  // A duration is joined to the complaint before it.
  function find(heard, list) {
    const words = clean(heard).split(' ');
    const longest = [...list].sort((a, b) => b.say.length - a.say.length);
    const found = [];
    for (let at = 0; at < words.length; ) {
      const rest = `${words.slice(at).join(' ')} `;
      const phrase = longest.find((item) => rest.startsWith(`${item.say} `));
      if (!phrase) {
        at++;
        continue;
      }
      if (phrase.duration && found.length) found.push(`${found.pop()} ${phrase.text}`);
      // Two strengths of one medicine sound the same: both are offered.
      else found.push(...list.filter((item) => item.say === phrase.say).map((item) => item.text));
      at += phrase.say.split(' ').length;
    }
    return [...new Set(found)];
  }

  window.EyeNovaVoiceMatch = { clean, spoken, durations, phrases, find };
})();
