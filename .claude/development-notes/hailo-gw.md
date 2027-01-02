# hailo-gw

**Written 2026-10-15, against the tree at `8fa87e6`**, which Z committed as *"Documentation housekeeping"*. hailo-gw is Z's own OpenAI-compatible gateway for a Hailo-10H NPU, outside the rule on other people's code (`llama-serve.md`). Its files are in `.tmp/hailo-gw`, untracked, and run on a machine of Z's; nothing here says which, or where. Z plans to publish it as a gist linked from the manual (`planned.md`).

## Models read from a folder

Z, 2026-10-15: *"Instead of setting up models one by one in hailo-gw.env, can we convert it to all models read from a folder?"*

**Before:** the environment file listed the models in `HAILO_GW_SLOT_MODELS`, as `id=vlm|llm:file.hef`, comma-separated, with the HEFs in `HAILO_GW_MODEL_DIR`. Whisper was set apart, by `HAILO_GW_STT_ENABLE`, `HAILO_GW_STT_ID` and `HAILO_GW_STT_HEF`. The HEFs sit in one flat folder per HailoRT version, two Whisper models among them. A model's kind decides which HailoRT class loads it, and only a vision model takes images.

**What Z chose**, from three questions the agent put, each with the agent's recommendation, which Z took in each case:

- **A model's kind comes from a subfolder**: every `.hef` in `vlm/`, `llm/` or `stt/` under `HAILO_GW_MODEL_DIR`, a file or a symlink to one, is a model of that kind. Dropped: telling the kind from the file name, which would misread a future model named otherwise, and loading each HEF to see which class takes it, which costs NPU time at each start and rests on how HailoRT refuses the wrong class, never observed.
- **A model's id is its file name without `.hef`, lowercased.** With symlinks, the link's name is the id, so today's ids, such as `qwen3-1.7b` for `Qwen3-1.7B-Instruct.hef`, stay as they are, and LMconman sees the same models.
- **Whisper is the one `.hef` in `stt/`**; none turns speech off. This replaces the three `HAILO_GW_STT_*` settings.

**What the agent decided, for Z to keep or change:**

- **The folders are read once, at startup.** Adding or removing a model takes a restart of the service.
- **It stops at startup, saying why**, when the folder is missing, no `vlm/` or `llm/` model is found, `stt/` holds more than one, two models share an id, ids differ only in case, a link points to nothing, or the default is not among the models.
- **It stops when the environment file still sets one of the four replaced variables**, so an old environment file is not silently ignored.
- **`HAILO_GW_MODEL_DIR` is `/opt/hailo-gw/models` in the environment file and the default**, a folder of links into the HailoRT version's folder of HEFs, as in the layout Z chose. The systemd unit needs no change: it already makes `/opt/hailo-gw` readable.
- **When no default is set, it is the first `vlm/` model by name, else the first `llm/` one.**
- **The smoke test is left as it is**: it loads every HEF by name with the gateway stopped, and does not read the environment file.
- **The manual**: where the models are, the folders' permissions, the links made after downloading the HEFs, the behavior and configuration tables, how to add, remove or rename a model, what to do when updating from the old environment file, and the rollback to HailoRT 5.1.1, whose saved environment file still sets the replaced variables. An open item's example in the old format was dropped.

**How it was checked.** `hailo_gw.py` cannot run here, so a script in the agent's scratchpad imports it in a process of its own for each case, with stub modules for HailoRT, numpy and Pillow, a made-up key, and folders of files and symlinks. 18 checks pass:

- today's models as links named by their ids, with Whisper, the list `/v1/models` gives, and the default, set and unset;
- a plain file's name lowercased, other files left out, and an empty `stt/` turning speech off;
- a stop for two models in `stt/`, a link to nothing, one id in `vlm/` and `llm/`, ids differing only in case, a flat folder of HEFs, a folder that does not exist, each replaced variable still set, and a default that is not a model.

