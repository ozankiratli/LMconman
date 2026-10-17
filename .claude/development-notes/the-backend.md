# The backend

**Written 2026-10-12, against the tree at `bd9f11a`**, which Z committed as *"conversations tables done, initial database stage complete"*. The database was built; nothing of the backend was.

Z: *"committed. Backend."* This note records how the backend is built: what the agent decided, what Z decided, and how each part was checked.

## What the brief already settled

- **FastAPI**, a Python backend, with a plain HTML, CSS and JavaScript frontend and no build step: the defaults Z accepted (`product-brief.md`). Its libraries are in `install/requirements.txt`, added at Z's word and under Z's review (`the-database.md`, 2026-10-12).
- **The backend talks to the model servers, and the browser talks only to the backend** (`the-backbone.md`).
- **Accounts were to be wired after the interface works** (`product-brief.md`): Z, *"We will wire it after we confirm the interface working."* Since then the database was built so that every function acting for a person takes that person's session (`the-database.md`, decision (a)), which bears on that order; the agent raised it with Z, below.

## The groundwork

Built first, since every later part needs it and none of it waits on a decision of Z's.

- **`aiconman/`**, a Python package at the repository's root, run by Uvicorn as `uvicorn --factory aiconman.app:create_app`.
- **`aiconman/config.py` is the only reader of the configuration.** It reads `config.yml` from `config/` or the folder `AICONMAN_CONFIG_DIR` names, fills each secret left empty there from `.env`, and checks that every setting the backend needs is there and of its type, naming the setting when one is not. The scripts in `install/` had read `config.yml` with code of their own and filled the secrets by sourcing `.env` in bash; two readers of one file can come to disagree, so `install/common.sh` now runs `aiconman/config.py` as a script, which prints the settings as shell assignments, and its own `.env` fallback is gone. `.env` is now read by Python, one `KEY=value` per line, with quotes around a value removed and nothing else interpreted; a line that is not `KEY=value` is refused, naming its line. As before, a secret in the calling shell's environment is not read.
- **What the backend needs from the configuration**, the agent's reading of the template: the server's address and `public_url`; the database and the app role, not the owner; the storage folder; the sign-in settings; and the connections' key. Nextcloud's settings and `auth.state_secret` are needed only while Nextcloud sign-in is on. With both ways of signing in off, password sign-in is on, as the template says. Nextcloud's addresses are made from `instance_address`, and `redirect_uri` from `public_url`, unless set.
- **`aiconman/db.py`** connects as the app role and calls the schema's functions, the only thing that role may do. A function's refusal, SQLSTATE `AI001`, becomes `Refused` with its key.
- **`aiconman/app.py`** answers a refusal with its key as JSON, `{"error": "last_admin"}`, and an HTTP status: 401 for a session that cannot be used; 403 for a person not allowed, `not_admin`, `password_change_required`, `deactivated` and `sign_up_closed`; 404 for a key naming something that does not exist; 409 for one naming something taken; 400 otherwise. `GET /api/health` says whether the backend reaches its database and finds the schema seeded.
- **FastAPI's own documentation pages are off.** Fetched from a default FastAPI application in the agent's process, `/docs` loads from `cdn.jsdelivr.net` and `fastapi.tiangolo.com`, and `/redoc` also from `fonts.googleapis.com`; the interface loads nothing from outside the household's network (`the-interface.md`).

## How it is tested

- **The standard library's `unittest`**, so no test library is added; the tests are in `tests/backend/`.
- **No server is started and no port is touched.** The application runs inside the test's own process, reached through HTTPX's transport for an application. Starlette's test client, which FastAPI offers, warned on import that using HTTPX with it is deprecated, so it is not used.
- **`tests/backend/test_config.py`**, 18 tests on configurations in temporary folders, needs no database: secrets from `config.yml`, from `.env`, and which wins; `.env`'s quotes, comments and blank lines, and a line refused; the calling shell not read; a missing file, a file that is not YAML, a setting missing, a port and a switch of the wrong type; password sign-in on when both are off; Nextcloud's settings needed only when its sign-in is on, its addresses made and overridden; the templates, filled in, loading; and the script's shell assignments, read back by bash, a quote and a dollar sign intact.
- **`tests/backend/test_app.py`**, 6 tests against the scratch database as the app role, refusing to run without `AICONMAN_CONFIG_DIR` or with it naming `config/`: the health check; the documentation pages answering 404; refusals answered with their key and status; a function's rows; a refusal coming back as `Refused` with its key; and the app role refused a table. They pass with deprecation warnings raised as errors.
- **Two copies with a rule broken** each fail the test for it: refusals not recognized as such, and every refusal answered 400.
- **The scripts' tests pass through the new reader**: `tests/install/test_create_database.sh`, with its `.env` cases, `tests/install/test_build_schema.sh`, and `tests/db/run.sh`.

## Added later on 2026-10-12, against `1974f52`: password accounts

Z committed the groundwork as `1974f52`, *"FastAPI backend ground work"*, and answered the agent's three questions: *"1. Password accounts make sense. Build them. 2. Password hashing, definitely. 3. Agreed."* So password accounts are built now, ahead of the interface; Nextcloud sign-in, which was to be reused from Z's other project, comes after the interface works. Passwords are hashed with scrypt from Python's standard library. And the reads the connections and chat need are proposed in the reading log before those stages: R-018 to R-020.

**Built:** `aiconman/passwords.py`, `aiconman/sessions.py`, `aiconman/storage.py` and `aiconman/accounts.py`, the endpoints under `/api`: the options a sign-in page needs (`GET /api/auth/options`); signing up, in and out; one's own account, its sessions elsewhere, username, display name, theme and password, giving up the admin role, and deleting it (`/api/me`); and the admin's accounts and settings (`/api/admin`). Linking and unlinking Nextcloud wait for Nextcloud sign-in.

**What the agent decided, for Z to keep or change:**

- **scrypt's cost is N = 2^17, r = 8, p = 1**, with a 16-byte random salt and a 32-byte hash. On this machine one hash took 486 ms and 128 MiB; N = 2^16 took 226 ms and 64 MiB, and 2^15 113 ms and 32 MiB. The cost is written into each password's salt string, `scrypt$n=131072,r=8,p=1$<salt>`, so it can be changed for new passwords without breaking old ones. A password is hashed in a thread, so that the server goes on answering meanwhile.
- **A password is normalized to NFC before it is hashed**, so that the same characters typed on another device sign in.
- **The password rules, read from Z's** (*"16 char min 2 uppercase 2 lowercase 2 number 2 symbol minimum"*): at least 16 characters; at least two letters each that Unicode counts as uppercase and as lowercase; two digits; and two symbols, a symbol being any character that is not a letter, a digit or a space. A password over 1024 characters is refused as malformed. A weak one is refused with the rules it misses, by name, for the interface's checklist.
- **Signing in with a username that does not exist answers as a wrong password does**, without hashing anything, so its answer comes sooner. Usernames are not hidden: signing up says when one is taken.
- **The session cookie** holds 32 random bytes; only their SHA-256 reaches the database. It is hidden from the page's scripts, sent only to this site (`SameSite=Strict`), sent only over HTTPS when `auth.cookie_secure` is on, and kept as long as a session can last at most; the database decides when a session ends earlier. `SameSite=Strict` also keeps it off the request that brings a person back from another site, which matters when Nextcloud sign-in is built: its callback will need a cookie of its own.
- **A request that changes something is refused when its `Origin` header names another site than `server.public_url`**, as a second guard beside `SameSite=Strict`. A request without one passes. From the agent's knowledge, not from a read, browsers send `Origin` with every request from another site and with every request of their own site that is not a GET or a HEAD. A consequence for anyone setting AIconman up: `public_url` must be the address in the browser's bar, scheme, host and port, or every change is refused.
- **A deleted account's folder** is removed after the database has deleted the account. If removing it fails, the failure is logged and the answer says `"folder_removed": false`; the account is gone either way.
- **The admin creates accounts only while password sign-in is on**, since such an account signs in with its first password.
- **A malformed request** is answered 400, `{"error": "request_invalid", "fields": [...]}`, like every refusal, rather than FastAPI's own 422.

**How it was checked.** `tests/backend/test_accounts.py`, 22 tests, each against a schema rebuilt for it, through the application in the test's process, each person a client with their own cookie and the site's own `Origin`: the options; a weak password and the rules it misses; the first account the admin; the cookie's attributes; signing in, failing, and signing out; a password typed in another Unicode form; no cookie and an unknown one; a request from another site refused, one without `Origin` passing; a malformed request; password sign-in switched off; signing out elsewhere; changing one's username, display name, theme and password; deleting one's account and its folder; a member refused administration; an account the admin creates having to change its password first; a reset; closing and reopening sign-up; making and giving up the admin role; deactivating; and deleting an account and its folder. Most lower scrypt's cost to 2^10 to keep the run short; the salt string carries the cost, so the path is the same. One runs at the real cost and reads what the database stored: the salt string with the real cost, a 32-byte hash that the password reproduces, and no trace of the password. All 46 of the backend's tests pass, with deprecation warnings as errors. Three copies with a rule broken each fail the test for it: no NFC, no check of `Origin`, and a cookie sent with `SameSite=Lax`.

## Added later on 2026-10-12, against `1974f52`: Z's review of the password accounts

Z staged the password accounts without committing them, with two changes to the agent's decisions above:

- **Symbols, spaces and pasted passwords.** Z: *"Symbol is anything that is not alphanumeric. Numbers don't count as symbols. Space should not be allowed in the password also if there is whitespace left when the user copy their passwords etc, it should be automatically removed."* So whitespace at either end of a password is removed before it is checked or hashed, at every step that takes one: signing up, signing in, changing it, and the admin's creating and resetting. Whitespace left inside is refused, as the rule `spaces`. A symbol is any character that is not a letter or a digit; whitespace, refused anyway, is not counted as one, so that the interface's checklist does not tick symbols for a password it refuses for its spaces. Trimming and NFC are one function, `passwords.normalized`, which both the rules and the hashing use.
- **The refusal's name.** Z: *"Wrong credentials" would be the right error.* The refusal of a wrong password and of an unknown username, one and the same, is now `wrong_credentials`, renamed from `sign_in_failed` in the schema, the backend and their tests by an announced `sed`.

**Checked:** three more tests, 49 in all: a password signed up with whitespace around it signs in with it and without it; a space inside is refused as `spaces`; and a password with digits and no symbols misses only `symbols`. The schema's 256 checks pass with the renamed key. Two copies with a rule broken each fail the test for it: no trimming, and spaces allowed.

## Added later on 2026-10-12, against `fdd5bb8`: connections

Z committed the password accounts as `fdd5bb8`, *"API work: passwords, sessions, accounts"*, cleared R-021, and: *"Connections next."* R-021 was read first (`dev/READING-LOG.md`, `the-backbone.md`).

**Built:** `aiconman/keys.py`, the connections' keys encrypted; `aiconman/servers.py`, checking a model server; `aiconman/connections.py`, the endpoints: the models a signed-in account may use (`GET /api/models`), and the admin's connections, their keys, their models' settings, checking one, and checking every one at once, the button Z asked for (`/api/admin/connections`, `/api/admin/models`); and `aiconman/refresh.py` with `install/refresh_models.sh`, the scheduled refresh, which cron runs every 30 minutes, as Z asked, through the line the manual gives.

**What the agent decided, for Z to keep or change:**

