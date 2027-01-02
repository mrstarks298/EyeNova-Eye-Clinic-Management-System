# Speak

The doctor clicks a box on the paper, presses Speak and says the words. The matching phrases
are written into that box, and the patient bar offers Undo. A denied phrase ("no watering") is not
written; an unclear one is marked to check.

| File | What it does |
| --- | --- |
| `voice.js` | The limited list, writing what was heard, the line in the patient bar, Undo |
| `match.js` | Turns the words heard into phrases of the list (no screen, no microphone) |
| `engine.js` | Microphone and the Vosk model, inside the browser |

The library and the model are in `../../vendor/vosk/` (see its README).

A word the model does not have can never be heard. `words-en-in.txt` lists the words it has,
so phrases that cannot be heard are counted on screen. Most medicine names are among them.
