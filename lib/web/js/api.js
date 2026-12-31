// Calls to the backend's API, at api/ relative to the page, so that the
// interface works under whatever path a reverse proxy serves it at.

import { eventReader } from "./events.js";

// A refusal: its HTTP status, its key, such as wrong_credentials, and the
// answer's other fields, such as the rules a weak password misses. A request
// that got no answer has status 0 and the key "unreachable".
export class ApiError extends Error {
  constructor(status, body) {
    const key = (body && body.error) || (status ? `http_${status}` : "unreachable");
    super(key);
    this.status = status;
    this.key = key;
    this.body = body || {};
  }
}

// What the page does when an answer says its session is gone.
let sessionLost = () => {};

export function onSessionLost(handler) {
  sessionLost = handler;
}

// The refusal an answer of STATUS with BODY makes, after telling the page
// when it says the session is gone.
function refused(status, body) {
  const error = new ApiError(status, body);
  if (error.key === "session_invalid") sessionLost();
  return error;
}

function request(method, body, signal) {
  return {
    method,
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  };
}

async function answerOf(response) {
  const text = await response.text();
  try {
    return text ? JSON.parse(text) : null;
  } catch {
    return null;
  }
}

// The answer to METHOD api/PATH, with BODY sent as JSON when given, as JSON;
// throws ApiError for a refusal or no answer.
export async function api(method, path, body) {
  let response;
  try {
    response = await fetch(new URL(`api/${path}`, document.baseURI), request(method, body));
  } catch {
    throw new ApiError(0, null);
  }
  const data = await answerOf(response);
  if (!response.ok) throw refused(response.status, data);
  return data;
}

// The answer to POST api/PATH, the query in PATH, with BLOB as the request's
// raw body, as JSON; throws ApiError for a refusal or no answer.
export async function upload(path, blob) {
  let response;
  try {
    response = await fetch(new URL(`api/${path}`, document.baseURI), {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": blob.type || "application/octet-stream" },
      body: blob,
    });
  } catch {
    throw new ApiError(0, null);
  }
  const data = await answerOf(response);
  if (!response.ok) throw refused(response.status, data);
  return data;
}

// The name a Content-Disposition header DISPOSITION gives its file, or
// FALLBACK when it names none.
export function filenameOf(disposition, fallback) {
  const named = /filename="([^"]+)"/.exec(disposition || "");
  return named ? named[1] : fallback;
}

// The file GET api/PATH answers, as { blob, name }, NAME the one its answer
// gives it, else FALLBACK; throws ApiError for a refusal or no answer.
export async function download(path, fallback) {
  let response;
  try {
    response = await fetch(new URL(`api/${path}`, document.baseURI), request("GET"));
  } catch {
    throw new ApiError(0, null);
  }
  if (!response.ok) throw refused(response.status, await answerOf(response));
  let blob;
  try {
    blob = await response.blob();
  } catch {
    throw new ApiError(0, null);
  }
  return { blob, name: filenameOf(response.headers.get("Content-Disposition"), fallback) };
}

// Posts BODY to api/PATH, or gets it when BODY is undefined, and passes each
// event of the reply it streams to ON_EVENT as it arrives. Throws ApiError for
// a refusal, or for an answer that stops coming, and the AbortError of SIGNAL
// when the page stops following it.
export async function stream(path, body, signal, onEvent) {
  let response;
  try {
    response = await fetch(new URL(`api/${path}`, document.baseURI),
      request(body === undefined ? "GET" : "POST", body, signal));
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(0, null);
  }
  if (!response.ok) throw refused(response.status, await answerOf(response));
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const events = eventReader();
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      for (const event of events.push(decoder.decode(value, { stream: true }))) onEvent(event);
    }
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(0, null);
  }
}
