# llama-gw

**Written 2026-10-18, against the tree at `38a02a5`**, which Z committed as *"Stop fixes, background chats, animations, find out order fix"*. llama-gw is the third stage of the line for each server (`the-backend.md`, 2026-10-17): a gateway in front of llama.cpp's server that keeps a line of requests, and the service around both. It replaces llama-serve (`llama-serve.md`), and lives in `utils/llama-gw`, as Z decided for it and hailo-gw on 2026-10-17 (`planned.md`). Its files run on a machine of Z's; nothing here says which, or where.

## Z's word

Z: *"llama-gw This one is involved but I think you have everything you need. Complete all necessary steps in one pass. I will then replace the services etc on the Pi."*

What was settled before, on 2026-10-17 (`the-backend.md`): llama-gw is *"a gateway in front of llama.cpp's server, a proxy of ours like hailo-gw holding the line"*, LMconman's line is a backstop for any server, and the order was LMconman, then hailo-gw, then llama-gw. The agent wrote then that llama-gw *"needs reads of llama.cpp's documentation on parallel requests and loading models"*. It did not: the gateway holds requests to as many at once as it is set to, so what the server does with several at once, or how it chooses a model to unload, never reaches it. What it needs of the server, the reads already cleared give:

- **R-031**, the router: a POST names its model in its body and a GET in its query, and a model not loaded is loaded for the request unless it adds `?autoload=false`. So what can load a model, and must wait, is known without reading further.
- **R-023**, the options: the `LLAMA_ARG_*` variables, `--host`, whose value ending in `.sock` binds a UNIX socket, `--port`, `--api-key-file` and its format, `--parallel` and `--models-max`.
- **R-003** and **R-019**: `GET /health` needs no key, keys are sent as `Authorization: Bearer`, `POST /tokenize` and `POST /v1/chat/completions/input_tokens` count tokens, and a server's slots answer requests.
- **llama-serve's measurements on Z's instance** (`llama-serve.md`): the router's search of a cache under its user's home, the model list naming files without `.gguf`, and llama.cpp's error shape, `error.code`, `error.message`, `error.type`, with the code the HTTP status.

No new read was proposed, and none was made.

## What was built

Six files in `utils/llama-gw`, written new: `llama_gw.py`, the gateway; `llama-gw.env`, the settings of both; `llama-gw.service` and `llama-gw-server.service`, the units; `smoke_test.py`; and `Manual.md`. The gateway's line follows hailo-gw's, Z's own work (`hailo-gw.md`), written again for asyncio: tickets in the order taken, a place counting those with a turn, the place told when it changes and every 5 seconds, `: queue-place 0` at the turn, and `: queue-error` once the stream has begun. Its manual and smoke test grew from llama-serve's, which the agent wrote.

**What the agent decided, for Z to keep or change:**

- **Two units, one user.** `llama-gw-server` runs `llama-server` on `127.0.0.1`, and `llama-gw` the gateway on the network; the gateway's unit `Requires=` the server's, so starting it starts the server, and restarting the server restarts it. Restarting the gateway, after a change to its code, leaves the server and its loaded models alone.
- **One settings file for both**, `/etc/llama-gw/llama-gw.env`: the gateway reads the server's address, port, key file and model from the same `LLAMA_ARG_*` variables the server reads, so the two cannot disagree.
- **One key file, checked twice.** The gateway checks the key before a request joins its line, so a request without one never holds a place; then passes the header on, and the server checks it again against the same file, read in llama.cpp's format, one key a line and `#` for comments. The gateway does not start without the file, or with one that holds no key.
- **What waits:** every request but a GET, a HEAD or an OPTIONS, and a GET naming a model without `autoload=false`. On a server started with one model, the two counting requests pass at once, since they cannot load another, so that LMconman's meter does not wait behind a reply being written; on a router they wait like any POST.
- **One at a time by default**, `LLAMA_GW_AT_A_TIME=1`, a knob for a server with more slots.
- **A client that goes** leaves the line while it waits, polled every second for a request told nothing, which no stream ends; and ends its turn once answered, the gateway closing its request to the server.
- **The answer closes its own stream** when it ends, however it ends, rather than leaving it to be freed: the failure LMconman's own *Stop* had on 2026-10-15 (`the-backend.md`), a stream left waiting at the piece it last handed over.
- **No HTTP middleware.** hailo-gw limits a body's size in an `@app.middleware`, which wraps every answer in Starlette's `BaseHTTPMiddleware`; llama-gw does it in its one handler, before the body is read and after. The agent chose this before testing, from its own knowledge of how that middleware stands between a stream and its client, and did not measure the alternative.
- **A UNIX socket** as the server's address works with the gateway, and its checks use one so that they need no second port; with llama.cpp's server it is not tried, as the manual says.
- **Ports in the file**: the gateway on `8080`, the server on `8081`. Z's instance's port stays out of the repository; *Replacing llama-serve* in the manual tells Z to set `LLAMA_GW_PORT` to llama-serve's old port, which keeps LMconman's connection as it is.
- **The gateway runs on the system's Python** with Debian's `python3-fastapi`, `python3-uvicorn` and `python3-httpx`, as hailo-gw runs on Debian's FastAPI and Uvicorn. FastAPI, Uvicorn and HTTPX are libraries Z approved for LMconman (`CLAUDE.md`).
- **Its checks live in the agent's scratchpad**, as hailo-gw's do; the smoke test is the one tracked.

