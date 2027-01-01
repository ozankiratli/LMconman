// Administration, for an admin: two tabs, Connections and Users, at
// #/admin/connections and #/admin/users, the one shown drawn pressed, and
// LMconman's version under either.
// Connections holds the household's connections and, under them, members' own
// servers. Users holds the sign-up switch, with Add user, which opens creating
// an account with a first password in a dialog, and the accounts, each with
// its role, ways in and status, and what
// the admin may do with it: make it an admin, reset its password, deactivate
// or reactivate it, and delete it. One's own account, and another admin's
// beyond its password, are left to their owner. ON_MODELS_CHANGE is called
// after a change that may change the models anyone can use.

import { api } from "../api.js";
import { accountStatus, waysIn } from "../describe.js";
import { h, icon } from "../dom.js";
import { refusal } from "../messages.js";
import {
  bandSlot, busy, confirmDialog, dialog, field, noteSlot, passwordChecklist, passwordField, section, switchField,
} from "../ui.js";
import { connectionsTab } from "./connections.js";

// The sign-up switch, and Add user, which calls ADD.
function signUp(settings, add) {
  const band = bandSlot();
  const note = noteSlot();
  const open = settings.find((setting) => setting.key === "allow_auto_signup");
  const toggle = switchField("Anyone can create an account", Boolean(open?.value), "When off, only you can create accounts.");
  toggle.input.addEventListener("change", async () => {
    band.clear();
    try {
      await api("PUT", "admin/settings/allow_auto_signup", { value: toggle.input.checked });
      note.show(toggle.input.checked ? "Sign-up is open." : "Sign-up is closed.");
    } catch (error) {
      toggle.input.checked = !toggle.input.checked;
      band.show(refusal(error.key));
    }
  });
  return h("section", { class: "card settings-section" },
    h("div", { class: "section-head" }, h("h2", {}, "Sign-up"),
      h("button", { type: "button", class: "button", onclick: add }, icon("user-plus"), "Add user")),
    toggle.el, band.el, note.el);
}

// Creating an account with a first password, in a dialog, which closes once
// the account is created, ACCOUNTS has said so and read its list again.
async function create(app, accounts) {
  const band = bandSlot();
  const username = field("Username", { autocomplete: "off", spellcheck: "false", autocapitalize: "none", maxlength: "50" },
    "Lowercase letters, digits, - and _.");
  username.input.addEventListener("input", () => {
    username.input.value = username.input.value.toLowerCase();
  });
  const display = field("Display name", { maxlength: "100" }, "The username, when left empty.");
  const first = passwordField("First password", "new-password");
  const rules = passwordChecklist(first.input, app.options.password_rules);
  let go = null;
  await dialog({
    title: "Create an account", icon: "user-plus", focus: username.input,
    content: [h("p", { class: "hint" }, "The account changes its first password at its first sign-in."),
      username.el, display.el, first.el, rules.el, band.el],
    actions: [{
      label: "Create account", kind: "main", bind: (button) => { go = button; },
      press: () => busy(go, async () => {
        band.clear();
        if (!rules.allMet()) {
          band.show(refusal("password_weak"));
          return undefined;
        }
        try {
          await api("POST", "admin/accounts", {
            username: username.input.value, password: first.input.value, display_name: display.input.value.trim() || null,
          });
          await accounts.reload();
          accounts.note.show(`Created ${username.input.value}, who chooses a password of their own at the first sign-in.`);
          return true;
        } catch (error) {
          band.show(refusal(error.key));
          return undefined;
        }
      }),
    }],
  });
}

