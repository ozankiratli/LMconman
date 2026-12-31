// Back from Nextcloud, at #/nextcloud: what the trip there and back came to. A
// failure on the way back is in the address, after failed=. Otherwise the
// backend holds who Nextcloud verified, and what for: to sign in, which signs
// that person in, or asks a new one for a username while sign-up is open; or
// to connect the account signed in, which connects it and opens profile
// settings.

import { api } from "../api.js";
import { h, icon, replace } from "../dom.js";
import { refusal } from "../messages.js";
import { failedOf } from "../routes.js";
import { bandSlot, brand, busy, cardPage, field, loader } from "../ui.js";

// The failures that going to Nextcloud again can mend.
const RETRY = ["nextcloud_state", "nextcloud_expired", "nextcloud_denied", "nextcloud_failed", "unreachable"];

export function nextcloud(app) {
  const band = bandSlot();
  const body = h("div", { class: "stack" }, loader("Signing in with Nextcloud"));
  const page = cardPage(h("h1", { class: "card-title" }, brand()), band.el, body);
  const back = () => (app.me
    ? h("p", { class: "switch" }, h("a", { href: "#/profile" }, "Back to profile settings"))
    : h("p", { class: "switch" }, h("a", { href: "#/sign-in" }, "Back to signing in")));

  // Says why with KEY's words, and offers going to Nextcloud again when that
  // can mend it, and the way back.
  const stop = (key) => {
    band.show(refusal(key));
    replace(body,
      RETRY.includes(key)
        ? h("a", { class: "button", href: app.me ? "auth/nextcloud?link=1" : "auth/nextcloud" },
          icon("nextcloud"), h("span", {}, "Try again"))
        : null,
      back());
  };

  const chooseUsername = (subject) => {
    const username = field("Username", {
      name: "username", autocomplete: "username", required: true, maxlength: "50", autocapitalize: "none",
      spellcheck: "false", oninput: (event) => { event.target.value = event.target.value.toLowerCase(); },
    }, "1 to 50 lowercase letters, digits, - or _.");
    const submit = h("button", { type: "submit", class: "button button-main" }, icon("user-plus"), h("span", {}, "Create account"));
    const form = h("form", {
      class: "stack",
      onsubmit: async (event) => {
        event.preventDefault();
        band.clear();
        await busy(submit, async () => {
          try {
            await api("POST", "auth/nextcloud/sign-up", { username: username.input.value });
            app.go("#/chat");
          } catch (error) {
            if (RETRY.includes(error.key)) stop(error.key);
            else band.show(refusal(error.key));
          }
        });
      },
    }, username.el, submit);
    body.replaceChildren(
      h("p", { class: "lead" }, "You signed in to Nextcloud as ", h("strong", {}, subject),
        ". Choose a username to create your account here."),
      form,
      h("p", { class: "hint" }, "The account signs in with Nextcloud. You can add a password in profile settings."),
      back());
    username.input.focus();
  };

  (async () => {
    const failed = failedOf(location.hash);
    if (failed) return stop(failed);
    let verified;
    try {
      verified = await api("GET", "auth/nextcloud/verified");
    } catch (error) {
      return stop(error.key);
    }
    if (verified.intent === "link") {
      try {
        await api("POST", "me/nextcloud");
        return app.go("#/profile");
      } catch (error) {
        return stop(error.key);
      }
    }
    try {
      await api("POST", "auth/nextcloud/sign-in");
      return app.go("#/chat");
    } catch (error) {
      if (error.key !== "no_account") return stop(error.key);
      return app.options.sign_up_open ? chooseUsername(verified.subject) : stop("nextcloud_no_account");
    }
  })();
  return page;
}
