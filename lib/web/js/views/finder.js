// The search over every one of one's chats: a field in the middle of the top
// bar, with what it finds under it as it is typed. Each chat found shows its
// title and day, and up to three of its messages that hold every word, the
// part around the word shown, marked when it is in another version than the
// one the chat shows. ON_PICK(id, message, query) is called with the chat
// picked, and the message, or null for the chat alone. The arrow keys move
// through what is found, Enter in the field picks the first, and Escape
// closes it. On a phone or a narrow window app.css shows it only once open() is
// called, over the whole screen, with Close.

import { ApiError, api } from "../api.js";
import { dayLabel } from "../days.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import { excerpt } from "../search.js";
import { bandSlot } from "../ui.js";

const WAIT_MS = 200;

// The magnifier, drawn by app.css.
export function searchGlyph() {
  return h("span", { class: "search-glyph", "aria-hidden": "true" });
}

function marked(text, query, length) {
  const [before, hit, after] = excerpt(text, query, length);
  return [before, hit ? h("mark", {}, hit) : null, after];
}

export function finder(onPick) {
  const input = h("input", {
    class: "input", type: "search", placeholder: "Search all chats", "aria-label": "Search all chats", autocomplete: "off",
    spellcheck: "false", maxlength: "200", oninput: () => soon(), onfocus: () => { if (input.value.trim()) show(); },
  });
  const count = h("p", { class: "hint", role: "status" });
  const band = bandSlot();
  const results = h("div", { class: "finder-results" });
  const panel = h("div", { class: "finder-panel card", hidden: true }, count, band.el, results);
  const el = h("div", { class: "finder", role: "search" },
    h("div", { class: "finder-bar" }, searchGlyph(), input,
      h("button", { type: "button", class: "button button-icon button-quiet finder-close", "aria-label": "Close", onclick: () => close() },
        icon("x"))),
    panel);

  let timer = 0;
  let ticket = 0;

  function outside(event) {
    if (!el.contains(event.target) && !el.classList.contains("finder-open")) hide();
  }

  function show() {
    panel.hidden = false;
    document.addEventListener("pointerdown", outside, true);
  }

  function hide() {
    panel.hidden = true;
    document.removeEventListener("pointerdown", outside, true);
  }

  // Hides what was found and, on a phone, the field; a search still going is
  // dropped.
  function close() {
    clearTimeout(timer);
    ticket += 1;
    hide();
    el.classList.remove("finder-open");
  }

  function pick(chat, message) {
    const query = input.value;
    close();
    onPick(chat.conversation_id, message, query);
  }

  function drawn(chat, query) {
    const more = chat.total - chat.messages.length;
    return h("section", { class: "finder-chat" },
      h("button", { type: "button", class: "finder-hit finder-title", onclick: () => pick(chat, null) },
        h("strong", {}, marked(chat.title || "Untitled", query, 100)), h("span", { class: "hint" }, dayLabel(new Date(chat.updated_at)))),
      chat.messages.map((message) => h("button", {
        type: "button", class: "finder-hit", onclick: () => pick(chat, message.message_id),
      }, h("span", { class: "finder-who" }, message.role === "user" ? "You" : "Reply",
        message.other ? h("span", { class: "chip" }, "another version") : null),
      h("span", { class: "finder-text" }, marked(message.content, query, 160)))),
      more > 0 ? h("p", { class: "hint finder-more" }, `and ${more} more in this chat`) : null);
  }

  function soon() {
    clearTimeout(timer);
    ticket += 1;
    if (!input.value.trim()) {
      results.replaceChildren();
      count.textContent = "";
      band.clear();
      hide();
      return;
    }
    timer = setTimeout(find, WAIT_MS);
  }

  async function find() {
    const asked = ++ticket;
    const query = input.value;
    let found;
    try {
      found = await api("POST", "search", { query });
    } catch (error) {
      if (asked !== ticket) return;
      results.replaceChildren();
      count.textContent = "";
      band.show(refusal(error instanceof ApiError ? error.key : "unexpected"));
      show();
      return;
    }
    if (asked !== ticket) return;
    band.clear();
    const { chats, more } = found;
    count.textContent = chats.length === 0 ? "Nothing matches."
      : `${more ? "The latest " : ""}${chats.length} ${chats.length === 1 ? "chat" : "chats"}`;
    results.replaceChildren(...chats.map((chat) => drawn(chat, query)));
    results.scrollTop = 0;
    show();
  }

  el.addEventListener("keydown", (event) => {
    const hits = [...results.querySelectorAll(".finder-hit")];
    const at = hits.indexOf(document.activeElement);
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (at !== -1) input.focus();
      close();
    } else if (event.key === "ArrowDown" || (event.key === "ArrowUp" && at !== -1)) {
      event.preventDefault();
      if (event.key === "ArrowUp" && at === 0) input.focus();
      else if (!panel.hidden) hits[Math.min(hits.length - 1, at + (event.key === "ArrowDown" ? 1 : -1))]?.focus();
    } else if (event.key === "Enter" && document.activeElement === input && !panel.hidden && !event.isComposing) {
      event.preventDefault();
      hits[0]?.click();
    }
  });

  return {
    el,
    close,
    open() {
      el.classList.add("finder-open");
      if (input.value.trim()) show();
      input.focus();
      input.select();
    },
  };
}

// Brings the first word of QUERY found in ELEMENT into view, marked where the
// browser can mark a range, or ELEMENT's top when none is found; and moves the
// focus to ELEMENT, outlined until it leaves.
export function reveal(element, query) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const ranges = [];
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.parentElement.closest(".model-name, .message-actions, .reasoning")) continue;
    const text = node.data.toLowerCase();
    for (const word of words) {
      for (let at = text.indexOf(word); at !== -1 && at + word.length <= node.data.length; at = text.indexOf(word, at + word.length)) {
        const range = document.createRange();
        range.setStart(node, at);
        range.setEnd(node, at + word.length);
        ranges.push(range);
      }
    }
  }
  const mark = globalThis.CSS?.highlights && globalThis.Highlight;
  if (mark) CSS.highlights.set("found", new Highlight(...ranges));
  element.classList.add("found");
  element.tabIndex = -1;
  element.focus({ preventScroll: true });
  element.addEventListener("blur", () => {
    element.classList.remove("found");
    if (mark) CSS.highlights.delete("found");
  }, { once: true });
  const scroller = element.closest(".conversation");
  const box = scroller.getBoundingClientRect();
  const first = ranges[0]?.getBoundingClientRect();
  scroller.scrollTop += first ? first.top - box.top - box.height / 3 : element.getBoundingClientRect().top - box.top - 16;
}