**From the agent's own knowledge, not a read:** systemd's meaning of `Requires=` and `After=`; the names of Debian's packages; HTTP's hop-by-hop headers, which the gateway does not pass on; and Starlette's `Request.is_disconnected()`, part of its public interface.

## How it was checked

**The gateway's checks**, 16, in the agent's scratchpad (`llama-gw/test_gateway.py`): the gateway served by Uvicorn on 127.0.0.1:8644, in front of a made-up llama.cpp server served by Uvicorn on a UNIX socket in a temporary folder, with real HTTP clients. They check: the key, needed but for `/health`, a wrong one refused before the server is asked, and the header passed on without `X-Queue-Place`; a request told its place, `: queue-place 1`, and again after the interval, and `0` at its turn, reaching the server only once the first has ended; a request told nothing waiting, and leaving the line when its client goes; a request told its place leaving when its client goes; a client going while answered, the next taking its turn; a client that stops reading and goes; the answer, called as an ASGI app with a send that never returns and the request cancelled there, with the garbage collector off and every answer kept, closing its stream and ending its turn; a plain answer ending its turn; an error at the turn as a `: queue-error` line with llama.cpp's own error, and passed back as it was to a request told nothing; a server that does not answer, 502 either way; a GET naming a model waiting, and one with `autoload=false`, the model list and a `/props` naming none passing; counting waiting on a router and not with one model; two at a time, the third told place 2; a body too large refused, by its length, chunked, and announced and never sent; and a key file with no key, or none named, or a turn count of 0, refusing to start. All 16 pass, in each of five runs.

**Copies that fail**, 14, each at its check: a placed request that goes staying in line; a plain answer keeping its turn; a wait told nothing never looking for its client; every GET waiting; `autoload=false` ignored; the place header passed on; one model ignored; one at a time whatever is set; a place without those with a turn; the place told once; any key taken; an error at the turn passed back raw; the answer's stream left open; and no limit on the body. Two of them first survived. The stream left open passed because Python frees an answer at once, closing its stream, when nothing else holds it, and because Uvicorn lets a write to a client that has gone finish; the check was written again as the ASGI call above, whose send never returns. The body without its check before reading passed because the check after reading caught it; the check now also sends a length it never fills, and the copy then failed, at first by hanging the run, since the check's own socket stayed open, which a `finally` fixed.

**Found by the checks, in the checks:** five failed at first because each threw away the stream of a request meant to hold its turn, and Python closed it, so the gateway rightly ended the turn. Keeping every stream for the test's length fixed them.

**The smoke test**, against the gateway in front of a made-up server answering as the reads describe, in the agent's scratchpad (`llama-gw/smoke_harness.py`): every check passed, the line's reporting places `[1, 0]` and the second reply beginning after the first ended; with `LLAMA_GW_AT_A_TIME=2`, the line's check failed and the test exited with 1. Its first draft compared when the two requests ended, which would hold even with no wait; it now compares when the second reply began with when the first ended.

**The units:** `systemd-analyze verify` reports only that `/usr/local/bin/llama-server` does not exist on this machine; a copy with one directive misspelled is reported too.

**Not checked:** a real llama.cpp server behind the gateway. This machine has one, `/usr/sbin/llama-server`, and a model in `.tmp/models`, but starting it is a process of minutes and much of the machine, and was not run without Z's word. Nor the Pi, Debian's older packages, a UNIX socket with llama.cpp's server, or more than one at a time with a real router.
