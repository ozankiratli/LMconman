// Exporting and importing conversations: a dialog that downloads one
// conversation, or one reply with the message it answers, as JSON or as
// Markdown; and profile settings' Your chats, which downloads every
// conversation either way, and imports a JSON file LMconman exported, adding
// its conversations to one's own.

import { ApiError, download, upload } from "../api.js";
import { h, icon } from "../dom.js";
import { importRefusal, refusal } from "../messages.js";
import { bandSlot, busy, dialog, noteSlot, saveFile, section } from "../ui.js";

const FORMATS = [
  { value: "json", extension: "json", label: "JSON", hint: "Every version of every message, with its images. LMconman imports it again." },
  { value: "markdown", extension: "md", label: "Markdown", hint: "The messages as they are shown, to read. Images are named, not included." },
];

// Downloads the export at api/PATH in FORMAT, saved under the name its answer
// gives, else NAME and the format's extension.
async function save(path, format, name) {
  const { extension } = FORMATS.find((each) => each.value === format);
  const { blob, name: given } = await download(`${path}?format=${format}`, `${name}.${extension}`);
  saveFile(blob, given);
}

const said = (error) => refusal(error instanceof ApiError ? error.key : "unexpected");

let dialogs = 0;

// Asks in which format to export, and downloads it: TITLE heads the dialog,
// LINES say what the export holds, PATH is its address under api/, and NAME
// the file's name when the answer gives none. True once it is downloaded.
export async function exportDialog({ title, lines, path, name }) {
  const group = `export-${++dialogs}`;
  const band = bandSlot();
  const choices = h("div", { class: "choices", role: "radiogroup", "aria-label": "Format" },
    FORMATS.map((format, n) => h("label", { class: "choice choice-hinted" },
      h("input", { type: "radio", name: group, value: format.value, checked: n === 0 }),
      h("span", { class: "choice-text" }, h("strong", {}, format.label), h("span", { class: "hint" }, format.hint)))));
  let button = null;
  return Boolean(await dialog({
    title, icon: "download",
    content: [...lines.map((line) => h("p", {}, line)), choices, band.el],
    actions: [{
      label: "Download", kind: "main",
      bind: (made) => { button = made; },
      press: () => busy(button, async () => {
        band.clear();
        try {
          await save(path, choices.querySelector("input:checked").value, name);
          return true;
        } catch (error) {
          if (error instanceof ApiError && error.key === "session_invalid") return null;
          band.show(said(error));
          return undefined;
        }
      }),
    }],
  }));
}

// Profile settings' Your chats; ON_IMPORTED is called after an import.
export function chatsSection(onImported) {
  const band = bandSlot();
  const note = noteSlot();
  const everything = (format, label) => {
    const button = h("button", {
      type: "button", class: "button",
      onclick: () => busy(button, async () => {
        band.clear();
        try {
          await save("export", format, "lmconman-conversations");
        } catch (error) {
          band.show(said(error));
        }
      }),
    }, icon("download"), label);
    return button;
  };
  const chooser = h("input", { type: "file", accept: ".json,application/json", class: "visually-hidden", tabindex: "-1", "aria-hidden": "true" });
  const importing = h("button", { type: "button", class: "button", onclick: () => chooser.click() }, icon("upload"), "Import");
  chooser.addEventListener("change", () => {
    const [file] = chooser.files;
    chooser.value = "";
    if (!file) return;
    busy(importing, async () => {
      band.clear();
      try {
        const { conversation_ids: ids } = await upload("import", file);
        note.show(`Imported ${ids.length} ${ids.length === 1 ? "conversation" : "conversations"}.`);
        await onImported();
      } catch (error) {
        band.show(importRefusal(error instanceof ApiError ? error.key : "unexpected"));
      }
    });
  });
  return section("Your chats",
    h("p", { class: "hint" }, "Export downloads every conversation: as JSON, with every version of every message and its images, which LMconman imports again; or as Markdown, to read. Import adds the conversations of a JSON file LMconman exported to your own, with their times."),
    band.el,
    h("div", { class: "section-actions" }, everything("json", "Export as JSON"), everything("markdown", "Export as Markdown"),
      importing, chooser, note.el));
}