Four copies of the gateway, each with one rule broken, fail them: ids not lowercased, two Whisper models taken, the replaced variables ignored, and a link to nothing taken.

**How the key was kept out.** The environment file and the manual hold the gateway's key. The environment file was read with the key's value masked, and edited only below it. The manual was searched first for the line holding the key, and only sections above that line were read and edited. A check after the edits found the key's line intact in both files.

**Not checked:** the gateway on the NPU, with HailoRT and the links on the machine it runs on. Deploying it, making the folder of links, and starting it are Z's.

## Added later on 2026-10-15, against `8fa87e6`: the HEFs under their own names, and the install rewritten

Z, on the links named by today's ids: *"This still has the problems. Let's not rename them when we're symlinking them. I suggest when we're downloading we download to llm vlm and stt folders inside /opt/hailo-models-5.4.0 or somewhere else and then symlink the folder to /opt/hailo-gw/models/"*

**The layout:** the HEFs are downloaded straight into `vlm/`, `llm/` and `stt/` in `/opt/hailo-models-5.4.0`, and that folder is linked as `/opt/hailo-gw/models`. The ids are now Hailo's file names lowercased, so `qwen3-1.7b` becomes `qwen3-1.7b-instruct` and `deepseek-r1-1.5b` becomes `deepseek-r1-distill-qwen-1.5b`, and LMconman will see those two as new models. The section above, where links kept today's ids, is superseded. The gateway's code needed no change: it follows a linked folder as it follows linked files.

**Whisper-Base sits at the top of the folder**, the agent's decision: the gateway takes one model in `stt/`, and the smoke test compares Whisper-Small with Whisper-Base. The gateway reads only the three folders, so it leaves Whisper-Base out. The smoke test now looks for each HEF in the folder of its kind first, and then at the top.

**The install, at Z's word:**

- *"To install 5.4.0 everything from 5.1.1 should be completely removed first. Nothing including the python packages can remain until 5.4.0 installed."* Step 1 now purges the 5.1.1 packages the manual lists as installed, after a dry run. It removes the 5.1.1 models' folder and reboots. Then five checks must print nothing: the packages, the loaded module, the DKMS module, the Python packages, and the import of `hailo_platform`.
- *"5.4 is available for Python 3.8, 3.10, 3.11, 3.12, 3.13"*. Step 2 says so, and takes the wheel whose tag matches the system's Python, `cp313` on Trixie.
- *"Snapshot for rollback (done before the upgrade): -> I think this is unnecessary."* The step is gone. The section on rolling back to 5.1.1 and the table's row of what is kept for it still rest on that snapshot; the agent asked Z what becomes of them.
- *"can we add the qwen coder model too?"* `Qwen2.5-Coder-1.5B-Instruct` is downloaded into `llm/` and added to the smoke test. The name is the one the manual lists among the 5.1.1 models. Whether 5.4.0 publishes the coder under that name was not checked, and the agent told Z so.

**Checked:** the scratch checks, now 20, add the manual's layout: a linked folder of plain files under Hailo's names, with Whisper-Base at the top, all served with the right kinds but Whisper-Base. The smoke test's lookup was run on a sample folder and found each file where the manual puts it. The key's line is intact in the environment file and the manual. **Not checked:** the removal and the install themselves, which run on Z's machine.

## Added later on 2026-10-15, against `8fa87e6`: Nextcloud's setup moved out

Z: *"Let's move the Nextcloud instructions and files to a new folder and another manual in that folder."*

The folder is `.tmp/nextcloud-ai`, named after its worker unit, the agent's choice. It holds `nextcloud-ai-worker.service`, moved from `.tmp/hailo-gw`, and `Manual.md`. The manual carries the gateway manual's Nextcloud section and the rest of what concerns Nextcloud alone: the two rows of the current state, the two lines on its logs, four rows of troubleshooting, four open items and five sources. Z's text moved as it was, and a script confirmed every moved line arrived verbatim, but two the agent changed: the workers' heading now names the unit's file, and the line on watching what Nextcloud sends says it runs on the gateway's machine. The new manual opens with a paragraph by the agent pointing to the gateway's manual.

