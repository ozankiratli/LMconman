# llama-gw

llama-gw runs llama.cpp's server, `llama-server`, as a systemd service for your local network, behind a gateway of its own. The gateway keeps a line of requests: a request that can make the server load or run a model waits there for its turn, in the order the requests came, and a client that asks is told its place while it waits. Everything else passes straight through. It is a set of six files and the steps below; the server itself is llama.cpp's, which you build or install first.

**It is for a local network or a VPN, and nothing else.** Do not expose the gateway or the server to the internet.

It was written for LMconman, the Language Model Connection Manager, and works with any client that speaks the OpenAI-compatible API. It replaces llama-serve, an earlier setup of the same server without the gateway; *Replacing llama-serve* below moves an installation of it over.

## How it fits together

```
clients --> llama-gw (the network, LLAMA_GW_PORT) --> llama-server (this machine alone, LLAMA_ARG_PORT)
```

Two services run as one user, `llama-gw`:

- **`llama-gw-server`** runs `llama-server`, listening on this machine alone, so that nothing on the network reaches it but through the gateway.
- **`llama-gw`** runs the gateway, which listens on the network and passes every request on to the server, and the server's answer back as it comes. Starting it starts the server; stopping or restarting the server stops or restarts it.

Both read one settings file, `/etc/llama-gw/llama-gw.env`, and one key file, `/etc/llama-gw/api-key`.

## What it needs

- A Linux machine with systemd, such as a Raspberry Pi 5.
- llama.cpp's server, `llama-server`, built or installed on it. llama-gw was written against build 11058, commit `f072b10`; another build may name its options differently.
- One or more models in GGUF format.
- Python 3 with FastAPI, Uvicorn and HTTPX, for the gateway. It was checked with FastAPI 0.143, Uvicorn 0.54 and HTTPX 0.28 on Python 3.14; your system's packages may be older, and the smoke test after installing shows whether they serve.
- Python 3 on the machine you run the smoke test from.

## The files

| File | Goes to | What it is |
|---|---|---|
| `llama_gw.py` | `/opt/llama-gw/llama_gw.py` | the gateway |
| `llama-gw.env` | `/etc/llama-gw/llama-gw.env` | the settings of the gateway and of the server |
| `llama-gw.service` | `/etc/systemd/system/llama-gw.service` | the systemd unit that runs the gateway |
| `llama-gw-server.service` | `/etc/systemd/system/llama-gw-server.service` | the systemd unit that runs the server |
| `smoke_test.py` | anywhere | checks the running gateway and server from any machine |
| `Manual.md` | `/opt/llama-gw/Manual.md` | this manual |

The services run as their own user, `llama-gw`, whose home is `/var/lib/llama-gw`. They read the models from `/opt/llama-gw/models` and the key from `/etc/llama-gw/api-key`, and can write only to their home.

## Installing

Run these on the machine that serves the models, from a folder holding the six files.

**1. The user and the folders.**

```
sudo useradd --system --user-group --home-dir /var/lib/llama-gw --no-create-home --shell /usr/sbin/nologin llama-gw
sudo mkdir -p /opt/llama-gw/models /etc/llama-gw
sudo install -d -o llama-gw -g llama-gw -m 700 /var/lib/llama-gw
```

The user's home is `/var/lib/llama-gw`, the one folder the services may write: llama.cpp's server, started for several models, looks for a cache under its user's home, and the services cannot see `/home`.

**2. The gateway's Python packages.** On Debian and Raspberry Pi OS:

```
sudo apt install python3-fastapi python3-uvicorn python3-httpx
```

**3. The models.** Copy your GGUF files into `/opt/llama-gw/models`, where the services can read them but not change them:

```
sudo cp your-model.gguf /opt/llama-gw/models/
sudo chmod 644 /opt/llama-gw/models/*.gguf
```

**4. The key.** Clients send it as `Authorization: Bearer <key>`. This makes a new random key and writes it where only root and the services can read it:

```
python3 -c "import secrets; print(secrets.token_urlsafe(32))" | sudo install -m 640 -o root -g llama-gw /dev/stdin /etc/llama-gw/api-key
```

