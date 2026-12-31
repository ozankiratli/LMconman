// Profile settings' Files tab: one's own files, newest first, with their
// number and size together, filters, and each file's size, day and use,
// Download and Delete; and Delete selected, for the files ticked. Deleting
// asks first, and says how many are used in messages.

import { ApiError, api } from "../api.js";
import { dayLabel } from "../days.js";
import { h, icon, replace } from "../dom.js";
import { FILTERS, kindName, loss, total, use } from "../filelist.js";
import { size } from "../media.js";
import { refusal } from "../messages.js";
import { bandSlot, busy, confirmDialog, noteSlot, section } from "../ui.js";

const ICONS = { image: "photo", audio: "file-music", transcript: "wave-sine" };

// An image small, opening whole in a new tab, or its kind's icon when it
// cannot be read; for another file, its kind's icon.
function preview(file) {
  const mark = () => h("span", { class: "file-preview" }, icon(ICONS[file.kind] || "photo"));
  if (file.kind !== "image") return mark();
  const address = `api/files/${file.file_id}`;
  const link = h("a", { class: "file-preview", href: address, target: "_blank", rel: "noopener", title: file.name, "aria-label": `Open ${file.name}` },
    h("img", { src: address, alt: "", loading: "lazy", onerror: () => link.replaceWith(mark()) }));
  return link;
}

export async function filesTab() {
  let files = await api("GET", "files");
  let filter = FILTERS[0];
  const ticked = new Set();
  const band = bandSlot();
  const note = noteSlot();
  const summary = h("p", { class: "hint files-total" });
  const list = h("ul", { class: "files" });

  const shown = () => files.filter(filter.keeps);

  // Deletes CHOSEN one after another, stopping at the first refusal, and
  // draws the files as they then are.
  const remove = async (chosen) => {
    const confirmed = await confirmDialog({
      title: chosen.length === 1 ? "Delete this file?" : `Delete ${chosen.length} files?`, icon: "trash", action: "Delete",
      lines: [chosen.length === 1 ? h("strong", {}, chosen[0].name) : total(chosen), loss(chosen)],
    });
    if (!confirmed) return;
    band.clear();
    let deleted = 0;
    let left = 0;
    let trouble = null;
    try {
      for (const file of chosen) {
        const { removed } = await api("DELETE", `files/${file.file_id}`);
        deleted += 1;
        if (!removed) left += 1;
      }
    } catch (error) {
      trouble = refusal(error instanceof ApiError ? error.key : "unexpected");
    }
    try {
      files = await api("GET", "files");
    } catch (error) {
      trouble = refusal(error instanceof ApiError ? error.key : "unexpected");
    }
    ticked.clear();
    draw();
    if (deleted > 0) note.show(`Deleted ${deleted} ${deleted === 1 ? "file" : "files"}.`);
    if (trouble) band.show(trouble);
    else if (left > 0) band.show(`${left} of the deleted files could not be removed from the server's disk. The server's log says why.`);
  };

  const every = h("input", {
    type: "checkbox",
    onchange: () => {
      ticked.clear();
      if (every.checked) for (const file of shown()) ticked.add(file.file_id);
      draw();
    },
  });
  const removeTicked = h("button", {
    type: "button", class: "button button-danger",
    onclick: () => busy(removeTicked, () => remove(shown().filter((file) => ticked.has(file.file_id)))).then(mark),
  }, icon("trash"), "Delete selected");
  const bar = h("div", { class: "files-bar" }, h("label", { class: "choice" }, every, "Select all"), removeTicked);

  // Sets what follows the ticks: Select all, and Delete selected.
  function mark() {
    const count = shown().length;
    every.checked = count > 0 && ticked.size === count;
    every.indeterminate = ticked.size > 0 && ticked.size < count;
    removeTicked.disabled = ticked.size === 0;
  }

  function row(file) {
    const tick = h("input", {
      type: "checkbox", checked: ticked.has(file.file_id), "aria-label": `Select ${file.name}`,
      onchange: () => {
        if (tick.checked) ticked.add(file.file_id);
        else ticked.delete(file.file_id);
        mark();
      },
    });
    return h("li", { class: "file" }, h("label", { class: "file-tick choice" }, tick), preview(file),
      h("div", { class: "file-about" }, h("span", { class: "file-name" }, file.name),
        h("span", { class: "file-facts" }, [kindName(file), size(file.size), dayLabel(new Date(file.created_at)), use(file)]
          .filter(Boolean).map((fact) => h("span", {}, fact)))),
      h("div", { class: "file-actions" },
        h("a", { class: "button button-small", href: `api/files/${file.file_id}`, download: file.name, "aria-label": `Download ${file.name}` },
          icon("download"), "Download"),
        h("button", { type: "button", class: "button button-small", "aria-label": `Delete ${file.name}`, onclick: () => remove([file]) },
          icon("trash"), "Delete")));
  }

  const filters = h("div", { class: "files-filters", role: "group", "aria-label": "Show" }, FILTERS.map((each) => h("button", {
    type: "button", class: "button button-small", dataset: { filter: each.key },
    onclick: () => {
      filter = each;
      ticked.clear();
      draw();
    },
  }, each.label)));

  function draw() {
    const now = shown();
    summary.textContent = filter.key === "all" ? total(files) : `${total(now)}, of ${total(files)}`;
    for (const button of filters.children) button.setAttribute("aria-pressed", String(button.dataset.filter === filter.key));
    bar.hidden = now.length === 0;
    replace(list, now.length ? now.map(row) : h("li", { class: "quiet" }, files.length ? filter.none : FILTERS[0].none));
    mark();
  }

  draw();
  return section("Your files",
    h("p", { class: "hint" }, "The images in your chats, and what you transcribed with its transcripts."),
    summary, filters, band.el, bar, list, note.el);
}
