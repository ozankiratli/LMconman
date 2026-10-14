// Choosing one's own password at the first sign-in, after the admin set one
// or reset it.

import { api } from "../api.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import { bandSlot, brand, busy, cardPage, passwordChecklist, passwordField } from "../ui.js";

export function firstPassword(app) {
  const band = bandSlot();
  const password = passwordField("New password", "new-password");
  const again = passwordField("New password again", "new-password");
  const rules = passwordChecklist(password.input, app.options.password_rules);
  const submit = h("button", { type: "submit", class: "button button-main" }, icon("lock"), h("span", {}, "Set my password"));

  const form = h("form", {
    class: "stack",
    onsubmit: async (event) => {
      event.preventDefault();
      band.clear();
      if (!rules.allMet()) return band.show(refusal("password_weak"));
      if (password.input.value !== again.input.value) return band.show(refusal("passwords_differ"));
      await busy(submit, async () => {
        try {
          await api("PUT", "me/password", { new_password: password.input.value });
          app.go("#/chat");
        } catch (error) {
          band.show(refusal(error.key));
        }
      });
    },
  }, password.el, rules.el, again.el, submit);

  return cardPage(
    h("h1", { class: "card-title" }, brand()),
    h("p", { class: "lead" }, `Welcome, ${app.me.display_name}. Your administrator chose your first password; choose your own to go on.`),
    band.el,
    form,
    h("p", { class: "switch" }, h("button", { type: "button", class: "link", onclick: () => app.signOut() },
      icon("logout"), h("span", {}, "Sign out"))),
  );
}