To see it, for pasting into a client: `sudo cat /etc/llama-gw/api-key`. The file may hold several keys, one per line, and lines starting with `#` are comments.

**5. The settings.**

```
sudo install -m 640 -o root -g llama-gw llama-gw.env /etc/llama-gw/llama-gw.env
sudoedit /etc/llama-gw/llama-gw.env
```

Set at least the gateway's port, and the model's file and name; *The settings* below explains each.

**6. The gateway and the units.** `llama-gw-server.service` starts `/usr/local/bin/llama-server`. If `command -v llama-server` prints another path, change `ExecStart` in it to that path first. Then:

```
sudo install -m 644 llama_gw.py Manual.md /opt/llama-gw/
sudo install -m 644 llama-gw.service llama-gw-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now llama-gw
```

Enabling `llama-gw` is enough: it starts `llama-gw-server` with it.

**7. Check it.** On the same machine, `curl http://127.0.0.1:<LLAMA_GW_PORT>/health` answers `{"status":"ok"}` once the server has loaded its model, HTTP 503 while it loads, and HTTP 502 while the server does not answer at all. From another machine, run the smoke test (below).

## The settings

`/etc/llama-gw/llama-gw.env` holds one `KEY=value` per line, with no quotes, no spaces around the `=`, and no comment on the same line as a value. To leave a setting to its default, comment its line; do not leave its value empty.

**The gateway's:**

| Variable | In the file | Default |
|---|---|---|
| `LLAMA_GW_BIND` | `0.0.0.0`, every address of the machine; or one of its addresses | -- |
| `LLAMA_GW_PORT` | `8080`, the port clients use | -- |
| `LLAMA_GW_AT_A_TIME` | `1`: how many requests that take a turn reach the server at once | `1` |
| `LLAMA_GW_CONNECT_TIMEOUT_S` | commented: seconds to wait for the server to accept a connection | `10` |
| `LLAMA_GW_MAX_BODY_MB` | commented: the largest request body taken, in megabytes | `50` |
| `LLAMA_GW_LOG_LEVEL` | commented | `INFO` |

**The server's**, each read by llama.cpp's server as the option it names; the gateway reads `LLAMA_ARG_HOST`, `LLAMA_ARG_PORT`, `LLAMA_ARG_API_KEY_FILE` and `LLAMA_ARG_MODEL` too:

| Variable | Option | In the file | The server's default |
|---|---|---|---|
| `LLAMA_ARG_HOST` | `--host` | `127.0.0.1`, this machine alone | `127.0.0.1` |
| `LLAMA_ARG_PORT` | `--port` | `8081`, a port no other program uses, and not `LLAMA_GW_PORT` | `8080` |
| `LLAMA_ARG_API_KEY_FILE` | `--api-key-file` | `/etc/llama-gw/api-key` | none: no key |
| `LLAMA_ARG_MODEL` | `--model` | the model's file | -- |
| `LLAMA_ARG_ALIAS` | `--alias` | the name clients use for the model | the file's path |
| `LLAMA_ARG_MODELS_DIR` | `--models-dir` | commented; the folder of models, for several | off |
| `LLAMA_ARG_MODELS_MAX` | `--models-max` | commented; how many models are loaded at once | `4`; `0` is no limit |
| `LLAMA_ARG_CTX_SIZE` | `--ctx-size` | `8192` tokens | `0`, the model's own |
| `LLAMA_ARG_N_PARALLEL` | `--parallel` | `1` slot, one request at a time | `-1`, the server decides |
| `LLAMA_ARG_THREADS` | `--threads` | commented | `-1`, the server decides |

The gateway needs `LLAMA_ARG_API_KEY_FILE`, and does not start without it, or with a file that holds no key. The server's unit also starts it with `--no-ui`, so llama.cpp's own chat page is not served.

**The context size** is how much text, in tokens, the model holds at once. A model's own is often far more than a small machine's memory holds, which is why the file sets one.

**A UNIX socket.** An `LLAMA_ARG_HOST` ending in `.sock` makes the server listen on that socket instead of a port, and the gateway reaches it there; it must be in a folder the services may write, such as `/var/lib/llama-gw`. The gateway's checks used one; with llama.cpp's server it is not tried.

