// What a refusal says to the person, by its key. A key without words of its
// own is shown as it is.

const WORDS = {
  unreachable: "LMconman did not answer. Check your connection and try again.",
  unexpected: "Something unexpected went wrong. Reload the page and try again.",
  wrong_credentials: "That username and password do not match an account.",
  deactivated: "This account is deactivated. Ask your administrator to reactivate it.",
  sign_up_closed: "Sign-up is closed. Ask your administrator for an account.",
  password_login_off: "Signing in with a password is turned off here.",
  username_taken: "That username is taken. Choose another.",
  username_invalid: "A username is 1 to 50 lowercase letters, digits, - or _.",
  password_weak: "The password does not meet every rule below.",
  passwords_differ: "The two passwords are not the same.",
  session_invalid: "You were signed out. Sign in again.",
  origin_refused: "This page's address is not the one LMconman is set up for. Open it at its own address.",
  request_invalid: "Something in the form is missing or not right.",
  no_model: "This conversation has no model. Choose one above.",
  no_such_model: "That model is not listed any more. Choose another above.",
  model_unavailable: "That model is not available any more. Choose another above.",
  no_such_conversation: "That conversation is not there any more.",
  parent_invalid: "The conversation changed in the meantime. Open it again and retry.",
  message_empty: "Write a message first.",
  title_invalid: "A title is at most 200 characters.",
  output_limit_invalid: "The output limit is a whole number above 0.",
};

export function refusal(key) {
  return WORDS[key] || `Something went wrong (${key}).`;
}

// Why a reply failed, by the key it was stored with: a key, then the
// server's own words after a colon, when it gave any.
const FAILURES = {
  timed_out: "The model's server did not answer in time.",
  unreachable: "The model's server could not be reached.",
  server_error: "The model's server stopped with an error.",
  unexpected_answer: "The model's server answered in a form LMconman does not read.",
  key_undecryptable: "The connection's key cannot be read. Ask your administrator to enter it again.",
};

export function failure(error) {
  const text = error || "";
  const colon = text.indexOf(": ");
  const key = colon === -1 ? text : text.slice(0, colon);
  const detail = colon === -1 ? "" : text.slice(colon + 2);
  const status = /^http_(\d{3})$/.exec(key);
  const words = FAILURES[key] || (status ? `The model's server answered with an error (HTTP ${status[1]}).`
    : `The reply failed (${key || "no reason given"}).`);
  return detail ? `${words} It said: ${detail}` : words;
}
