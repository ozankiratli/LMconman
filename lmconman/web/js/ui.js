// Pieces the screens share.

import { h, icon } from "./dom.js";
import { RULES, checklist, ruleLabels } from "./password.js";

let fields = 0;

// The brand: the name in three tones, in the title's font.
export function brand() {
  return h("span", { class: "brand" },
    h("span", { class: "brand-lm" }, "LM"),
    h("span", { class: "brand-con" }, "con"),
    h("span", { class: "brand-man" }, "man"));
}

// A place for one band, a refusal or an error, which each show replaces.
export function bandSlot() {
  const slot = h("div", { class: "band-slot" });
  return {
    el: slot,
    show(message) {
      slot.replaceChildren(h("p", { class: "band", role: "alert" }, icon("alert-triangle"), h("span", {}, message)));
    },
    clear() {
      slot.replaceChildren();
    },
  };
}

// A labeled input, with a HINT under it when given.
export function field(label, attributes, hint) {
  const id = `field-${++fields}`;
  const hintId = hint ? `${id}-hint` : null;
  const input = h("input", { id, class: "input", "aria-describedby": hintId, ...attributes });
  return {
    el: h("div", { class: "field" }, h("label", { for: id }, label), input,
      hint ? h("p", { id: hintId, class: "hint" }, hint) : null),
    input,
  };
}

// A password field, with a button that shows or hides what is typed. Spaces,
// and any other whitespace, are taken out as they are typed or pasted.
export function passwordField(label, autocomplete) {
  const id = `field-${++fields}`;
  const input = h("input", {
    id, class: "input", type: "password", autocomplete, required: true, spellcheck: "false",
    autocapitalize: "none",
  });
  input.addEventListener("input", () => {
    if (!/\s/u.test(input.value)) return;
    const caret = input.value.slice(0, input.selectionStart ?? input.value.length).replace(/\s/gu, "").length;
    input.value = input.value.replace(/\s/gu, "");
    input.setSelectionRange(caret, caret);
  });
  const toggle = h("button", {
    type: "button", class: "button button-icon", "aria-label": "Show password", "aria-pressed": "false",
    onclick: () => {
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      toggle.setAttribute("aria-pressed", String(!showing));
      toggle.setAttribute("aria-label", showing ? "Show password" : "Hide password");
      toggle.replaceChildren(icon(showing ? "eye" : "eye-off"));
    },
  }, icon("eye"));
  return { el: h("div", { class: "field" }, h("label", { for: id }, label), h("div", { class: "input-row" }, input, toggle)), input };
}

// The password rules as a checklist, each ticked off as INPUT meets it.
export function passwordChecklist(input, thresholds) {
  const labels = ruleLabels(thresholds);
  const items = {};
  for (const rule of RULES) items[rule] = h("li", { class: "rule" });
  const list = h("ul", { class: "checklist", "aria-label": "Password rules" }, ...Object.values(items));
  const update = () => {
    const met = checklist(input.value, thresholds);
    for (const rule of RULES) {
      items[rule].classList.toggle("met", met[rule]);
      items[rule].replaceChildren(icon(met[rule] ? "circle-check" : "circle-x", met[rule] ? "Met:" : "Not met:"),
        h("span", {}, labels[rule]));
    }
    return met;
  };
  input.addEventListener("input", update);
  update();
  return { el: list, allMet: () => Object.values(update()).every(Boolean) };
}

// Runs ACTION with BUTTON disabled and marked busy, so that it is not pressed
// twice.
export async function busy(button, action) {
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    return await action();
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

// A page that is one card, centered, with the line about where LMconman runs.
export function cardPage(...children) {
  return h("main", { class: "card-page" },
    h("section", { class: "card enter" }, ...children),
    h("p", { class: "footnote enter" }, "LMconman is for a local network or a VPN, and nothing else."));
}

// The loader: a spark going from the LM dot to the con dot and back.
export function loader(label = "Loading") {
  return h("div", { class: "loader", role: "status", "aria-label": label },
    h("span", { class: "lm" }), h("span", { class: "con" }), h("span", { class: "spark" }));
}

// A line being written: three words growing behind a caret, holding a
// reply's place until its first word.
export function writing(label = "Writing") {
  return h("div", { class: "writing", role: "status", "aria-label": label },
    h("span", { class: "word" }), h("span", { class: "word" }), h("span", { class: "word" }), h("span", { class: "caret" }));
}

// Copies TEXT; true when it was copied. A page served over plain HTTP has no
// clipboard API, and copies through a selected text area instead.
export async function copyText(text) {
  try {
    if (window.isSecureContext && navigator.clipboard) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Falls through to the text area.
  }
  const area = h("textarea", { class: "offscreen", readonly: true, "aria-hidden": "true" });
  area.value = text;
  document.body.append(area);
  area.select();
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  }
  area.remove();
  return copied;
}

