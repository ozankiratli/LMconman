// The microphone in the composer. Pressed, it records until it is pressed
// again, then sends the recording as a dictation, which the backend transcribes
// and keeps nothing of, and gives the text to ON_TEXT. Its status line shows
// the time recorded, with a button that drops the recording, as Escape does.
// It records only on a secure page, which browsers require; elsewhere,
// pressed, it says so. CHOICE() gives the { model_id, language } to use.

import { ApiError, upload } from "../api.js";
import { h, icon } from "../dom.js";
import { duration, recordingType } from "../media.js";

export function microphone({ choice, onText, onError }) {
  const usable = window.isSecureContext && Boolean(navigator.mediaDevices?.getUserMedia)
    && typeof MediaRecorder !== "undefined";
  const button = h("button", {
    type: "button", class: "button button-icon mic", "aria-label": "Dictate", title: "Dictate",
    "aria-disabled": usable ? null : "true",
  }, icon("microphone"));
  const words = h("span", { class: "status-text" });
  const status = h("div", { class: "composer-status", hidden: true }, icon("microphone"), words,
    h("button", {
      type: "button", class: "button button-icon button-quiet button-small", "aria-label": "Drop the recording",
      title: "Drop the recording", onclick: () => stop(false),
    }, icon("x")));
  let recorder = null;
  let stream = null;
  let chunks = [];
  let started = 0;
  let timer = 0;
  let keep = false;

  function show(recording) {
    button.classList.toggle("recording", recording);
    button.replaceChildren(icon(recording ? "player-stop" : "microphone"));
    button.setAttribute("aria-label", recording ? "Stop and transcribe" : "Dictate");
    button.title = recording ? "Stop and transcribe" : "Dictate";
    status.hidden = !recording;
  }

  function tick() {
    words.textContent = `Recording, ${duration((Date.now() - started) / 1000)}`;
  }

  async function start() {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      onError(new ApiError(0, { error: "microphone_refused" }));
      return;
    }
    const type = recordingType((candidate) => MediaRecorder.isTypeSupported(candidate));
    recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    chunks = [];
    recorder.addEventListener("dataavailable", (event) => chunks.push(event.data));
    recorder.addEventListener("stop", finish);
    recorder.start();
    started = Date.now();
    tick();
    timer = setInterval(tick, 500);
    show(true);
  }

  function stop(transcribe) {
    if (!recorder || recorder.state === "inactive") return;
    keep = transcribe;
    recorder.stop();
  }

  async function finish() {
    clearInterval(timer);
    for (const track of stream.getTracks()) track.stop();
    const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
    recorder = null;
    stream = null;
    chunks = [];
    show(false);
    const chosen = choice();
    if (!keep || !chosen) return;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    try {
      const query = new URLSearchParams({ model_id: String(chosen.model_id) });
      if (chosen.language) query.set("language", chosen.language);
      onText((await upload(`dictations?${query}`, blob)).text);
    } catch (error) {
      onError(error);
    } finally {
      button.disabled = false;
      button.removeAttribute("aria-busy");
    }
  }

  button.addEventListener("click", () => {
    if (!usable) onError(new ApiError(0, { error: "microphone_insecure" }));
    else if (recorder) stop(true);
    else start();
  });

  return {
    button,
    status,
    recording: () => recorder !== null,
    // Drops a recording under way.
    cancel: () => stop(false),
  };
}
