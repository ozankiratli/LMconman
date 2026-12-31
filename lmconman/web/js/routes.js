// The page's address after the #: the view it names. Anything else is the
// chat, which the page replaces with signing in while no one is signed in.

export const VIEWS = ["sign-in", "sign-up", "nextcloud", "chat"];

export function route(hash) {
  const name = (hash || "").replace(/^#\/?/, "").split(/[/?]/)[0];
  return VIEWS.includes(name) ? name : "chat";
}

// The key after failed= in the address, as the backend sends the browser back
// from Nextcloud with it, or null.
export function failedOf(hash) {
  const match = /^#\/?nextcloud\?(?:.*&)?failed=([a-z_]+)(?:&|$)/.exec(hash || "");
  return match ? match[1] : null;
}

// The conversation the address opens, #/chat/ID, or null for a new one.
export function conversationOf(hash) {
  const match = /^#\/?chat\/(\d+)$/.exec(hash || "");
  return match ? Number(match[1]) : null;
}

// The tabs of the screens that have them, the first shown when none is named.
const TABS = { profile: ["account", "connections", "files"], admin: ["connections", "users"] };

// The screen the address shows beside the list in place of a conversation:
// { name: "transcribe" } for #/transcribe; { name: "profile", tab } for
// #/profile, #/profile/account, #/profile/connections and #/profile/files, TAB
// "account", "connections" or "files"; and { name: "admin", tab } for #/admin, #/admin/connections and
// #/admin/users, TAB "connections" or "users"; null for a conversation.
export function panelOf(hash) {
  const match = /^#\/?(transcribe|profile|admin)(?:\/([a-z]+))?$/.exec(hash || "");
  if (!match) return null;
  const tabs = TABS[match[1]];
  if (!tabs) return match[2] ? null : { name: match[1] };
  if (match[2] && !tabs.includes(match[2])) return null;
  return { name: match[1], tab: match[2] || tabs[0] };
}
