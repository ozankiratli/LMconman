# Hailo-10H AI Gateway Manual

Oct 10, 2026 · @Z

A Raspberry Pi 5 runs a vision model, text models and Whisper on its Hailo-10H NPU and serves them to clients on the local network, LMconman and Nextcloud among them, through hailo-gw, an OpenAI-compatible gateway on port 8090. The runtime is HailoRT 5.4.0; the original 5.1.1 setup, and how to go back to it, are in `HailoRT-5.1.1.md`.

## Architecture

Clients call the gateway over plain HTTP with an API key; the gateway is the only process that opens the NPU, which holds one text or vision model plus Whisper. Dashed = planned.

## Current state

Everything AI runs on the Pi; its clients only call it over the LAN with an API key. Plain HTTP for now; TLS is an open item.

| Item | Value |
| --- | --- |
| Pi | Raspberry Pi 5 + AI HAT+ 2 (Hailo-10H, 8 GB on-board RAM), Debian 13 Trixie, static LAN IP |
| HailoRT | 5.4.0: `hailort` + `h10-hailort-pcie-driver` debs from Hailo's Developer Zone, both on `apt-mark hold` |
| Firmware | 5.4.0 (`hailortcli fw-control identify`) |
| Device node | `/dev/h1x-0` (was `/dev/hailo0` on 5.1.1) |
| Python binding | `hailort-5.4.0-cp313` wheel in venv `/opt/hailort5.4.0_venv` (`--system-site-packages`) |
| Gateway | `/opt/hailo-gw/hailo_gw.py`, FastAPI + uvicorn, 1 worker, user `hailo`, port 8090 |
| Config | `/etc/hailo-gw/hailo-gw.env` (root:hailo 0640) |
| API key | `/etc/hailo-gw/api-key` (root:hailo 0640) |
| Unit | `/etc/systemd/system/hailo-gw.service` |
| Models | `/opt/hailo-models-5.4.0/{vlm,llm,stt}/*.hef` (root-owned, 0644), linked as `/opt/hailo-gw/models` |
| Default model | `qwen3-vl-2b-instruct` + `whisper-small` |
| Other slot models | `qwen2-vl-2b-instruct`, `qwen3-1.7b-instruct`, `deepseek-r1-distill-qwen-1.5b`, `llama3.2-1b-instruct`, `qwen2.5-coder-1.5b-instruct` |
| Test assets | `/opt/hailo-gw/smoke_test_54.py`, `/opt/hailo-gw/testdata/speech.wav` (original in `/root/build/hailo-gw/`) |
| Clients | OpenAI-compatible ones on the LAN: LMconman, and Nextcloud's AI apps |

Anything else on the Pi's CPU, such as llama.cpp servers, competes with the gateway for CPU time.

## Measured limits

The NPU holds one generative model at a time plus Whisper, every text/vision model has a fixed 2048-token window, and vision models see a single small frame. These come from the smoke tests on 2026-10-09 (5.1.1) and 2026-10-10 (5.4.0).

**Hardware/runtime rules**

- One LLM or VLM at a time: loading a second fails with "KV-Cache is already in use by another model" (5.4.0; on 5.1.1 a bare `HAILO_INTERNAL_FAILURE`). Whisper can sit beside either.
- Swapping: on 5.4.0 a model can be released and another loaded on the same VDevice. On 5.1.1 an LLM could not be created after a VLM was released; only a full VDevice teardown worked.
- Context: 2048 tokens, input + output together, compiled into the HEF. About 1,500 English words in total.
- Vision frames: Qwen3-VL 512×288, Qwen2-VL 336×336, uint8 NHWC. Input is letterboxed to fit; documents and small text become unreadable.
- Whisper language: 5.1.1 had no auto-detection and defaulted to `en`; 5.4.0 defaults to `language=None` (behaviour untested).

**Per model on 5.4.0** (one prompt each, so speed is reliable but quality is anecdotal)

| Model | Kind | Load (s) | Speed (tok/s) | Notes |
| --- | --- | --- | --- | --- |
| Llama3.2-1B-Instruct | LLM | 16 | 9.6 | fastest; train question wrong |
| DeepSeek-R1-Distill-Qwen-1.5B | LLM | 26 | 7.1 | \~190 tokens of `<think>` before answering; wrong both runs |
| Qwen2-VL-2B-Instruct | VLM | 37 | 6.8 | concise; good text-only chat |
| Qwen3-1.7B-Instruct | LLM | 31 | 4.5 | no think block in this build; train question wrong |
| Qwen3-VL-2B-Instruct | VLM | 9–37 | 4.4 | wordy; landscape frame |
| Whisper-Small | STT | 2–6 | \~3× real time | 25 s clip in 7.8 s, word-perfect whole-clip |
| Whisper-Base | STT | 2 | \~14× real time | drops words; built-in segmentation skipped a sentence on 5.1.1 |

