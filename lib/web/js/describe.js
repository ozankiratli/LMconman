// How the profile and the admin's screens put things in words: an account's
// status and ways in, a connection's protocol and last check, and what a model
// can do, as its server reported it or as the admin set it.

const PROTOCOLS = { openai: "OpenAI-compatible", ollama: "Ollama" };

const CHECKS = {
  unreachable: "Unreachable",
  timed_out: "Did not answer in time",
  unauthorized: "Refused the key",
  not_recognized: "Not a model server LMconman knows",
  unexpected_answer: "Answered in a form LMconman does not read",
  base_url_invalid: "Not an http or https address",
  key_undecryptable: "Its key cannot be read",
};

export function protocolName(protocol) {
  return PROTOCOLS[protocol] || "not known yet";
}

// A connection's protocol: the one the admin set, or the one its check
// detected, or neither yet.
export function connectionProtocol(connection) {
  if (connection.protocol) return `${protocolName(connection.protocol)}, set`;
  if (connection.detected_protocol) return `${protocolName(connection.detected_protocol)}, detected`;
  return "Not detected yet";
}

// Why a check failed, from its key.
export function checkError(key) {
  const status = /^http_(\d{3})$/.exec(key || "");
  return CHECKS[key] || (status ? `Answered with HTTP ${status[1]}` : `Failed (${key})`);
}

// A connection's last check: its TEXT, and whether it FAILED.
export function checkResult(connection) {
  if (connection.check_error) return { failed: true, text: checkError(connection.check_error) };
  if (!connection.checked_at) return { failed: false, text: "Not checked yet" };
  const found = connection.models_found;
  return { failed: false, text: `${found} ${found === 1 ? "model" : "models"}` };
}

// An account's status: deactivated, its password to be changed, or active.
export function accountStatus(account) {
  if (!account.active) return "Deactivated";
  if (account.must_change_password) return "Must change password";
  return "Active";
}

// The ways an account signs in: "password", then each provider it is linked to.
export function waysIn(account) {
  return [...(account.has_password ? ["password"] : []), ...Object.keys(account.identities || {})];
}

// One of what a model can do, NAME "chat", "images" or "speech": CHOSEN,
// "server" while the admin leaves it to the server, or "yes" or "no"; SERVER,
// what the server reported, true, false or null when it did not say; and
// TESTED, what a test found, true or false, or null when none was run.
export function capability(model, name) {
  const set = model[`set_${name}`];
  return {
    chosen: set === null ? "server" : set ? "yes" : "no",
    server: model[`reported_${name}`],
    tested: model[`tested_${name}`] ?? null,
  };
}

// The choice that leaves one of what a model can do to its server, in words:
// what the server reported, VALUE; or, when it reported nothing, what a test
// found, TESTED; or that neither says.
export function reported(value, tested = null) {
  if (value !== null) return value ? "Yes, reported" : "No, reported";
  if (tested !== null) return tested ? "Yes, tested" : "No, tested";
  return "Not reported";
}

// The connection of MODEL, a row of the models one may use, by name, marked
// when it is one's own.
export function connectionLabel(model) {
  return model.own ? `${model.connection_name} [Personal]` : model.connection_name;
}

// What stands in MODEL's window field while the admin has set none: the
// window its server reported, or else the one a test found, or that neither
// says.
export function windowHint(model) {
  if (model.reported_context) return `${model.reported_context}, reported`;
  if (model.tested_context) return `${model.tested_context}, tested`;
  return "Not reported";
}

// What a test of Find out found, as a line: the model's name, and what it
// does, or that it did not, with the accuracy of its transcript when there is
// one; or, for the window, the window found, or that none was, with the
// number of tries.
const OUTCOMES = {
  chat: ["chats", "did not chat"],
  images: ["reads images", "did not read images"],
  speech: ["transcribes audio", "did not transcribe audio"],
  describes: ["describes audio", "did not describe audio"],
};

export function outcome(test) {
  if (test.test === "context") {
    const tries = test.tries === 1 ? "1 try" : `${test.tries} tries`;
    return test.succeeded ? `${test.name}: window ${test.window} tokens, tested (${tries})`
      : `${test.name}: no window found (${tries})`;
  }
  const [does, doesNot] = OUTCOMES[test.test];
  const accuracy = test.accuracy == null ? "" : ` (${test.accuracy}% accurate)`;
  return `${test.name}: ${test.succeeded ? does : doesNot}${accuracy}`;
}

// What PUT admin/models/ID takes for MODEL with CHANGE, the one value changed:
// every value the admin set, since the endpoint sets all four at once.
export function modelSettings(model, change) {
  return { chat: model.set_chat, images: model.set_images, speech: model.set_speech, context: model.set_context, ...change };
}