What stays in the gateway's manual: its purpose and architecture, which name Nextcloud as its client, a section *Clients* and a row of the current state pointing to the new manual, and the items on the gateway's TLS and firewall and on choosing its default model. Its open items' heading *Nextcloud* became *Other clients*, keeping Frigate and Home Assistant. The section holding the key was read only with the key's value masked, and only lines without the key were edited.

## Added later on 2026-10-15, against `8fa87e6`: Nextcloud on either server

Z asked whether the llama.cpp models could be wired to Nextcloud too. The agent asked which llama.cpp server, and whether hailo-gw should forward to it. Z stopped the question: *"I realized what I suggested would not work. NC cannot connect to both hailo and llama.cpp at the same time (it's fine). What we need is that user can use any of them. As long as they set it up right."*

So the Nextcloud manual now sets Nextcloud up for one server at a time, hailo-gw or llama.cpp's server as llama-serve runs it. Its settings are a table with a column for each server, and the health check and the firewall note cover both. For llama-serve, the facts come from llama-serve's own manual, which is Z's: the address on port 8790 under `/v1`, the key's line in `/etc/llama-serve/api-key`, `/health`, the model names, and one slot as its settings file ships. That llama.cpp's server has no transcription endpoint is what LMconman's manual already says. The workers' paragraph now speaks of the server, not the Pi. llama-serve's own manual was not changed.

**Not checked:** Nextcloud with llama-serve; both run on Z's machines.

## Added later on 2026-10-15, against `8fa87e6`: the key in a file, and installing the gateway

Z: *"something is wrong with hailo-gw after I changed stuff. One more change can we move api-key to separate file api-key"*, and *"I feel like hailo-gw installation part is missing."*

**What was found of "something is wrong":** since the agent's last edit, only the manual had changed, by Z. The code parsed, and the 20 scratch checks passed. What is wrong was not found; the agent asked Z whether it is the gateway running on Z's machine, whose journal would say.

**The key in a file.** The gateway reads its key from the file `HAILO_GW_API_KEY_FILE` names, `/etc/hailo-gw/api-key` by default, root:hailo 0640, as llama-serve keeps its key in `/etc/llama-serve/api-key`. The agent's decisions:

- **The file holds one key**, its whole content without surrounding whitespace, of at least 32 characters on one line. llama-serve's file, read by llama.cpp, takes several keys and comments; hailo-gw's takes one, which is what Z asked for.
- **It stops at startup** when the file cannot be read, or does not hold one such key, naming the file and never its content; and when the environment file still sets `HAILO_GW_API_KEY`, as for the other replaced settings.
- **The unit needs no change:** the service's user reads the file through `/etc/hailo-gw`, which the Pi base setup makes root:hailo 0750.

The environment file and the manual each held the key's value once, a template's. Both lines were removed, or replaced, by announced one-line `sed`s, so the value never entered the conversation. A check afterwards found no `HAILO_GW_API_KEY=` line in the environment file and no 64-hex string in the manual. The manual's companion-files line now says the key file is made on the Pi.

**Installing the gateway** is a new section of the manual, after the HailoRT 5.4.0 install, whose last step now installs and runs the smoke test and points to it. It installs the code, makes the key, installs and edits the settings, installs and starts the unit, and checks the journal and `/healthz`, then points to the HTTP tests and to Nextcloud's manual. Operations' *Deploy or update* became *Update*: it keeps the bind address and leaves the key file alone. The first install's key line moved into the new section, and a step moves a key from an old environment file into the key file. The state, permissions and configuration tables, the HTTP tests, the rollback note and the Nextcloud manual's key row now name the key file.

**Checked:** the scratch checks, now 26: the key accepted from its file and another refused, `HAILO_GW_API_KEY` still set, and a key file missing, short, of two lines or empty, each stopping it without its content in the message. Three copies of the gateway fail them: the old variable ignored, any key taken, and any bearer token accepted. **Not checked:** the gateway on the Pi.