// A button that copies what TEXT() gives, and shows for a moment whether it
// did: an icon alone, named LABEL, or with the word Copy beside it when WORDED.
export function copyButton(text, label = "Copy", worded = false) {
  const face = (name, word) => (worded ? [icon(name), word] : [icon(name)]);
  const button = h("button", {
    type: "button", class: worded ? "button" : "button button-icon button-quiet", "aria-label": label, title: label,
    onclick: async () => {
      const copied = await copyText(text());
      button.replaceChildren(...face(copied ? "check" : "x", copied ? "Copied" : "Not copied"));
      button.setAttribute("aria-label", copied ? "Copied" : "Could not copy");
      setTimeout(() => {
        button.replaceChildren(...face("copy", "Copy"));
        button.setAttribute("aria-label", label);
      }, 1500);
    },
  }, ...face("copy", "Copy"));
  return button;
}

// Hands BLOB to the browser to save as NAME.
export function saveFile(blob, name) {
  const address = URL.createObjectURL(blob);
  const link = h("a", { href: address, download: name, hidden: true });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(address), 60000);
}

let dialogs = 0;

// A dialog over the dimmed page, in the form every dialog shares: its title
// beside ICON, a close button, CONTENT, and ACTIONS as buttons at the foot,
// after Cancel, or CANCEL's own word. Each action is { label, kind: "main" or
// "danger", press, bind }, where press() gives the dialog's result, or
// undefined to keep it open, and bind(button), when given, is handed the
// action's button to enable it as the content changes. Resolves to that
// result, or null when the dialog is cancelled or closed. The element FOCUS
// takes the focus, or else the cancel button.
// With LIGHT, a press outside the dialog cancels it. With FROM, an element, the
// dialog grows out of that element's middle.
export function dialog({ title, icon: iconName, content, actions, focus, cancel: cancelWord = "Cancel", light = false, from = null }) {
  return new Promise((resolve) => {
    const id = `dialog-${++dialogs}`;
    let result = null;
    const box = h("dialog", { class: "dialog card", "aria-labelledby": id });
    const close = (value) => {
      result = value;
      box.close();
    };
    const cancel = h("button", { type: "button", class: "button", onclick: () => close(null) }, cancelWord);
    const buttons = actions.map((action) => {
      const button = h("button", {
        type: "button", class: `button button-${action.kind}`,
        onclick: async () => {
          const value = await action.press();
          if (value !== undefined) close(value);
        },
      }, action.label);
      action.bind?.(button);
      return button;
    });
    box.append(
      h("header", { class: "dialog-head" }, icon(iconName), h("h2", { id }, title),
        h("button", { type: "button", class: "button button-icon button-quiet", "aria-label": "Close", onclick: () => close(null) },
          icon("x"))),
      h("div", { class: "dialog-body" }, content),
      h("footer", { class: "dialog-foot" }, cancel, buttons));
    box.addEventListener("close", () => {
      box.remove();
      resolve(result);
    });
    if (light) {
      const outside = (event) => {
        const edge = box.getBoundingClientRect();
        return event.clientX < edge.left || event.clientX > edge.right || event.clientY < edge.top || event.clientY > edge.bottom;
      };
      // Text selected in the dialog and let go outside it ends in a click there
      // too: a press counts by where it began as well.
      let began = false;
      box.addEventListener("pointerdown", (event) => { began = outside(event); });
      box.addEventListener("click", (event) => { if (began && event.target === box && outside(event)) close(null); });
    }
    document.body.append(box);
    const start = from?.getBoundingClientRect();
    box.showModal();
    if (start) {
      box.classList.add("dialog-grows");
      box.style.setProperty("--from-x", `${start.left + start.width / 2 - box.offsetLeft}px`);
      box.style.setProperty("--from-y", `${start.top + start.height / 2 - box.offsetTop}px`);
    }
    (focus || cancel).focus();
  });
}

// Asks before an action that cannot be undone: LINES say what it touches, and
// a band says it cannot be undone. True when the person confirms with ACTION.
export async function confirmDialog({ title, icon: iconName, lines, action }) {
  const content = [...lines.filter(Boolean).map((line) => h("p", {}, line)),
    h("p", { class: "band" }, icon("alert-triangle"), h("span", {}, "This cannot be undone."))];
  return Boolean(await dialog({ title, icon: iconName, content, actions: [{ label: action, kind: "danger", press: () => true }] }));
}

// A switch: a checkbox drawn as one, with LABEL and a HINT under it.
export function switchField(label, checked, hint) {
  const id = `field-${++fields}`;
  const input = h("input", { id, type: "checkbox", role: "switch", class: "switch-input", checked, "aria-describedby": hint ? `${id}-hint` : null });
  return {
    el: h("div", { class: "switch-field" },
      h("label", { for: id, class: "switch-label" }, input, h("span", { class: "switch-track", "aria-hidden": "true" }), h("span", {}, label)),
      hint ? h("p", { id: `${id}-hint`, class: "hint" }, hint) : null),
    input,
  };
}

// A section of a settings page: a card with its TITLE.
export function section(title, ...children) {
  return h("section", { class: "card settings-section" }, h("h2", {}, title), ...children);
}

// A line that says what an action did, for a moment and for screen readers.
export function noteSlot() {
  const note = h("p", { class: "note", role: "status" });
  let timer = 0;
  return {
    el: note,
    show(text) {
      note.textContent = text;
      clearTimeout(timer);
      timer = setTimeout(() => {
        note.textContent = "";
      }, 4000);
    },
  };
}
