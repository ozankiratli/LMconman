// Signing up with a password: a username, the password twice, and the rules
// as a checklist. The first account becomes the admin; the database decides.

import { api } from "../api.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import { bandSlot, brand, busy, cardPage, field, passwordChecklist, passwordField } from "../ui.js";

export function signUp(app) {
  const band = bandSlot();
  const username = field("Username", {
    name: "username", autocomplete: "username", required: true, maxlength: "50", autocapitalize: "none",
    spellcheck: "false", oninput: (event) => { event.target.value = event.target.value.toLowerCase(); },
  }, "1 to 50 lowercase letters, digits, - or _.");
  const password = passwordField("Password", "new-password");
  const again = passwordField("Password again", "new-password");
  const rules = passwordChecklist(password.input, app.options.password_rules);
  const submit = h("button", { type: "submit", class: "button button-main" }, icon("user-plus"), h("span", {}, "Create account"));

  const form = h("form", {
    class: "stack",
    onsubmit: async (event) => {
      event.preventDefault();
      band.clear();
      if (!rules.allMet()) return band.show(refusal("password_weak"));
      if (password.input.value !== again.input.value) return band.show(refusal("passwords_differ"));
      await busy(submit, async () => {
        try {
          await api("POST", "auth/sign-up", { username: username.input.value, password: password.input.value });
          app.go("#/chat");
        } catch (error) {
          band.show(refusal(error.key));
        }
      });
    },
  }, username.el, password.el, rules.el, again.el, submit);

  return cardPage(
    h("h1", { class: "card-title" }, brand()),
    h("p", { class: "lead" }, "Create your account."),
    band.el,
    form,
    h("p", { class: "switch" }, h("a", { href: "#/sign-in" }, "I have an account")),
  );
}