Z then pasted the Pi base setup's table of paths, owners and modes: *"Can you write instruxtions to copy these and generate api key."* So the copying and the key moved under that table, in one block: the code and the smoke test into `/opt/hailo-gw`, the settings and the unit into place, and the key made, each with the table's owner and mode. *Installing the gateway* now edits the settings, starts the unit and checks it, and the HailoRT install's last step runs the smoke test the base setup put in place. The section above, where *Installing the gateway* copied the files and made the key, is superseded on that point.

## Added 2026-10-16, against `c2423d5`: 5.1.1 in a file of its own, and the coder's name

Z: *"Rewrite 5.1.1 and move it somewhere else"*. The 5.1.1 install, the rollback and the table's row of what was kept for it left the manual for `HailoRT-5.1.1.md`, beside it: what 5.1.1 was, and going back to it. Since Z dropped the snapshot, going back removes 5.4.0 wholly, as 5.1.1 was removed before 5.4.0, installs 5.1.1 from Raspberry Pi's repos again, downloads its HEFs into `vlm/`, `llm/` and `stt/` and points the link at them, and edits the unit and the settings for 5.1.1 with `sed`. The 5.4.0 HEFs may stay or go, the reader's choice; the smoke test, written for 5.4.0, does not apply. Nothing of it was run.

On the coder's file name for 5.4.0, which the agent had taken from the manual's 5.1.1 list and said it had not checked, Z: *"Qwen2.5-Coder-1.5B-Instruct is correct."*

## Added later on 2026-10-16, against `c2423d5`: transcriptions for Whisper alone

LMconman's Find out found every hailo-gw model to transcribe: the gateway took a transcription's `model` only for compatibility, and transcribed with Whisper whatever it named. Z: *"Transcriptions should only be sent to transcribe models."* The gateway now answers a transcription naming another model than its Whisper with 404, *"model '...' does not transcribe; the transcription model is '...'"*, as it answers a chat for a model it does not have; one naming Whisper, or no model, goes on as before. The manual's endpoint table and its routing say so.

**Checked:** the scratch checks, now 28, call the endpoint through FastAPI's test client, with no device: a slot model's id is refused with 404 and the message, and Whisper's id, or none, goes on to the audio. A copy that takes any model fails them. **Not checked:** the gateway on the NPU, which Z deploys.

## Added later on 2026-10-16, against `c2423d5`: the models' windows, from Hailo's list

Asked whether Hailo's models' windows can be found online, the agent wrote R-036 and, where its README pointed, R-037, both cleared by Z. Hailo's list of its generative models, `docs/MODELS.rst` in its model zoo for them, gives a *Context Length* of 2048 for each model the gateway serves: Qwen3-VL-2B-Instruct, Qwen2-VL-2B-Instruct, Qwen3-1.7B-Instruct, DeepSeek-R1-Distill-Qwen-1.5B, Llama3.2-1B-Instruct, and Qwen2.5-Coder-1.5B-Instruct, which Z's smoke tests of 2026-10-10 did not cover. The lengths stand beside links to the 5.4.0 files. The list does not say whether the length counts the input and the output together; Z's smoke tests found that they do. The gateway takes each loaded model's capacity from HailoRT, and refuses a prompt that leaves fewer than 32 tokens of it for the answer.

## Added 2026-10-17, against `82ff1bb`: requests for different models, in turn

Z, on one server shared by several people: *"This opens a question of queueing the requests. Let's say: Hailo is on stand-by withi Model1 loaded. UserA wants to use Model2 from Hailo, and UserB wants to use Model3. UserA sent the request at TimeT and UserB at TimeT+1. UserB's request should be completed after UserA meaning: 1) Hailo unloads Model1 and loads Model2 2) Hailo answers UserA 3) Hailo unloads Model2 and loads Model3 4) Hailo answers UserB. It is not ideal but we don't want it to cut halfway or something."*

