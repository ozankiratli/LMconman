// The model picker in the top bar: a button showing the model and its
// connection, opening a list of MODELS grouped by connection, one's own marked,
// the chosen one checked, with a green tick in a square before each its server
// says is loaded, an image after each that reads images, and, when SPEECH is
// true, a line saying speech models are under Transcribe. LOADED gives, each time the
// list opens, the ids of the models loaded, as a promise of a Set; their ticks
// show once it is kept. ON_CHOOSE is given the model picked. The arrow keys
// move through the list, Escape closes it. A heading and Close sit above the
// list, shown by app.css only on a phone, where the list covers the screen.

import { connectionLabel } from "../describe.js";
import { h, icon } from "../dom.js";

export function modelPicker(models, onChoose, speech = false, loaded = async () => new Set()) {
  const name = h("span", { class: "picker-name" });
  const where = h("span", { class: "picker-where" });
  const button = h("button", {
    type: "button", class: "button picker-button", "aria-haspopup": "menu", "aria-expanded": "false",
    onclick: () => (panel.hidden ? open() : close(true)),
  }, h("span", { class: "picker-label" }, name, where), icon("chevron-down"));
  const menu = h("div", { class: "picker-menu", role: "menu", "aria-label": "Models" });
  const panel = h("div", { class: "picker-panel card", hidden: true },
    h("div", { class: "picker-head" },
      h("h2", { class: "picker-title" }, "Choose a model"),
      h("button", { type: "button", class: "button button-icon button-quiet", "aria-label": "Close", onclick: () => close(true) },
        icon("x"))),
    menu);
  const el = h("div", { class: "picker" }, button, panel);
  let chosen = null;

  const options = () => [...menu.querySelectorAll(".picker-option")];

  function draw() {
    const groups = new Map();
    for (const model of models) {
      if (!groups.has(model.connection_id)) groups.set(model.connection_id, []);
      groups.get(model.connection_id).push(model);
    }
    menu.replaceChildren(...[...groups.values()].map((list) => h("div", {
      class: "picker-group", role: "group", "aria-label": connectionLabel(list[0]),
    },
    h("p", { class: "picker-connection" }, connectionLabel(list[0])),
    list.map((model) => h("button", {
      type: "button", class: "picker-option", role: "menuitemradio", "aria-checked": String(model.model_id === chosen),
      dataset: { modelId: String(model.model_id) },
      onclick: () => {
        close(true);
        onChoose(model);
      },
    }, h("span", { class: "picker-slot" },
      h("span", { class: "picker-loaded", title: "Loaded", hidden: true }, icon("check", "Loaded"))),
    h("span", { class: "picker-option-name" }, model.name),
    model.images ? h("span", { class: "picker-images", title: "Reads images" }, icon("photo", "Reads images")) : null)))));
    if (speech) {
      menu.append(h("p", { class: "picker-foot" }, "Speech models are under ",
        h("a", { href: "#/transcribe", onclick: () => close(false) }, "Transcribe"), "."));
    }
  }

  function outside(event) {
    if (!el.contains(event.target)) close(false);
  }

  // Asks which models are loaded, and ticks them, while the list opened by
  // the same asking is still open.
  let asking = 0;
  async function tickLoaded() {
    const asked = ++asking;
    let ids;
    try {
      ids = await loaded();
    } catch {
      return;
    }
    if (asked !== asking || panel.hidden) return;
    for (const option of options()) {
      option.querySelector(".picker-loaded").hidden = !ids.has(Number(option.dataset.modelId));
    }
  }

  function open() {
    draw();
    panel.hidden = false;
    button.setAttribute("aria-expanded", "true");
    (options().find((option) => option.getAttribute("aria-checked") === "true") || options()[0])?.focus();
    document.addEventListener("pointerdown", outside, true);
    tickLoaded();
  }

  function close(returnFocus) {
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", outside, true);
    if (returnFocus) button.focus();
  }

  panel.addEventListener("keydown", (event) => {
    const list = options();
    const at = list.indexOf(document.activeElement);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      list[(at + step + list.length) % list.length]?.focus();
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      (event.key === "Home" ? list[0] : list[list.length - 1])?.focus();
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close(true);
    } else if (event.key === "Tab") {
      close(false);
    }
  });

  return {
    el,
    // Shows MODEL as chosen; with none, the NAME of a model no longer listed,
    // or a prompt to choose one.
    show(model, missingName) {
      chosen = model ? model.model_id : null;
      name.textContent = model ? model.name : missingName || "Choose a model";
      where.textContent = model ? connectionLabel(model) : missingName ? "not available" : "";
      button.classList.toggle("picker-missing", !model);
    },
    disable(off) {
      button.disabled = off;
      if (off) close(false);
    },
  };
}
