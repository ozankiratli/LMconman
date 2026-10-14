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

// A password field, with a button that shows or hides what is typed.
export function passwordField(label, autocomplete) {
  const id = `field-${++fields}`;
  const input = h("input", {
    id, class: "input", type: "password", autocomplete, required: true, spellcheck: "false",
    autocapitalize: "none",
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