The gateway holds one lock over a whole chat request, choosing the model, the swap and the whole answer, which is generated before any of it is sent; a transcription takes it for each chunk; the return to the default model after idling takes it only when it is free. The agent measured it rather than read it: in its scratchpad, `queue_probe.py` loads `hailo_gw.py` with the stub modules of its earlier checks, puts a made-up NPU under the gateway's own `chat_completions`, a swap taking 0.5 s and an answer 1 s, and sends requests from threads.

- **Two requests**, A for model2 at 0 s and B for model3 at 0.1 s: model1 to model2 at 0.0, A answered from 0.5 to 1.5 and returned at 1.5, model2 to model3 at 1.5, B answered from 2.0 to 3.0 and returned at 3.0. Z's four steps, in that order, A not cut.
- **Three requests**, A, B and C 0.05 s apart, for three models: answered A, B, C in all of 20 runs. Python's `threading.Lock` does not promise its waiters the order they came in; the order seen is a measurement, not a guarantee. A queue of tickets would make it one.
- **On LMconman's side**, each request is sent as it comes, and the server orders them. LMconman waits for each piece of an answer up to the connection's answer timeout; the gateway sends B nothing until B's answer is whole, so B's wait, A's swap and answer and then its own, is all within that one wait. A wait longer than the timeout ends B's reply as failed, with *Retry*, and leaves A as it is.

## Added later on 2026-10-17, against `0436e8f`: a line of tickets

The second stage of the line Z designed (`the-backend.md`, 2026-10-17: a line for each server), after LMconman's, which reads a server's place lines. Z: *"ticket queue: hailo-gw next"*.

**What was built** in `.tmp/hailo-gw/hailo_gw.py`, a copy of the file before it in the agent's scratchpad, as `.tmp/` is not tracked:

- **The line:** `Line` takes the place of the lock. A request takes a ticket and has the NPU when its ticket is the oldest waiting and the NPU is free; its place is the tickets ahead of it, the one with the NPU included. Starting up and stopping, each chat request that does not ask for its place, and each chunk of a transcription take a turn and wait unseen; the return to the default model after idling takes the NPU only when no ticket has it or waits for it.
- **A chat request** is checked before it takes a ticket, so that a body the gateway does not take, or a model named that does not exist or does not read the images sent, is still refused with its HTTP status; the model is chosen at its turn, as it may depend on the model loaded.
- **A streamed chat request sent with `X-Queue-Place: 1`** is answered at once with a stream: its place, as LMconman's manual describes the lines, when it changes and every 5 s, `PLACE_EVERY_S`; `: queue-place 0` at its turn when it waited; then the answer, or an error as a `: queue-error` line. It looks at its place every 0.2 s, `PLACE_LOOK_S`, without blocking and without a thread; closed while it waits, as when its client has gone, it leaves the line. At its turn its answer is made in a thread started at once, which frees the NPU itself when the answer is done.
- **The gateway's manual** says the same under *Behaviour*, and no longer speaks of a lock.

**How it got there.** The first version waited in a thread for its place. The agent's check found a client that closed its stream not leaving the line; looking for why, the agent read twelve lines of Starlette's `responses.py` in a slip (R-038, cleared by Z after it was reported, with `dev/facts/starlette-streaming-disconnect.md`). Z chose to have the rest written in this session, which held those lines: *"Here, as planned"*. The agent rewrote the waiting as above and added a look at whether the client is still there, through FastAPI's `request.is_disconnected()`. The test that had failed then turned out to be wrong too: its client, reading its first place, closed its stream by breaking out of HTTPX's lines, and so had already left. With the test fixed, every check passed; a copy without the look at the client passed as well, including a client leaving while no line was sent for 60 s, so the look was taken out again, its reason disproved. A test that cancels a reply during its answer then found the first way of keeping the NPU, a shielded wait for the answer's thread, freeing the NPU within 0.3 s while the answer was still made; the thread now frees the NPU itself.

