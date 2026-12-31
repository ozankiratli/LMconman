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
  no_such_message: "That message is not there any more.",
  messages_invalid: "Those messages cannot be exported together. Choose each question with its reply.",
  reply_running: "This conversation's reply is still being written. Wait for it, or stop it.",
  no_such_reply: "That reply is not being written any more.",
  import_invalid: "That file is not one LMconman exported as JSON, or it was changed after.",
  parent_invalid: "The conversation changed in the meantime. Open it again and retry.",
  message_empty: "Write a message first.",
  title_invalid: "A title is at most 200 characters.",
  output_limit_invalid: "The output limit is a whole number above 0.",
  file_too_large: "That file is larger than LMconman takes here. The administrator sets the limit.",
  file_type_invalid: "LMconman does not read that kind of file.",
  image_unreadable: "That image could not be read. LMconman takes PNG, JPEG and GIF images, and others the browser can open.",
  model_reads_no_images: "This model reads no images. Remove them, or choose a model that reads them.",
  no_such_file: "That file is not among your files any more.",
  file_not_an_image: "Only images can be attached to a message.",
  file_missing: "A file of this conversation is gone from the disk.",
  model_does_not_transcribe: "That model does not transcribe speech. Choose another.",
  transcription_failed: "The speech model's server could not transcribe it.",
  language_invalid: "A language is two lowercase letters, such as en or de.",
  microphone_insecure: "The microphone works only when LMconman is served over HTTPS.",
  microphone_refused: "LMconman may not use the microphone. Allow it in the browser's settings for this page.",
  current_password_wrong: "The current password is not right.",
  custom_theme_invalid: "A color of the custom theme is not right. Reset it, or reload the page and try again.",
  display_name_invalid: "A display name is 1 to 100 characters.",
  last_admin: "You are the only administrator. Make another account an admin first.",
  confirmation_mismatch: "That is not this account's username.",
  not_admin: "Only an administrator can do that.",
  not_self: "Your own account is changed in your profile settings.",
  admin_account: "An administrator's account cannot be deactivated or deleted. They give up the role first.",
  no_such_account: "That account is not there any more.",
  name_taken: "A connection by that name exists. Choose another.",
  name_invalid: "A connection's name is 1 to 100 characters.",
  base_url_invalid: "The base URL is not an http or https address.",
  connect_timeout_invalid: "A timeout is a whole number of seconds above 0.",
  answer_timeout_invalid: "A timeout is a whole number of seconds above 0.",
  requests_at_a_time_invalid: "Requests at a time is a whole number above 0, or empty.",
  context_invalid: "A window is a whole number of tokens above 0.",
  guess_invalid: "The guess for the window is a whole number of tokens above 0.",
  own_servers_closed: "Your administrator has turned off adding and changing servers of your own.",
  no_such_connection: "That connection is not there any more.",
  protocol_unknown: "LMconman does not know yet which protocol this server speaks. Check the connection first.",
  api_key_invalid: "That key is not one LMconman can keep.",
  api_key_taken: "That key is already in use by another connection.",
  nextcloud_login_off: "Signing in with Nextcloud is turned off here.",
  nextcloud_state: "Signing in with Nextcloud took too long, or began in another window. Try again.",
  nextcloud_expired: "Signing in with Nextcloud took too long, or did not finish. Try again.",
  nextcloud_denied: "Nextcloud did not sign you in.",
  nextcloud_failed: "Nextcloud could not be reached, or did not answer as LMconman expects. Try again, or ask your administrator.",
  nextcloud_no_account: "No account here is connected to that Nextcloud account, and sign-up is closed. Ask your administrator for an account.",
  identity_taken: "That Nextcloud account is connected to another account here.",
  already_linked: "This account is connected to another Nextcloud account. Disconnect it first.",
  last_sign_in: "Nextcloud is this account's only way in. Set a password first.",
  not_linked: "This account is not connected to Nextcloud.",
};

export function refusal(key) {
  return WORDS[key] || `Something went wrong (${key}).`;
}

// What a refused import says, by its key: words of its own for an image in the
// file that is not one; the usual words for the keys in AS_USUAL; and for any
// other key, a rule of the database the file broke, import_invalid's.
const AS_USUAL = new Set(["unreachable", "unexpected", "session_invalid", "origin_refused", "file_too_large"]);

export function importRefusal(key) {
  if (key === "file_type_invalid") return "An image in that file is not a PNG, JPEG or GIF image.";
  return refusal(AS_USUAL.has(key) ? key : "import_invalid");
}

// Why a reply failed, by the key it was stored with: a key, then the
// server's own words after a colon, when it gave any.
const FAILURES = {
  timed_out: "The model's server did not answer in time.",
  unreachable: "The model's server could not be reached.",
  server_error: "The model's server stopped with an error.",
  unexpected_answer: "The model's server answered in a form LMconman does not read.",
  key_undecryptable: "The connection's key cannot be read. Ask your administrator to enter it again.",
  image_unseen: "The model did not name the color of the picture it was sent.",
  speech_unheard: "The transcript had less than half of the words that were spoken.",
  audio_undescribed: "The model did not answer about what it heard.",
  window_unbounded: "The server took every prompt, up to the longest Find out sends, so no window was found.",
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
