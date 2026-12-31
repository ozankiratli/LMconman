// The Transcribe screen: an audio file, chosen or dropped, a speech model and a
// language give the file's transcript, which the backend keeps with the audio
// among one's own files. The transcript can be copied, downloaded, or used to
// start a chat with ON_START_CHAT. The model and the language chosen are kept
// in the browser, where the microphone finds them too.

import { upload } from "../api.js";
import { connectionLabel } from "../describe.js";
import { h, icon } from "../dom.js";
import { size, speechModels } from "../media.js";
import { failure, refusal } from "../messages.js";
import { bandSlot, busy, copyButton, field, writing } from "../ui.js";

const KEY = "lmconman.speech";
let panels = 0;

function remembered() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || {};
  } catch {
    return {};
  }
}

function remember(choice) {
  try {
    localStorage.setItem(KEY, JSON.stringify(choice));
  } catch {
    // A browser that keeps no storage asks again on the next visit.
  }
}

// What the microphone uses, from MODELS: the model last chosen here while it is
// still listed, or else the first known to transcribe; and the language last
// chosen. Null without a model.
export function dictationChoice(models) {
  const { known, unknown } = speechModels(models);
  const saved = remembered();
  const model = [...known, ...unknown].find((m) => m.model_id === saved.model_id) || known[0];
  return model ? { model_id: model.model_id, language: saved.language || "" } : null;
}

// Words for a refusal of an audio file.
function said(error) {
  if (error.key === "transcription_failed" && error.body.reason) return failure(error.body.reason);
  if (error.key === "file_type_invalid") return "That audio is not WAV, FLAC, Ogg, WebM, MP4 or MP3.";
  return refusal(error.key);
}

export function transcribePanel(models, onStartChat) {
  const { known, unknown } = speechModels(models);
  const id = `transcribe-${++panels}`;
  const band = bandSlot();
  const result = h("section", { class: "transcript card", hidden: true, "aria-live": "polite" });
  let audio = null;

  if (known.length + unknown.length === 0) {
    return h("div", { class: "transcribe" }, h("div", { class: "empty enter" }, icon("wave-sine"),
      h("h2", {}, "No model to transcribe with yet"),
      h("p", {}, "The administrator adds a connection to a server that transcribes speech.")));
  }

  const chosen = h("p", { class: "drop-chosen", hidden: true });
  const fileInput = h("input", { id: `${id}-file`, type: "file", accept: "audio/*", class: "visually-hidden" });
  const choose = (file) => {
    audio = file || null;
    chosen.hidden = !audio;
    chosen.replaceChildren(...(audio ? [icon("file-music"), h("span", {}, `${audio.name}, ${size(audio.size)}`)] : []));
    go.disabled = !audio;
  };
  fileInput.addEventListener("change", () => choose(fileInput.files[0]));
  const drop = h("label", { class: "drop", for: `${id}-file` }, icon("upload"),
    h("span", {}, "Choose an audio file, or drop one here"), chosen, fileInput);
  drop.addEventListener("dragover", (event) => {
    event.preventDefault();
    drop.classList.add("over");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    drop.classList.remove("over");
    choose(event.dataTransfer.files[0]);
  });

  const saved = remembered();
  const option = (model) => h("option", { value: model.model_id, selected: model.model_id === saved.model_id },
    `${model.name} (${connectionLabel(model)})`);
  const select = h("select", { id: `${id}-model`, class: "input" },
    known.length ? h("optgroup", { label: "Speech models" }, known.map(option)) : null,
    unknown.length ? h("optgroup", { label: "Not known to transcribe" }, unknown.map(option)) : null);
  const language = field("Language", {
    maxlength: "2", placeholder: "Any", autocomplete: "off", spellcheck: "false", autocapitalize: "none",
  }, "Two letters, such as en or de. Empty lets the model tell.");
  language.input.value = saved.language || "";

  const go = h("button", { type: "button", class: "button button-main", disabled: true, onclick: () => transcribe() },
    "Transcribe");

  async function transcribe() {
    band.clear();
    const choice = { model_id: Number(select.value), language: language.input.value.trim() };
    remember(choice);
    result.hidden = false;
    result.replaceChildren(writing("Transcribing"));
    await busy(go, async () => {
      try {
        const query = new URLSearchParams({ model_id: String(choice.model_id), name: audio.name });
        if (choice.language) query.set("language", choice.language);
        show(await upload(`transcriptions?${query}`, audio));
      } catch (error) {
        result.hidden = true;
        band.show(said(error));
      }
    });
  }

  function show(done) {
    result.replaceChildren(
      h("h2", {}, "Transcript"),
      h("p", { class: "transcript-text" }, done.text),
      h("div", { class: "transcript-actions" },
        copyButton(() => done.text, "Copy the transcript", true),
        h("a", { class: "button", href: `api/files/${done.transcript.file_id}`, download: done.transcript.name },
          icon("download"), "Download"),
        h("button", { type: "button", class: "button button-main", onclick: () => onStartChat(done.text) },
          "Start a chat")));
  }

  return h("div", { class: "transcribe" },
    h("div", { class: "transcribe-inner" },
      h("section", { class: "card transcribe-card" }, drop,
        h("div", { class: "fields-row" },
          h("div", { class: "field" }, h("label", { for: `${id}-model` }, "Speech model"), select),
          language.el),
        band.el, go),
      result));
}