**How it was checked**, in the agent's scratchpad, `hailo/test_line.py`, 12 checks, on stub modules for HailoRT, NumPy and Pillow and a made-up NPU whose answers wait for a gate, the gateway's own app served by Uvicorn over a Unix socket: the line alone, tickets in the order taken with their places, a wait ending at the next change, twelve threads taking their turns in order, and the return to the default model not taken while a ticket waits; and through the app, a waiting request told 1, a request behind it told 2 and then 1 when the first closes its stream, its place 0 and then its answer; places said again while they stay the same; a client leaving while no line is sent for 60 s; an error at its turn as a `: queue-error` line in a stream answered 200; a client that does not ask waiting unseen; a client leaving during its answer, the next request not starting until that answer is done; a reply cancelled during its answer, the NPU busy until the answer is done; and an unknown model refused with 404 before the line. Three runs in a row, each 12 of 12. Ten copies fail, each at its own check: the last to come served first, the one with the NPU not counted ahead, no place 0, a place said only when it changes, no leaving the line when closed while waiting, the NPU freed when the reply stops waiting, an error at the turn not sent as a line, a client that does not ask not in the line, the return to the default model taken while requests wait, and an unknown model not refused before the line. And LMconman's own relay, `relay.stream`, against the gateway over the socket: a reply waiting behind one request read as places 1 and 0 and then its answer; a prompt too long for the made-up model at its turn as `http_400` with the gateway's words.

**Not checked:** a Hailo device; a transcription's chunks taking their turns, which needs FFmpeg and NumPy; the Starlette and Uvicorn on the Pi, whose versions may not be the ones the check ran with; and Nextcloud, which sends no `X-Queue-Place` and should see the gateway as before.

## Added later on 2026-10-17, against `0436e8f`: the NPU in a worker process

Z deployed the line and found replies slow, and no place shown with two requests from two accounts. Z let the agent use the gateway's key, read from a file Z keeps and never printed, to test the gateway over HTTP.

**What was measured.** With the model loaded, a long answer, 300 tokens, took about 30 s, as the gateway's manual measured that model; `/healthz`, sent 3 s in, and a streamed request asking for its place, sent 4 s in, were both answered only when the long answer ended, the second with no place, its turn having come by then. HailoRT's `generate_all` holds the process that calls it until the answer is done, so the gateway could not take a second request, nor tell it its place, while a model wrote. The agent's checks had not shown it: their made-up model waited in a way that lets the rest of the process run. The slowness is the models' own; the line adds nothing measurable to it.

**Z's choice,** of three the agent set out, the others being HailoRT's token-by-token `generate`, which Z's smoke test lists for its `LLM` and not for its `VLM`, and both: *"A process for the NPU"*.

**What was built.** The gateway starts a worker process with `spawn`, the default model loaded there, and speaks to it through a pipe, one command at a time, each sent during a turn in the line: an answer, what Whisper hears in a chunk, a swap, and closing. The worker owns the NPU, as `npu`, so that `_answer` and the helpers it calls run there unchanged; in the gateway's process `npu` is an `NpuWorker`, which keeps the line, the time of the last use, the return to the default model after idling, and a copy of the NPU's state that the worker sends back with each answer, from which `/healthz` answers at once. A worker that has stopped is started again, and the request that found it stopped is answered 503.

**How it was checked**, in the agent's scratchpad, `hailo/test_line.py` and `hailo/fake_npu.py`: the gateway's checks now start the real worker process, whose made-up model holds its process's interpreter lock while it waits, by a regular expression that backtracks; a check first shows that model keeping an event loop in the process it runs in from running, by 0.3 s and more, so that the checks after it can fail. With it, the gateway answers `/healthz` in under 0.4 s while a model writes, and a request sent then is told its place within a second; the earlier checks pass with the worker as they did before it. 14 checks, three runs each 14 of 14. The ten copies of the line's mutants fail again, eight at their checks, and two by hanging until stopped after 150 s: no leaving the line when closed while waiting, whose ticket the checks' clean-up then waits behind, and the NPU freed before the answer is done, which lets two requests use the worker's pipe at once. LMconman's relay against the gateway reads places 1 and 0, the answer, and an error at the turn as `http_400`. A small app run as the gateway is run, `python -m uvicorn` with `--app-dir`, started a worker by `spawn` that imported the app and did not start Uvicorn again, and answered over a Unix socket. Two of the agent's probes, run as scripts, first failed for their own reasons, a script started by path being run again in each worker it starts, and were fixed. The tracebacks of one quoted lines of Uvicorn's, Click's and Starlette's source, as R-038's did; nothing from them is used.