Load times are dominated by reading the HEF from storage; a recently loaded model loads faster from the page cache. The "train question" was: leaves 14:20, trip 95 min, arrival? (correct: 15:55). Don't trust any of these models with arithmetic.

Not available on this hardware: image generation, text-to-speech, embeddings.

## Pi base setup

The gateway runs as an unprivileged system user `hailo` that can read models and code but write only its own state directory.

```bash
useradd --system --user-group \
        --home-dir /var/lib/hailo-gw \
        --shell /usr/sbin/nologin \
        --comment "Hailo inference gateway" hailo
install -d -o hailo -g hailo -m 0750 /var/lib/hailo-gw       # state + hailort.log
install -d -m 0755 /opt/hailo-gw /opt/hailo-gw/testdata      # code, root-owned
install -d -m 0750 -o root -g hailo /etc/hailo-gw            # config
```

| Path | Owner / mode | Why |
| --- | --- | --- |
| `/var/lib/hailo-gw` | hailo:hailo 0750 | working dir; HailoRT writes `hailort.log` into the current directory |
| `/opt/hailo-gw/*.py` | root 0644 | a compromised gateway cannot modify its own code |
| `/opt/hailo-models-*/{vlm,llm,stt}/*.hef` | root 0644, folders 0755 | same for the models |
| `/opt/hailo-gw/models` | root, a link | the model folder the gateway serves |
| `/etc/hailo-gw/hailo-gw.env` | root:hailo 0640 | settings readable only by root and the service |
| `/etc/hailo-gw/api-key` | root:hailo 0640 | API key readable only by root and the service |
| `/opt/hailort5.4.0_venv` | root, `go-w` | Python binding |

**Putting the files in place, and making the key.** From the directory holding the companion files, as root; each gets the owner and mode in the table:

```bash
install -m 0644 hailo_gw.py smoke_test_54.py /opt/hailo-gw/
install -m 0640 -o root -g hailo hailo-gw.env /etc/hailo-gw/hailo-gw.env
install -m 0644 hailo-gw.service /etc/systemd/system/hailo-gw.service
openssl rand -hex 32 | install -m 0640 -o root -g hailo /dev/stdin /etc/hailo-gw/api-key
ls -l /opt/hailo-gw /etc/hailo-gw
```

The last line but one makes a new random key, 64 hex characters, and writes it where only root and the service can read it; it is never printed. Clients send it as `Authorization: Bearer <key>`. To see it, for pasting into a client: `cat /etc/hailo-gw/api-key`. The file holds the one key on one line; writing a new one the same way and restarting the service changes the key. The models, their folders and their link are made in the HailoRT 5.4.0 install, step 6, and the venv in its step 5. The service is started only once those exist (Installing the gateway).

Gotchas:

- `/root` is 0700. Anything the `hailo` user must read (test scripts, audio files) cannot live under `/root`; install a readable copy under `/opt/hailo-gw/`.
- Run manual tests as the service user from a writable directory: `cd /tmp && runuser -u hailo -- …`. Otherwise HailoRT warns it cannot write `hailort.log`.
- Device access: the device node is world-accessible after the driver install (`identify` worked as `hailo` without extra rules). A udev rule restricting it to the `hailo` group was proposed for `/dev/hailo0`; it does not match the 5.4.0 name `/dev/h1x-0`. See open items.

Apt packages for the gateway (installed system-wide, used through the venv):

```bash
apt install python3-fastapi python3-uvicorn python3-multipart python3-pil python3-numpy ffmpeg espeak-ng
```

`espeak-ng` is only for generating test speech.

## HailoRT 5.4.0 install (current)

Raspberry Pi's repos stop at 5.1.1, so 5.4.0 comes from Hailo's Developer Zone: runtime and driver as debs, the Python binding as a wheel in a venv. Only those three pieces are needed.

**Do not install `hailo-gen-ai-model-zoo` (hailo-ollama).** It depends on the generic `hailort` package, so apt pulls in the Hailo-8 runtime 4.23.0 and removes the H10 packages; its 5.1.1→5.2.0 upgrade script ran `rm -rf` on the model directory; it serves text LLMs only; and its 5.4 build needs Python 3.12, which Trixie does not ship. The gateway replaces it.

