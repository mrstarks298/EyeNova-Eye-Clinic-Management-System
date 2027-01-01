'use strict';
// The microphone and the Vosk speech model. Recognition runs in this browser: no sound is sent
// anywhere. The library and the model are fetched the first time Speak is used.
(() => {
  const LIBRARY = '/assets/vendor/vosk/vosk.js';
  const MODEL = '/assets/vendor/vosk/model-en-in.tar.gz';
  let model = null;

  function addScript(src) {
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = src;
      script.onload = resolve;
      script.onerror = () => reject(new Error('The speech library could not be loaded.'));
      document.head.append(script);
    });
  }

  // The library keeps the model in browser storage. When that fails it only reports an error,
  // so the error is listened for here; otherwise the screen would wait for ever.
  function createModel(url) {
    return new Promise((resolve, reject) => {
      const created = new window.Vosk.Model(url, -1);
      const failed = () =>
        reject(new Error('The speech model could not be saved. Do not use a private window.'));
      created.on('load', ({ result }) => (result ? resolve(created) : failed()));
      created.on('error', failed);
    });
  }

  // Loads the library and the model once; a failed load can be tried again.
  function load() {
    model ||= (async () => {
      const found = await fetch(MODEL, { method: 'HEAD' });
      if (!found.ok) throw new Error('The speech model is not on the server yet.');
      if (!window.Vosk) await addScript(LIBRARY);
      return createModel(new URL(MODEL, window.location.origin).href);
    })().catch((error) => {
      model = null;
      throw error;
    });
    return model;
  }

  async function microphone() {
    if (!navigator.mediaDevices) throw new Error('The microphone needs https or this computer.');
    try {
      return await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
    } catch {
      throw new Error('No microphone, or the browser was not allowed to use it.');
    }
  }

  // Listens for the given phrases until stop() is called. onText gets each finished sentence
  // and its words with the model's score for each: [{ word, conf }].
  async function listen(words, onText) {
    const loaded = await load();
    const stream = await microphone();
    const context = new AudioContext();
    const recognizer = new loaded.KaldiRecognizer(
      context.sampleRate,
      JSON.stringify([...words, '[unk]']),
    );
    recognizer.setWords(true);
    recognizer.on('result', ({ result }) => {
      const text = result.text.replaceAll('[unk]', ' ').trim();
      if (text) onText(text, result.result || []);
    });
    const source = context.createMediaStreamSource(stream);
    const processor = context.createScriptProcessor(4096, 1, 1);
    processor.onaudioprocess = (event) => recognizer.acceptWaveform(event.inputBuffer);
    source.connect(processor);
    processor.connect(context.destination);
    return function stop() {
      processor.onaudioprocess = null;
      source.disconnect();
      processor.disconnect();
      stream.getTracks().forEach((track) => track.stop());
      context.close();
      // The last words are still being worked out: ask for them, then free the recognizer.
      recognizer.retrieveFinalResult();
      setTimeout(() => recognizer.remove(), 1500);
    };
  }

  window.EyeNovaVoiceEngine = { listen };
})();
