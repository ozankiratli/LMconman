// Exporting and importing conversations: a dialog that downloads one
// conversation, or one reply with the message it answers, as JSON or as
// Markdown; dialogs that list a conversation's messages, or one's
// conversations, to search and choose from, and download those ticked the same
// way; and profile settings' Your chats, which downloads every conversation,
// or those chosen, and imports a JSON file LMconman exported, adding its
// conversations to one's own.

import { ApiError, api, download, upload } from "../api.js";
import { dayLabel } from "../days.js";
import { h, icon, replace } from "../dom.js";
import { importRefusal, refusal } from "../messages.js";
import { exchanges, excerpt, matches } from "../search.js";
import { bandSlot, busy, dialog, field, noteSlot, saveFile, section } from "../ui.js";

const FORMATS = [
  { value: "json", extension: "json", label: "JSON", hint: "Every version of every message, with its images. LMconman imports it again." },
  { value: "markdown", extension: "md", label: "Markdown", hint: "The messages as they are shown, to read. Images are named, not included." },
];

// Downloads the export at api/PATH in FORMAT, saved under the name its answer
// gives, else NAME and the format's extension.
async function save(path, format, name) {
  const { extension } = FORMATS.find((each) => each.value === format);
  const { blob, name: given } = await download(`${path}${path.includes("?") ? "&" : "?"}format=${format}`, `${name}.${extension}`);
  saveFile(blob, given);
}

const said = (error) => refusal(error instanceof ApiError ? error.key : "unexpected");

let dialogs = 0;

// Asks in which format to export, and downloads it: TITLE heads the dialog,
// LINES say what the export holds, PATH() is its address under api/, and NAME
// the file's name when the answer gives none. CHOICES, when given, are the
// dialog's content before the formats, and BIND is handed its Download button.
// MORE are buttons, each { label, icon, press }, that close the dialog and open
// another in its place; JSON is the JSON format's hint. True once it is downloaded.
export async function exportDialog({ title, lines = [], path, name, choices: before = null, bind = () => {}, more = [], focus, json = FORMATS[0].hint }) {
  const group = `export-${++dialogs}`;
  const band = bandSlot();
  const choices = h("div", { class: "choices", role: "radiogroup", "aria-label": "Format" },
    FORMATS.map((format, n) => h("label", { class: "choice choice-hinted" },
      h("input", { type: "radio", name: group, value: format.value, checked: n === 0 }),
      h("span", { class: "choice-text" }, h("strong", {}, format.label), h("span", { class: "hint" }, format.value === "json" ? json : format.hint)))));
  let button = null;
  let next = null;
  const others = more.map((each) => h("button", {
    type: "button", class: "button",
    onclick: (event) => {
      next = each.press;
      event.currentTarget.closest("dialog").close();
    },
  }, icon(each.icon), each.label));
  const downloaded = Boolean(await dialog({
    title, icon: "download", focus,
    content: [...lines.map((line) => h("p", {}, line)), others.length ? h("div", { class: "section-actions" }, others) : null,
      before, choices, band.el],
    actions: [{
      label: "Download", kind: "main",
      bind: (made) => {
        button = made;
        bind(made);
      },
      press: () => busy(button, async () => {
        band.clear();
        try {
          await save(path(), choices.querySelector("input:checked").value, name);
          return true;
        } catch (error) {
          if (error instanceof ApiError && error.key === "session_invalid") return null;
          band.show(said(error));
          return undefined;
        }
      }),
    }],
  }));
  return next ? next() : downloaded;
}

