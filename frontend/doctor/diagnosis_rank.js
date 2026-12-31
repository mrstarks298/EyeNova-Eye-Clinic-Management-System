'use strict';
// Ranks the possible diagnoses for what the doctor has written.
// The rules and the scores are the same as in the source file. No screen code here.
// The data is in diagnosis_rules.json:
//   c = complaints and their other words, rows = diagnoses of a complaint,
//   f = history factors (for example diabetes), prior = how usual a diagnosis is.
(() => {
  // Score of a row by how common its causes are.
  const COMMONNESS = { Common: 8, Less: 4, Rare: 2, Listed: 6 };
  // History that outweighs everything else, and history that means an injury.
  const DOMINANT = /injury|trauma|welding/i;
  const INJURY = /injury|trauma/i;
  // "no pain", "without redness": a word written like this is not a complaint.
  const NEGATION = /(\bno|\bnil|\bnot|\bdenies|\bwithout|\bnon)[\s-]+([a-z]+\s+){0,3}$/i;
  // Short history words that are safe to search for.
  const SHORT_WORDS = ['DM', 'BP', 'RA', 'TB'];

  const keyOf = (text) =>
    String(text || '')
      .toLowerCase()
      .replace(/[“”"]/g, '')
      .replace(/\s+/g, ' ')
      .trim();

  // Finds a word or phrase only when it stands alone. Short ones must match capitals.
  function wordPattern(term) {
    const safe = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp(`(^|[^A-Za-z])${safe}(?![A-Za-z])`, term.length <= 3 ? 'g' : 'gi');
  }

  // Reads "One eye, Sudden, Painless" into one eye or both, onset, pain and commonness.
  function readWhen(when) {
    const text = String(when || '').toLowerCase();
    const result = { eyes: '', onset: '', pain: '', commonness: 'Listed' };
    if (/one eye/.test(text)) result.eyes = 'one';
    else if (/both eyes/.test(text)) result.eyes = 'both';
    if (/sudden or comes and goes/.test(text)) result.onset = 'sudden-or-passing';
    else if (/sudden/.test(text)) result.onset = 'sudden';
    else if (/comes and goes/.test(text)) result.onset = 'passing';
    else if (/gradual/.test(text)) result.onset = 'gradual';
    if (/painless/.test(text)) result.pain = 'painless';
    else if (/painful/.test(text)) result.pain = 'painful';
    if (/more common/.test(text)) result.commonness = 'Common';
    else if (/less common/.test(text)) result.commonness = 'Less';
    else if (/rare/.test(text)) result.commonness = 'Rare';
    return result;
  }

  // What the complaint itself says about eyes, onset and pain.
  function readComplaint(text) {
    const lower = text.toLowerCase();
    const result = { eyes: '', onset: '', pain: '' };
    if (/\b(both eyes?|bilateral|bilaterally|b\/l)\b/i.test(text) || /\b(OU|BE)\b/.test(text)) {
      result.eyes = 'both';
    } else if (
      /\b(right eye|left eye|one eye|unilateral|rt eye|lt eye)\b/i.test(text) ||
      /\b(RE|LE|OD|OS)\b/.test(text)
    ) {
      result.eyes = 'one';
    }
    if (/\b(transient|comes and goes|on and off|episodic|intermittent)\b/.test(lower)) {
      result.onset = 'passing';
    } else if (
      /\b(sudden|suddenly|acute|overnight|since (this )?(morning|yesterday|today|last night)|\d+\s*(hours?|hrs?|days?)|few days)\b/.test(
        lower,
      )
    ) {
      result.onset = 'sudden';
    } else if (
      /\b(gradual|gradually|slow|slowly|progressive|chronic|\d+\s*(months?|years?|yrs?)|long standing)\b/.test(
        lower,
      )
    ) {
      result.onset = 'gradual';
    }
    if (/\b(painless|no pain|without pain|not painful|pain ?free)\b/.test(lower)) {
      result.pain = 'painless';
    } else if (/\b(pain|painful|ache|aching|hurts)\b/.test(lower)) {
      result.pain = 'painful';
    }
    return result;
  }

  // True when one of the words is written and not denied.
  function written(text, patterns) {
    return patterns.some((pattern) => {
      pattern.lastIndex = 0;
      let match;
      while ((match = pattern.exec(text))) {
        const at = match.index + match[1].length;
        if (!NEGATION.test(text.slice(Math.max(0, at - 28), at))) return true;
      }
      return false;
    });
  }

  // Prepares the data once, so that each search is quick.
  function prepare(data) {
    const diagnoses = {};
    const add = (name) => {
      const key = keyOf(name);
      diagnoses[key] = diagnoses[key] || { name, weight: data.prior[key] ?? 1 };
      return key;
    };
    const complaints = data.c.map((complaint) => {
      // "Name (other name)" and the synonym list are all accepted.
      const terms = [complaint.name.replace(/\s*\(.*?\)/g, '').toLowerCase()];
      (complaint.name.match(/\((.*?)\)/g) || []).forEach((part) => {
        terms.push(part.slice(1, -1).toLowerCase());
      });
      (complaint.syn || '').split(',').forEach((word) => terms.push(word.trim().toLowerCase()));
      return {
        id: keyOf(complaint.name),
        patterns: [...new Set(terms.filter(Boolean))].map(wordPattern),
      };
    });
    const byComplaint = {};
    data.rows.forEach((row) => {
      const when = readWhen(row.when);
      const id = keyOf(row.sym);
      byComplaint[id] = byComplaint[id] || [];
      // Diagnoses listed first in a row score a little more.
      row.dx.forEach((name, index) => {
        byComplaint[id].push({
          ...when,
          key: add(name),
          score: Math.max(0.5, COMMONNESS[when.commonness] - 0.25 * index),
          needsInjury: /traum|injur/i.test(row.when),
        });
      });
    });
    const factors = data.f.map((factor) => ({
      id: factor.name,
      mayAdd: factor.add,
      patterns: (factor.kw || '')
        .split(',')
        .map((word) => word.trim())
        .filter((word) => word.length > 2 || SHORT_WORDS.includes(word))
        .map(wordPattern),
      items: factor.dx.map((name, index) => [add(name), Math.max(1, 5 - index)]),
    }));
    // Medicines and advice of a diagnosis; a row named "All" or "Common" applies to every one.
    const medicines = Object.fromEntries(data.rx.map((row) => [keyOf(row.dx), row]));
    const common = data.rx.find((row) => /^(all|common)\b/i.test(row.dx));
    return { diagnoses, complaints, byComplaint, factors, medicines, common };
  }

  // False when the complaint clearly contradicts the row.
  function agrees(row, said) {
    if (said.eyes && row.eyes && row.eyes !== said.eyes) return false;
    if (said.pain && row.pain && row.pain !== said.pain) return false;
    if (!said.onset || !row.onset || row.onset === said.onset) return true;
    return row.onset === 'sudden-or-passing' && said.onset !== 'gradual';
  }

  // The ten most likely diagnoses. chief = complaints, history = illness and eye surgery.
  function rank(rules, chief, history) {
    const all = `${history}\n${chief}`;
    const complaints = rules.complaints.filter((c) => written(chief, c.patterns));
    const factors = rules.factors.filter((f) => written(all, f.patterns));
    const said = readComplaint(chief);
    const injured = factors.some((f) => INJURY.test(f.id));
    const score = {};
    const boostedBy = {};

    // Each complaint adds the best score of each of its diagnoses.
    complaints.forEach(({ id }) => {
      const best = {};
      (rules.byComplaint[id] || []).forEach((row) => {
        if (row.needsInjury && !injured) return;
        if (agrees(row, said) && (!best[row.key] || row.score > best[row.key])) {
          best[row.key] = row.score;
        }
      });
      Object.entries(best).forEach(([key, value]) => {
        score[key] = (score[key] || 0) + value * rules.diagnoses[key].weight;
      });
    });

    // History raises the diagnoses it is linked with; some history also adds new ones.
    factors.forEach((factor) => {
      factor.items.forEach(([key, boost]) => {
        if (score[key] === undefined && factor.mayAdd && complaints.length) score[key] = 0;
        if (score[key] === undefined) return;
        score[key] += boost * 2;
        boostedBy[key] = [...(boostedBy[key] || []), factor.id];
      });
    });

    // After an injury or welding, diagnoses not linked to it count half.
    const dominant = factors.map((f) => f.id).filter((id) => DOMINANT.test(id));
    if (dominant.length) {
      Object.keys(score).forEach((key) => {
        if (!dominant.some((id) => (boostedBy[key] || []).includes(id))) score[key] *= 0.5;
      });
    }

    const name = (key) => rules.diagnoses[key].name;
    return Object.keys(score)
      .sort((a, b) => score[b] - score[a] || name(a).localeCompare(name(b)))
      .slice(0, 10)
      .map(name);
  }

  // The Rx and Advice lines of one diagnosis.
  function linesOf(rules, name) {
    const own = rules.medicines[keyOf(name)];
    const clean = (lines) => lines.map((line) => line.trim().replace(/,$/, '')).filter(Boolean);
    const review = own?.review ? [`Review: ${own.review}`] : [];
    return {
      rx: clean([...(own?.rx || []), ...(rules.common?.rx || [])]),
      advice: clean([...(own?.adv || []), ...review, ...(rules.common?.adv || [])]),
    };
  }

  // The lines of several diagnoses together. A line with a number (a medicine or a dose) is
  // listed once; headings such as "Topically" are kept for each diagnosis.
  function rxLines(rules, names) {
    const result = { rx: [], advice: [] };
    const listed = new Set();
    names.forEach((name) => {
      const lines = linesOf(rules, name);
      for (const kind of ['rx', 'advice']) {
        const added = lines[kind].filter(
          (line) => !/\d/.test(line) || !listed.has(kind + line.toLowerCase()),
        );
        added.forEach((line) => listed.add(kind + line.toLowerCase()));
        result[kind].push(...added);
      }
    });
    return result;
  }

  window.EyeNovaDiagnosisRank = { prepare, rank, rxLines };
})();
