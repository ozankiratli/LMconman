// The page's address after the #: the view it names. Anything else is the
// chat, which the page replaces with signing in while no one is signed in.

export const VIEWS = ["sign-in", "sign-up", "chat"];

export function route(hash) {
  const name = (hash || "").replace(/^#\/?/, "").split(/[/?]/)[0];
  return VIEWS.includes(name) ? name : "chat";
}

// The conversation the address opens, #/chat/ID, or null for a new one.
export function conversationOf(hash) {
  const match = /^#\/?chat\/(\d+)$/.exec(hash || "");
  return match ? Number(match[1]) : null;
}

// Whether the address is the Transcribe screen's, #/transcribe, which the
// chat's view shows beside its list.
export function isTranscribe(hash) {
  return /^#\/?transcribe$/.test(hash || "");
}
