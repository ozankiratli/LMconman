// Signing in: with a username and password, through Nextcloud, or both, as
// the backend has them on; and the way to sign up while that is open.

import { api } from "../api.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import { bandSlot, brand, busy, cardPage, field, passwordField } from "../ui.js";

export function signIn(app) {
  const { options } = app;
  const band = bandSlot();
  const parts = [
    h("h1", { class: "card-title" }, brand()),
    h("p", { class: "lead" }, "Sign in to talk with the models on your network."),
    band.el,
  ];

  if (options.password_login) {
    const username = field("Username", {
      name: "username", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false",
    });
    const password = passwordField("Password", "current-password");
    const submit = h("button", { type: "submit", class: "button button-main" }, icon("login-2"), h("span", {}, "Sign in"));
    parts.push(h("form", {
      class: "stack",
      onsubmit: async (event) => {
        event.preventDefault();
        band.clear();
        await busy(submit, async () => {
          try {
            await api("POST", "auth/sign-in", { username: username.input.value, password: password.input.value });
            app.go("#/chat");
          } catch (error) {
            band.show(refusal(error.key));
            password.input.select();
          }
        });
      },
    }, username.el, password.el, submit));
  }

  if (options.nextcloud_login) {
    if (options.password_login) parts.push(h("p", { class: "or" }, "or"));
    parts.push(h("a", { class: "button", href: "auth/nextcloud" }, icon("nextcloud"), h("span", {}, "Sign in with Nextcloud")));
  }

  if (options.password_login && options.sign_up_open) {
    parts.push(h("p", { class: "switch" }, h("a", { href: "#/sign-up" }, icon("user-plus"), h("span", {}, "Create an account"))));
  }
  return cardPage(...parts);
}
