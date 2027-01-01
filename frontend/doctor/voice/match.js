'use strict';
// Turns the words heard into phrases of the limited list. No screen and no microphone here.
(() => {
  const NUMBERS = { 1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven',
    8: 'eight', 9: 'nine', 10: 'ten', 12: 'twelve', 15: 'fifteen', 20: 'twenty' };
  const UNITS = ['day', 'week', 'month', 'year'];
  // Words of the diagnosis file that the Indian English model does not know.
  const UNKNOWN = /\b(aana|aankh|crusting|dard|dhundhla|jalan|kachra|khujli|laal|lagophthalmos|madarosis|metamorphopsia|nyctalopia|oscillopsia|pani|photopsia|tirchi)\b/;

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

  // The list to listen for, each once: [{ text: what is written, say: what is spoken }].
  function phrases(texts) {
    const list = new Map();
    for (const text of texts) {
      const say = clean(text);
      if (say && !UNKNOWN.test(say) && !list.has(say)) list.set(say, { text: text.trim(), say });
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
      else found.push(phrase.text);
      at += phrase.say.split(' ').length;
    }
    return [...new Set(found)];
  }

  window.EyeNovaVoiceMatch = { clean, durations, phrases, find };
})();