1. Remove everything of 5.1.1 first, its Python packages and models included; nothing of it may remain when 5.4.0 is installed. Dry run, read every `Purg` and `Remv` line, then purge and reboot, so that the old driver is unloaded:

   ```bash
   systemctl stop hailo-gw
   apt purge --simulate hailo-h10-all h10-hailort h10-hailort-pcie-driver python3-h10-hailort \
                        hailo-tappas-core python3-hailo-tappas hailo-models rpicam-apps-hailo-postprocess
   apt purge hailo-h10-all h10-hailort h10-hailort-pcie-driver python3-h10-hailort \
             hailo-tappas-core python3-hailo-tappas hailo-models rpicam-apps-hailo-postprocess
   apt autoremove --purge
   rm -rf /opt/hailo-models
   reboot
   ```

   Then check that nothing is left; each of these must print nothing:

   ```bash
   dpkg -l | grep -iE 'hailo|h10'
   lsmod | grep -i hailo
   dkms status | grep -i hailo
   ls /usr/lib/python3/dist-packages | grep -i hailo
   python3 -c "import hailo_platform" 2>/dev/null && echo "hailo_platform is still importable"
   ```
2. Get from the Developer Zone (login required): `h10-hailort-pcie-driver_5.4.0_all.deb`, `hailort_5.4.0_arm64.deb`, and the Python binding's wheel for the system's Python. 5.4.0 has wheels for Python 3.8, 3.10, 3.11, 3.12 and 3.13; the tag matches `python3 --version`, `cp313` for Trixie's Python 3.13: `hailort-5.4.0-cp313-cp313-linux_aarch64.whl`. Kept in `/root/build/hailort-5.4.0/`.
3. Dry run, read every `Remv` line, then install, hold, reboot:

   ```bash
   apt install --simulate ./h10-hailort-pcie-driver_5.4.0_all.deb ./hailort_5.4.0_arm64.deb
   apt install ./h10-hailort-pcie-driver_5.4.0_all.deb ./hailort_5.4.0_arm64.deb
   apt-mark hold hailort h10-hailort-pcie-driver
   reboot
   ```
4. Verify: `hailortcli fw-control identify` → `Firmware Version: 5.4.0`, `HAILO10H`. `dpkg -l | grep -iE 'hailo|h10'` should show only `hailort` and `h10-hailort-pcie-driver` at 5.4.0.
5. Python binding in a venv. The wheel's tag must match the Python the venv is made from, `cp313` for Trixie's. `--system-site-packages` keeps FastAPI, uvicorn, Pillow and numpy coming from apt:

   ```bash
   python3 -m venv --system-site-packages /opt/hailort5.4.0_venv
   /opt/hailort5.4.0_venv/bin/pip install /root/build/hailort-5.4.0/hailort-5.4.0-cp313-cp313-linux_aarch64.whl
   chown -R root:root /opt/hailort5.4.0_venv && chmod -R go-w /opt/hailort5.4.0_venv
   /opt/hailort5.4.0_venv/bin/pip list --local      # ideally only hailort
   cd /tmp && runuser -u hailo -- /opt/hailort5.4.0_venv/bin/python -c \
     "import fastapi, uvicorn, multipart, PIL, numpy, hailo_platform; print('OK', hailo_platform.__version__, hailo_platform.__file__)"
   ```

   The path printed must be inside the venv.
