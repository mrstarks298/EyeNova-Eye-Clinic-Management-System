'use strict';
// Turns the words heard into phrases of the limited list. No screen and no microphone here.
(() => {
  const NUMBERS = { 1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven',
    8: 'eight', 9: 'nine', 10: 'ten', 12: 'twelve', 15: 'fifteen', 20: 'twenty' };
  const UNITS = ['day', 'week', 'month', 'year'];
  // Words that turn the meaning round, and everyday words between them and a complaint. Both are
  // listened for, so that "there is no watering" is not heard as just "watering".
  const DENIALS = ['no', 'not', 'without'];
  const FILLERS = ['there', 'is', 'are', 'has', 'have', 'the', 'a', 'and', 'with', 'patient', 'complains', 'of'];
  // The model's score below which a word is shown as "check".
  const SURE = 0.8;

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

  // True when "no", "not" or "without" stands before the word at this place.
  function denied(words, at) {
    let before = at - 1;
    while (before >= 0 && FILLERS.includes(words[before])) before--;
    return DENIALS.includes(words[before]);
  }

  // The phrases found in what was heard, in the order spoken; the longest phrase wins.
  // A duration is joined to the complaint before it. doubtful: words the model was not sure of.
  // Returns { found: [{ text, check }], refused: [the phrases that were denied] }.
  function find(heard, list, doubtful = []) {
    const words = clean(heard).split(' ');
    const longest = [...list].sort((a, b) => b.say.length - a.say.length);
    const found = [],
      refused = [];
    let lastRefused = false;
    for (let at = 0; at < words.length; ) {
      const rest = `${words.slice(at).join(' ')} `;
      const phrase = longest.find((item) => rest.startsWith(`${item.say} `));
      if (!phrase) {
        at++;
        continue;
      }
      const length = phrase.say.split(' ').length;
      const check = words.slice(at, at + length).some((word) => doubtful.includes(word));
      if (phrase.duration) {
        // A duration of a denied complaint belongs to nothing.
        if (found.length && !lastRefused) {
          const last = found.pop();
          found.push({ text: `${last.text} ${phrase.text}`, check: check || last.check });
        } else if (!found.length && !lastRefused) found.push({ text: phrase.text, check });
      } else if ((lastRefused = denied(words, at))) {
        refused.push(phrase.text);
      } else {
        // Two strengths of one medicine sound the same: both are offered.
        const same = list.filter((item) => item.say === phrase.say);
        found.push(...same.map((item) => ({ text: item.text, check })));
      }
      at += length;
    }
    const once = new Map(found.map((item) => [item.text, item]));
    return { found: [...once.values()], refused };
  }

  window.EyeNovaVoiceMatch = {
    alsoListenFor: [...DENIALS, ...FILLERS],
    SURE,
    clean,
    spoken,
    durations,
    phrases,
    find,
  };
})();
