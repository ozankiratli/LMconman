// Profile settings, in two tabs, Account and Model servers, at
// #/profile/account and #/profile/servers, the one shown drawn pressed.
// Account holds one's own account, with its username, display name, role and
// ways in; the password, with the checklist; Nextcloud, connected or not,
// while Nextcloud sign-in is on or the account is connected; the theme;
// exporting and importing one's chats; signing out here or everywhere else;
// giving up admin; and deleting the account, which its username typed again
// enables. Model servers holds one's own. APP holds the account signed in;
// ON_CHANGE is given the account as the backend gives it after a change,
// ON_MODELS_CHANGE is called after a change that may change one's models, and
// ON_CONVERSATIONS_CHANGE after an import.

import { api } from "../api.js";
import { waysIn } from "../describe.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import { THEMES, applyTheme } from "../theme.js";
import { bandSlot, busy, dialog, field, noteSlot, passwordChecklist, passwordField, section } from "../ui.js";
import { connectionsTab } from "./connections.js";
import { chatsSection } from "./exports.js";

const THEME_NAMES = {
  device: "Follow the device", dark: "Dark", light: "Light",
  "dark-hc": "Dark, with high contrast", "light-hc": "Light, with high contrast",
};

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
    type: "button", class: "button button-main",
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
  const ways = waysIn(app.me).map((way) => (way === "password"
    ? h("span", { class: "way" }, icon("key"), "Password")
    : h("span", { class: "way" }, icon("nextcloud"), "Nextcloud")));
  return section("Account", username.el, display.el,
    h("dl", { class: "facts" },
      h("dt", {}, "Role"), h("dd", {}, app.me.role === "admin" ? "Administrator" : "Member"),
      h("dt", {}, "Signs in with"), h("dd", {}, ways.length ? ways : "Nothing yet")),
    band.el, actions(save, note.el));
}

function password(app, onChange) {
  const band = bandSlot();
  const note = noteSlot();
  const has = app.me.has_password;
  const current = has ? passwordField("Current password", "current-password") : null;
  const fresh = passwordField(has ? "New password" : "Password", "new-password");
  const rules = passwordChecklist(fresh.input, app.options.password_rules);
  const again = passwordField("The new password again", "new-password");
  const go = h("button", {
    type: "button", class: "button button-main",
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
  return section("Password", current?.el, fresh.el, rules.el, again.el, band.el, actions(go, note.el));
}

// Nextcloud: the Nextcloud user the account is connected to, with Disconnect;
// or Connect to Nextcloud, which goes to Nextcloud and back.
function nextcloudSection(app, onChange) {
  const band = bandSlot();
  const note = noteSlot();
  const inner = h("div", { class: "stack" });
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
  }, "Disconnect");
  function draw() {
    const user = app.me.identities?.nextcloud;
    inner.replaceChildren(...(user
      ? [h("p", { class: "connected" }, icon("nextcloud"), h("span", {}, "Connected to Nextcloud as ", h("strong", {}, user))),
        actions(disconnect)]
      : [h("p", { class: "hint" }, "Connect this account to your Nextcloud account to sign in with Nextcloud as well."),
        actions(h("a", { class: "button", href: "auth/nextcloud?link=1" }, icon("nextcloud"), h("span", {}, "Connect to Nextcloud")))]));
  }
  draw();
  return section("Nextcloud", inner, band.el, note.el);
}

let themes = 0;

function theme(app, onChange) {
  const band = bandSlot();
  const name = `theme-${++themes}`;
  const choose = async (chosen) => {
    applyTheme(chosen);
    band.clear();
    try {
      onChange(await api("PUT", "me/theme", { theme: chosen }));
    } catch (error) {
      band.show(refusal(error.key));
    }
  };
  return section("Theme",
    h("div", { class: "choices", role: "radiogroup", "aria-label": "Theme" }, THEMES.map((each) => h("label", { class: "choice" },
      h("input", { type: "radio", name, value: each, checked: app.me.theme === each, onchange: () => choose(each) }),
      THEME_NAMES[each]))),
    band.el);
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

function administrator(onChange) {
  const band = bandSlot();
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
  return section("Administrator",
    h("p", { class: "hint" }, "You manage the household's accounts and connections."),
    band.el, actions(h("button", { type: "button", class: "button", onclick: giveUp }, "Give up admin")));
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
  return h("div", { class: "own-servers" }, tab || section("Personal model servers",
    h("p", { class: "quiet" }, "Your administrator has turned off adding servers of your own.")));
}

export async function profilePanel(app, tab, onChange, onModelsChange, onConversationsChange) {
  const link = (name, label, iconName) => h("a", {
    class: "button tab", href: `#/profile/${name}`, "aria-current": tab === name ? "page" : null,
  }, icon(iconName), label);
  return h("div", { class: "settings" }, h("div", { class: "settings-inner settings-wide" },
    h("nav", { class: "tabs", "aria-label": "Profile settings" }, link("account", "Account", "user"),
      link("servers", "Model servers", "server")),
    ...(tab === "servers" ? [await servers(onModelsChange)] : [
      account(app, onChange), password(app, onChange),
      app.options.nextcloud_login || app.me.identities?.nextcloud ? nextcloudSection(app, onChange) : null,
      theme(app, onChange), chatsSection(onConversationsChange), sessions(app),
      app.me.role === "admin" ? administrator(onChange) : null, deletion(app)])));
}