6. Models. HEFs are Hailo-compiled files; Hugging Face only has the original weights, which the NPU cannot run. Download into a **new** directory: the filenames match the 5.1.1 ones and `wget -c` would "resume" an old file into a corrupt one.

   Each HEF goes into the folder of its kind, `vlm/`, `llm/` or `stt/`, under its own name, and the gateway serves what is in them: every `.hef` in one is a model of that kind, its id the file name without `.hef`, lowercased. `stt/` holds one Whisper, or none to turn speech off; a HEF at the top of the folder, such as Whisper-Base here, which only the smoke test uses, is not served. The folder is linked as `/opt/hailo-gw/models`, where the gateway looks.

   ```bash
   install -d -m 0755 /opt/hailo-models-5.4.0/vlm /opt/hailo-models-5.4.0/llm /opt/hailo-models-5.4.0/stt
   cd /opt/hailo-models-5.4.0
   B=https://dev-public.hailo.ai/v5.4.0/blob
   for m in Qwen3-VL-2B-Instruct Qwen2-VL-2B-Instruct; do wget -c -P vlm "$B/$m.hef"; done
   for m in Qwen3-1.7B-Instruct DeepSeek-R1-Distill-Qwen-1.5B Llama3.2-1B-Instruct Qwen2.5-Coder-1.5B-Instruct; do
     wget -c -P llm "$B/$m.hef"
   done
   wget -c -P stt "$B/Whisper-Small.hef"
   wget -c "$B/Whisper-Base.hef"
   chmod 0644 */*.hef *.hef && ls -lhR
   ln -s /opt/hailo-models-5.4.0 /opt/hailo-gw/models
   ```

   Expected sizes: VLMs \~2.2 GB, DeepSeek 2.4 GB, Qwen3/Llama \~1.8 GB, Whisper-Small 388 MB, Whisper-Base 155 MB. A much smaller file is a saved error page.

   The ids: `qwen3-vl-2b-instruct` and `qwen2-vl-2b-instruct`; `qwen3-1.7b-instruct`, `deepseek-r1-distill-qwen-1.5b`, `llama3.2-1b-instruct` and `qwen2.5-coder-1.5b-instruct`; and `whisper-small`.
7. Make the smoke test's test speech and run the smoke test (Operations section, Smoke test); the Pi base setup put it in place. Then install the gateway (next section).

## Installing the gateway

Run these on the Pi as root, after the Pi base setup, whose last commands put the files in place and made the key, and the HailoRT 5.4.0 install, models and smoke test included.

1. **The settings.** Set at least the address to listen on and the default model; Configuration, under The gateway, explains each:

   ```bash
   editor /etc/hailo-gw/hailo-gw.env
   ```
2. **The unit:**

   ```bash
   systemctl daemon-reload
   systemctl enable --now hailo-gw
   ```
3. **Check it.** A cold start takes 30-40 s; `TimeoutStartSec=180` covers it. The journal's last line names the loaded models and the available ones:

   ```bash
   journalctl -u hailo-gw -n 20 --no-pager      # ready: qwen3-vl-2b-instruct, whisper-small (available: ...)
   curl -s http://127.0.0.1:8090/healthz; echo
   ```

   Then the HTTP tests (Operations), and a client (Clients).

## The gateway (hailo-gw)

The gateway starts a worker process that owns the NPU, holds one slot model plus Whisper, and does each swap, answer and transcription the gateway hands it, so that the gateway's own process goes on answering, `/healthz` and a waiting request's place among them, while a model writes: HailoRT holds the process that calls it until the answer is done, measured on 2026-10-17. The gateway gives the NPU to one request at a time, in the order the requests came, through a line of tickets; it must run with exactly one uvicorn worker. A worker that stops is started again, and the request that found it stopped is answered 503. The journal shows the worker's lines beside the gateway's.

