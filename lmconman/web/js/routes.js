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

// The screen the address shows beside the list in place of a conversation:
// { name: "transcribe" } for #/transcribe, { name: "profile" } for #/profile,
// and { name: "admin", tab } for #/admin, #/admin/users and
// #/admin/connections, TAB "users" or "connections"; null for a conversation.
export function panelOf(hash) {
  const match = /^#\/?(transcribe|profile|admin)(?:\/(users|connections))?$/.exec(hash || "");
  if (!match || (match[2] && match[1] !== "admin")) return null;
  return match[1] === "admin" ? { name: "admin", tab: match[2] || "users" } : { name: match[1] };
}