// The export dialog of a list to search and tick: ROWS are each { key, texts,
// aside }, TEXTS the texts searched, the first shown strong, and ASIDE a word
// beside it; TICKED is the set of keys ticked, which stay ticked while the
// search hides their rows; NOUN is what a row is, in the plural; and PATH(keys)
// the address under api/ of an export of those ticked, in the rows' order.
async function choosing({ title, noun, rows, ticked, path, name, json }) {
  let button = null;
  const search = field(`Search the ${noun}`, { type: "search", autocomplete: "off", spellcheck: "false" });
  const count = h("p", { class: "hint", role: "status" });
  const none = h("p", { class: "quiet" }, rows.length ? "Nothing matches." : `There are no ${noun} yet.`);
  const items = rows.map((row) => {
    const tick = h("input", {
      type: "checkbox",
      onchange: () => {
        if (tick.checked) ticked.add(row.key);
        else ticked.delete(row.key);
        mark();
      },
    });
    const about = h("span", { class: "choice-text" });
    return { row, tick, about, el: h("li", {}, h("label", { class: "choice choice-hinted" }, tick, about)) };
  });
  const shown = () => items.filter(({ el }) => !el.hidden);
  const every = h("input", {
    type: "checkbox",
    onchange: () => {
      for (const { row } of shown()) {
        if (every.checked) ticked.add(row.key);
        else ticked.delete(row.key);
      }
      mark();
    },
  });

  // Sets what follows the ticks: each row's, Select all's for the rows shown,
  // the count and Download.
  function mark() {
    for (const { row, tick } of items) tick.checked = ticked.has(row.key);
    const now = shown();
    const on = now.filter(({ tick }) => tick.checked).length;
    every.checked = now.length > 0 && on === now.length;
    every.indeterminate = on > 0 && on < now.length;
    every.disabled = now.length === 0;
    count.textContent = `${ticked.size} of ${rows.length} chosen`;
    if (button) button.disabled = ticked.size === 0;
  }

  function find() {
    const query = search.input.value;
    for (const { row, about, el } of items) {
      el.hidden = !matches(row.texts.join("\n"), query);
      if (el.hidden) continue;
      replace(about, row.texts.map((text, n) => {
        const [start, hit, rest] = excerpt(text, query);
        const line = [start, hit ? h("mark", {}, hit) : null, rest];
        if (n > 0) return h("span", { class: "hint" }, line);
        return h("span", { class: "pick-head" }, h("strong", {}, line), row.aside ? h("span", { class: "hint" }, row.aside) : null);
      }));
    }
    none.hidden = shown().length > 0;
    mark();
  }
  search.input.addEventListener("input", find);
  find();
  return exportDialog({
    title, name, json, focus: search.input,
    path: () => path(rows.filter((row) => ticked.has(row.key)).map((row) => row.key)),
    choices: h("div", { class: "pick" }, search.el,
      h("div", { class: "pick-bar" }, h("label", { class: "choice" }, every, "Select all"), count),
      h("ul", { class: "pick-list", "aria-label": title }, items.map(({ el }) => el)), none),
    bind: (made) => {
      button = made;
      mark();
    },
  });
}

const query = (name, ids) => ids.map((id) => `${name}=${id}`).join("&");

// Asks which messages of the conversation ID to export, each question ticked
// with its reply, and downloads them; the one holding the message TICKED is
// ticked to begin with.
export async function chooseMessages(id, ticked = null) {
  let pairs;
  try {
    pairs = exchanges(await api("GET", `conversations/${id}/messages`));
  } catch (error) {
    await trouble("Choose messages", error);
    return false;
  }
  const shownAs = (message) => message.content.trim() || (message.files || []).map((file) => file.name).join(", ")
    || (message.role === "user" ? "Image deleted" : "No text");
  const rows = pairs.map((pair, n) => ({
    key: n, texts: [shownAs(pair.question), pair.reply ? shownAs(pair.reply) : "No reply"],
  }));
  const start = pairs.findIndex((pair) => pair.ids.includes(ticked));
  return choosing({
    title: "Choose messages", noun: "messages", rows, ticked: new Set(start === -1 ? [] : [start]), name: "messages",
    json: "The versions shown, with their images. LMconman imports it again, as one conversation.",
    path: (keys) => `conversations/${id}/export?${query("message", keys.flatMap((n) => pairs[n].ids))}`,
  });
}

// Asks which of one's conversations to export, the one TICKED ticked to begin
// with, and downloads them.
export async function chooseChats(ticked = null) {
  let conversations;
  try {
    conversations = await api("GET", "conversations");
  } catch (error) {
    await trouble("Choose chats", error);
    return false;
  }
  return choosing({
    title: "Choose chats", noun: "chats", ticked: new Set(ticked === null ? [] : [ticked]), name: "lmconman-conversations",
    rows: conversations.map((each) => ({
      key: each.conversation_id, texts: [each.title || "Untitled"], aside: dayLabel(new Date(each.updated_at)),
    })),
    path: (ids) => `export?${query("conversation", ids)}`,
  });
}

// Says in a dialog titled TITLE why its list could not be read.
async function trouble(title, error) {
  if (error instanceof ApiError && error.key === "session_invalid") return;
  await dialog({
    title, icon: "download", cancel: "Close", actions: [],
    content: h("p", { class: "band" }, icon("alert-triangle"), h("span", {}, said(error))),
  });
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
    h("p", { class: "hint" }, "Export downloads every conversation, or with Choose chats those you pick: as JSON, with every version of every message and its images, which LMconman imports again; or as Markdown, to read. Import adds the conversations of a JSON file LMconman exported to your own, with their times."),
    band.el,
    h("div", { class: "section-actions" }, everything("json", "Export as JSON"), everything("markdown", "Export as Markdown"),
      h("button", { type: "button", class: "button", onclick: () => chooseChats() }, icon("check"), "Choose chats"), importing, chooser, note.el));
}
