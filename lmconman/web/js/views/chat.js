// The chat's frame: the sidebar, with the brand and the person signed in; the
// top bar; the conversation; and the composer. On a phone, the sidebar is a
// drawer the top bar opens. With no model to talk to, the conversation says
// how to get one.

import { h, icon } from "../dom.js";
import { brand } from "../ui.js";

export function chat(app, models) {
  const shell = h("div", { class: "shell", dataset: { drawer: "closed" } });
  const setDrawer = (open) => {
    shell.dataset.drawer = open ? "open" : "closed";
    menu.setAttribute("aria-expanded", String(open));
  };
  const menu = h("button", {
    type: "button", class: "button button-icon menu", "aria-label": "Conversations", "aria-expanded": "false",
    "aria-controls": "sidebar", onclick: () => setDrawer(shell.dataset.drawer !== "open"),
  }, icon("menu-2"));

  const sidebar = h("aside", { id: "sidebar", class: "sidebar" },
    h("div", { class: "sidebar-brand" }, brand()),
    h("nav", { class: "sidebar-list", "aria-label": "Conversations" }, h("p", { class: "quiet" }, "No conversations yet.")),
    h("div", { class: "sidebar-foot" },
      h("span", { class: "who", title: app.me.username }, app.me.display_name),
      h("button", { type: "button", class: "button button-icon", "aria-label": "Sign out", onclick: () => app.signOut() },
        icon("logout"))));

  const empty = models.length === 0
    ? h("div", { class: "empty enter" }, icon("plug"), h("h2", {}, "No model to talk to yet"),
      h("p", {}, "Add an LLM connection to start. Only the administrator can add one. If you are seeing this, please contact your administrator."))
    : h("div", { class: "empty enter" }, h("p", {}, "No conversations yet."));

  const main = h("main", { class: "main" },
    h("header", { class: "topbar" }, menu),
    h("section", { class: "conversation", "aria-live": "polite" }, empty),
    h("footer", { class: "composer" },
      h("textarea", { class: "input", rows: "1", placeholder: "Message...", "aria-label": "Message", disabled: true }),
      h("button", { type: "button", class: "button button-main", disabled: true }, "Send")));

  shell.append(sidebar, h("div", { class: "scrim", onclick: () => setDrawer(false) }), main);
  shell.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && shell.dataset.drawer === "open") {
      setDrawer(false);
      menu.focus();
    }
  });
  return shell;
}