**Endpoints**

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/healthz` | none | status, loaded models, default model |
| GET | `/v1/models` | Bearer | all slot models + Whisper id (Nextcloud fills its dropdown from this) |
| POST | `/v1/chat/completions` | Bearer | chat; routed by `model`; image parts need a VLM |
| POST | `/v1/audio/transcriptions` | Bearer | Whisper, by its id or no model named; any format ffmpeg reads; `json`, `text`, `verbose_json` |

**Behaviour**

- **Models:** read once at startup from `HAILO_GW_MODEL_DIR`: every `.hef` in its `vlm/`, `llm/` and `stt/` folders, a file or a symlink to one, is a model of that kind, its id the file name without `.hef`, lowercased. The gateway does not start, and says why in the journal, when no `vlm/` or `llm/` model is found, `stt/` holds more than one, two models share an id, a link points to nothing, the default is not among the models, or the environment file still sets `HAILO_GW_SLOT_MODELS` or `HAILO_GW_STT_ENABLE`, `_ID` or `_HEF`, which the folders replace. It also does not start when the key file cannot be read or holds no single key of at least 32 characters, or when the environment file still sets `HAILO_GW_API_KEY`, which the key file replaces.
- **Model routing:** a request naming a model gets it (swapping if needed). No model named → whatever is loaded, so no swap; an image with a text-only model loaded → the default VLM. Unknown model → 404; image to an LLM → 400. A transcription naming a model other than Whisper → 404, so only the model that transcribes is listed as one by clients that test it.
- **Swaps (5.4.0):** release the slot model, load the new one on the same VDevice; Whisper stays. If that fails, full VDevice rebuild; if the target cannot load, restore the default and return 503. After `HAILO_GW_IDLE_RETURN_S` idle seconds the default returns.
- **Stateless chat:** model context is cleared before and after each request; clients resend history. Output = `max_tokens` (default 512), capped at what the 2048 window leaves; fewer than 32 tokens free → 400 `context_length_exceeded`. Image tokens are not counted in that check.
- **Cleanup:** `<|im_end|>`, `<|endoftext|>`, `<|eot_id|>` stripped. DeepSeek's `<think>…</think>` moves to `reasoning_content` when `HAILO_GW_STRIP_THINK=1`.
- **Streaming:** pseudo-streaming. The full answer is generated, then sent as SSE chunks.
- **The line:** requests have the NPU one at a time, in the order they came. A streamed chat request sent with the header `X-Queue-Place: 1`, as LMconman sends it, is told its place while it waits: a comment line `: queue-place N` in its stream, N the requests ahead of it, the one being answered included, when N changes and every 5 s, and `: queue-place 0` at its turn. An error once its turn has come, the stream having begun, is sent as `: queue-error` and a JSON object of the status it would have answered and its `error`. Other requests wait in the same line unseen, and are answered as before. A request whose client goes leaves the line; one whose answer has begun keeps the NPU until the answer is done. The return to the default model after idling waits until no request has the NPU or waits for it.
- **Images:** base64 `data:` URLs only (fetching URLs would make the Pi an SSRF relay). EXIF rotation applied, letterboxed to the model's frame, fresh writable numpy array (HailoRT rejects read-only buffers).
- **Audio:** decoded by ffmpeg via a temp file (m4a needs seeking) to float32 mono 16 kHz in \[-1, 1). Long audio is cut at the quietest 100 ms between MIN and MAX seconds; each chunk takes its own turn at the back of the line, so chat requests come between chunks.
- **Privacy:** prompts, images and audio are never logged, only sizes and timings: `chat model=… prompt=… completion=… swap=…s total=…s`.

**Configuration** (`/etc/hailo-gw/hailo-gw.env`)

| Variable | Current value | Meaning |
| --- | --- | --- |
| `HAILO_GW_API_KEY_FILE` | `/etc/hailo-gw/api-key` | the file holding the API key: one key of at least 32 characters, on one line, made with `openssl rand -hex 32` |
| `HAILO_GW_BIND` / `HAILO_GW_PORT` | `0.0.0.0` / `8090` | bind to the Pi's LAN IP later |
| `HAILO_GW_MODEL_DIR` | `/opt/hailo-gw/models` | the folder whose `vlm/`, `llm/` and `stt/` hold the models |
| `HAILO_GW_DEFAULT_MODEL` | `qwen3-vl-2b-instruct` | loaded at start, used when none named; when unset, the first `vlm/` model by name, else the first `llm/` one |
| `HAILO_GW_IDLE_RETURN_S` | `900` | 0 = never swap back |
| `HAILO_GW_STRIP_THINK` | `1` | split DeepSeek reasoning out |
| `HAILO_GW_DEFAULT_MAX_TOKENS` | `512` | when the request sets none |
| `HAILO_GW_STT_CHUNK_MIN_S` / `_MAX_S` | `40` / `60` | MAX 0 = no chunking (5.1.1 used 6/10) |
| `HAILO_GW_STT_LANGUAGE` | `en` | empty = HailoRT default (untested) |
| `HAILO_GW_MAX_BODY_MB` | `50` | request size limit |
| `HAILO_GW_FFMPEG_TIMEOUT_S` | `120` (default, not in file) | audio decode limit |
| `HAILO_GW_LOG_LEVEL` | `INFO` |  |

systemd `EnvironmentFile` rules: no quotes, no comments after a value on the same line.

## systemd unit

The unit runs the venv's Python as `hailo`, read-only everywhere except its state directory, with access to exactly one device node. After any HailoRT upgrade, check the `DeviceAllow` line first: the node was renamed from `/dev/hailo0` to `/dev/h1x-0` at 5.4.0, and the filter then blocks it with EPERM.

```ini
[Unit]
Description=Hailo-10H OpenAI-compatible inference gateway
Documentation=file:///opt/hailo-gw/hailo_gw.py
After=network-online.target
Wants=network-online.target

[Service]
Type=exec
User=hailo
Group=hailo
EnvironmentFile=/etc/hailo-gw/hailo-gw.env
Environment=PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WorkingDirectory=/var/lib/hailo-gw
ExecStart=/opt/hailort5.4.0_venv/bin/python -m uvicorn hailo_gw:app --app-dir /opt/hailo-gw --host ${HAILO_GW_BIND} --port ${HAILO_GW_PORT} --workers 1
Restart=on-failure
RestartSec=10
TimeoutStartSec=180
TimeoutStopSec=30

NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/var/lib/hailo-gw
ReadOnlyPaths=/opt/hailo-models-5.4.0 /opt/hailo-gw /opt/hailort5.4.0_venv
DevicePolicy=closed
# Device node name changes between HailoRT versions: /dev/hailo0 (5.1.1), /dev/h1x-0 (5.4.0)
DeviceAllow=/dev/h1x-0 rw
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
UMask=0077

[Install]
WantedBy=multi-user.target
```

The template file delivered with this manual matches the unit above. An earlier copy sent during setup still said `DeviceAllow=/dev/hailo0 rw`; discard it.

## Clients

Any OpenAI-compatible client on the LAN can use the gateway, with its address, `http://<the Pi>:8090/v1`, and the key. LMconman adds it as a connection and is told a request's place in the line (The line, under Behaviour). Nextcloud's AI apps use it as an OpenAI-compatible service; their setup is not part of this manual.

## Operations

Update code and config, smoke-test the NPU with the gateway stopped, and test the HTTP paths with curl. A first install is under Installing the gateway.

**Update** (from the directory holding the new files; keeps the bind address; the key file is not touched)

```bash
OLDBIND=$(sed -n 's/^HAILO_GW_BIND=//p' /etc/hailo-gw/hailo-gw.env)
cp /etc/hailo-gw/hailo-gw.env /etc/hailo-gw/hailo-gw.env.bak
install -m 0640 -o root -g hailo hailo-gw.env /etc/hailo-gw/hailo-gw.env
sed -i "s|^HAILO_GW_BIND=.*|HAILO_GW_BIND=$OLDBIND|" /etc/hailo-gw/hailo-gw.env
unset OLDBIND
install -m 0644 hailo_gw.py /opt/hailo-gw/
install -m 0644 hailo-gw.service /etc/systemd/system/
systemctl daemon-reload && systemctl restart hailo-gw
journalctl -u hailo-gw -n 20 --no-pager      # ready: qwen3-vl-2b-instruct, whisper-small
```

Updating from a gateway whose env held the key in `HAILO_GW_API_KEY`: write it to the key file first, before the update above replaces the env; a kept env that still sets `HAILO_GW_API_KEY` stops the gateway, saying so. The `.bak` copy still holds the old key; delete it once the gateway runs.

```bash
sed -n 's/^HAILO_GW_API_KEY=//p' /etc/hailo-gw/hailo-gw.env | install -m 0640 -o root -g hailo /dev/stdin /etc/hailo-gw/api-key
```

Updating from a gateway that read `HAILO_GW_SLOT_MODELS`: move the HEFs into the folders of their kind and link the folder first. The env installed above no longer sets `HAILO_GW_SLOT_MODELS` or `HAILO_GW_STT_*`; a kept env that still sets them stops the gateway, saying so. The ids are now the file names, so `qwen3-1.7b` becomes `qwen3-1.7b-instruct` and `deepseek-r1-1.5b` becomes `deepseek-r1-distill-qwen-1.5b`; a client that names the old ids needs the new ones.

```bash
cd /opt/hailo-models-5.4.0 && install -d -m 0755 vlm llm stt
mv Qwen3-VL-2B-Instruct.hef Qwen2-VL-2B-Instruct.hef vlm/
mv Qwen3-1.7B-Instruct.hef DeepSeek-R1-Distill-Qwen-1.5B.hef Llama3.2-1B-Instruct.hef llm/
mv Whisper-Small.hef stt/
ln -s /opt/hailo-models-5.4.0 /opt/hailo-gw/models
```

**Models** (add or remove one; the gateway reads the folders only at startup)

```bash
cd /opt/hailo-models-5.4.0
wget -c -P llm https://dev-public.hailo.ai/v5.4.0/blob/<Model>.hef && chmod 0644 llm/<Model>.hef   # add a text model (vlm/ for vision)
mv llm/<Model>.hef .                                       # stop serving it, keeping the file
systemctl restart hailo-gw
journalctl -u hailo-gw -n 20 --no-pager      # ready: ... (available: ...)
```

**Smoke test** (checks API signatures, every model alone, which models share the NPU, the release bug, Whisper Small vs Base; \~10–15 min, Nextcloud AI is down meanwhile)