// The accounts' section, listing FIRST until reload() reads the list again,
// and its note.
function accounts(app, first) {
  const band = bandSlot();
  const note = noteSlot();
  const list = h("ul", { class: "accounts" });
  const reload = async () => {
    list.replaceChildren(...(await api("GET", "admin/accounts")).map(row));
  };
  const act = async (work, done) => {
    band.clear();
    try {
      await work();
      if (done) note.show(done);
      await reload();
    } catch (error) {
      band.show(refusal(error.key));
    }
  };

  const makeAdmin = async (account) => {
    const sure = await dialog({
      title: `Make ${account.username} an administrator?`, icon: "users",
      content: h("p", {}, "They will manage the household's accounts and connections. Only they can give the role up again."),
      actions: [{ label: "Make admin", kind: "main", press: () => true }],
    });
    if (sure) await act(() => api("POST", `admin/accounts/${account.account_id}/make-admin`), `${account.username} is an administrator.`);
  };

  const reset = async (account) => {
    const fresh = passwordField("New password", "new-password");
    const rules = passwordChecklist(fresh.input, app.options.password_rules);
    const inner = bandSlot();
    const chosen = await dialog({
      title: `Reset ${account.username}'s password`, icon: "key",
      content: [h("p", { class: "warning" }, icon("alert-triangle"),
        h("span", {}, "Their current password stops working now, and they change the new one at their next sign-in.")),
      fresh.el, rules.el, inner.el],
      actions: [{
        label: "Reset password", kind: "main",
        press: () => {
          if (rules.allMet()) return fresh.input.value;
          inner.show(refusal("password_weak"));
          return undefined;
        },
      }],
    });
    if (chosen) {
      await act(() => api("POST", `admin/accounts/${account.account_id}/reset-password`, { password: chosen }),
        `${account.username}'s password is reset.`);
    }
  };

  const remove = async (account) => {
    const sure = await confirmDialog({
      title: `Delete ${account.username}'s account?`, icon: "trash", action: "Delete",
      lines: [h("strong", {}, account.display_name), "The account, with all its chats, files and transcripts."],
    });
    if (sure) await act(() => api("DELETE", `admin/accounts/${account.account_id}`), `${account.username}'s account is deleted.`);
  };

  const button = (label, onclick) => h("button", { type: "button", class: "button button-small", onclick }, label);
  function row(account) {
    const own = account.account_id === app.me.account_id;
    const member = account.role === "member";
    return h("li", { class: "account" },
      h("div", { class: "account-who" }, h("strong", {}, account.display_name),
        h("span", { class: "quiet" }, account.username), own ? h("span", { class: "chip" }, "you") : null),
      h("div", { class: "account-facts" },
        h("span", { class: "chip" }, member ? "Member" : "Administrator"),
        h("span", { class: "ways" }, waysIn(account).map((way) => icon(way === "password" ? "key" : "nextcloud",
          way === "password" ? "Signs in with a password" : "Signs in with Nextcloud"))),
        h("span", { class: account.active ? "status" : "status status-off" }, accountStatus(account))),
      h("div", { class: "account-actions" }, own ? h("a", { href: "#/profile" }, "Your profile settings") : [
        member && account.active ? button("Make admin", () => makeAdmin(account)) : null,
        button("Reset password", () => reset(account)),
        member ? button(account.active ? "Deactivate" : "Reactivate", () => act(
          () => api("PUT", `admin/accounts/${account.account_id}/active`, { active: !account.active }),
          `${account.username} is ${account.active ? "deactivated" : "active again"}.`)) : null,
        member ? h("button", {
          type: "button", class: "button button-icon button-quiet button-small", "aria-label": `Delete ${account.username}`,
          title: "Delete", onclick: () => remove(account),
        }, icon("trash")) : null,
      ]));
  }
  list.replaceChildren(...first.map(row));
  return { el: section("Accounts", band.el, note.el, list), reload, note };
}

async function usersTab(app) {
  const [settings, list] = await Promise.all([api("GET", "admin/settings"), api("GET", "admin/accounts")]);
  const listed = accounts(app, list);
  return h("div", { class: "settings-stack" }, signUp(settings, () => create(app, listed)), listed.el);
}

// Members' own model servers: the switch that lets members add them, and each
// member's, with its owner, address and models, and Remove, which asks first.
async function memberServers() {
  const [settings, first] = await Promise.all([api("GET", "admin/settings"), api("GET", "admin/member-connections")]);
  const band = bandSlot();
  const note = noteSlot();
  const open = settings.find((setting) => setting.key === "allow_own_servers");
  const toggle = switchField("Members can add their own model servers", Boolean(open?.value),
    "When off, members keep the servers they have and cannot add others.");
  toggle.input.addEventListener("change", async () => {
    band.clear();
    try {
      await api("PUT", "admin/settings/allow_own_servers", { value: toggle.input.checked });
      note.show(toggle.input.checked ? "Members can add servers." : "Members cannot add servers.");
    } catch (error) {
      toggle.input.checked = !toggle.input.checked;
      band.show(refusal(error.key));
    }
  });
  const slot = h("div", {});
  const draw = (rows) => slot.replaceChildren(rows.length === 0
    ? h("p", { class: "quiet" }, "No member has a server of their own.")
    : h("div", { class: "table-scroll" }, h("table", { class: "model-table member-servers" },
      h("thead", {}, h("tr", {}, ["Member", "Server", "Address", "Models"].map((label) => h("th", { scope: "col" }, label)),
        h("td", {}))),
      h("tbody", {}, rows.map((row) => h("tr", {},
        h("td", {}, row.owner_username), h("th", { scope: "row" }, row.name), h("td", {}, row.base_url),
        h("td", {}, row.models.join(", ") || "None found"),
        h("td", { class: "model-find" }, h("button", {
          type: "button", class: "button button-small", "aria-label": `Remove: ${row.name} of ${row.owner_username}`,
          onclick: () => remove(row),
        }, "Remove"))))))));
  const remove = async (row) => {
    const sure = await confirmDialog({
      title: "Remove this server?", icon: "trash", action: "Remove",
      lines: [h("strong", {}, `${row.name}, of ${row.owner_username}`),
        "Its models leave the member's list. Their conversations keep their messages, and can go on with another model."],
    });
    if (!sure) return;
    band.clear();
    try {
      await api("DELETE", `admin/member-connections/${row.connection_id}`);
      draw(await api("GET", "admin/member-connections"));
      note.show(`${row.name} is removed.`);
    } catch (error) {
      band.show(refusal(error.key));
    }
  };
  draw(first);
  return section("Members' own servers", toggle.el, band.el, note.el, slot);
}

export async function adminPanel(app, tab, onModelsChange) {
  const link = (name, label, iconName) => h("a", {
    class: "button tab", href: `#/admin/${name}`, "aria-current": tab === name ? "page" : null,
  }, icon(iconName), label);
  const { version } = await api("GET", "admin/version");
  return h("div", { class: "settings" }, h("div", { class: "settings-inner settings-wide" },
    h("nav", { class: "tabs", "aria-label": "Administration" }, link("connections", "Connections", "server"),
      link("users", "Users", "users")),
    ...(tab === "users" ? [await usersTab(app)] : [await connectionsTab(onModelsChange), await memberServers()]),
    h("p", { class: "hint version" }, `LMconman ${version}`)));
}