- **A connection's key is encrypted with AES-256-GCM** from the `cryptography` library, its key derived from `connections.encryption_key`, whatever text that is, by HKDF-SHA256; a stored key is a version byte, a random 12-byte nonce, and the ciphertext with its tag. A key the configured secret no longer opens fails the check as `key_undecryptable`. Whitespace around a key is removed, as around a password, and an empty key is no key. No endpoint returns a key.
- **A connection's base URL is what the protocol's paths are added to**: for the OpenAI-compatible protocol, the address its API is under, which usually ends in `/v1`; for Ollama's own API, the server's address. The key is sent as a bearer token to both.
- **Detection** asks `GET <base>/api/version` and takes a version for Ollama; otherwise `GET <base>/models`, and takes a list of models for the OpenAI-compatible protocol. An Ollama server given with `/v1` answers as the second, which works, but without Ollama's reports of what a model can do; the manual says to give Ollama's own address. The agent's first docstring said Ollama was tried first because it also serves the OpenAI protocol; the order does not decide that, and the docstring was corrected before handing over.
- **What a check reads**, from the reads: from Ollama, `/api/tags`, then `/api/show` for each model: it chats when its capabilities include `completion`, reads images when they include `vision`; other values are passed over, and with no capabilities both are unknown. Speech is false, Ollama having no transcription endpoint (R-002), and the window is left unknown, for the admin to set (Z's answer on gap 1). The window a loaded model runs with, which `/api/ps` gives (R-021), is not used: it would come and go as models are loaded and unloaded. From an OpenAI-compatible server, `/models`: whether a model reads images from llama.cpp's `input_modalities`, where given; whether it chats is left unknown, since `output_modalities` does not say (R-019). The window comes from llama.cpp's `GET /props`, its slot's `n_ctx`, but only from a server listing exactly one model: a router lists several, and a request to it can load a model for everyone using it.
- **A failed check is named by a key**: `unreachable`, `timed_out`, `unauthorized` (401 or 403), `http_<status>`, `unexpected_answer`, `not_recognized`, or `key_undecryptable`. A request to a server waits up to 10 seconds to connect and 30 for each answer.
- **Checking every connection** asks all the servers at once, then records the results one by one; a connection removed meanwhile is skipped. The scheduled refresh does the same, with no session, through `refresh_targets` and `refresh_record_check`. It prints nothing when it finishes: a server that does not answer is that connection's recorded error, not the refresh's, and only a failure of the refresh itself ends it with an error, which cron reports.
- **A connection is checked once it is saved.** The design's editor has *Check* beside *Save*; checking values not saved yet would need an endpoint of its own.

**How it was checked.** `tests/backend/test_connections.py`, 22 tests, against made-up servers answering in the test's own process through HTTPX's `MockTransport`, as the reads describe Ollama, llama.cpp and a plain OpenAI-compatible server; no request left the process, and none reached a real server. Without a database: a key coming back as it went in, encrypted differently each time, not held in the stored bytes, refused by another secret and when damaged; Ollama detected and its capabilities read, given with `/v1` answering as OpenAI-compatible; llama.cpp detected with its images and its slot's window; a plain server's names only; a server listing several models not asked for `/props`; a protocol given not detected; the key sent as a bearer token; and each failure named. Against the scratch database: a connection added, checked, and its models seen by a member; a key stored encrypted, never in any answer, sent to its server, and removed; a key the secret no longer opens; every connection checked at once, one of them down; the admin's window seen by members and a window of 0 refused; a connection renamed, refused a protocol and a taken name, and removed; a member refused every admin endpoint; the scheduled refresh recording every connection with no session; and `install/refresh_models.sh` running quietly. All 71 of the backend's tests pass. Three copies with a rule broken each fail the tests for it: `/props` asked of a router, no bearer token, and a refresh that records nothing.

## Added later on 2026-10-12, against `fdd5bb8`: Z's review of the connections

Z, on the agent's three decisions: *"1. Timeouts: (Not realistic! LOL! We are talking about people patching things together) 1 mins to connect and 5 mins for each answer or something is more realistic. The admin should set it in seconds on their end. 2. Good! 3. Yes, it's a good idea. Do these before we move on to Chat!"*

- **Each connection has its own two timeouts, in seconds, which the admin sets**: how long to wait for the server to accept a connection, 60 by default, and how long for each answer, 300 by default. The agent read *"the admin"* as AIconman's admin role, as everywhere else, and *"on their end"* as each connection, since each server is patched together differently. The defaults are written once, in `aiconman/servers.py`, and the backend fills them in when the admin gives none; the database requires both values, above 0, and has no defaults of its own, so that the two cannot disagree. `GET /api/admin/connections/defaults` gives them to the interface. Changing a connection takes both again: an edit that left one out would otherwise put it back to its default. Every request of a check carries its connection's timeouts, and the chat will use the same two.
- **The names of a failed check stay.**
- **Checking values not saved yet**: `POST /api/admin/connections/try` checks what the editor holds, a base URL, a protocol, timeouts, and the key typed in it, or, when none is typed and the connection is saved, its saved key; it records nothing. With no connection row to stand for the admin's right to it, it asks the database first through `admin_confirm`, which refuses anyone but an active admin.
- **A base URL that is not an `http` or `https` address with a host** fails a check as `base_url_invalid` before any request. An address the database has saved always passes; this is for values not saved yet, which nothing else has checked. Through a made-up transport, HTTPX itself accepted an address with a space or `ftp://`, and raised a plain `ValueError` for one without a scheme or a host.

**Checked:** the schema gained the two columns and `admin_confirm` (`the-database.md`); the existing calls in the schema's tests gained the timeouts by an announced `sed`, and the tests gained checks of the timeouts and of `admin_confirm`, with a helper, `pg_temp.passes`, for a call that must not be refused. A first version checked `admin_confirm(...) IS NULL`, which failed: a function returning `void` is not NULL. 265 schema checks and 76 backend tests pass: every request carrying its connection's timeouts, the admin's own timeouts reaching the server, an address that is not one refused before any request, an edit refused without its timeouts, values checked before saving, with a typed key and with the saved one, recording nothing, and a member refused both new endpoints. Two copies with a rule broken each fail the tests for it: requests without their timeouts, and the saved key used over a typed one.

## Added later on 2026-10-12, against `05038e0`: chat

Z committed the connections as `05038e0`, *"API work: connections"*, settled Ollama's window (*"Your solution is correct."*: `num_ctx` is sent only for a window the admin set, and 4096 is assumed otherwise), and: *"Chat comes next."* Two facts the chat needs for llama.cpp are not in what was read: which field limits a reply's length, and how a stream carries a model's reasoning. R-022 proposes reading them; until then the chat follows the OpenAI reference.

**Built:** `aiconman/relay.py`, speaking both protocols as the reads describe them, and `aiconman/conversations.py`, the endpoints: one's own conversations, their title, model and settings, and deleting them (`/api/conversations`); the path a conversation shows (`GET /api/conversations/{id}/messages`); choosing a version (`POST /api/messages/{id}/choose`); and sending a message and regenerating a reply, each streaming the reply back. The schema's `model_access` now also gives a model's window (`the-database.md`).

**What the agent decided, for Z to keep or change:**

- **A reply streams to the browser as server-sent events**: `user`, with the id of the person's message, when the request added one; `delta` for each piece, with its text and reasoning; and at the end `done`, with the reply's id, state and counts, or `failed`, with its id and error. The browser reads them from the response of its POST, since the browser's own `EventSource` can only GET.
- **A reply is stored when it ends**, as `complete`; as `failed`, with what had arrived and the error; or as `stopped`, with what had arrived, when the browser goes away before the end. **Stop is the browser going away**, closing the request, with no endpoint of its own: it needs no memory of running replies in the backend, so it works however many processes run it; a page reloaded mid-reply stops it the same way. The store is shielded from the cancellation that stops the reply, with `anyio`, which Starlette and HTTPX bring in and is now used directly.
- **What the model is sent**: the system prompt, when there is one, then the path to the person's message, leaving out failed replies, whose text is empty or broken off; a stopped reply goes as far as it got. To the OpenAI-compatible protocol, `stream_options.include_usage`, and the output limit as `max_completion_tokens`, the reference's name; to Ollama, the window as `options.num_ctx` only when the admin set one, the output limit as `options.num_predict`, and no `think`, so the model's own default holds. Ollama's `thinking` is the reply's reasoning; an OpenAI-compatible server's reasoning waits for R-022.
- **A failed reply's error** is a key, `unreachable`, `timed_out`, `unexpected_answer`, `http_<status>`, `server_error` for an error within a stream, or `key_undecryptable`, followed, when the server said why, by a colon and its words: an error's `message` where it has one, its text otherwise (Z's answer on gap 5), at most 1000 characters.
- **A conversation without a usable model refuses a message before anything is added to it**: `no_model` when it has none, and the database's refusals for a model not found or with no protocol.
- **Regenerating** takes a person's message on the path the conversation shows, and streams another reply to it; the earlier one stays. **Editing** is sending another message after the same reply.
- **The first message of an untitled conversation gives it its title**: its first line with text, its spaces run together, at most 60 characters.
- **Not in this step**: images in a message, which wait for uploads, with the files; and the context meter, the count of the conversation and the draft against the window, which comes next.

**How it was checked.** `tests/backend/test_chat.py`, 13 tests against the scratch database and made-up servers in the test's own process: a conversation and its settings, refused to another person; a message sent, its reply streamed as events and stored with its model, connection and counts, the request's exact body, and the title made; the system prompt, the history and the output limit sent; Ollama's reasoning stored, and `num_ctx` sent only once the admin set a window, with `num_predict`; a server's error, a failed reply left out of what follows; an error partway, keeping what arrived; a server that does not answer; regenerating, versions, and choosing the earlier one; editing; nothing added without a usable model; another person refused; and a reply stopped, both by cancelling the task that reads it and by closing it after its first piece, stored as stopped with what had arrived. All 89 of the backend's tests pass. Three copies with a rule broken each fail the tests for it: failed replies sent as history, a stopped reply not stored, and `num_ctx` always sent.

**Not checked:** a browser going away under Uvicorn, where Starlette cancels the reply through its own task group, which keeps cancelling until a scope is shielded; the tests cancel it as plain asyncio does. Checking that needs a server on a port of its own, which waits for Z's answer on a port for the agent's tests.

**Added later on 2026-10-12:** Z, on the port: *"Again 8644 was the logical choice, I should have been clear about this. Of course you can use it."* The agent had proposed 8644 on 2026-10-11, and recorded it as not taken up when Z did not answer. `CLAUDE.md` now names 8644 as the port of the agent's test servers. The check of a browser going away under Uvicorn is the next step of the chat, after the compaction of the agent's context Z asked for.

## Added later on 2026-10-12, against `05038e0`: R-022 and the context meter

After the compaction, Z: *"R-022 cleared. context calculator next."* R-022 was read first (`dev/READING-LOG.md`, `the-backbone.md`). The chat is still not committed, so this stage sits in the same uncommitted tree.

**What R-022 changed in the chat:** an OpenAI-compatible server's reasoning is read from each choice's `delta`, in `reasoning_content`, beside `content`, and kept as the reply's reasoning, as Ollama's `thinking` is. Where in a chunk the field sits is the agent's reading, not the README's (gap 2 in `the-backbone.md`). The output limit is still sent as `max_completion_tokens`, which the README neither confirms nor rules out (gap 1). No reasoning option is sent, so the server's own setting holds, as with Ollama's `think`.

**Built:** `aiconman/meter.py`, the count and the window; `POST /api/conversations/{id}/count`, in `aiconman/conversations.py`; in `aiconman/relay.py`, the count of a request by llama.cpp's `input_tokens`; in `aiconman/servers.py`, the check finding whether a server counts; and the schema's `models.counts_tokens`, which `model_access` gives (`the-database.md`).

**What the agent decided, for Z to keep or change:**

- **The count is exact only where the last check found the server counting.** A check asks an OpenAI-compatible server that lists exactly one model to count a short chat request at `<base>/chat/completions/input_tokens`, and records whether it answered with a count. A server listing several models is not asked, as it is not asked for `/props`: a request to a router can load a model for everyone using it, and a person opening a conversation would load its model before sending anything. The meter asks only a server recorded as counting, so a server without the endpoint is not sent a failing request each time the meter updates. A server that starts counting is found at the next check, by the admin or the scheduled refresh.
- **The exact count is of the request the chat would send**: the same body, built by the same function, posted to `input_tokens` instead of `chat/completions`. A test compares the two bodies.
- **The estimate is a token for every 4 bytes of the messages' text in UTF-8**, rounded up. This is the agent's choice, from its own knowledge rather than a source: in English, about four characters make a token; bytes rather than characters, so that text whose characters take several bytes, and usually more tokens each, is undercounted less. It leaves out what a chat template adds around each message.
- **A count the server does not give** -- it does not answer, refuses, or the key no longer opens -- **falls back to the estimate**, marked as not exact. The answer does not say why.
- **The window** is the model's, as the admin set it or the server reported it. For an Ollama model with neither, 4096, marked as assumed (Z's answer on the Ollama window). For any other server with neither, it is unknown, and the answer gives none.
- **The endpoint takes what sending takes**, `content` and `parent_id`, and counts what sending them would send: the system prompt and the path to `parent_id`, which must be a reply on the path the conversation shows, or no path when it is null; then the draft, when it has text. An empty draft counts the conversation alone, and nothing at all counts 0, exactly, without asking the server. It answers `tokens`, `exact`, `window` and `window_assumed`, and refuses what sending refuses: `no_model`, a model the last check did not find, another person's conversation, and `parent_invalid`.
- **When the interface asks**, on opening a conversation, as the draft changes, or after a reply, is the frontend's to decide. Each ask of a server that counts is a request to it.
- **Not counted:** the room the reply will take. The meter shows what the conversation and the draft take, as the design has it.

**How it was checked.** The schema's tests gained five checks, 270 in all: a new model recorded as counting, one checked again, one a failed check leaves as it was, one no longer counting, and a value that is not true or false refused. The backend's tests gained six, 95 in all, against the made-up servers, where llama.cpp counts a request as 100 tokens and 10 for each message, which no estimate gives: an OpenAI-compatible server's reasoning streamed and stored; a check asking a single model's server to count and recording it, a server that does not count recorded so, and a router asked neither for `/props` nor for a count; an exact count with the key sent, its body the same as the send that followed; the parent's rules and the refusals, and nothing counted without a request; an estimate for Ollama, by bytes and not characters, with 4096 assumed and then the admin's window, and for a server not counting, with no window and no request; and the estimate when the counting server does not answer. The install tests pass.

Seven copies with a rule broken, each run against the test file that covers its rule, each fail only the test that checks that rule: the estimate by characters; a count of a body other than the chat's; every single model recorded as counting; reasoning read from another field; every OpenAI-compatible server asked to count; 4096 assumed for every server; and a check that does not update `counts_tokens`. The first run of the copies also failed the refresh script's test and could not run the schema's: the copies had no `.venv`. With the repository's linked into each, only the intended tests failed.

**Not checked:** a real llama.cpp server's count, which the made-up one gives as R-019 describes; the estimate against any real tokenizer; gaps 1 and 2 of R-022; and, still, a browser going away under Uvicorn.

**For Z's database:** the schema changed, so `aicm_db` takes it through `install/build_schema.sh --rebuild`, which dumps it first. That is Z's to run.

## Added 2026-10-13, against `b4680e1`: the chat's two readings of llama.cpp, confirmed

The project is LMconman now (`the-rename.md`). Measured on a real llama.cpp server through llama-serve's smoke test (`the-backbone.md`, 2026-10-13): the output limit sent as `max_completion_tokens` holds, and a stream carries the reasoning in each choice's `delta.reasoning_content`. `lmconman/relay.py` already did both, so nothing changes in it. llama.cpp's errors outside a stream carry `error.message`, which `relay.py` shows. Its errors within a stream are still not seen.

## Added later on 2026-10-13, against `97c13c9`: a browser going away under Uvicorn, and the chat finished

Z committed llama-serve's work as `97c13c9`, *"llama-serve work complete"*, and: *"You can continue with disconnect check. Also we can finish the chat work."*

**The check.** A new test in `tests/backend/test_chat.py` serves the application with Uvicorn on 127.0.0.1:8644, the port of the agent's test servers, inside the test's own process and only while it runs; the made-up model server sends one piece of a reply and then waits. A browser, an HTTPX client over a real connection with the person's cookie, sends a message, reads up to the first piece, and closes the connection. The reply is stored as `stopped`, with the piece that had arrived. This is the path the two earlier stop tests could not reach: there Starlette notices the browser has gone, and cancels the reply through its own task group. The test passes; the whole backend suite, 96 tests, passes; nothing listens on 8644 before or after.

**Two copies with the stop path broken**, each run against the chat tests, each differing from the code in exactly the two lines shown by `diff`:

- **The store on stop without `anyio`'s shield:** the new test fails, the reply never stored within five seconds; the two earlier stop tests still pass. So under Uvicorn and Starlette the shield is what lets a stopped reply be stored, as the chat's decision assumed, and only the new test shows it.
- **No store on stop at all:** all three stop tests fail.

**The end of the stage.** The pass over the comments the chat and the meter added, by the search `CLAUDE.md` gives, found no clause to move to the notes: of its three hits, two are in the schema of the database's stage, saying what a reply keeps its model's name for and what the backend does with a returned path, and one says why `load_tests` lists the stop tests.

**The chat is finished**, apart from what was always another stage's: images in a message, with the files. What it has not seen is how llama.cpp or an OpenAI-compatible server reports an error within a stream; `relay.py` takes one as `server_error`, with the server's words.

To run the check: `LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p test_chat.py`, with 8644 free.

## Added later on 2026-10-13, against `68a0d39`: speech and files, the plan, and files

Z committed the finished chat as `68a0d39`, *"API work: chat finished"*, and: *"Rest of the backend is next"*. The agent proposed the next stage, speech and files, in three steps, each reviewed before the next: files (uploading, listing, reading and deleting one's own); images in messages; and speech, through the OpenAI transcription endpoint, for the *Transcribe* screen and the microphone in the chat box. It asked two questions and proposed five decisions. Z: *"1. all of them 2. Agreed on not keeping the mic recording. I like your other decisions. Go on/"*. So:

- **Every image on a conversation's path is sent again** with each later message, to a model that reads images.
- **The *Transcribe* screen keeps the audio and its transcript as files**; a recording made with the microphone in the chat box is transcribed into the input and not kept.
- **An upload's size is limited** by a setting, `storage.max_upload_mb`, 25 by default.
- **Images are PNG, JPEG or GIF**, recognized by their bytes; llama.cpp's documentation lists those and not WebP (R-022), and converting or resizing would need an image library not approved, so the browser converts anything else before it uploads.
- **No thumbnails are made on the server**; the browser scales the image it has.
- **The context meter leaves images out of its count**, and says so: counting one exactly could make a server run its vision step at every update.
- **Attaching an image to a model known not to read images is refused**; to one whose reading is unknown, it is sent.

**Step 1, built:** `lmconman/files.py`, the endpoints `GET /api/files`, `POST /api/files`, `GET /api/files/{id}` and `DELETE /api/files/{id}`; `storage.max_upload_mb` in `lmconman/config.py` and the configuration's template; and the statuses of three refusals in `lmconman/app.py`.

**What the agent decided, for Z to keep or change:**

- **An upload is the request's raw body**, with the file's name in the query, not a multipart form. It is written to disk as it arrives, and refused as `file_too_large` (413) the moment it passes the limit, and at once when its declared length already does; a multipart form is parsed whole before an endpoint sees it, so its size could only be judged after the disk had taken it all. The browser sends a file as a body with one call.
- **Only images are uploaded in this step.** Audio arrives with its transcription, in the third step, which stores it.
- **The type is the bytes'**: a PNG, JPEG or GIF signature at the start, else `file_type_invalid` (415), an empty body included. The type stored and served is the one found, never the name's or the browser's.
- **An image is stored at `images/<32 random hex digits>.<extension>`** in the account's folder, written first under `.part` and renamed once whole, then recorded; whatever fails along the way leaves no file behind. The name the person gave is kept for showing and downloading, without its folders or control characters, and `image.<extension>` when nothing is left of it.
- **The database is asked only before and after the body arrives**, not held open while it does: whether the session may act, then the record.
- **Reading a file** answers an image to be shown in the page and anything else to be downloaded, under its given name, with `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox`, so that nothing served from a person's files can act as a page. A record whose file is gone from disk is `file_missing` (404).
- **Deleting a file** removes its record, which detaches it from its messages, then the file on disk; if the disk refuses, that is logged and the answer says `"removed": false`, as for an account's folder.

**How it was checked.** `tests/backend/test_files.py`, 7 tests against the scratch database and its storage folder, removing the accounts' folders after each: an image uploaded, listed, read with its headers, and deleted from the record and the disk; the type taken from the bytes, a JPEG named `.png` and a GIF with no extension, and an SVG and an empty body refused; a name's folders and control characters dropped; an upload over a limit of 1 MB refused, by its declared length and when streamed without one, leaving nothing on disk, and one at the limit taken; another person refused reading and deleting; a file gone from disk; nothing without a session. `tests/backend/test_config.py` gained two: the limit's default and a value, and a limit below 1 refused. All 105 of the backend's tests pass. Four copies with a rule broken each fail the tests for it, their diffs printed first: no limit while the body streams; any bytes taken as an image; a refused upload's partial file left; and a name's folders kept.

**Not checked:** an upload through a real Uvicorn server and a browser; the tests send it through the application in their own process.

**Added later on 2026-10-13: step 2 waits on one fact.** Z: *"Continue"*. Images in messages need, for the OpenAI-compatible protocol, the fields of a text part beside an image part in one message; what was read records the image part, through llama.cpp's README (R-022), but not the text part (R-006). Under the rule on gaps, step 2 stops there, and R-024 proposes reading it from the OpenAI reference. Everything else of the step is designed above.

## Added later on 2026-10-13, against `68a0d39`: step 2, images in messages

Z cleared R-024, and it was read (`dev/READING-LOG.md`): a text part is `{"type": "text", "text": ...}`; an image part is `{"type": "image_url", "image_url": {"url": ..., "detail": ...}}`, its `url` *"Either a URL of the image or the base64 encoded image data"*, of the format URI; `detail` is optional, `auto`, `low`, `high` or `original`, its default in a guide not read.

**Built:** `model_access` gives whether a model reads images, the admin's value over the reported one (`the-database.md`); sending a message takes `file_ids`, the images attached to it; sending, regenerating and counting carry the images on the path; and the relay sends them in each protocol's shape.

**What the agent decided, for Z to keep or change:**

- **An image goes to an OpenAI-compatible server as the message's parts**: its text first, when it has any, then each image as a `data:<type>;base64,` URL, the form llama.cpp's README gives (R-022) for the URI the reference asks for; `detail` is left out, so the server's default holds. A message without images keeps its text as a plain string, as before. **To Ollama**, a message's images are a list of base64 strings beside its text (R-018).
- **What the model is sent is made before the person's message is added**: the attachments checked, the path's images read from disk and encoded. So a refusal or an image missing from disk (`file_missing`) leaves nothing half added. A message follows a reply on the path the conversation shows, as the count already asked; a reply on another version of the conversation is `parent_invalid` for a message too now, where before the database would have taken it. Sending and counting make the path the same way.
- **What may be attached** is one's own images: another person's file is `no_such_file`, one of another kind `file_not_an_image`, and any image to a model known not to read images `model_reads_no_images`, each before anything is added.
- **A model known not to read images** is sent a conversation's earlier messages without their images; one whose reading is unknown is sent them.
- **The meter** counts the text alone, sending the server's count no image, and answers `images_left_out`, the number of images on the path and attached to the draft. Its `exact` still says whether the text's count is the server's.
- **Images are read whole into memory** for each request, as many as the path holds, each up to the upload limit.

**How it was checked.** `tests/backend/test_chat.py` gained seven tests, against the made-up servers, with images uploaded through the files' endpoint: an image sent to llama.cpp as parts, stored with its message, and counted on its file; every image on the path sent again, with a regenerated reply, and a message that is an image alone; Ollama's images as base64; a model known not to read images, refusing a new one and sent the text alone; another person's file and a file of another kind refused; an image gone from disk refused before anything is added; and the meter's count, with two images left out of it and none in the request it counted. The meter's three earlier tests gained `images_left_out`. The schema gained a check of `model_access`'s images. The schema's 271 checks, both install tests and the backend's 112 tests pass. Five copies with a rule broken each fail the tests for it, their diffs printed first: the path's images not sent again; the text part dropped; Ollama's images dropped; no refusal for a model known not to read images; and its images sent to it anyway.

**Not checked:** an image sent to a real server. A model on Z's llama.cpp instance that reads images would show it; its three models read text alone, by the agent's own knowledge of them, which no check has confirmed.

## Added later on 2026-10-13, against `68a0d39`: step 3, speech

Z rebuilt `lmcm_db` for step 2, and: *"db is rebuilt, restart the server. Continue to step 3"*. The agent stopped the server on 8642, the process it had started, and started it again (log rows `008B`, `008C`).

**Built:** `lmconman/speech.py`, with `POST /api/transcriptions`, the *Transcribe* screen's, and `POST /api/dictations`, the microphone's; in `lmconman/relay.py`, the transcription request; in `lmconman/files.py`, audio recognized, and the receiving of an upload shared by both kinds of file; and `model_access` gives whether a model transcribes speech (`the-database.md`).

**What the agent decided, for Z to keep or change:**

- **Two endpoints, one for each way in**: a transcription keeps the audio, at `audio/<random name>.<extension>`, and its transcript, a UTF-8 text file at `transcripts/<random name>.txt` named after the audio, recorded in one transaction, so that both are kept or neither; a dictation gives the text and keeps nothing, the audio on disk only while it is transcribed (Z's answer on recordings).
- **The audio arrives as an upload does**: the request's raw body, written as it comes, refused as `file_too_large` past `storage.max_upload_mb`. It is recognized by its first bytes as WAV, FLAC, Ogg, WebM, MP4 or MP3, the formats the transcription endpoint lists (R-006); anything else, AAC's own stream among it, is `file_type_invalid`. The signatures are the agent's own knowledge of those formats, not something read for this project. The type found names the file sent to the server, `audio.<extension>`.
- **The request to the server** is a form of the file, the model, the language when given and `json` as the answer's format, and its answer's `text` is the transcript (R-006). The key and the timeouts are the connection's, as for a chat.
- **Who is asked:** a model on an Ollama connection, whose protocol has no transcription endpoint (R-002), and a model known not to transcribe are refused as `model_does_not_transcribe` before the audio arrives; a model not known either way, as a plain OpenAI-compatible server's are, is asked. A language is two lowercase letters, an ISO-639-1 code (R-006), or `language_invalid`.
- **A transcription that fails** is `transcription_failed`, answered 502, with the server's words as its `reason`, written as a failed reply's error is, and keeps nothing.

**How it was checked.** `tests/backend/test_speech.py`, 8 tests against the made-up servers, of which the plain OpenAI-compatible one now transcribes and the crashing one fails every transcription: a transcription keeping both files, the request's fields, the connection's key sent, and both files read back; a dictation keeping nothing, without a language; each format recognized, and AAC, text and an empty body refused; models that do not transcribe refused before the audio, an Ollama one even when the admin marks it as transcribing; a failed transcription keeping nothing; a language that is not a code; audio over the limit, declared and streamed; and no session. The schema gained a check of `model_access`'s speech. The schema's 272 checks, both install tests and the backend's 120 tests pass. Five copies with a rule broken: the dictation's audio kept, the language not sent, a failed transcription's partial file left, and AAC taken for MP3 each fail the tests for them; the Ollama connection not refused passed at first, since an Ollama model is recorded as not transcribing and the speech check refused it anyway. A test of an Ollama model the admin marks as transcribing was added, and with it that copy fails too.

**Not checked:** a transcription by a real server. Z's Hailo gateway serves the endpoint (`the-backbone.md`), and would show it.

**Speech and files is built**, its three steps uncommitted. `lmcm_db` takes `model_access`'s new column through one more rebuild, which is Z's to run, and the server on 8642 runs step 3 only after it is restarted.

## Added 2026-10-14, against `79e11a0`: Nextcloud sign-in, proposed

Z committed the frontend's fourth stage, and: *"Nextcloud login next."*

**What exists already.** The database signs up, signs in, links and unlinks an identity (`db/accounts.sql`), refusing an identity linked to another account, a second Nextcloud for one account, a deactivated account, sign-up while it is closed, and removing an account's last way in. The configuration makes Nextcloud's three addresses and the callback's address, `server.public_url` followed by `/auth/nextcloud/callback` (`the-database.md`, 2026-10-12). The sign-in card's *Sign in with Nextcloud* leads to `/auth/nextcloud` while `auth.nextcloud_login` is on (`the-frontend.md`).

**What the stage would build:**

1. **The flow:** `/auth/nextcloud` sends the browser to Nextcloud's authorize address; Nextcloud sends it back to the callback, which exchanges the code for a token, asks Nextcloud who signed in, and then signs that account in, or opens sign-up, or says why not.
2. **Signing up through Nextcloud:** a Nextcloud user with no account chooses a username, while sign-up is open; with it closed, a red band says to ask the administrator for an account (`the-interface.md`, 2026-10-11).
3. **Linking and unlinking** Nextcloud in profile settings, the section the fourth stage left out.
4. **The manual's step** for registering LMconman in Nextcloud.
5. **Checks** against a made-up Nextcloud: its answers to the backend come from the test's own process, as the made-up model servers' do, and the page a browser is sent to is served by the test's application on 8644, so no other port is needed. The check against a real Nextcloud is Z's, with a client Z registers and secrets the agent never sees.

**What the agent would decide, unless Z says otherwise:**

- **Nextcloud's token is used once**, to ask who signed in, and never stored, since R-017 found that it gives full access to the person's Nextcloud files.
- **The identity is Nextcloud's unchanging id for the user**, and its name to show is kept as the label profile settings and administration show. An account made through Nextcloud takes that name as its display name.
- **The flow's `state` is random**, kept in a cookie of its own for a few minutes, signed with `auth.state_secret` and sent back only to LMconman, and checked against the `state` Nextcloud returns. The cookie is `SameSite=Lax`, since the session cookie's `Strict` keeps a cookie off the request that comes back from Nextcloud. Whether a browser keeps the session cookie set on that request is checked by the flows, not assumed.
- **Sign-up through Nextcloud waits ten minutes** for the username, as in Z's other project, in a second signed cookie holding who Nextcloud verified.

**The facts it needs.** R-028 is written in `dev/READING-LOG.md` for Z to clear: OAuth 2.0's authorization code grant from RFC 6749, and Nextcloud's documentation on the signed-in user's profile and on registering a client. Z's other project signs in through Nextcloud already, and the plan since 2026-10-11 has been to reuse its sign-in here (`product-brief.md`); reading its provider code waits for Z.

## Added 2026-10-14, against `79e11a0`: the Nextcloud sign-in of Z's other project

Z: *"You can read my other project's Nextcloud sign-in. I think that would be the easiest deployment, as I already developed it once. Check the other project and let me know if we still need R-028."*

**What was read**, from 21:37 to 21:38: that project's tracked files, listed by name; its authentication module's outline, its top, where its settings and cookies are defined, the handler that starts the flow, the callback, and the function that writes its session cookie, after a search of those lines for a secret written into the code found only setting names and the names of its signers' salts; and its README's lines on Nextcloud's OAuth client. Not its environment file, and nothing else.

**What it does:**

- **Starting:** a random `state` of 24 bytes, URL-safe; the browser sent to the authorize address with `client_id`, `response_type=code`, `redirect_uri` and `state`; and the `state` kept in a cookie signed with `auth.state_secret`, for 600 seconds, hidden from scripts, `SameSite=Lax`, and HTTPS-only when the configuration says so.
- **The callback** refuses a missing or expired cookie, a `state` different from the cookie's, and a missing `code`. It posts a form to the token address with `grant_type=authorization_code`, the `code`, `redirect_uri`, `client_id` and `client_secret`, and takes `access_token` from the answer. It then asks the profile address once, with `Authorization: Bearer` and the token, `OCS-APIRequest: true`, which its comment says Nextcloud requires or answers with HTML or a 401, and `Accept: application/json`. The user's id is `ocs.data.id`; it also takes `ocs.data.email`. The token is never stored or logged.
- **Then:** an account that may not sign in, deactivated, is told so. An identity with no account, while sign-up is open, gets a second signed cookie holding who Nextcloud verified, for 600 seconds, and the page that asks for a username; with sign-up closed, it is told to ask an admin. A known account gets a session, whose cookie is `SameSite=Lax`, and is sent to `/`.
- **Its errors** are plain text with a status, not pages.
- **Registering:** its README says the client is registered in Nextcloud's Security settings, and that the redirect address must match the registered one byte for byte.
- **It signs its cookies with itsdangerous**, a library not on LMconman's approved list.
- **It reads no name to show** from the profile.

**What follows for LMconman, as the agent proposes it:**

- **R-028 is not needed.** What it sought is in the code above, as it works against Z's Nextcloud, apart from a name to show. Without one, an identity's label is the Nextcloud user's id, and an account made through Nextcloud takes its chosen username as its display name until the person changes it, as the database already does when the display name is empty. A name from Nextcloud's profile would need R-028's part on the OCS API.
- **The callback does not sign anyone in.** LMconman's session cookie is `SameSite=Strict`, where that project's is `Lax`, and the request back from Nextcloud comes from another site. The callback checks `state`, asks Nextcloud who it is, and hands that to the page in a signed cookie for ten minutes; the page then signs in, signs up with a username, or links, by a request of LMconman's own, whose answer sets the session cookie. A refusal comes back as a red band through the refusals the API already has, and nothing depends on how a browser treats a `Strict` cookie set on a request from another site.
- **Linking from profile settings** goes the same way: the page asks the backend to link the identity Nextcloud verified to the account signed in.
- **The cookies are signed with Python's own `hmac`**, SHA-256 over the value and the time it was made, rather than adding itsdangerous, unless Z approves itsdangerous.

## Added 2026-10-14, against `79e11a0`: sessions of 180 days, and Nextcloud only for accounts that exist

Z: *"One thing about NC login, make sure the login cookie lasts a long time. This is local so logging in 6 months is OK."* The template's session lengths are now 180 days without use and 180 days in any case, `idle_minutes: 259200` and `absolute_hours: 4320`, where they were 30 and 90 days, and the manual says so. They apply to every session, however it began. A `config/config.yml` made earlier keeps its own values until they are changed there.

Z: *"Nextcloud user id can be shown in profile settings "Connected to Nextcloud as: userid" or something. We won't use it as username or anything here."* So an identity's label is the Nextcloud user id, shown in profile settings, and used for nothing else.

Z: *"One thing we might want to do different here might be to setup the account with password first then connecting account to Nextcloud and be able to login anytime. But not sign up with it."* So nobody signs up through Nextcloud. An account is made with a password, by its owner or by the admin, connects Nextcloud in profile settings, and from then on can sign in with Nextcloud as well. A Nextcloud user with no account connected is told to sign in with a password and connect Nextcloud in profile settings. This replaces *Sign up with Nextcloud* in `the-interface.md` (2026-10-11), and the sign-up card proposed above is not built.

**What follows:**

- The database's `sign_up_identity` is no longer called.
- Every account has a password, so unlinking Nextcloud is never refused as the account's last way in.
- With no sign-up through Nextcloud, password sign-in turned off would leave new accounts, and accounts not yet connected, no way in. Raised with Z.

## Added 2026-10-14, against `79e11a0`: signing up through Nextcloud, allowed again

Z, answering the point on password sign-in: *"You're right. I think my decisionin the last round was wrong. If the user does not want to set up passwords it should be allowed. My bad. Nextcloud sign up should be allowed."*

So signing up through Nextcloud is back as `the-interface.md` drew it on 2026-10-11: a Nextcloud user with no account chooses a username while sign-up is open, and with it closed is told to ask the administrator for an account. An account made that way has no password until its owner sets one in profile settings. What the section above says follows from no sign-up through Nextcloud no longer holds: `sign_up_identity` is used; unlinking Nextcloud is refused while it is an account's only way in; and password sign-in can still be turned off, as the configuration allows. The sessions of 180 days, and the Nextcloud user id shown in profile settings, stand.

## Added 2026-10-14, against `79e11a0`: Nextcloud sign-in built

Z, on signing the cookies: *"hmac vs itsdangerous. hmac is fine."*

**Built:**

- **`lmconman/signed.py`:** a value and the time it was signed, as JSON in URL-safe base64, with an HMAC-SHA256 of both and the value's purpose, made with `auth.state_secret`; a value signed for one purpose, changed, or older than its age is refused.
- **`lmconman/nextcloud.py`:** `/auth/nextcloud` sends the browser to Nextcloud's authorize address with a random `state`, kept with what the trip is for, signing in or connecting, in a signed cookie for ten minutes. `/auth/nextcloud/callback` checks the `state`, exchanges the code at the token address, asks the profile address once, with `OCS-APIRequest: true`, who the token's user is, and drops the token; it hands the Nextcloud user's id to the page at `#/nextcloud` in a second signed cookie, for ten minutes. A failure on the way back sends the browser to `#/nextcloud?failed=` with its key: the state wrong or too old, Nextcloud refusing, or Nextcloud failing or unreachable. The page then asks the API: `GET /api/auth/nextcloud/verified`; `POST /api/auth/nextcloud/sign-in`; `POST /api/auth/nextcloud/sign-up` with a username; `POST /api/me/nextcloud` to connect the account signed in, and `DELETE` to disconnect it. Both cookies are named after `auth.cookie_name`, `SameSite=Lax`, hidden from scripts, and HTTPS-only when the session cookie is.
- **The interface:** the page at `#/nextcloud`, which finishes the trip: it signs in, asks a new Nextcloud user for a username while sign-up is open, connects and opens profile settings, or says why not, offering *Try again* where going to Nextcloud again can mend it; and a *Nextcloud* section in profile settings, *Connected to Nextcloud as* the user's id with *Disconnect*, or *Connect to Nextcloud*, shown while Nextcloud sign-in is on or the account is connected. The refusals have words of their own.
- **The manual:** *Signing in with Nextcloud*, on registering LMconman in Nextcloud, configuring it, Apache and the `Authorization` header, how people use it, and what LMconman keeps, from Z's other project's README and from R-017.

**What the agent decided, for Z to keep or change:**

- **Nextcloud is asked for nothing but who signed in**, and its token is dropped once that is known.
- **The cookies' names are made from `auth.cookie_name`**, so that two LMconman on one host, whose cookies a browser shares across ports, keep them apart.
- **A request to Nextcloud may take 15 seconds**, as in Z's other project.
- **Profile settings show the *Nextcloud* section while Nextcloud sign-in is on, or the account is connected**, so that an account can disconnect after the administrator turns Nextcloud sign-in off.
- **The account's "Signs in with" line says *Nextcloud*** without the user's id, which the *Nextcloud* section shows.

**How it was checked.**

- `tests/backend/test_signed.py`, 6 tests needing no database: a value back, another secret or purpose, a changed value or signature, an age passed, a time too far ahead, and anything else, garbage included.
- `tests/backend/test_nextcloud.py`, 14 tests against the scratch database, with a made-up Nextcloud in `tests/backend/fake_servers.py` that exchanges each code once, for the made-up client only, and gives the profile only with `OCS-APIRequest: true`: the start and its cookie; a `state` wrong, from another browser, or too old; a refusal at Nextcloud told apart from a Nextcloud that fails or is unreachable; signing up with a username and no password, and the first account the admin; signing in, with the session cookie; sign-up closed; a username taken or invalid, the hand-off kept; a deactivated account; the hand-off's ten minutes; connecting and disconnecting; connecting without a session; one Nextcloud user to one account and one account to one Nextcloud user; Nextcloud kept while it is the only way in; and Nextcloud sign-in off.
- Nine copies of the backend, each with one rule broken, fail those tests: the header dropped, any `state` taken, the cookies never cleared, the state cookie `Strict`, the client's secret not sent, the hand-off lasting for ever, connecting taken for signing in, the signature not checked, and the purpose left out of it.
- `node --test tests/web/`: 41 tests, one of them new, on `#/nextcloud` and its `failed=`.
- `dev/render/shots.py` turns Nextcloud sign-in on, with the made-up Nextcloud, and an authorize page of its own served beside the application; `--flows` goes through 45 steps, 8 of them new: connecting alex's account, signing in with it, a new Nextcloud user signing up, *Disconnect* refused as the only way in, sign-up closed, a refusal at Nextcloud, a Nextcloud user connected to another account, and disconnecting. Two copies of the interface, each with one rule broken, fail at their step: the username card shown with sign-up closed, and profile settings not redrawn after *Disconnect*. It renders 280 screens; the new ones are the username card, a refusal at Nextcloud, and profile settings at the *Nextcloud* section, and the sign-in card now has *Sign in with Nextcloud*. The agent looked at each in the four themes at both widths.
- All 147 backend tests pass.

**Found while checking, and fixed: a check that could not fail.** The flows first sent the browser to a made-up authorize page at LMconman's own address, which sent it straight back. A copy whose state cookie was `SameSite=Strict` passed them, so they could not tell whether the cookies survive the trip back from another site. Serving the page at `localhost:8644`, another site than `127.0.0.1:8644` to the browser, was not enough either: while the page redirected at once, the browser still counted the trip as begun on LMconman's page, and the `Strict` copy passed again. With the made-up page a page of its own, which sends the browser on by itself as a real Nextcloud's page does, the `Strict` copy fails at the first Nextcloud step, and the code as it is passes. The runner for that copy is in the agent's scratchpad.

**Slips:** the Write tool turned the `\u00e9` escapes of a test into the character itself, as it had before (`the-frontend.md`); they were written back by an announced `sed` on that one line. The Edit tool then did the same to the escape in this very line as it was written; the ASCII check before handing over found it, and it was written back the same way.

**Not checked:** a real Nextcloud, whose check is Z's, with a client Z registers and secrets the agent never sees; a Nextcloud behind Apache; and browsers other than Chromium. Z's server on 8642 has had the code since it reloaded with it, and shows *Sign in with Nextcloud* once `auth.nextcloud_login` is on in Z's configuration and the server is restarted.

## Added 2026-10-15, against `79e11a0`: finding out what models can do

Asked how what a model can do is set, and whether it could be more automatic, the agent listed three ways to fill in what servers leave unreported: A, a *Find out* button for each connection, which tests each thing not reported with the smallest real request; B, reading more of what servers already report, starting with llama.cpp's router; and C, guessing from models' names. Z: *"A + B is the right design."*

**What the agent proposes, to settle before building:**

- **Find out**, on a connection's models, after a confirmation saying that each test loads the model on its server: for each model, and each of chat, images and speech its server did not report, the smallest request that does it: a reply of one token; the same with an image of one pixel; and half a second of silence to the transcription address.
- **A test that succeeds records Yes, as found by testing**, kept apart from what the server reported and from what the admin set, and shown as such. One that fails changes nothing, and shows the server's answer for the admin to judge.
- **An image test counts only where the server is known to refuse an image a model cannot read**, since a server that drops it would pass any model. R-031 asks what llama.cpp does.
- **Never on the scheduled refresh**, since testing loads models, which can push out a model in use.
- **B begins with llama.cpp's router**, where chat and the window go unreported: what it reports for each model, from R-031.
- **The database keeps what testing found** in three new columns beside the reported and the set ones, so `lmcm_db` takes a rebuild, which is Z's.

## Added 2026-10-15, against `8fa87e6`: Find out and the router's windows, built

Built at Z's *"OK. Next A + B"*, after R-031.

**What was built.**

- **The schema** (`db/connections.sql`): `models` gains `tested_chat`, `tested_speech` and `tested_at`. What a test found counts after the admin's value and the server's report, in `models()` and `model_access`. `admin_models` returns it, and `admin_record_tests` records it, a NULL leaving what was found before. A check now keeps what a server reported before, for chat, images, speech and the window, where it now reports nothing.
- **The router's windows** (`lmconman/servers.py`): on a server that lists several models, each model whose entry carries `architecture` or `meta` is taken as loaded, and its window is asked of `GET /props?model=NAME&autoload=false`.
- **Find out** (`lmconman/find_out.py`): `POST /api/admin/connections/{id}/find-out`, for an admin. For each model present, and only what is neither set, nor reported, nor tested, it asks for a reply of one token, and, on the OpenAI-compatible protocol, a transcript of half a second of silent WAV. The models are tested one after another. A test that succeeds is recorded; one that fails records nothing, and its answer is returned. The connection is then checked again. It refuses a connection whose protocol is not known yet, and one whose key cannot be read.
- **The interface**: *Find out* under a connection's models, after a confirmation that says each test loads its model. What it found is listed under the button, a line for each test, with the server's answer under a test that failed, or *Nothing was left to find out.* A choice left to the server reads *Yes, tested* where a test found it. Find out waits for the model changes still being saved.
- **The manual**: *Find out* under *Connections*, and what llama.cpp reports, the router's loaded models among it.

**What changed from the proposal: no image test.** R-031 did not find what llama.cpp answers to an image for a model that reads none, so a test with an image could not be shown able to fail, and none was built. Instead, the check after the tests asks the router again, and a model the chat test loaded then reports whether it reads images, and its window.

**Rests on what R-031 left open.** Two facts the router code leans on were not found in the sections read: whether a model the router has not loaded carries `architecture` or `meta` in `/v1/models`, and what `GET /props?model=NAME&autoload=false` answers for it. The made-up router in `tests/backend/fake_servers.py` leaves both out for a model not loaded and answers 400. That is the agent's invention, not a fact. The code takes no window from an answer other than 200 with `n_ctx`, and `autoload=false` is documented. The risk left is a router that answers 200 with a window of its own for a model it has not loaded, which would be recorded as that model's. Z decides how this is settled: with data from Z's router, which is a request to Z's server and Z's to allow, or with a further read.

**What the agent decided, for Z to keep or change:**

- **A test records only what a model does.** A failure can be the server's, the network's or the model's, so it is shown and not stored as *No*.
- **Keeping the last report**, so that a router's models do not lose their window and images each time they are unloaded.
- **One model at a time**, so that a server which holds one model is not asked to load several at once.
- **Speech is tested only on the OpenAI-compatible protocol**, the one with a transcription endpoint. An empty transcript counts as transcribing, since silence has no words.
- **The button has no icon**, since none of the icons carried fits; the dialog uses the server icon.

**How it was checked.**

- `tests/db/run.sh`: 281 pass, among them a section *What testing found*, and the keeping of the last report.
- `tests/backend/test_find_out.py`, 6 tests: the router, where chat is found for three models, speech fails with the server's 404, and an unloaded model's images and window are recorded after the tests load it; the requests are a reply of one token and a WAV; a plain gateway, where whisper-1 transcribes and its failed chat gives the server's words; what is known is not tested, and a second run tests nothing new; a member refused; a connection never checked refused. `test_connections.py`'s router test now expects the windows of the loaded models, two requests to `/props` with `autoload=false`, and no model loaded. The whole backend suite, 153 tests, passes.
- `node --test tests/web/`: 42 pass, with *Yes, tested* and the lines of what Find out found.
- `dev/render/shots.py --flows`: 47 steps, one new: Find out asks first and *Cancel* sends nothing to the server; it then lists what it found and why a test failed, the model's choice reads *Yes, tested*, and a second run tests only what is still unknown. 296 screens, among them the confirmation and the results, which the agent looked at in the four themes at both widths.
- Nine mutants, in a copy of the repository in the agent's scratchpad, each fail: `unknown()` ignoring what was tested; the results not recorded; no check after the tests; the router's `/props` without `autoload=false`; `models()` ignoring a tested chat; a check forgetting what was reported; `reported()` ignoring what was tested; and, in the flows, the choice ignoring what was tested, and *Cancel* not stopping Find out. The `models()` mutant first passed the schema tests, which reached chat only through a model whose server reports it; a model whose chat is never reported was added to that test, and the mutant then failed.

**Found while checking, not fixed: a step of the flows failed once.** The first run of the flows failed at the step that saves the username twice in profile settings, which A+B does not touch: the name was not stored back. The agent tested the timing directly, repeating that step alone 30 times and recording whether *Save* was still disabled at the second click. It never was, and every repeat stored the name back. The next full run passed. Nothing was changed.

**Not checked:** a real llama.cpp router, nor a real transcription server given silence, nor Ollama's answer to Find out, which are requests to Z's servers and Z's to allow. `lmcm_db` lacks the new columns until Z rebuilds it, and until then Find out on Z's 8642 fails, while the rest works.

## Added later on 2026-10-15, against `8fa87e6`: Find out for each model

Z: *"Let's make find out a button column on the right. A button for each model. And at the header line it finds out for all models."*

**What was built.** The model table has a last column: *Find out* in each row, for that model alone, and *Find out all* at the column's head, for every model. A model not found at the last check has no button. The endpoint takes `{"model_id": ...}`, and refuses with `no_such_model` a model that is not among the connection's models found at the last check; without it, it tests every model as before. While one runs, every Find out button is disabled. What was found is listed under the table, as before.

**A correction to the section above:** the flows then had 46 steps, not 47. There were 45 before A+B, and one new.

**How it was checked.**

- `test_find_out.py`, 7 tests, one new: one model of the router tested alone, the others left untested, and a model of another connection refused. A copy whose endpoint ignores `model_id` fails it. The whole backend suite, 154 tests, passes.
- The flows, 47 steps: the row's button on `pi`, as before, and a new step on the gateway, where `whisper-1`'s button finds nothing left, since the admin set all it does, and *Find out all* then tests `qwen3-4b`, whose transcribing reads *Yes, tested*. A copy whose row button sends no `model_id` fails at `whisper-1`.

**Found while checking: the flows failed often, and one cause was the script's.** Five runs failed at steps the change does not touch: the microphone's dictation twice, the second stage's *Stop* once, which Z deferred, and the account created as kim twice. Two more failed in the new steps, on the agent's own assumptions: the step after `vault`'s ran while `vault` was still being redrawn, and the agent had the gateway's models in the wrong order, though `admin_models` orders them by name. Both were fixed in the script. For "Created kim", the handler shows its note and then reloads the accounts with the button still disabled, and the script waited only for the note. The agent tested it directly, repeating the step 20 times: the button was still disabled at the next click 4 times, and 3 of those clicks were dropped. The script now waits for no button to be busy before each account, and four runs in a row then passed every step. The microphone's two failures and the username step's are not explained. The microphone passed in every run after them that reached it, eight of them.

**Found by looking at the screens: the column is out of sight at 1280 px.** Measured in Chromium, the table needs 720 px, and the editor gives it 618 at 1280 px. From 1440 px the editor has its full 742 px, and the table fits. Below that, the column is reached by scrolling the table sideways. The fix is Z's to choose.

**Every Find out button is disabled until the answer comes.** Z asked for it, and then: *"It already does."*, *"It responded too quickly."* The flows now hold the garage's test at its made-up server and check both buttons disabled, and enabled again after the answer: 48 steps, and a copy that does not disable them fails. A screen of the held state, `admin-finding`, scrolls the table to its last column, which is otherwise out of sight on a phone and at 1280 px.

Z: *"You can drop it."* The step and the screen were removed, and the flows are back to 47 steps and the screens to 296.

Z: *"Let's decrease the font size for Find out column"*. Its buttons are now in 12 px type, against the 13 px of the selects beside them. The screens do not show the column, out of sight at 1280 px and on a phone, so the agent looked at it at 1440 px, in a scratch copy of the render script.

## Added later on 2026-10-15, against `8fa87e6`: the *Stop* failure, explained and fixed

Z: *"Now the stop error."* The failure is the one `the-frontend.md` recorded on 2026-10-14 and Z deferred: the page said the reply stopped, and the conversation as stored did not hold it. It happened again on 2026-10-15, in a run of the flows: the stored conversation ended at the person's message.

**How it was measured.** A probe in the agent's scratchpad, a copy of the render script, repeats the flow's step: the model switched just before sending, the reply's first words on the page, then *Stop*. After each press it records when the backend stores the stopped reply, when the page says *Reply stopped.*, and, through a wrapper in its own process around the database call that stores it, which exception the reply was handling when it was stored.

- **Pressed at the first words, 100 times:** most replies were stored about 30 ms after the press, a few 0.3 to 1.05 s after it. In the run that recorded the exception, 29 of 30 were stored from the cancellation, 8 ms after the press, and one from `GeneratorExit`, 813 ms after it.
- **Pressed a second later, 30 times,** while the made-up server held the reply: all 30 were stored from the cancellation, within 10 ms.
- **With the garbage collector off, 30 times:** 3 were not stored within 6 s, and the page said *Reply stopped.* after its 2 s of reading. Each was stored at 6.05 s, from `GeneratorExit`, right after the probe called `gc.collect()`.

**The cause.** When the browser goes while the server is between handing over two pieces of the reply, the response stops at that hand-over, and the reply's generator is left waiting at the piece it last gave. Nothing closes it but the garbage collector, and the reply is stored, as stopped, only when it does: mostly within a second, but with no bound. When it takes longer than the page's 2 s, the person sees *Reply stopped.* and no reply. When the browser goes while the generator itself waits on the model server, the cancellation reaches it there, and it is stored at once.

**The fix,** the agent's: `EventStream`, in `conversations.py`, closes the reply's generator when the response ends, however it ends, so the reply is stored at once on either path. It keeps *Stop* as it was designed, the browser going away. An explicit stop request, which the page would send and the stream would answer with its end, was the other way, and changes the design; it was not built.

**How it was checked.**

- `test_chat.py`'s new `test_a_reply_waiting_on_its_piece_when_the_browser_goes_is_stored_at_once` calls the application as an ASGI app, with a made-up server, `halting` in `fake_servers.py`, that sends three pieces at once and then waits. The browser takes none of them, the request is cancelled while the reply waits on its second piece, and the garbage collector is off. It fails on the code before the fix, 3 of 3, the conversation ending at the person's message, and passes with it, 3 of 3. Its first form, which failed the browser's send on the first piece of the slow server, passed on the unfixed code: there the cancellation reached the reply while it waited on the server, so it could not fail, and it was rewritten.
- The backend's 155 tests pass.
- The probe, with the fix and the garbage collector off: 60 of 60 stored within 90 ms; 5 from `GeneratorExit`, each 7 to 15 ms after the press.
- The flows pass 47 steps, three runs in a row.

**Not explained still:** the flows' failures at the microphone's dictation and at saving the username twice, on 2026-10-15; neither recurred.

## Added 2026-10-16, against `c2423d5`: a model on, off or removed, and the model table at full width

Z, after committing: *"What is the solution for Find out"*, about the column out of sight below 1440 px, *"YEs to image test"*, and *"We need to allow enable/disable or remove of each model from the model list."* The agent put four questions, each with its recommendation. Z chose: the model table in a card of its own at full width; Find out asking about a picture for images; a disabled model hidden and refused; and, against the agent's recommendation of removing only models not found at the last check, *"Any model. Refresh all brings it back."*

**What was built** (the image test is next, as a change of its own).

- **The schema:** `models.enabled`, true when a model is first found, and kept by later checks. `models()` leaves out a disabled model; `model_access` and `_usable_model` refuse it with `model_unavailable`, the key a model not found already had, whose words, *"That model is not available any more. Choose another above."*, fit both. `admin_models` returns it. `admin_set_model_enabled` turns a model on or off, and `admin_delete_model` removes it; conversations and messages keep its name and lose it as their model, by the foreign keys' `ON DELETE SET NULL`. A later check that finds it adds it as new.
- **The endpoints:** `PUT /api/admin/models/{id}/enabled` with `{"enabled": ...}`, and `DELETE /api/admin/models/{id}`.
- **The interface:** the models leave the editor's card for a card of their own, *Models of* the connection, under both the list and the editor; a phone stacks it under the editor, and its table scrolls sideways. Each model has an *On* checkbox, and *Remove* beside *Find out*, after a confirmation. A model that is off is muted. The manual's Connections has *On, and Remove*.

**What the agent decided, for Z to keep or change:**

- **A disabled model can still be found out about**, since the admin may want to know what it does before turning it on.
- **Remove's confirmation says a check brings the model back**, rather than the usual *This cannot be undone.*, which would be false for a model its server still lists.
- **The view draws the editor and the models together**, once both are fetched. The flows found a moment in which the editor showed one connection and the table another's models, which a person would see too.

**How it was checked.**

- `tests/db/connections.sql`, a section *Enabling and removing models*, 14 checks: a member refused, a model that does not exist, enabled when found, off leaving the members' list but not the admin's, refused for a request and for a conversation, kept off by a check, on again; removing refused to a member, a model that does not exist, the model leaving both lists, its conversation kept with no model, and a check adding it again as new, enabled, with nothing set. 295 pass. Three copies of the schema each fail a check: `models()` listing a disabled model, `model_access` sending to one, and a conversation taking one.
- `test_connections.py`, `test_the_admin_disables_enables_and_removes_a_model`; the backend's 156 tests pass.
- The flows, 48 steps, twice: one new, turning `qwen3-4b` off and on, and removing `whisper-1`, which *Refresh all* brings back with a new id and nothing set. They first failed twice, on the agent's own code: a row whose cells were appended as an array, which the page turned into text, and the editor and the table of different connections at once.
- 296 screens; at 1280 px the whole table is in sight, *On* and the buttons included.

**The schema's change and `lmcm_db`.** Z asked whether the database needs a rebuild. It does: until then, Z's server on 8642, running the new code, shows every model as off, and *On* and *Remove* fail. A rebuild empties the database after dumping it. The agent offered a one-off migration that would keep the data. Z: *"How do I migrate? Did we build that? if not don't build."* None was built, and LMconman still changes its schema only by a rebuild. Z then: *"We will build a migration once we are ready to start versioning. It's just too early."*

## Added later on 2026-10-16, against `c2423d5`: Find out's image test

Z: *"Image test."* As Z chose, from the agent's proposal: a model is asked about a picture, rather than counted as reading images when its server accepts one, which holds only where a server is known to refuse a picture a model cannot read.

**What was built.**

- **The test** (`find_out.py`): a 64 by 64 PNG of one plain color, made by the module, sent with *"What color is this picture? Answer with one word."*, a reply of at most 32 tokens; then again with another color. The two colors are drawn at random from red, green, blue and yellow. A model whose replies name both, as words, in any case, reads images; the first that does not ends the test. A failure is the server's, as a reply records it, or `image_unseen`, with what the model said.
- **Which models are asked:** those whose images are not known, but not one known not to chat, nor one whose chat test failed in the same run, since neither could answer.
- **The schema:** `models.tested_images`, counted after the admin's value and the server's report in `models()` and `model_access`; `admin_models` returns it; `admin_record_tests` takes it, a fifth argument.
- **The interface:** a line for each image test, *reads images* or *did not read the pictures*, with *"The model did not name the color of the picture it was sent."* and what it said; the confirmation says what the test sends. The manual's Find out says how it works.
- **The made-up servers:** `picture_color` in `fake_servers.py` reads the first pixel of a request's PNG and names the nearest of the test's colors. The router's models that take images name it; a new plain server, `vision`, has `sees`, which names it, and `blind`, which drops the picture and says *Hi*.

**What the agent decided, for Z to keep or change:**

- **Two pictures, of four colors**, so that a model that cannot see and guesses at random names both at most once in twelve times: one in four for the first, and one in three for the second if it never repeats a color. A blind model more often says it cannot see, or answers something else.
- **32 tokens for each reply**, since a model may say more than one word, or think first.
- **The color is matched as a word in the reply's text**, not in its reasoning, which may name colors without having seen.
- **Ollama is tested too, where its report does not say**, since the relay sends it pictures as it sends the chat's.

**How it was checked.**

- `tests/db/connections.sql`: what a test found of images counts where nothing else says, the server's report wins over it, and the admin sees it. 295 pass.
- `test_find_out.py`, 9 tests, two new: `sees` found to read images and `blind` not, with *"image_unseen: Hi"*, the question as sent, two pictures of different colors; and on the plain gateway, a model whose chat test fails and one the admin set not to chat are not sent a picture. The router's `c`, whose images were unknown, is shown two pictures and found to read them, and its requests are counted apart from the chat test's. The backend's 158 tests pass.
- Node: the image test's two lines. The flows, 49 steps, one new: Find out all on `vision`, its lines and words, and `sees`' *Reads images* reading *Yes, tested*. 296 screens.
- Four copies with a rule broken each fail: any answer taken, a model known not to chat shown pictures, one color asked twice, and `models()` ignoring what the test found.

**Not checked:** a real model given the pictures; whether a 2B vision model names a plain color is a fact of the model, and Z's servers would show it.

**The lines' words, and a first run on Z's gateway.** Z ran Find out on hailo-gw and pasted what it showed for `qwen2-vl-2b-instruct`: *chats*, *transcribes*, *transcribes*. The second line was the image test's: Z's page had been loaded before the lines' words changed, and the earlier words named every test but chat *transcribes*. Z asked for *transcribes images* and *transcribes audio*, then: *"reads iimages is better"*. The lines are now *reads images* and *transcribes audio*, and *did not read images* and *did not transcribe audio*. Z's run also shows the image test passed for a real vision model.

It shows too that every hailo-gw model passes the audio test: the gateway's transcription endpoint takes the request's `model` only for compatibility, and always transcribes with its Whisper. So LMconman records each of its models as transcribing, which is true of what a request naming one gets, and misleading. The agent offered to have hailo-gw refuse a transcription naming a model other than its Whisper, as it refuses a chat for a model it does not have; it is Z's to decide.

**A second run, after Z restarted LMconman.** Z pasted what Find out showed for `qwen3-vl-2b-instruct`: *chats*; *did not transcribe*, with *The reply failed (image_unseen)* and the model's answer, which is not recorded here; and *transcribes*. Z: *"I think something is not right"*.

- **The page was older than the code.** The words were the earlier scripts', which the browser still ran: a restart of the server does not reach a page already loaded, and the files were served with no `Cache-Control`, which leaves a browser free to reuse them unasked, by its own reckoning, for hours in the case of a page two days unchanged. Every answer now carries `Cache-Control: no-cache`, so that a browser asks before reusing a file, and an update reaches the next load. `test_web.py` checks it of the page's files, and fails on a copy without it.
- **The image test failed a model that reads images.** `qwen3-vl-2b-instruct` did not name the color, where `qwen2-vl-2b-instruct` named both. The agent's guess was that a picture of one plain color has nothing in it, and a model may say so. The agent proposed two changes, a colored circle on white with *"What color is the circle?"*, and the picture before the question, which the relay sends after it, and offered Z a script to settle them on the gateway with data. Nothing is changed of the test yet.

**The script, and audio.** Z: *"Write the script and we can test it."* It is `.tmp/probes/image_probe.py`, for Z to run against the gateway, with Python's standard library alone: for each model, four ways, a plain picture or a circle of the color on white, the question before the picture, as LMconman sends it, or after; a few tries of each with a color drawn at random; each answer printed, then how often each way named the color. The key is read from a file and never printed. The agent tried it against a stand-in server of its own on 8644, which names the color only when the question comes first; it counted both outcomes.

On audio, Z: *"It should not if the model can really transcribe. vlms can describe an audio I think. That is the test, if it can process audio but not transcribe it, it should be its own category."* The agent read it as: a model passes the audio test only if it really transcribes; and a model that takes audio in a chat without transcribing it is a capability of its own. It set out three changes for Z to choose among and order: hailo-gw refusing a transcription that names a model other than its Whisper, since its vision models take pictures and not sound; an audio test that sends a spoken word and checks the transcript holds it, as the image test checks the color; and *hears audio*, a model that takes audio inside a chat message, as the OpenAI protocol's audio part allows, which needs the reference's audio part, unprinted in R-024, and llama.cpp's documentation on audio input read first, and a way for the chat to send audio to such a model.

**What the probe found.** Z ran it against hailo-gw, three tries of each way for each of its vision models. How many tries named the color:

| Model | Plain, question first | Plain, picture first | Circle, question first | Circle, picture first |
| --- | --- | --- | --- | --- |
| `qwen2-vl-2b-instruct` | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| `qwen3-vl-2b-instruct` | 0 of 3 | 3 of 3 | 0 of 3 | 2 of 3 |

So the order decides it, and the agent's guess about the plain picture was wrong: with the picture first, `qwen3-vl-2b-instruct` named a plain picture's color every time, and a circle's two times in three. The image test now sends the picture before the question, and keeps the plain picture. The relay takes a message's `images_first`, which Find out alone sets; a chat's images still follow its text, as before. `test_find_out.py` checks the order, and a copy that sends the question first fails it. The backend's 158 tests and the flows' 49 steps pass.

Whether a chat's images should come before its text too is Z's to decide: the probe asked one question, and showed one of two models answering it only with the picture first.

**A slip, found and mended before any commit.** The section *A second run* above first held the agent's translation of what `qwen3-vl-2b-instruct` answered, and log row 0100 a paraphrase of it. `CLAUDE.md` keeps what anyone says to a real model out of the repository, unless Z approves it by name. Both were taken out before a commit; the probe's answers are not recorded, only their counts, and neither is the gateway's address.

## Added later on 2026-10-16, against `c2423d5`: *No, tested*, and a model tested again

Z ran Find out on hailo-gw: `qwen3-1.7b-instruct`, a text model, *did not read images*, the gateway answering HTTP 400 that the model does not accept images. Z: *"It says this but does not set the value to "No, tested""*. That was the agent's decision of 2026-10-15, that a test records only what a model does, since a failure can be the server's or the network's. The agent asked which failures should record no, and whether Find out should test again what it recorded as no; Z chose the agent's recommendations, and then added: *"One thing we should allow is if the user wants to test a tested model again "Find out" button of the model should redo the test."*

**What was built.**

- **What a test records** (`find_out.py`, `verdict`): yes when it succeeds; no when the server refuses the request, with HTTP 400, 404, 405, 415 or 422, or the model names a picture's color wrongly, `REFUSALS`; and nothing for any other failure, a server out of reach, a timeout, a key refused, too many requests, or a server error. A later test's yes or no replaces an earlier one; nothing keeps it.
- **Which tests run:** *Find out all* tests only what nothing says yet, so a no stays, as Z chose. A model's own *Find out* tests again whatever its server does not report and the admin has not set, what was tested before included, as Z added.
- **The interface:** a choice left to the server reads *No, tested* where a test found no. The confirmations say which way a run tests, and what is recorded. The manual's Find out says it all.
- **A consequence:** a model tested not to chat now leaves the chat's model picker, and one tested not to transcribe leaves *Transcribe*, as one reported or set so does.

**How it was checked.** `test_find_out.py`, 11 tests, two new: a server's error, HTTP 500, records nothing, and a second run tests the same again; and a model's own Find out tests again what was tested, but not what the admin set or the server reported, while *Find out all* tests nothing more. The tests that saw the server refuse now expect *no*. `tests/db/connections.sql`: a test's no replaces a yes found before; 296 pass. Node: *No, tested*. The flows' step on `pi` now finds *No, tested* for transcribing, the model's own Find out finding the same again, and *Find out all* finding nothing left; 49 steps pass. Three copies with a rule broken fail: failures recording nothing, a server error taken for a refusal, and a model's own Find out not testing again. The backend's 160 tests pass; 296 screens.

## Added later on 2026-10-16, against `c2423d5`: images first in every chat, and the audio test set out

Asked whether a chat's images should come before its text too, as the image test's now do, Z: *"Yes."* The relay now sends every OpenAI-compatible message's images before its text, and the `images_first` switch, which only the image test set, is gone. `test_chat.py`'s two tests of an image's parts expect the image first; a copy that sends the text first fails them and the image test's check of the order. The backend's 160 tests pass.

On audio, Z: *"For audio, we should use a 30 second paragraph. Starts with: "Summarize this:" If the model transcribes it close to same, it transcribes. If it instead explains it, then the model can describe audio."*

**What the agent set out, for Z to decide, before anything is built:**

- **The clip:** a paragraph spoken by `espeak-ng`, installed on Z's machine, at 150 words a minute, made 16 kHz mono WAV with `ffmpeg`; carried with LMconman as a file. The agent's draft, 76 words, measured 29.8 s and 953 KB: *"Summarize this: The village library opened a new reading room last spring. It has tall windows that face the river, twelve wooden tables, and a quiet corner with soft chairs for children. On weekday mornings, retired teachers read stories aloud there. In the afternoons, students come in to study after school. The librarian says that visits have doubled since the room opened, and the town now plans to keep it open in the evenings next year."*
- **Where it goes:** to the transcription endpoint, on the OpenAI-compatible protocol, as the silence goes now; and, to see whether a model describes audio, in a chat message, once R-034 and R-035, written for Z to clear, give the audio part's form and whether llama.cpp takes it.
- **How a reply is judged:** *close to the same* as the paragraph's words, in order, compared without case or punctuation, for *transcribes audio*; not close, but naming several of its words of substance, such as *library*, *river*, *children* and *students*, for *describes audio*; neither, for a failure.
- **Describes audio** as a capability of its own, beside *Transcribes*, with nothing in the chat yet that sends a model audio.
- **hailo-gw**, still open: refusing a transcription that names a model other than its Whisper, without which its vision models pass as transcribing.

**What Z decided, and the probe.** Z cleared R-034 and R-035, and: *"1. Paragraph sounds great. 2. Let's test both with a script first for all models? 3. Agreed. 80% sounds good. For the rest, let's see the data first. 4. Can be in the audio column as a value "Not reported,Transcribes, Decribes, Both, No"? 5. Transcriptions should only be sent to transcribe models."*

- **The reads:** R-034, the OpenAI reference's audio part: `{"type": "input_audio", "input_audio": {"data": <base64>, "format": "wav" or "mp3"}}`. R-035, llama.cpp's documentation: its server takes audio, through `libmtmd`, on `/chat/completions`, for a model loaded with its multimodal projector, and lists Ultravox, Voxtral, Qwen3-ASR, and Qwen2.5 and Qwen3 Omni and Gemma 4 among the models that take it. It does not say in what part a request carries the audio, nor whether the model list says a model takes it.
- **The probe,** `.tmp/probes/audio_probe.py`, for Z to run: it makes the clip from the paragraph it holds, with `--make-clip`, so the text and the clip come from one source; then sends it to every model a server lists, or those named, at the transcription endpoint and in a chat message as the audio part alone. For each answer it gives how much of the paragraph it covers, the paragraph's words found in it in order as a share of all its words, and which of six key words it names. Against a stand-in of the agent's own, a transcript with a few words wrong covered 96% and named all six; a summary covered 17% and named all six; refusals showed as such.
- **The Audio column**, one choice for both kinds, *Not reported*, *Transcribes*, *Describes*, *Both* or *No*, waits for the probe's data, as the judging of a description does. Z's *Decribes* is read as *Describes*.
- **hailo-gw** now refuses a transcription naming a model other than its Whisper, as the agent read Z's 5 (`hailo-gw.md`).

**What the audio probe found.** Z ran it against hailo-gw, as deployed before that change, and against llama-serve, a llama.cpp router with three text models. The models' answers are not recorded here; what each way answered is:

| Server | Transcription endpoint | Chat, the clip as an audio part |
| --- | --- | --- |
| hailo-gw, every model, Whisper's included | 200, covering 91% of the paragraph, naming all six key words | 400, *"unsupported content part 'input_audio'"* |
| llama-serve, each of its three models | 501, *"The current model does not support audio input."* | 500, *"audio input is not supported"*, with a hint that the model may need its projector |

- **A real transcript clears 80% with room:** Whisper's, of `espeak-ng`'s voice, covered 91%.
- **No model took audio in a chat**, so there is no data yet for *describes*. On hailo-gw, the 400 is a refusal and would record no; on llama.cpp, the 500 is a server error, and would record nothing.
- **llama.cpp's server answers the transcription endpoint**, refusing it, 501, for a model without audio input. The manual's *Speech* said *"Ollama and llama.cpp have none"*; *"and llama.cpp"* is taken out, and nothing is claimed of what it does with an audio model. Its 501 is not among the refusals that record no.

Z then: *"Should we try with something else: "Explain this: encyclopedia""*, *"Between the vlms and whisper"*, *"I'll apply the new code"*, and *"Can you give me specific instructions?"* The agent wrote the steps to deploy hailo-gw's new code, the key moved to its file first where the environment still held it, and how to check that a vision model's transcription is refused, 404, and Whisper's answered, 200. On the short clip, it answered that a transcriber would give the phrase back and a model that hears would explain the word, but that neither server has a model taking audio in a chat, so describing needs an audio model, such as one llama.cpp lists, loaded with its projector.

Z: *"It was the right code on the server. 1) fine. 2) vlm should be describing it but it doesn't that's why we should try short test too."*

- **HTTP 501 records no** (`REFUSALS`), llama.cpp's answer for a model without audio input; its 500 for audio in a chat still records nothing. `test_find_out.py`'s `VerdictTest` sets out what each failure records, and a copy without 501 fails it.
- **The short clip** is in the probe, `--clip explain`: *"Explain this: encyclopedia."*, 2.7 s, with the words an explanation would likely name, *reference*, *knowledge*, *information*, *book*, *article*, *topic* and *subject*. On made-up answers, a transcript covers all of the phrase and names none of them; an explanation covers a third and names five.
- **The vision models and audio.** The agent told Z that Qwen2-VL and Qwen3-VL take text and pictures, R-035 listing them among the vision models and the audio models apart, and that hailo-gw's chat refuses an audio part before any model sees it, so a shorter clip would not change their answer; hailo-gw could instead transcribe an audio part with Whisper and give the model the text, which would again be Whisper hearing.
- **The code on the gateway.** The probe got 200 from hailo-gw's transcription endpoint for every vision model, which the code with row 010F's change answers with 404. The agent gave Z two commands to see which code the gateway runs and whether it restarted after it was installed.

**With the new code on the gateway.** Z ran the probe with the short clip: every hailo-gw model but Whisper was refused at the transcription endpoint, 404; Whisper's transcript covered the whole phrase and named none of the key words; and every model refused the clip in a chat, 400, which hailo-gw's own reading of a message gives for any part but text and an image, before a model is asked. Z: *"This doesn't sound right"*; the agent set out why the gateway answers so, and that its vision models take pictures and its text models text. Z: *"OK! No actually I'm wrong it is correct. For microphone, we will always use whisper to convert it to text and the text entry will be the input for the model. This actually makes sense."*

That is how the microphone already works: a dictation is transcribed by a model that transcribes, and its text goes into the message box. The agent proposed, for Z to decide: Find out's audio test sending the short clip in place of silence, a transcript covering at least 80% of the phrase recording *Transcribes, tested*, and a refusal *No, tested*; and *describes* left out, nothing in LMconman sending a model audio in a chat, and no model on Z's servers taking it.

## Added later on 2026-10-16, against `c2423d5`: the audio test, built

Z: *"Yeah "describes" is out and we should disable those, we should still keep it as code for later deployment. Let's write a medium length text between short and long. Decrease the value to 50% and report accuracy during the test."*

**The text and the clip.** The agent wrote the text, without numbers, since a transcriber may write a number as figures: *"Explain this: A lighthouse stands on the rocks at the harbor entrance. Its lamp turns all night, and ships use the light to find the safe channel into the port."* It is 30 words, between the phrase's 3 and the paragraph's 76, and the clip is 10.8 s and 346 KB, against 2.7 s and 29.8 s. The agent's reply to Z gave it as 28 words; with *"Explain this:"* it is 30, as `find_out.words` counts it. *"Explain this:"* stays at its head, so that the same clip serves the describing test if it is turned on. The text is `SPEECH` in `find_out.py`; `dev/speech/speak.py` speaks it into `lmconman/find_out.wav` the way the probe made its clips, `espeak-ng` at 150 words a minute and `ffmpeg` to 16 kHz mono 16-bit, and writes the text into the file as its comment. A test reads that comment back and compares it with `SPEECH`, so the clip cannot fall behind its text unnoticed; the probe's clips carried `ffmpeg`'s own LIST chunk, and hailo-gw's Whisper read them, so the chunk is not new to it. Neither tool is installed by LMconman; they are needed only to speak the clip again. The clip has not been sent to a real server; Whisper's accuracy on it is Z's to see.

**The rule.** Accuracy is the share of the text's words a transcript has in their order, lowercased and without punctuation, as `difflib`'s matching blocks count them, the probe's measure; it is a whole percentage, rounded down, so that a line never shows 50% for a transcript that failed. At 50% or more the model transcribes, *Yes, tested*; below, the failure is `speech_unheard`, with the transcript after it, and records *No, tested*, as a picture's color named wrongly does. A refusal gives no transcript and so no accuracy. Each outcome now carries `accuracy`, and the line reads, for instance, *"whisper-1: transcribes audio (93% accurate)"*. The made-up gateway's whisper-1 hears the clip with two words wrong, 93%; its qwen3-4b gives the first two words, 6%, and is said not to transcribe, with the reason.

**Describing, kept and off.** `describes()` sends the clip alone in a chat message, as an `input_audio` part (R-034), and takes an answer with less than half of the text's words that names at least two of a list of word starts, *lighthouse*, *ship*, *harbo*, *coast*, *beacon*, *navigat*, *guid* and *sailor*, as describing it. The list and the two are the agent's, with no data behind them, since no model on Z's servers took audio in a chat. It runs only while `DESCRIBING` is `True`; it is `False`, and nothing in the schema records what it finds. The relay's OpenAI-compatible message takes `audio` beside `images` for it; a chat sends none. A test turns it on against a made-up server whose models answer about the clip, give its words back, refuse the part or drop it.

**Checked.** The backend's 165 tests, Node's 43, and the flows' 49 steps pass. Nine copies, each with one change, fail: 50% refused; words counted in any order; describing on; a poor transcript recording nothing; any transcript taken; the text changed without the clip spoken again; an answer naming no key words taken as describing; the audio part in another form; and a line without its accuracy. A screenshot of the gateway's findings, from a scratch copy of the flows, shows both of qwen3-4b's lines, the second with its accuracy and the transcript.

**Not checked:** the clip against any real server, and the describing test against any model that takes audio.

## Added later on 2026-10-16, against `c2423d5`: finding a model's window by testing, set out

Z asked for *"a calculated context window check"* in Find out, then: *"Is context window something we can claculate for each model?"* The agent answered that it is not the model's alone: the server runs a model with a window its owner chose, llama.cpp's `--ctx-size`, Ollama's `num_ctx` or its default, a Hailo model's capacity compiled into its file. So a window can be read where a server reports it, as LMconman does from llama.cpp's `/props`, or measured by testing where a server refuses a prompt longer than it; a plain OpenAI-compatible server, hailo-gw among them, reports none. hailo-gw refuses such a prompt, HTTP 400 `context_length_exceeded`, when it leaves fewer than 32 tokens for the answer, from the capacity HailoRT gives for the loaded file. How llama.cpp and other servers answer at the limit is not known from any read or data.

Z then: *"sending growing requests is one idea. I think there are better search algorithms. We can use an algorithm where the user guesses a value, the model first goes and checks 1x if it passes, it looks at maybe something like 6x, if it still passes it checks 36x, if 6x fails it checks 2x. (so at every passing state 6x growth, and at every fail 3x shrink). Until there is one passing and one failing value. Then takes average of the two. until the difference between the two values are less than 10% of the original x value."* And: *"For Hailo models can we find the information online?"*

**The search, simulated.** The agent simulated it in its scratchpad, with no server: a try passes when its length is no more than the window. Windows of 512, 2016 (hailo-gw's 2048 less its 32), 4096, 8192, 32768 and 131072, against guesses of 512, 2048, 4096 and 32768, 24 cases in all:

| Variant | Tries | Found over the window | Worst error |
| --- | --- | --- | --- |
| As Z set it: x6 on a pass and /3 on a failure until bracketed, then averages; stops when the two are less than 10% of the guess apart; gives the average | 4 to 19 | 11 of 24 | +58%, a guess of 32768 for a window of 512 |
| The same, going on with x6 and /3 while the next try falls between the pass and the failure, which is how the agent read *"if 6x fails it checks 2x"* | 4 to 18 | 17 of 24 | +58% |
| Bracketed as Z set it; stops when the two are less than 10% of the pass apart; gives the largest pass | 5 to 11 | 0 of 24 | -8.6% |

What the agent read from it: the average of a pass and a failure can lie above the window, and a window recorded too large lets the meter show room the server refuses; and a tolerance of 10% of the guess makes the answer coarse when the guess is high and the tries many when it is low, where 10% of the pass is the same share whatever the guess. Going on with x6 and /3 inside the bracket did not save tries. The largest try is up to six times the window, the x6 step past it. Not settled by the simulation: lengths are LMconman's estimate of tokens except where a server counts them; a failure must be told apart from other refusals, which record no for chat today; and a server that cuts a long prompt short rather than refusing it would pass every try.

**The Hailo read.** Z's smoke tests of 2026-10-09 and 2026-10-10 found every text and vision model with a fixed window of 2048 tokens, input and output together; they did not cover Qwen2.5-Coder-1.5B-Instruct, added later. The agent wrote R-036, Hailo's listing of its generative models, for Z to clear, and told Z that hailo-gw already reads each loaded file's exact capacity from HailoRT, a listing online being a second source that may not match the files deployed.

Z: *"Let's work on the context window. The shape you describe is the shape I was thinking of, stopped short of describing which model to use. Simple question if we decrease the error rate to 5% from 10%, how many more tries do we add? Also would using 4x-1/2x or other multipliers decrease the number of tries?"* The agent took the shape as the third row above: bracketed by multipliers, then averaged until the pass and the failure are less than a share of the pass apart, the pass recorded.

**Tolerance and multipliers, simulated.** 2,000 windows, log-uniform from 256 to 262144 tokens, each searched from two kinds of guess: any length in the same range, and one within 4 times of the window either way. Tries, as mean, 95th percentile and most:

| Up, down | Any guess, 10% | Any guess, 5% | Guess within 4x, 10% | Guess within 4x, 5% |
| --- | --- | --- | --- | --- |
| x6, /3 | 7.8, 10, 12 | 8.7, 11, 13 | 6.7, 8, 8 | 7.6, 9, 9 |
| x4, /2 | 8.0, 12, 15 | 8.9, 13, 16 | 6.2, 7, 8 | 7.1, 8, 9 |
| x4, /4 | 7.7, 10, 11 | 8.6, 11, 12 | 6.5, 7, 8 | 7.4, 8, 9 |
| x3, /3 | 7.7, 11, 13 | 8.7, 12, 14 | 6.4, 8, 8 | 7.3, 9, 9 |
| x2, /2 | 8.3, 13, 15 | 9.2, 14, 16 | 5.9, 7, 8 | 6.9, 8, 9 |
| x6, /2 | 8.0, 12, 15 | 9.0, 13, 16 | 6.5, 8, 8 | 7.5, 9, 9 |
| x8, /2 | 8.1, 12, 15 | 9.1, 13, 16 | 6.8, 8, 9 | 7.7, 9, 10 |
| x8, /4 | 7.8, 10, 12 | 8.8, 11, 13 | 7.1, 8, 9 | 8.0, 9, 10 |
| x16, /4 | 8.0, 10, 12 | 9.0, 11, 13 | 7.6, 10, 10 | 8.6, 11, 11 |

- **5% adds one try at most**, 0.93 to 0.98 on average, for every pair: each average halves the gap, so halving the tolerance takes one more halving or none. Every recorded window lay within the tolerance below the real one. How close LMconman's estimate of tokens comes to a server's own count has not been measured, which bounds what 5% means where the server does not count.
- **The multipliers move the mean by less than one try.** How far the guess is matters more: about 8 tries from any guess, about 6 to 7 from one within 4 times. A small *down* costs most when the guess is far too high, as x4, /2 and x2, /2 take up to 15; a small *up* is cheapest when the guess is close. x4, /4 had the fewest at most from any guess, 11.
- **The try past the window** is at most *up* times it, so x4 sends a failing try at most 4 times the window where x6 sends one at most 6 times. A guess far above the window is itself the largest try, whatever the multipliers.

**A claim corrected.** The agent told Z that x4, /4 had the lowest worst case from a bad guess, 11 tries. Z: *"how does this work. it shouldn't."* It was wrong: the table's *most* is the most among 2,000 random cases, not the worst case. Over every window and every guess on a grid of 401 lengths from 256 to 262144, the worst cases at 10%, and at 5%, are:

| Up, down | 10% | 5% | 10%, guess too low / too high |
| --- | --- | --- | --- |
| x6, /3 | 12 | 13 | 11 / 12 |
| x4, /2 | 15 | 16 | 12 / 15 |
| x4, /4 | 12 | 13 | 12 / 11 |
| x2, /2 | 16 | 17 | 16 / 15 |
| x3, /3 | 13 | 14 | 13 / 12 |
| x6, /2 | 15 | 16 | 11 / 15 |
| x8, /2 | 15 | 16 | 12 / 15 |
| x8, /4 | 12 | 13 | 12 / 11 |
| x16, /4 | 12 | 13 | 12 / 11 |

x4, /4's worst case is a guess at the bottom of the range for a window at its top: 256 times 4 five times is 262144, which passes, so a sixth step is needed to fail. The random cases missed that corner. A worst case is bracketing and averaging together: a larger *up* brackets a window above the guess in fewer steps but leaves a wider bracket to average, which gives back about a try, while a smaller *down* adds steps to bracket a window below the guess without saving any averaging, since a gap of 2 or of 3 times the pass both take 5 averages to come under 10% of it. So x6, /3 is at its worst going down, and x4, /4 going up, and neither is better. The means and the 95th percentiles above came from the random cases and stand.

**Z's choice, and the probe.** Z: *"6-3 with 5% error it is. We should try a probe first. R-036 cleared."* The search is x6 on a pass and /3 on a failure, then the average until the pass and the failure are less than 5% of the pass apart, and the largest pass is the window found.

- **The Hailo reads.** R-036's README gave no context lengths and pointed to `docs/MODELS.rst`, which R-037, cleared by Z, read: 2048 for each of the six models hailo-gw serves, the coder among them (`hailo-gw.md`). Whether that counts the input and the output together, the list does not say.
- **The probe,** `.tmp/probes/window_probe.py`, for Z to run, Python's standard library alone, as the other probes are. For each model named, it sends Hello first, and leaves a model whose Hello fails; then it runs the search from the guess Z gives. A try is one user message of plain words repeated, as many tokens long as LMconman's estimate counts, a token for 4 bytes, sent for a reply of one token, not streamed. Any error status is a failure and is printed with the error; a timeout or a failed connection ends the search with nothing found. Where the server counts a request's tokens before it is sent, at llama.cpp's `input_tokens`, each try is counted there first, and each answer's `usage.prompt_tokens` is printed, so the estimate can be set beside the server's own count. A pass whose `prompt_tokens` is under half the estimate is said to be possibly cut short. A try longer than a ceiling, 1,048,576 tokens unless set, is not sent; the ceiling is tried in its place, and if it passes the search ends with no failure. The models' replies are not printed.
- **Tried against stand-ins** of the agent's own on 8644, each started and stopped by its process id. One with a window of 8192 that refuses a longer prompt with 400 and counts tokens, at 4.3 bytes a token: 7 tries from a guess of 2048, the largest pass 8768 by the estimate and 8165 by the stand-in's count. One with a window of 2048, from a guess of 100000: 10 tries, the largest pass 2159 and 2018. One that cuts a long prompt to 4096 and answers 200: each try past it said to be possibly cut short, and the search ended at the ceiling. A key refused: Hello failed, and nothing more was sent.

**A slip.** Writing R-037's *Done*, the agent added a *Cleared* line of its own above it, marked as written by Z, which left Z's own *Cleared* line below the *Done*. It saw the two lines when it checked the entry, took its own out, and moved the *Done* after Z's line, which was not changed. Every entry now has the one *Cleared* line Z wrote; `git diff dev/READING-LOG.md | grep -c "written by Z"` gives 0.

**What the window probe found on hailo-gw.** Z ran it for `llama3.2-1b-instruct`, from a guess of 4096. The gateway does not count a request's tokens before it is sent. The tries, with lengths as LMconman estimates them:

| Try | Estimated | Bytes | Answer | Gateway's `prompt_tokens` | Gateway's refusal |
| --- | --- | --- | --- | --- | --- |
| 1 | 4096 | 16389 | 400 | | *"prompt is about 3308 tokens but the model context is 2048"* |
| 2 | 1365 | 5463 | 200 | 1134 | |
| 3 | 2730 | 10926 | 400 | | about 2208 |
| 4 | 2047 | 8187 | 200 | 1683 | |
| 5 | 2388 | 9555 | 200 | 1958 | |
| 6 | 2559 | 10237 | 400 | | about 2069 |
| 7 | 2473 | 9893 | 200 | 2026 | |

- **The search ended in 7 tries**, its pass and failure 86 apart, under 5% of the pass, 124. The largest pass is 2473 by the estimate, 2026 by the gateway's count, under the 2048 of Hailo's list (R-037) and of Z's smoke tests.
- **Every refusal was 400**, with `type` and `code` both `context_length_exceeded`, and came back at once. No read says how other servers refuse a prompt longer than the window, nor what OpenAI's protocol calls it.
- **LMconman's estimate counts this text about 22% high**: 4.82 to 4.88 bytes a token by the gateway's count, against the estimate's 4; the gateway's count is 0.82 of the estimate at every pass. The text is plain short English words, and other text will differ.
- **So the two counts of the window differ:** 2473 in the estimate's tokens, 2026 in the server's. The agent asked Z which to record.

**And on llama-serve.** Z ran it for `Qwen3-4B-Instruct-2507-Q4_K_M`, from a guess of 4096. llama.cpp counts a request's tokens before it is sent, and its count matched the answer's `prompt_tokens` at every pass:

| Try | Estimated | Bytes | Counted before | Answer | llama.cpp's refusal |
| --- | --- | --- | --- | --- | --- |
| 1 | 4096 | 16389 | 3308 | 200 | |
| 2 | 24576 | 98309 | 19802 | 400 | *"request (19802 tokens) exceeds the available context size (4096 tokens), try increasing it"* |
| 3 | 14336 | 57348 | 11555 | 400 | the same, 11555 |
| 4 | 9216 | 36868 | 7431 | 400 | the same, 7431 |
| 5 | 6656 | 26627 | 5369 | 400 | the same, 5369 |
| 6 | 5376 | 21505 | 4338 | 400 | the same, 4338 |
| 7 | 4736 | 18946 | 3823 | 200 | |
| 8 | 5056 | 20226 | 4081 | 200 | |
| 9 | 5216 | 20863 | 4209 | 400 | the same, 4209 |

- **9 tries**, the guess passing, the next try, 6 times it, failing, and seven averages; the pass and the failure ended 160 apart, under 5% of the pass, 253. The largest pass is 5056 by the estimate and 4081 by llama.cpp's count, the window it names being 4096.
- **Every refusal was 400**, `type` `exceed_context_size_error` and `code` 400, at once. The two servers name the refusal differently; both answer 400, and on neither was a try refused for anything but its length.
- **The estimate counts this text about 24% high**: 4.95 bytes a token by Qwen3's count, 4.82 to 4.88 by Llama 3.2's on the gateway, against the estimate's 4.
- **Against the windows the servers name**, the server's count of the largest pass lies 1.1% under on hailo-gw, 2026 of 2048, and 0.4% under on llama-serve, 4081 of 4096; the estimate lies 20.8% and 23.4% over.

## Added later on 2026-10-16, against `c2423d5`: Find out's window test, built

The agent set the test out in six points, the server's count recorded, a guess field defaulting to 4096, and asked whether to build it. Z: *"1. Sounds good. 2. Yes. 3. Yes. 4. Definitely. 5. Yes. 6. Correct. default 4096 is good for our target audience build it."*

**What was built.**

- **When it runs:** after the other tests and the second check of the connection, on the OpenAI-compatible protocol, for each model the Find out covers that chats, by what the admin set, the server reported or a test found, and whose window nothing gives: not set, not reported, and, for *Find out all*, not tested. A model's own *Find out* searches again a window it found before. Running after the second check matters on llama.cpp's router, which reports the window of each model the chat test loaded.
- **The search** is the probe's, in `find_out.window`: from the guess, x6 after a try the server takes and /3 after one it refuses, until both are found, then halfway between until they are less than 5% of the longest taken apart. Each try is one user message of plain words, cut to the length in `meter.estimate`'s tokens, for a reply of one token. A refusal whose key is in the 400s is too long; any other failure, a 500, a timeout, the server out of reach, ends the search with the failure. A try of one token refused ends it with that refusal, and a try of 1,048,576 taken ends it with `window_unbounded`; neither records anything.
- **What is recorded:** `models.tested_context`, the server's `prompt_tokens` for the longest try taken, or its length in the estimate's tokens when the answer gives no count. `models()` and `model_access` count it after the admin's window and the server's, so the meter and the chat use it; `admin_record_tests` takes it as a sixth argument and refuses one below 1 with `context_invalid`, as the window's constraint does.
- **The guess** is a field in the Find out dialog, holding 4096 when it opens; the dialog refuses one that is not a whole number above 0 before anything is sent. The endpoint takes `guess` and searches no window without one, and refuses one below 1 with `guess_invalid`. The agent kept 4096 in the page alone: no endpoint gives the page settings, and a default in both the page and the backend would be two copies kept in step by hand, against `CLAUDE.md`.
- **The interface:** the line reads *"sees: window 2867 tokens, tested (6 tries)"*, or *"no window found"* with the tries and the reason; the window field of a model the admin set none for reads *"2867, tested"* where the server reports none. The dialog's paragraph says what the test sends; the manual's *Finding a window* says how it searches and what it records.

**How it was checked.** The made-up vision server now has a window of 3000 tokens, counting 5 bytes a token, and refuses a longer request with 400; the hearing server refuses text over 8000 bytes and gives no count; a new server, boundless, has a model that takes anything and one that fails with 500 past 1000 bytes. The expected tries were worked out by hand from the search and the fakes before the tests ran: on vision from 4096, 4096 refused, 1365, 2730 and 3413 taken, 3754 refused, 3583 taken, ending 171 apart, and 3583 is 2867 by the server's count; from a guess of 100, eleven tries, ending at 3740, 2992; on hearing, seven tries ending at 1961 by the estimate; on boundless, five tries to the ceiling, and one try ending at the 500. The tests matched them. Schema 297, backend 171, Node 45 and the flows' 51 steps pass, one step new, and 296 screens; the dialog was looked at in the light theme at a desktop's width and the dark theme at a phone's. Thirteen copies, each with one change, fail: the estimate recorded for the server's count; the average recorded for the longest pass, 3668 by the estimate, above the window; the tolerance taken of the guess; a server error taken for too long; a reported window searched; a model not known to chat searched; a search without a guess; x3 on a pass; the search run before the second check, which searched the router's model c; `models()` without the tested window; the window not recorded; the field's placeholder without it; and the dialog sending any guess.

**Not checked:** the test against a real server through LMconman; Z's probe runs, on hailo-gw and llama-serve, are its data. The schema changed again, so `lmcm_db` needs Z's rebuild.

**Added 2026-10-17: the longest pass, and a search without end.** Z: *"Do we ever assign a value smaller than the largest passing value. It feels like it should not because of x6 /3 logic but wanted to confirm."* The search's lower bound only rises: going up, each try taken is longer than the last; going down, the first try taken ends that part; while averaging, a try taken lies above the bound. So the window recorded is the server's count of the longest try taken, never of a shorter one; it is in the server's tokens, so it is a smaller number than the try's length where the estimate counts high, as 2026 for 2473 on hailo-gw. The agent ran `find_out.window` against made-up windows of 21, 50, 100, 300, 1000, 2016, 4081, 8191, 32767 and 131071 tokens from guesses of 1, 7, 100, 4096, 100000 and 1048576: in all 60, the window recorded was the longest try taken.

The same run found a fault: under a window of 20 tokens, the search sent one try again and again, stopped by the run after 60, at 8, 15 and 19 tokens. When the two bounds are a token apart, their average is the lower one, taken again, and 5% of a bound under 20 is less than a token, so the gap never came under it. The search now ends too when its bounds are a token apart; the manual says so. A test with a window of 8 tokens, its tries worked out by hand, ends in 11 tries at 8, and the old ending fails it. For a window of 21 tokens or more the ending is as before, 5% of the bound being a token or more, and the Find out tests, now 23, pass. `.tmp/probes/window_probe.py` ends its search the same old way.

## Added 2026-10-17, against `82ff1bb`: servers of one's own, the database and the backend

Z committed the window work as `82ff1bb`, *"Model capability detection work completed"*, then: *"Before we move on to export and import. I want to add a functionality thet would be really helpful. User scoped model servers. The same kind of design with the admin side ones but these ones are added by each user and can be used by them. (A situation where a household has a main machine they serve models but then each person has their own RPi's with AI hats, so they don't need to share the models. No waiting for model switching when two people are using two different models at the same time etc.)"*

The agent set out what follows from the household's connections, a server of one's own working as one of theirs, seen and used by its owner alone and gone with the account, and asked four questions. Z's answers, as chosen among the agent's options: **an admin switch, on by default**, the agent having recommended it off by default, since until then only an admin could make LMconman's machine send requests to an address they typed; **the admin sees that they exist**, name, address and models, never the key, and may remove one; **a section of profile settings**, where the agent had recommended a screen of its own; and **names unique within each scope**, the picker setting one's own apart.

**What the agent decided.** The switch governs adding, as sign-up's governs accounts: with it off, a member cannot add a server, try one, or change one's address, and keeps checking, testing, using and removing the ones they have; an admin removes any. The admin does not manage a member's server otherwise: changing it, checking it or testing it is refused as for any account but its owner. One connection's and one model's operations act for whoever manages it, an admin for the household's and an owner for their own, rather than being written twice: ten functions lost their `admin_` prefix, and the API paths of one connection or model their `/admin`, by an announced `sed`, the suites passing unchanged after it. Lists, creation, trying and checking all stay in two scopes.

**What was built.**

- **The schema:** `connections.owner`, an account or NULL for the household's, removed with its account; `name_taken` is unique over the owner and the name, NULLs as one, so the household's names are unique among themselves and each account's among its own, PostgreSQL 15's `NULLS NOT DISTINCT`, within 16. `_managed` and `_managed_model` give the connection or model to whoever manages it, refuse a member the household's as `not_admin`, and refuse anyone another account's as not existing. `models()` adds `own`, lists the household's first and then one's own, and leaves out other accounts'; `model_access` and a conversation's choice of model refuse another account's as `no_such_model`. `own_connections`, `own_create_connection`, `own_confirm` and `own_servers_open` serve the owner; `admin_member_connections` and `admin_delete_member_connection` the admin; `managed_connection` gives one row to whoever manages it. The setting `allow_own_servers` is seeded true; `own_servers_closed` answers 403. The scheduled refresh checks every connection, one's own among them.
- **The endpoints:** under `/api/admin/connections` and `/api/own/connections`, the list, the defaults, adding, trying and checking all, the own defaults adding `open`; `/api/admin/member-connections`, listed and removed; and `/api/connections/{id}` and `/api/models/{id}` with their paths for everything else. Find out moved with them, and returns the connection by `managed_connection`.
- **The interface** changed only its paths, and the flows theirs; nothing of it shows a server of one's own yet. The picker still groups models by the connection's name, which would put a household *pi* and one's own *pi* together; the next stage groups by connection and marks one's own.

**How it was checked.** `tests/db/connections.sql` has 43 new checks, 340 in all, over a member's own server: named as the household's and another member's are, but not twice; listed only to its owner; its models after the household's and in no one else's list, used and chosen for a conversation by no one else, the admin included; every operation on it refused to another member and to the admin; the owner changing it, its key, what its model does, and turning it off; the admin's list, with owner and models, and removal, refused for a household connection; with the switch off, adding, trying and changing refused, checking and using not; and an account's servers going with it. `tests/backend/test_own_connections.py`, 5 tests, does the same through the endpoints, with a reply from one's own model. Schema 340, backend 177 and the flows' 51 steps pass. Ten copies, each with one change, fail: anyone managing any connection; everyone's own models in everyone's list; another's model used; a conversation with another's; adding while closed; changing while closed; one name across everyone; the admin removing a household connection as a member's; one's own models listed before the household's; and the switch always reported open. The ninth first passed: the test's two servers had one name, and the order fell to the models' names, which the database's collation sorted as expected under the copy too, ignoring their punctuation; the test's own server was renamed to sort first, and the copy fails it.

**Not checked:** the interface for any of it, the next stage; a rebuild of `lmcm_db` is needed again, and until it Z's running instance, which reloads, calls functions its database does not have.

## Added later on 2026-10-17, against `82ff1bb`: one API key, one connection

The interface of one's own servers was built (`the-frontend.md`, 2026-10-17). Z: *"OK! One thing we should block is adding a server with the same API key twice."* A stored key is encrypted under a random nonce, so two stored copies of one key differ, and the database cannot compare them. The agent asked two questions; Z chose, of the agent's options and as it recommended, a key **unique across every connection**, the household's and every account's own, so that a member cannot add the household's server again as their own, and **whatever its address**, so that one server under two addresses is caught too, two different servers sharing a key then not both being addable.

**What was built.** `keys.fingerprint` gives a key's HMAC-SHA256 under a key that HKDF-SHA256 derives from `connections.encryption_key`, with a purpose of its own, `lmconman connection key fingerprint`, apart from the encryption's; it is the same for the same key and secret, and the database never sees the key. `stored_key` gives the encrypted key and its fingerprint, from the key with the whitespace at its ends removed, and both are sent wherever a key is: adding a connection in either scope, and changing a key. `connections.api_key_fingerprint` is unique, refused as `api_key_taken`, which answers 409, and the constraint `api_key_fingerprint_invalid` keeps a key and its fingerprint together, both there or neither; connections with no key are many. A key is free again once its connection has another or is removed. A change of the configured secret changes every fingerprint, as it leaves every key unreadable. The schema's tests gained the fingerprint in their 25 calls by an announced `sed`, from `pg_temp.fp`, a key's SHA-256 standing in for the backend's fingerprint. The manual's paragraph on the key says it.

**How it was checked.** Nine schema checks, 349 in all: a key a household connection has, refused to another household connection and to a member's own under another address; a member's key refused to the household and as another connection's new key; a key without its fingerprint, and a fingerprint without its key, refused; keyless connections many; a key freed by a new key and by removal. Backend, 179: the fingerprint the same for one key and secret and otherwise not, 32 bytes, without the key in it; and through the endpoints, a key refused again with spaces around it, under another address, to the household, to another member and as a new key, a keyless connection still added, and the key free once its connection is removed or rekeyed. The flows' 54 steps pass. Copies that fail: keys allowed to repeat; the fingerprint taken over the key as typed, spaces and all; a new key keeping the old fingerprint; the fingerprint not keyed by the secret; and a key kept without its fingerprint.

**Not checked:** the refusal's words in the interface, which shows any refusal by its key as every other; the schema changed again, so `lmcm_db` needs a rebuild.

## Added later on 2026-10-17, against `e8ca67d`: export and import, the database and the backend

Z set the order of the work (`planned.md`): export and import, then a ticket queue in hailo-gw, then the rest. *"Next: export/import"*.

**What was settled before** (`the-interface.md`, 2026-10-11): export and import at three sizes, a whole conversation, one message, and several chosen, the last left for the polishing; export as JSON and Markdown, import of JSON alone; and, in the database, an imported reply keeping its model's name without a model (`the-database.md`, 2026-10-12). The agent set out what it would decide, and asked four questions; Z chose each as the agent recommended: **every version in the JSON**, the Markdown holding the path shown; **images inside the JSON**, in base64; **original times kept**; and **downloaded at once**, nothing kept.

**What the agent decided.** An import never merges: each conversation in a file becomes a new one of the importer's, a one-message file too. A conversation's model is matched by its name and its connection's among the models the importer may use, the household's first when one's own has the same names, and left unchosen when none matches; replies keep their names and no model. One message exported is the message alone, or, for a reply, the reply after the message it answers, so that it comes back in as a pair, the answered message without its own parent. A file names its format and version, `lmconman-conversations` and 1, and an import of anything else is refused. Only LMconman's own files are imported; another program's would need reads first. A file is imported whole or not at all.

**What was built.**

- **The database:** `_exported` gives a conversation as an export holds it, its title, times, system prompt, output limit, model by name and connection, leaf, and every message in the order added, each with its parent, role, content, reasoning, names, counts, state, error, time and images by path, name and type; given message ids, only those, a parent left out read as none. `export_conversations` gives one's own, those named or all, the most recently changed first; `export_message` one message, as above. `import_conversations` takes a JSON array of conversations, each image given as the file the backend has written, and adds them in one call, keeping each conversation's and message's time, the tree and the leaf; it refuses, as `import_invalid`, a message whose parent is not an earlier one, an id given twice, a leaf that is none of the messages, or a value not of its kind, and otherwise refuses as the rule broken, such as `parent_invalid` for a reply opening the conversation, `error_invalid` or `title_invalid`.
- **The backend,** `lmconman/exports.py`: `GET /api/export` for everything, `GET /api/conversations/{id}/export` and `GET /api/messages/{id}/export`, each with `format` json or markdown, answering a file to save, named after the conversation's title or the date; and `POST /api/import`, the file as the request's body, within `storage.max_upload_mb`. The JSON's images are read from disk into base64; one whose file is gone is left out. The Markdown is each conversation's title and its path, each message under who wrote it and when in UTC, a reply's reasoning quoted before it, an image by name, and a failed or stopped reply said so. An import is checked against the format, each image decoded and recognized by its first bytes as PNG, JPEG or GIF, written into `images/` under a random name, and the files written are removed when anything is refused.

**How it was checked.** `tests/db/conversations.sql` gained 27 checks, 376 in all: the export of the conversation its tests build, with versions, a stopped and a failed reply, an imported one and images, holds every message in order, its title, model, leaf and two images in order, a version chosen first so that the leaf is not the newest message; everything exported is every conversation; another person's is refused; one reply comes with the message it answers, and a person's message alone. Imported back, the copy has the title, settings and times, every message with its time and names and no model, the same path and versions, the model of the same names, and its images as files in order. A message keeps a time given it; an import with no messages has its own; and each refusal named above is checked, a refused import adding none of its conversations. `tests/backend/test_exports.py`, 5 tests: a conversation with an image and a regenerated reply exported, its file's name and form, the image's bytes in it; imported by another account, its path, versions, times, names and image's bytes the same, and its model matched; the Markdown holding the path, the image's name and one reply of two; one message and everything; another person refused; and an import refused for its format, its version, an image not in base64 or not an image, and a reply opening it, with no file and no conversation left, and one too large. Seven copies fail: an import dated now; the leaf ignored; no model matched; images left out of the JSON; the Markdown holding every version; files left when an import is refused; and only the path exported. The first passed the schema's checks at first, the test's one transaction giving the original and the copy the same time, and a message with a time of its own now catches it.

**Not checked:** the interface, the next stage, and the manual, which waits for it; an export of everything with its images may pass the upload limit and be refused on import, which the manual should say. The schema changed, so `lmcm_db` needs a rebuild.

## Added later on 2026-10-17, against `e2c4e5b`: a line for each server, designed

Z, after the export's interface: *"The ticket queue and request place in line next."* It was planned in hailo-gw (`hailo-gw.md`, 2026-10-17: requests for different models, in turn), with *"we can also show if the user's request is in line and how many requests ahead of it."*

**What hailo-gw does now**, read in `.tmp/hailo-gw/hailo_gw.py`, Z's own code: one `threading.Lock` over each chat request, the model chosen, swapped in and the whole answer generated under it before any of it is sent; a transcription takes it for each chunk; the return to the default model after idling takes it only when it is free. Waiting for the lock is invisible to the client.

**The agent's proposal:** each request a ticket, served strictly in the order taken; "ahead" counting every request before it, the one being answered included; each chunk of a transcription taking its turn at the back, so that chat requests still come between chunks; the return to the default model only when the line is empty; and a request whose client has gone leaving the line. Z chose each of the four questions asked with it as the agent recommended, but the first:

- **Where the line lives.** Z: *"I think we should build one in hailo-gw and another in llama-gw. We also build one on LMcm as a backstop, so it still works with any server."*
- **How the place reaches LMconman:** lines in the reply. LMconman asks for them with a request header; while a request waits, the gateway sends a comment line with its count when the count changes and every few seconds, and other clients see nothing new. An error after waiting comes as a line LMconman reads, the reply having begun.
- **The timeout:** the wait in line does not count; the answer timeout covers the swap and the answer once its turn comes.
- **What the person sees:** the place alone, *In line, 2 ahead*, in place of the line being written, and at its turn the line being written.

**Four more, asked after.** llama-serve is a systemd unit that runs llama.cpp's server with no process of its own to hold a line, and LMconman runs as one process, so a line kept in its memory serves every request it sends. Z chose as the agent recommended, but the first, where the agent recommended nothing:

- **llama-gw** is a gateway in front of llama.cpp's server, a proxy of ours like hailo-gw holding the line; it needs reads of llama.cpp's documentation on parallel requests and loading models.
- **LMconman's line** is set for each connection by whoever manages it, as *Requests at a time*: empty sends every request as it comes, as now; 1 makes a line; more lets that many through at once.
- **Each connection has its own line**, a household connection and a personal one to the same server apart, which the manual says.
- **The order:** LMconman first, its line, reading a server's place lines, showing the place, and the manual's account of the signal; then hailo-gw's tickets and lines; then llama-gw, each reviewed before the next.

**The first stage, LMconman's, built.**

- **The database:** `connections.requests_at_a_time`, NULL or above 0 (`requests_at_a_time_invalid`); given to the create functions as a last argument that defaults to NULL, and to `update_connection` as one that does not, so that a change leaving it out is refused rather than clearing it; returned with the connection's rows, and by `model_access`, with the connection's id, and `connection_access`.
- **The line,** `lmconman/line.py`: one for each connection id, in the application's memory, a ticket waiting until it is first and fewer than requests at a time have their turn; its place, the requests ahead of it, the ones with their turn included, given each time it changes; a ticket that stops waiting leaving it.
- **What waits in it:** a chat reply, which streams its place as the event `queue`, and `queue` with 0 at its turn; a transcription, from *Transcribe* and the microphone; and each of Find out's tests and each try of its search for a window, so that people's requests come between them.
- **A server's own line:** the relay sends every chat on the OpenAI-compatible protocol with `X-Queue-Place: 1`, reads `: queue-place N` as a place, passed to the browser as the same event, and `: queue-error` and a JSON object as a failure of that object's status, as an error status before the stream would be. The names are the agent's; the manual gives them, for any gateway to send.
- **The interface:** *Requests at a time* in a connection's form, the household's and one's own, under the timeouts, empty for as many as come; a reply in a line shows *In line, 2 ahead* in place of the line being written.

**Not built in this stage:** places for a transcription in a server's line, which answers it in one piece and cannot carry place lines, so that it waits there unseen and its wait counts against the answer timeout; and a line shared by connections to one address, where Z chose each connection's own.

**How it was checked.** `tests/db/connections.sql` gained 7 checks, 383 in all: a connection made without requests at a time has none; the admin sets them, and `model_access`, with the connection's id, `connection_access`, `managed_connection` and `admin_connections` give them; a member's own connection is made with them; and 0 and -2 are refused. `tests/backend/test_line.py`, 9 tests: the line alone, every request at once without a number, one at a time in the order they came, two at a time, and a ticket that stops waiting leaving its place to the one behind; through the application, a second reply to a connection of one at a time not reaching the server until the first is done, its events `queue` 1 and 0 before its pieces; a server's places 2, 1 and 0 passed on, with the header sent; an error line at the turn failing the reply as `http_400` with the server's words; a transcription and Find out sending nothing while the line is held; and, with a made-up gateway served by Uvicorn over a Unix socket, so that HTTPX's read timeout is a real one, place lines 0.4 s apart keeping a reply waiting 1.2 s past an answer timeout of 1 s, while a server silent for 1.6 s times out. Nine existing backend tests that change a connection now send its requests at a time, which a change must. Flows, 61, 2 new, in a fresh folder: a server's line holding a reply two places from its turn, the page showing *In line, 2 ahead* with the line being written hidden, and the reply at its turn; and *Requests at a time* set to 1 in the laptop's form, a reply held there, and the page's reply showing *In line, 1 ahead* and not reaching the server until the first is done. Screens, 340, 8 new, a reply in a server's line in the four themes at both widths; looked at: dark at a desktop's width, light with high contrast at a phone's, and the connection's form light. Copies that fail: the last to come served first, a place given only the first time, a ticket that stops waiting staying, a reply's line ignoring its number, a server's places not read, the header not sent, an error line ignored, a transcription and Find out's tests not waiting, the answer timeout over the whole wait, requests at a time not given to the backend, and 0 taken, each at its test; and at the flows, the line being written left beside the place, the place never shown, and the form never sending the number. Two copies were first written so that the code would not run, a generator without its `yield` and `async for` over a list, and were written again as the two above that run and behave wrongly.

**Not checked:** a real gateway, which the next stage builds; a line under many requests at once; and the schema on PostgreSQL 16. The schema changed again, so `lmcm_db` needs a rebuild; until it has one, by a reading of the code and not run, LMconman on port 8642 cannot send a chat, the code asking `model_access` for columns `lmcm_db` does not have.