```bash
systemctl stop hailo-gw
cd /tmp && runuser -u hailo -- /opt/hailort5.4.0_venv/bin/python \
    /opt/hailo-gw/smoke_test_54.py /opt/hailo-gw/testdata/speech.wav 2>&1 | tee /root/build/hailo-gw/smoke54.log
systemctl start hailo-gw
```

Test speech (25 s; the last sentence marks whether long audio is fully transcribed):

```bash
cd /root/build/hailo-gw && espeak-ng -s 150 -w speech.wav "The quick brown fox jumps over the lazy dog. \
This is a test of the Hailo speech recognition pipeline running on a Raspberry Pi. \
We want to check whether the transcription continues past the first ten seconds of audio. \
If it stops early, the gateway must split long recordings into shorter pieces. \
This sentence should appear near the end of the transcript, around twenty five seconds in."
install -m 0644 speech.wav /opt/hailo-gw/testdata/
```

**HTTP tests** (on the Pi; swap `127.0.0.1` for the Pi's address to test from another machine)

```bash
KEY=$(cat /etc/hailo-gw/api-key); GW=http://127.0.0.1:8090
curl -s $GW/healthz; echo
curl -s $GW/v1/models -H "Authorization: Bearer $KEY"; echo
curl -s $GW/v1/chat/completions -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Say hello in five words."}],"max_tokens":32}'; echo
IMG=$(python3 -c "from PIL import Image,ImageDraw;import io,base64;i=Image.new('RGB',(400,300),'white');ImageDraw.Draw(i).ellipse((120,70,280,230),fill='red');b=io.BytesIO();i.save(b,'PNG');print(base64.b64encode(b.getvalue()).decode())")
curl -s $GW/v1/chat/completions -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d "{\"messages\":[{\"role\":\"user\",\"content\":[{\"type\":\"image_url\",\"image_url\":{\"url\":\"data:image/png;base64,$IMG\"}},{\"type\":\"text\",\"text\":\"What is in this image?\"}]}],\"max_tokens\":32}"; echo
curl -s $GW/v1/audio/transcriptions -H "Authorization: Bearer $KEY" -F file=@/opt/hailo-gw/testdata/speech.wav; echo
curl -s $GW/v1/chat/completions -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"llama3.2-1b-instruct","messages":[{"role":"user","content":"Hi"}],"max_tokens":16}'; echo   # forces a swap
curl -s -o /dev/null -w '%{http_code}\n' $GW/v1/models          # expect 401
unset KEY
```

From another machine, read the key with `read -rs KEY` instead of pasting it into the command line.

**Logs**

- `journalctl -u hailo-gw -f`: per-request `chat … prompt=… completion=… swap=…s` and `stt audio=…s chunks=…` lines, swaps, idle returns.
- `/var/lib/hailo-gw/hailort.log`: HailoRT's own log.

## Troubleshooting

Every row below happened during setup; causes are confirmed unless the row says otherwise.

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Failed to open device file /dev/h1x-0 with error 1`, service restart loop | `DeviceAllow` still names `/dev/hailo0`; 5.4.0 renamed the node | `DeviceAllow=/dev/h1x-0 rw`, daemon-reload, restart |
| `ModuleNotFoundError: hailo_platform` from `/usr/lib/python3/…` | old unit runs system Python, whose 5.1.1 binding was removed | unit must run `/opt/hailort5.4.0_venv/bin/python` |
| `HAILO_INVALID_OPERATION(6) – KV-Cache is already in use` | two generative models on one device | by design: one slot model at a time |
| `HAILO_INTERNAL_FAILURE(8)` creating an LLM (5.1.1) | LLM after a released VLM, or LLM+VLM together | 5.1.1: full VDevice teardown per swap; fixed in 5.4.0 |
| `ValueError: array is not writeable` (VLM) | `np.asarray` on a PIL image is read-only | `np.array(…)` copy (in gateway) |
| Transcript missing a sentence mid-clip | Whisper-Base built-in segmentation skipped 8–13 s (5.1.1) | quiet-point chunking; on 5.4.0 Whisper-Small handles whole clips |
| Words garbled at fixed 10 s boundaries | cut through a word | cut at quietest 100 ms between MIN/MAX |
| `python3: can't open file '/root/…': Permission denied` | `/root` is 0700 to the `hailo` user | put files under `/opt/hailo-gw/` |
| `Cannot create log file hailort.log` | cwd not writable by `hailo` | `cd /tmp` (manual) or `WorkingDirectory` (unit) |
| `400 context_length_exceeded` | prompt + history over 2048 tokens | shorter input; long documents do not fit |
| Empty answer from DeepSeek | ran out of `max_tokens` while still in `<think>` | raise `max_tokens` or use another model |
| Apt removes `h10-hailort` and installs `hailort 4.23.0` | `hailo-gen-ai-model-zoo` depends on generic `hailort` | never install the zoo package |

HailoRT's own hint `run 'dmesg | grep hailo'` is worth following for driver errors. The lines `Failed to connect to server` after a device-open failure are HailoRT's fallback attempt, not a second problem.

## Open items and next steps

TLS and a firewall on the Pi belong together, since both touch the gateway's name and port.

**Security and network**

- [ ] TLS. A certificate for the gateway's name, issued on another machine by a DNS-01 challenge, which never contacts the Pi, and copied to the Pi by a deploy hook, with no certificate credentials on the Pi. Then uvicorn `--ssl-certfile/--ssl-keyfile` or a reverse proxy in front, and the clients' URLs changed to `https://`.
- [ ] Bind `HAILO_GW_BIND` to the Pi's static LAN IP instead of `0.0.0.0`.
- [ ] A firewall on the Pi: accept tcp 8090 only from the gateway's clients. Today anything on the LAN can reach it; only the API key protects it.
- [ ] udev rule for `/dev/h1x-0` restricting it to group `hailo` (get the match with `udevadm info -a -n /dev/h1x-0 | grep -E 'KERNEL|SUBSYSTEM' | head -3`).

**Gateway and models**

- [ ] Model comparison: the same 5–6 Nextcloud-style prompts (summarize, rewrite, title, translate, short Q&A) through every slot model; read side by side before choosing the default.
- [ ] Test `HAILO_GW_STT_LANGUAGE` empty on 5.4.0 with non-English audio (auto-detection?).
- [ ] Verify 40–60 s audio chunks on a recording longer than 60 s.
- [ ] Count VLM image tokens so the context check includes them (currently an estimate of \~144 per frame).
- [ ] Documents/receipts: Tesseract OCR on the CPU, or multi-frame tiling (4–6 tiles max in 2048 tokens).
- [ ] Optional: proxy llama.cpp servers on the Pi's CPU through the gateway, with thread/`CPUQuota` limits so they don't slow the NPU path.
- [ ] Optional: real token streaming via `generate()`; Ollama-compatible routes; Qwen2-1.5B function-calling model (5.4 `generate_all` has a `tools` argument).

**Other clients**

- [ ] Frigate / Home Assistant: the VLM fits event descriptions (Frigate GenAI) and "what's on camera" questions, not per-frame detection.

Longer term: a larger accelerator lifts the 2048-token and 2B-parameter ceiling; the gateway's OpenAI-style interface means its clients would only need a new service URL.

## Files and sources

Companion files (delivered with this manual): `hailo_gw.py`, `hailo-gw.env` (template), `hailo-gw.service`, `smoke_test_54.py`, and `HailoRT-5.1.1.md`, on the original setup and going back to it. The key file, `/etc/hailo-gw/api-key`, is made on the Pi (Pi base setup). Live copies are on the Pi at the paths in Current state.

- [Hailo GenAI model zoo: models for v5.4.0 (main)](https://github.com/hailo-ai/hailo_model_zoo_genai/blob/main/docs/MODELS.rst)
- [Hailo GenAI model zoo: models for v5.1.1](https://github.com/hailo-ai/hailo_model_zoo_genai/blob/v5.1.1/docs/MODELS.rst)
- [Hailo GenAI model zoo: changelog](https://github.com/hailo-ai/hailo_model_zoo_genai/blob/main/docs/CHANGELOG.rst)
- [Hailo community: hailo-ollama supports only LLM text generation](https://community.hailo.ai/t/hailo-ollama-support-for-model-explorer-genai-models/19275)
- [Hailo community: Hailo-10H / Pi 5 / Trixie packages](https://community.hailo.ai/t/missing-debian-trixie-packages-in-developer-zone-original-ai-hat-2-manual-gives-non-working-device/19450)
- [Hailo community: hailo-gen-ai-model-zoo 5.3.0 uninstallable on Pi](https://community.hailo.ai/t/bug-report-hailo-gen-ai-model-zoo-5-3-0-uninstallable-on-raspberry-pi-with-hailo-10h/19226)
- [hailo-rpi5-examples #194: 5.2.0 upgrade wipes models, installs wrong runtime](https://github.com/hailo-ai/hailo-rpi5-examples/issues/194)