**Prompts are not logged.** The gateway logs each request's method, path, status, wait and time, and nothing of its content. The server writes prompts to files only when `--log-prompts-dir` is given, which llama-gw does not do. Both services' messages go to systemd's journal.

## One model, or several

**One model** is what the file sets up: `LLAMA_ARG_MODEL` names its file, and `LLAMA_ARG_ALIAS` the name clients see in the model list and send in requests.

**Several models:** comment `LLAMA_ARG_MODEL` and `LLAMA_ARG_ALIAS`, and set `LLAMA_ARG_MODELS_DIR` to the folder of models. The server then loads a model when a request names it, and keeps at most `LLAMA_ARG_MODELS_MAX` loaded; on a machine with little memory, `1`. The model list names each model by its file's name without `.gguf`, and requests use that name.

## The line

**What waits for its turn:** every request but a `GET`, a `HEAD` or an `OPTIONS`, which is every request that can make the server load or run a model, and a `GET` that names a model in its query without `autoload=false`, as `GET /props?model=...` does on a server with several models, where it loads the model. On a server with one model, `LLAMA_ARG_MODEL` set, the two requests that count tokens, `POST /tokenize` and `POST /v1/chat/completions/input_tokens`, do not wait, since they cannot load another; with several, they wait like the rest. Every other request, the model list and the health check among them, passes at once.

**How many at once:** `LLAMA_GW_AT_A_TIME`, `1` unless you change it. Raise it only as far as the server answers at once, `LLAMA_ARG_N_PARALLEL`; with several models and room for one loaded, keep it at `1`, so that a request for another model waits for the one being answered rather than reaching the server while it answers.

**Being told the place.** A streamed request sent with the header `X-Queue-Place: 1`, as LMconman sends each chat, is told its place while it waits: a comment line in the event stream, `: queue-place 2`, the number of requests ahead of it, those being answered included, whenever the number changes and every 5 seconds, and `: queue-place 0` when its turn comes. The server's reply follows as usual. An error from the server once the turn has come, or no answer from it, is sent as `: queue-error` and a JSON object, `{"status": 400, "error": {...}}`, the server's own error where it gave one. A request without the header waits in silence.

**A client that goes** while it waits leaves the line, and one that goes while it is answered ends its turn: the gateway closes its request to the server, and the next request has its turn.

**One process.** The gateway keeps the line in its own process, so it runs with exactly one Uvicorn worker, as the unit starts it.

## Running it

```
systemctl status llama-gw llama-gw-server
sudo systemctl restart llama-gw-server   # after changing the server's settings; restarts the gateway too
sudo systemctl restart llama-gw          # after changing the gateway's settings or llama_gw.py
sudo systemctl stop llama-gw llama-gw-server
journalctl -u llama-gw -u llama-gw-server -f   # their messages, as they come
```

Each service restarts on its own if it stops with an error.

## Replacing llama-serve

An installation of llama-serve moves over without changing the address or the key clients use. Run these on the machine that serves the models.

1. **Stop llama-serve**, and keep it from starting again: `sudo systemctl disable --now llama-serve`.
2. **Make llama-gw's user and folders**, step 1 of *Installing*, and install its Python packages, step 2.
3. **Move the models:** `sudo mv /opt/llama-serve/models/* /opt/llama-gw/models/`.
4. **Keep the key:** `sudo install -m 640 -o root -g llama-gw /etc/llama-serve/api-key /etc/llama-gw/api-key`.
5. **The settings:** install `llama-gw.env` as in step 5 of *Installing*, then carry over from `/etc/llama-serve/llama-serve.env` the model settings, `LLAMA_ARG_MODEL` and `LLAMA_ARG_ALIAS`, or `LLAMA_ARG_MODELS_DIR` and `LLAMA_ARG_MODELS_MAX`, with `/opt/llama-serve/models` changed to `/opt/llama-gw/models`, and the context size, slots and threads. Set `LLAMA_GW_PORT` to llama-serve's old `LLAMA_ARG_PORT`, so that clients keep their address, and give the server a port of its own in `LLAMA_ARG_PORT`, with `LLAMA_ARG_HOST` at `127.0.0.1`.
6. **Install and start**, step 6 of *Installing*, and check it, step 7.
7. **Once it serves**, remove what is left of llama-serve: `sudo rm /etc/systemd/system/llama-serve.service`, `sudo systemctl daemon-reload`, `sudo rm -r /etc/llama-serve /opt/llama-serve /var/lib/llama-serve`, and `sudo userdel llama-serve`.

