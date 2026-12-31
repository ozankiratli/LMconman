// Profile settings, in four tabs, Account, Appearance, Connections and Files,
// at #/profile/account, #/profile/appearance, #/profile/connections and
// #/profile/files, the one shown drawn pressed.
// Account holds one's own account, with its username, display name, role and
// ways in, Nextcloud among them, and giving up admin; the password, with the
// checklist; exporting and importing one's chats; signing out here or
// everywhere else; and deleting the account, which its username typed again
// enables. Appearance holds the text size and the custom theme, Connections one's own, and Files one's files. APP holds the account signed in;
// ON_CHANGE is given the account as the backend gives it after a change,
// ON_MODELS_CHANGE is called after a change that may change one's models, and
// ON_CONVERSATIONS_CHANGE after an import.

import { api } from "../api.js";
import { waysIn } from "../describe.js";
import { h, icon, replace } from "../dom.js";
import { refusal } from "../messages.js";
import { bandSlot, busy, dialog, field, noteSlot, passwordChecklist, passwordField, section } from "../ui.js";
import { appearanceTab } from "./appearance.js";
import { connectionsTab } from "./connections.js";
import { chatsSection } from "./exports.js";
import { filesTab } from "./files.js";

function actions(...children) {
  return h("div", { class: "section-actions" }, ...children);
}

// A username as the database takes it, lowercased as it is typed.
function lowercased(input) {
  input.addEventListener("input", () => {
    const at = input.selectionStart;
    input.value = input.value.toLowerCase();
    input.setSelectionRange(at, at);
  });
}

// Account: the username and the display name, saved together; the role and
// the ways in, with the Nextcloud user the account is connected to while
// Nextcloud sign-in is on or the account is connected, and Connect to
// Nextcloud, which goes to Nextcloud and back, or Disconnect from Nextcloud;
// and, for an admin, Give up admin.
function account(app, onChange) {
  const band = bandSlot();
  const note = noteSlot();
  const username = field("Username", { autocomplete: "username", spellcheck: "false", autocapitalize: "none", maxlength: "50" },
    "Lowercase letters, digits, - and _.");
  username.input.value = app.me.username;
  lowercased(username.input);
  const display = field("Display name", { autocomplete: "name", maxlength: "100" });
  display.input.value = app.me.display_name;
  const save = h("button", {
    type: "button", class: "button button-main card-corner",
    onclick: () => busy(save, async () => {
      band.clear();
      try {
        let me = app.me;
        if (username.input.value !== me.username) me = await api("PUT", "me/username", { username: username.input.value });
        if (display.input.value !== me.display_name) me = await api("PUT", "me/display-name", { display_name: display.input.value });
        onChange(me);
        note.show("Saved.");
      } catch (error) {
        band.show(refusal(error.key));
      }
    }),
  }, "Save");
  const disconnect = h("button", {
    type: "button", class: "button",
    onclick: () => busy(disconnect, async () => {
      band.clear();
      try {
        onChange(await api("DELETE", "me/nextcloud"));
        draw();
        note.show("Disconnected from Nextcloud.");
      } catch (error) {
        band.show(refusal(error.key));
      }
    }),
  }, icon("nextcloud"), h("span", {}, "Disconnect from Nextcloud"));
  const giveUp = async () => {
    band.clear();
    let accounts;
    try {
      accounts = await api("GET", "admin/accounts");
    } catch (error) {
      band.show(refusal(error.key));
      return;
    }
    if (accounts.filter((each) => each.role === "admin").length <= 1) {
      await dialog({
        title: "Give up admin", icon: "users", cancel: "Close", actions: [],
        content: h("p", { class: "band" }, icon("alert-triangle"), h("span", {}, refusal("last_admin"))),
      });
      return;
    }
    const sure = await dialog({
      title: "Give up admin?", icon: "users",
      content: h("p", {}, "You will no longer manage the household's accounts and connections. Only another administrator can make you one again."),
      actions: [{ label: "Give up admin", kind: "danger", press: () => true }],
    });
    if (!sure) return;
    try {
      onChange(await api("POST", "me/give-up-admin"));
    } catch (error) {
      band.show(refusal(error.key));
    }
  };
  const nextcloud = Boolean(app.options.nextcloud_login || app.me.identities?.nextcloud);
  const facts = h("dl", { class: "facts" });
  const row = actions();
  function draw() {
    const ways = waysIn(app.me).map((way) => (way === "password"
      ? h("span", { class: "way" }, icon("key"), "Password")
      : h("span", { class: "way" }, icon("nextcloud"), "Nextcloud")));
    const user = app.me.identities?.nextcloud;
    replace(facts,
      h("dt", {}, "Role"), h("dd", {}, app.me.role === "admin" ? "Administrator" : "Member"),
      h("dt", {}, "Signs in with"), h("dd", {}, ways.length ? ways : "Nothing yet"),
      nextcloud ? [h("dt", {}, "Nextcloud"), user
        ? h("dd", { class: "connected" }, "Connected as ", h("strong", {}, user)) : h("dd", {}, "Not connected")] : null);
    replace(row,
      nextcloud ? (user ? disconnect
        : h("a", { class: "button", href: "auth/nextcloud?link=1" }, icon("nextcloud"), h("span", {}, "Connect to Nextcloud"))) : null,
      app.me.role === "admin" ? h("button", { type: "button", class: "button", onclick: giveUp }, "Give up admin") : null);
    row.hidden = row.childElementCount === 0;
  }
  draw();
  return section("Account", username.el, display.el, facts, band.el, row, note.el, save);
}

