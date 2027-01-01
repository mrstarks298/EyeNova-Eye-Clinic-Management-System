# Speech recognition in the browser

| File | What it is |
| --- | --- |
| `vosk.js` | [vosk-browser](https://github.com/ccoreilly/vosk-browser) 0.0.8, Apache-2.0, unchanged |
| `model-en-in.tar.gz` | Vosk small Indian English model 0.4, Apache-2.0. About 36 MB, not kept in git |
| `words-en-in.txt` | The words that model knows, made by the same script |

Get the model once, on the computer that runs the server:

    .venv/bin/python scripts/get_voice_model.py
