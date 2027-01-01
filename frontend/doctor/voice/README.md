# Speak

The doctor speaks; matching phrases are offered; a tap writes one. Nothing is written by itself.

| File | What it does |
| --- | --- |
| `voice.js` | The panel: the limited list, suggestions, learned words |
| `match.js` | Turns the words heard into phrases of the list (no screen, no microphone) |
| `engine.js` | Microphone and the Vosk model, inside the browser |

The library and the model are in `../../vendor/vosk/` (see its README).
Learned words are kept in this browser, separately for each doctor.

A word the model does not have can never be heard. `words-en-in.txt` lists the words it has,
so phrases that cannot be heard are counted on screen. Most medicine names are among them.