function password(app, onChange) {
  const band = bandSlot();
  const note = noteSlot();
  const has = app.me.has_password;
  const current = has ? passwordField("Current password", "current-password") : null;
  const fresh = passwordField(has ? "New password" : "Password", "new-password");
  const rules = passwordChecklist(fresh.input, app.options.password_rules);
  rules.el.classList.add("checklist-columns");
  const again = passwordField("The new password again", "new-password");
  const go = h("button", {
    type: "button", class: "button button-main card-corner",
    onclick: () => busy(go, async () => {
      band.clear();
      if (!rules.allMet()) return band.show(refusal("password_weak"));
      if (fresh.input.value !== again.input.value) return band.show(refusal("passwords_differ"));
      try {
        const me = await api("PUT", "me/password", { current_password: current ? current.input.value : null, new_password: fresh.input.value });
        for (const each of [current, fresh, again]) if (each) each.input.value = "";
        fresh.input.dispatchEvent(new Event("input"));
        onChange(me);
        note.show("The password is changed, and your other sessions are signed out.");
      } catch (error) {
        band.show(refusal(error.key));
      }
      return null;
    }),
  }, has ? "Change password" : "Set a password");
  return section("Password", current?.el, fresh.el, rules.el, again.el, band.el, note.el, go);
}

function sessions(app) {
  const band = bandSlot();
  const note = noteSlot();
  const others = h("button", {
    type: "button", class: "button",
    onclick: () => busy(others, async () => {
      band.clear();
      try {
        const { revoked } = await api("POST", "me/sign-out-others");
        note.show(`Signed out of ${revoked} other ${revoked === 1 ? "session" : "sessions"}.`);
      } catch (error) {
        band.show(refusal(error.key));
      }
    }),
  }, "Sign out everywhere else");
  return section("Sessions",
    h("p", { class: "hint" }, "Signing out everywhere else ends every session of this account but this one."),
    band.el, actions(h("button", { type: "button", class: "button", onclick: () => app.signOut() }, icon("logout"), "Sign out"), others, note.el));
}

function deletion(app) {
  const remove = async () => {
    const typed = field("Your username", { autocomplete: "off", spellcheck: "false", autocapitalize: "none" },
      `Type ${app.me.username} to enable.`);
    const band = bandSlot();
    const deleted = await dialog({
      title: "Delete your account?", icon: "trash",
      content: [h("p", {}, `Your account, ${app.me.username}, with all its chats, files and transcripts.`),
        h("p", { class: "band" }, icon("alert-triangle"), h("span", {}, "This cannot be undone.")), typed.el, band.el],
      actions: [{
        label: "Delete my account", kind: "danger",
        bind: (button) => {
          button.disabled = true;
          typed.input.addEventListener("input", () => {
            button.disabled = typed.input.value !== app.me.username;
          });
        },
        press: async () => {
          try {
            await api("POST", "me/delete", { username: typed.input.value });
            return true;
          } catch (error) {
            band.show(refusal(error.key));
            return undefined;
          }
        },
      }],
    });
    if (deleted) app.go("#/sign-in");
  };
  return section("Delete my account",
    h("p", { class: "hint" }, "Deletes this account with all its chats, files and transcripts."),
    actions(h("button", { type: "button", class: "button button-danger", onclick: remove }, icon("trash"), "Delete my account")));
}

// One's own model servers; while there are none and one may not add them, a
// line saying so.
async function servers(onModelsChange) {
  const tab = await connectionsTab(onModelsChange, "own");
  return h("div", { class: "own-servers" }, tab || section("Personal Connections",
    h("p", { class: "quiet" }, "Your administrator has turned off adding servers of your own.")));
}

export async function profilePanel(app, tab, onChange, onModelsChange, onConversationsChange) {
  const link = (name, label, mark) => h("a", {
    class: "button tab", href: `#/profile/${name}`, "aria-current": tab === name ? "page" : null,
  }, mark, label);
  return h("div", { class: "settings" }, h("div", { class: "settings-inner settings-wide" },
    h("nav", { class: "tabs", "aria-label": "Profile settings" }, link("account", "Account", icon("user")),
      link("appearance", "Appearance", h("span", { class: "type-glyph", "aria-hidden": "true" }, "Aa")),
      link("connections", "Connections", icon("server")), link("files", "Files", icon("photo"))),
    ...(tab === "appearance" ? [appearanceTab(app, onChange)] : tab === "connections" ? [await servers(onModelsChange)] : tab === "files" ? [await filesTab()] : [
      h("div", { class: "settings-pair" }, account(app, onChange), password(app, onChange)),
      chatsSection(onConversationsChange), sessions(app), deletion(app)])));
}
