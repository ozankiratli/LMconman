// The page: who is signed in decides the view, and the address after the #
// picks among the views open to them. Each change of address to another view,
// and each sign-in or sign-out, draws the page again; within the chat, the
// chat follows the address itself.

import { api } from "./api.js";
import { h } from "./dom.js";
import { refusal } from "./messages.js";
import { route } from "./routes.js";
import { applyTheme } from "./theme.js";
import { bandSlot, brand, cardPage, loader } from "./ui.js";
import { chat } from "./views/chat.js";
import { firstPassword } from "./views/first-password.js";
import { nextcloud } from "./views/nextcloud.js";
import { signIn } from "./views/sign-in.js";
import { signUp } from "./views/sign-up.js";

const root = document.getElementById("app");

const app = {
  options: null,
  me: null,
  // Goes to the view at HASH, drawing it again when the address is already there.
  go(hash) {
    if (location.hash === hash) show();
    else location.hash = hash;
  },
  async signOut() {
    try {
      await api("POST", "auth/sign-out");
    } finally {
      app.go("#/sign-in");
    }
  },
  // Draws the view again, from what the backend now holds.
  redraw() {
    current?.leave?.();
    current = null;
    show();
  },
};

// The account signed in, or null when no one is.
async function signedIn() {
  try {
    return await api("GET", "me");
  } catch (error) {
    if (error.status === 401) return null;
    throw error;
  }
}

// The view on the page, { name, el }; the chat's also has onRoute(hash), which
// follows a change of address within it, and leave(), called as it goes.
let current = null;

async function view() {
  app.options = app.options || await api("GET", "auth/options");
  app.me = await signedIn();
  const name = route(location.hash);
  if (name === "nextcloud") {
    if (app.me) applyTheme(app.me.theme);
    return { name, el: nextcloud(app) };
  }
  if (!app.me) {
    const signingUp = name === "sign-up" && app.options.password_login && app.options.sign_up_open;
    return signingUp ? { name: "sign-up", el: signUp(app) } : { name: "sign-in", el: signIn(app) };
  }
  applyTheme(app.me.theme);
  if (app.me.must_change_password) return { name: "first-password", el: firstPassword(app) };
  return chat(app, await api("GET", "models"));
}

async function show() {
  try {
    if (current?.onRoute && route(location.hash) === current.name) {
      await current.onRoute(location.hash);
    } else {
      current?.leave?.();
      current = null;
      current = await view();
      root.replaceChildren(current.el);
    }
  } catch (error) {
    current = null;
    const band = bandSlot();
    band.show(refusal(error.key || "unreachable"));
    root.replaceChildren(cardPage(h("h1", { class: "card-title" }, brand()), band.el,
      h("button", { type: "button", class: "button", onclick: () => show() }, "Try again")));
  }
  document.body.dataset.ready = "true";
}

root.replaceChildren(h("div", { class: "boot" }, loader()));
window.addEventListener("hashchange", show);
show();
