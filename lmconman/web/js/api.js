// Calls to the backend's API, at api/ relative to the page, so that the
// interface works under whatever path a reverse proxy serves it at.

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

// The answer to METHOD api/PATH, with BODY sent as JSON when given, as JSON;
// throws ApiError for a refusal or no answer.
export async function api(method, path, body) {
  let response;
  try {
    response = await fetch(new URL(`api/${path}`, document.baseURI), {
      method,
      credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, null);
  }
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}