## Connecting LMconman

In LMconman's *Connections*, add a connection with, or change llama-serve's to:

- **the base URL** `http://<this machine's address>:<LLAMA_GW_PORT>/v1`;
- **the key**, a line in `/etc/llama-gw/api-key`;
- **the protocol** left to be detected;
- **Requests at a time** left empty: the gateway keeps the line, and tells each chat its place.

With one model, LMconman reads the model's window from the server and counts a conversation's tokens exactly. With several, it reads the window of each model loaded when the connection is checked, or *Find out* finds it; the count is then an estimate.

## The smoke test

From any machine that reaches the gateway, with the key in a file of its own:

```
python3 smoke_test.py http://<this machine's address>:<LLAMA_GW_PORT> --key-file key.txt
```

It checks that the health endpoint answers without the key, that the model list is refused without the key and given with it, that the server counts a request's tokens, and the line: a second streamed chat, sent while a first is being answered, is told its place and then `0` before its reply, which begins once the first has ended. It then measures, and reports, whether a reply stops at the output limit, sent as `max_completion_tokens`, which fields a streamed reply carries, `reasoning_content` among them for a model that reasons, and the shape of the error for a malformed request. `--model NAME` picks the model; otherwise it asks the first the model list names, which, on a server with several models, may load it. It prints statuses, counts, places and the names of fields, never what the model wrote, and exits with 1 if a check fails. With `LLAMA_GW_AT_A_TIME` above 1, the check of the line fails, since the second chat does not wait.

## Troubleshooting

- **A service does not start, or restarts over and over:** `journalctl -u llama-gw -u llama-gw-server -n 50`. For the server, the usual causes are a model path that does not exist, a model under `/home`, a model file the `llama-gw` user cannot read, or a path in `ExecStart` that is not where `llama-server` is. For the gateway, a key file it cannot read or that holds no key, which its message names, or a missing Python package.
- **`Permission denied [/home/llama-gw/...]` in the journal:** the services' user has its home under `/home`, which they cannot see. Give it its folder as its home: `sudo usermod --home /var/lib/llama-gw llama-gw`, then restart the services.
- **HTTP 503 from `/health`:** the model is still loading. **HTTP 502:** the server behind the gateway does not answer: check `llama-gw-server`, and that `LLAMA_ARG_HOST` and `LLAMA_ARG_PORT` are where it listens.
- **HTTP 401:** the client sent no key, or one that is not in `/etc/llama-gw/api-key`. After changing the key file, restart both services.
- **HTTP 413:** the request is larger than `LLAMA_GW_MAX_BODY_MB`.
- **A client waits and is never told its place:** it did not send `X-Queue-Place: 1`, or its request is not streamed.
- **Nothing answers from another machine:** check that `LLAMA_GW_BIND` is not `127.0.0.1`, and that the machine's firewall lets `LLAMA_GW_PORT` through from your network. The server's port needs no opening.
- **A port is in use:** another program listens on `LLAMA_GW_PORT` or `LLAMA_ARG_PORT`; change it.

## Files and sources

The six files above are written for llama-gw; the gateway's line follows the one in [hailo-gw](https://github.com/ozankiratli/hailo-gw), the gateway for a Hailo NPU. What they say about llama.cpp's server comes from its documentation, `tools/server/README.md` in [github.com/ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp), read at four commits:

- `f072b103714dfa1eee531f80b24512faf38e3dd2`, the build named above: its table of options; and serving several models, how a request names a model, and when a model is loaded for it;
- `5c8854fd88319125125dc4b836c98b1b215b0f23`: the health endpoint, the model list, the key, and counting tokens;
- `358a420ec4ed59b6b0be08b1d1f71dd478b99a99`: the context size and the slots, the model list, and counting a chat request's tokens;
- `cbe28bb3cb0758f0c566a9a3561766821aeb0748`: chat completions, and the reasoning in a reply.