**Not checked:** the worker on the Pi with HailoRT, which Z deploys; HailoRT's objects in a process started by `spawn`; and a worker stopping on its own.

**On the Pi**, after Z deployed it, the same test as before, the default model loaded: `/healthz`, sent 3 s into a long answer, answered at once; the request asking for its place, sent at 4 s, was told 1 at once and every 5 s after, 0 when the long answer ended at 64 s, and then answered. The long answer was 301 tokens in about 64 s, as the gateway's manual measured that model. A worker stopping on its own is still not checked.

## Added later on 2026-10-17, against `0436e8f`: hailo-gw in the repository

Z: *"The development of hailo-gw and llama-gw is very intertwined with LMconman. Here's the new plan. We have a working hailo-gw. We will move it to utils/hailo-gw now and start tracking. After that I will commit."* It takes the place of the gists planned on 2026-10-12, and of the repositories of their own considered on 2026-10-17.

**Before the move**, each file was read whole and scanned for keys and network details, as the repository is public. No file held a key: the long values the scan found are parts of links to public pages. `hailo_gw.py`, `hailo-gw.service`, `smoke_test_54.py`, `HailoRT-5.1.1.md` and `hailo-gw.env` held no name of Z's machines; the env file gives port 8090 and `0.0.0.0` as its values. The manual named Z's Pi and Nextcloud server, Z's domain with its DNS provider and local resolver, a firewall rule by host, the other servers on the Pi and the project they serve, Z's planned workstation, and Nextcloud's manual in `.tmp`. Z, on that: *"Host names need cleaning you're right"*.

**What moved:** the six files, to `utils/hailo-gw`. The manual as it was is kept in `.tmp/hailo-gw-private`, untracked. In the moved manual, the Pi is *a Raspberry Pi 5*, its clients LMconman and Nextcloud's AI apps on the local network; the TLS and firewall items are kept without the names; and the lines on what else Z's machines run, and the links to Nextcloud's manual, are gone, its *Clients* section saying how a client connects. The unit's comment on its one worker now says what that worker's process keeps. The manual still has 22 characters outside ASCII, its ellipses, dashes, arrows, multiplication signs and the dot of its byline, left as Z wrote them.

**Not moved:** the agent's checks of the gateway, in its scratchpad, now pointed at `utils/hailo-gw/hailo_gw.py`, where they pass, 14 of 14.

## Added 2027-01-01, against `9303b60`: a repository of its own

Z asked whether the two gateways should be projects within this one or have repositories of their own, and what the agent thought. The agent recommended one for hailo-gw, which has a direction, users and versions of its own, now that the line the two were built around is finished, and leaving llama-gw here, small and finished. Z made the repository, [github.com/ozankiratli/hailo-gw](https://github.com/ozankiratli/hailo-gw), the agent copied the files there, and Z committed and pushed them. The six files there were the same as here, and `utils/hailo-gw` was then removed; `git log -- utils/hailo-gw` has its history. This note goes on there, in a copy, and ends here.

**The manual links to it**, as Z asked: *"We should put a link to that project in the connections portion of manual"*. It is a row of the table of base URLs under *Adding a connection*, and the line under *Queue places*.

**The checks are lost.** Those kept in the agent's scratchpad, above, were gone when the agent looked for them. They were never in a repository, which was the agent's mistake.
