# llama-serve

**Written 2026-10-12, against the tree at `4915cd3`**, which Z committed as *"API work: conversations"*. Nothing of llama-serve exists yet: `.tmp/llama-serve`, where it is to be built, is empty.

## Z's decision

Z answered yes to the agent's two questions after the context meter: one request to a llama.cpp server of Z's, to settle gaps 1 and 2 of R-022 (`the-backbone.md`), and a server on port 8644 for the check of a browser going away (`the-backend.md`). Z then asked: *"Do you know where the servers are?"* The agent's answer: it does not. Nothing in the repository or the notes names them, by the rule on Z's network in `CLAUDE.md`, and the agent did not go looking. Z went on:

> *"I discussed the issue with [Z's other project] where we created the tools and decided to keep running instances sandboxed. Because they don't have api keys etc and running within a project. Here's what we're going to do. We will create a new instance [on one of Z's machines, at a port of its own] to serve models to network."*

> *"We just need to build a framework like hailo-gw. (Actually it is good. We can put those together in two separate gists and add links to the manual when we're done.)"*

> *"That will be the next thing we will be building, before we can continue here."*

The bracketed parts replace the name of Z's other project, and the machine and the port, which are Z's network and stay out of the repository. So:

- **The llama.cpp instances that [Z's other project] runs stay within it.** They have no keys, and AIconman's work does not use them; the request Z allowed waits for the new instance.
- **A new llama.cpp instance serves models to the network**, set up by **llama-serve**, a framework like the one around the Hailo gateway (`hailo-gw`), Z's own gateway for a Hailo NPU (`product-brief.md`).
- **Both are to be published as gists of their own**, linked from the manual, once done. The gateway's manual is rewritten before it goes anywhere (Z, 2026-10-11, `product-brief.md`).
- **llama-serve is built next**, in `.tmp/llama-serve`, and AIconman's work waits for it. The agent takes the check on port 8644 to come after it too.
- **The build Z runs** reports `version: 0.4.1-dev (build 11058, commit f072b1037)`, built for Linux on aarch64.

## What was read of the gateway

The gateway is Z's own work, outside the rule on other people's code, and Z asked for llama-serve to be built like it. Z moved its five files into `.tmp/hailo-gw`: the gateway (`hailo_gw.py`), its environment file, its systemd unit, its manual, and a smoke test.

Read on 2026-10-12: the systemd unit, whole; the manual's headings, its section on the gateway, and its section on files and sources. The environment file holds a value for the gateway's key, so only the names of its settings and the lengths of their values were read. A script found that value once in the manual and nowhere in the other three files, and printed the manual with it masked, so the value never reached the agent's context; the manual calls it the template's key. The gateway's code and its smoke test were not read.

The shape it gives:

- **The program in a directory of its own**, read-only to the service; its settings in an environment file under `/etc`, which systemd reads; its state in a directory under `/var/lib`; and a system user of its own.
- **A systemd unit** that starts the program after the network, restarts it on failure, gives a model's load time to finish, and hardens it: no new privileges, the system read-only except its state, no home directories, a private `/tmp`, only the device it needs, and only the address families it uses.
- **A manual**: the architecture, the current state, measured limits, the machine's base setup, installing, the program and its settings as a table, the unit, operations, troubleshooting, rollback, open items, and files and sources.
- **A smoke test.**

## The agent's proposal, for Z

llama.cpp's server is already the program, so llama-serve is what runs it as a service and documents it. Four files, written new, in AIconman's house style:

1. **`llama-serve.env`**, the settings: the address and port, the models, the key's file, the context size, the slots and the threads. It ships with no key, and the manual says how to make one.
2. **`llama-serve.service`**, the systemd unit, hardened like the gateway's: a user of its own, the models read-only, and the key in a file only that user can read. Whether a small launcher script has to turn the settings into the server's options depends on R-023: if each option has an environment variable, the environment file sets them directly.
3. **`smoke_test.py`**, on Python's standard library alone, run from any machine on the network: the health check without a key; the model list with the key, and refused without it; a streamed chat with a small output limit, to a model that reasons, which settles gaps 1 and 2 of R-022 with data; and a token count. It prints what it measured -- statuses, counts, lengths and field names -- and nothing the model wrote.
4. **`Manual.md`**, for a reader of AIconman's manual who runs their own server: what llama-serve is, what it needs, installing it, its settings, running it, troubleshooting, and its files and sources.

The options' names, defaults and environment variables come from **R-023** in `dev/READING-LOG.md`, llama.cpp's server README at the commit Z's build reports, for Z to clear.

**Asked of Z:**

1. **One model, or several loaded on demand?** A server started without a model loads models on demand and routes each request by its `model` (R-003). The answer changes the settings and the unit.
2. **Is `.tmp/llama-serve` to be a git repository of its own?** AIconman's repository ignores `.tmp/`, so llama-serve's changes would not show in the IDE's diff view. A gist is itself a git repository, so a history begun now could carry over.

## Added 2026-10-13, against `b4680e1`: what R-023 found

The project is LMconman now (`the-rename.md`). Z cleared R-023, and it was read at commit `f072b10`, the build Z runs; `dev/READING-LOG.md` has the options in full. It stopped after a slip: a match on name prefixes printed four rows beyond the entry, which are not used, and the router section was not read.

**What it means for the proposal:**

- **The environment file can set the server directly.** Nearly every option llama-serve needs has an environment variable of its own, `LLAMA_ARG_HOST`, `LLAMA_ARG_PORT`, `LLAMA_ARG_MODEL` or `LLAMA_ARG_MODELS_DIR`, `LLAMA_ARG_API_KEY_FILE`, `LLAMA_ARG_CTX_SIZE`, `LLAMA_ARG_N_PARALLEL`, `LLAMA_ARG_THREADS` among them, so the unit can start the server with no options and no launcher script, systemd reading the file. A switch turned off by a variable, such as the web page's, is the one thing the rows leave open: what value turns it off.
- **The key goes in a file** named by `LLAMA_ARG_API_KEY_FILE`, one key per line, readable only by the service's user, rather than in the environment file.
- **Prompts are not logged** unless `--log-prompts-dir` is set, which llama-serve does not set; whether `--verbose` logs them is not said, so llama-serve does not set that either.
- **The server listens on `127.0.0.1` by default**; serving the network means setting the address.
- **Reasoning:** `--reasoning-format deepseek` puts the thoughts in `reasoning_content`, and the default is `auto`. The smoke test shows where they come in a stream (gap 2 of R-022).

**Asked of Z again**, since the files depend on it: **one model, or several loaded on demand?** For one, the file names the model; for several, a directory of models and how many stay loaded, and the router section of the README becomes a read of its own, since the slip stopped this one before it. And whether `.tmp/llama-serve` is to be a git repository of its own.

## Added later on 2026-10-13, against `b4680e1`: llama-serve, built

Z, on the frontend's empty page at 8642 and what comes next: *"Oh I thought we started designing the front end. My bad. If not it's fine. llama-serve first"*. The two questions above drew no answer, so the agent decided both, for Z to change: the files serve **either one model or several**, one model set and several commented beside it; and **`.tmp/llama-serve` is not a git repository**, so its files do not show in the IDE's diff view. Nothing from the four rows of R-023's slip is used.

**Built**, in `.tmp/llama-serve`, written new: `llama-serve.env`, the settings; `llama-serve.service`, the unit; `smoke_test.py`; and `Manual.md`.

**What the agent decided, for Z to keep or change:**

- **The unit follows the shape of Z's gateway's unit**: a user of its own, the settings from an environment file under `/etc`, state under `/var/lib`, the program's files read-only, restart on failure, and the same hardening. It allows no device, since llama.cpp runs on the CPU here; and it starts `/usr/local/bin/llama-server`, a path the manual tells the reader to check.
- **The settings are llama.cpp's own variables**, `LLAMA_ARG_*`, which systemd reads from the file, so there is no launcher script. A setting left to the server's default is commented, not left empty, since what an empty value does is not in what was read.
- **The web page is off**, by `--no-webui` in the unit, the one way to turn it off that R-023 shows; what value its variable takes to turn it off is open.
- **The key lives in a file**, `/etc/llama-serve/api-key`, readable by root and the service's group, made with the same command LMconman's manual uses for its secrets.
- **The file sets a context size, 8192, and one slot.** The server's default context size is the model's own, which can be far more than a small machine's memory holds; one slot answers one request at a time with the whole context. Both are the owner's to change.
- **Several models** are a directory, with at most one loaded at once when the commented lines are used. How the router names the models in a directory is in the README's section that the slip stopped the read before; the manual says only that the model list shows the names.
- **The port in the file is the one Z chose for the instance.** The files are in `.tmp/`, which git ignores; what the published gist carries is Z's to decide when it is made.
- **The smoke test** checks the health endpoint without a key, the model list refused without the key and given with it, and the token count; and measures whether a reply stops at `max_completion_tokens` and at `max_tokens`, which fields a streamed delta carries, and the shape of an error for a malformed request. That settles gaps 1 and 2 of R-022, and shows one error of llama.cpp's (gap 3), once Z runs it against the instance. It reads the key from a file, and prints statuses, counts, lengths and field names, never what the model wrote.

**How it was checked.** `systemd-analyze verify` on the unit reports only that `/usr/local/bin/llama-server` does not exist on this machine; on a copy with one directive misspelled, it also reports the unknown key, so it does read the directives. The smoke test ran against a made-up llama.cpp server, answering as the reads describe, in a thread on 127.0.0.1:8644 that ended with the run: as described, every check passed and both limits held; with a server that ignores `max_completion_tokens`, the report said so, and that `max_tokens` held; with a server that gives the model list without a key, that check failed and the test exited with 1. Nothing listened on 8644 before or after. The command that writes the key file was run without root against a file in the scratchpad: it wrote 44 bytes, mode 640. The manual's claims were checked against the reads, which corrected three before handing over: its sources named one commit for sections read at four; it said a model loaded on demand can unload another, which the reads do not say; and it said the smoke test loads the first model on a server with several, which the reads do not say either.

**Not checked:** anything on a real llama.cpp server, or on the Pi. The unit, the settings and the smoke test meet a real server first when Z installs them.

## Added later on 2026-10-13, against `b4680e1`: the first start, and what it showed

Z installed llama-serve on the instance's machine. The service exited with status 1 a moment after starting, and systemd restarted it over and over. The journal, which Z pasted, gave the cause:

- **The server started as a router**, the mode for several models, and at start it looks for models in the Hugging Face cache under the home of the user it runs as, `/home/llama-serve/.cache/huggingface/hub`. The unit hides `/home` from the service (`ProtectHome=yes`), so the look was refused (*"Permission denied"*), and the server stopped. The agent had not foreseen it: R-023's rows say nothing of that cache, and the README's section on the router was not read.
- **`--no-webui` is deprecated** in this build, by its own message: *"Use --ui/--no-ui (or deprecated --webui/--no-webui) to enable/disable"*. R-023's row lists the four names without saying so.

**The fix:** the service's user takes `/var/lib/llama-serve`, the one folder the unit lets it write, as its home: `useradd --home-dir` in the manual's first step, and `usermod --home` for a user already made, which is also in the manual's troubleshooting. `/home` stays hidden. The unit starts the server with `--no-ui`. That a cache the router finds empty or missing lets it start is not known; the next start shows it.

**Added later on 2026-10-13:** Z: *"OK! It's working."*, with the instance's address and *"try"*. With the fix, the router starts. Since a check that needs a real key is Z's to run (`CLAUDE.md`), the agent asked only what needs none, from this machine over Z's network: `GET /health` answered 200, `{"status":"ok"}`; `GET /v1/models` without a key answered 401, `{"error":{"message":"Invalid API Key","type":"authentication_error","code":401}}`. So the instance is reachable from the network, and its key is enforced; and the refusal is the first of llama.cpp's errors seen, outside a stream, in the shape gap 5 named: `error.message`, `error.type`, `error.code` (gap 3 of R-022, in part). The rest of the smoke test needs the key, and is Z's to run.

**Added later on 2026-10-13:** Z ran the smoke test against the instance for each of its two models: *"All checks passed for both models."* So health without a key, the model list refused without the key and given with it, and the token count all hold on a real llama.cpp server. The measurements that settle gaps 1 and 2 of R-022 are the report's `info` lines, which the agent asked Z for. Neither model is one that reasons, by the agent's own knowledge of them rather than a read, so where `reasoning_content` comes in a stream would stay open unless a model that reasons is asked.

**Added later on 2026-10-13: a model that reasons.** Z: *"Let's also install a reasoning model. Which one do you think I should download?"* The agent proposed Qwen3-4B-Thinking-2507, from its own knowledge rather than a read: the thinking-only variant of a model the instance already serves, at the same size and quantization, so that every reply reasons. Z: *"Can you make .tmp/models/ and download it there?"* Hugging Face's API, asked for file names, sizes and license tags only, showed no GGUF from Qwen itself, and a Q4_K_M file from three quantizers; the agent took unsloth's, the one tagged `license:apache-2.0`, whose file name matches the instance's other models: `unsloth/Qwen3-4B-Thinking-2507-GGUF`, `Qwen3-4B-Thinking-2507-Q4_K_M.gguf`, 2,497,281,152 bytes, SHA-256 `ddd52e18200baab281c5c46f70d544ce4d4fe4846eab1608f2fff48a64554212` as Hugging Face publishes it. It is downloaded into `.tmp/models/`, which git ignores, and checked against that hash before it takes its name. It arrived at 19:17, 2,497,281,152 bytes, and `sha256sum -c` reported it `OK`.

**Added later on 2026-10-13: the smoke test, for three models.** Z put the model on the instance and ran the smoke test once for each of its three models, pasting the reports. Every check passed for each. The measurements: both `max_completion_tokens` and `max_tokens` held at 8 tokens, finish `length`, on all three; the model that reasons sent its reasoning in `delta.reasoning_content` and no content within the limit, the two others only `content` and `role`; a malformed request answered 400 with `error.code`, `error.message` and `error.type`. What that settles for LMconman is in `the-backbone.md`. The model list named the models by their files' names without `.gguf`, which the manual now says.

**Added later on 2026-10-13: Z's ruling on R-023's slip.** *"We record the mishap. We always try to do better. I think the likelihood of no mishaps is 0. Our goal is to demonstrate transperancy when it happens and try avoiding it."* The four rows the slip printed are not used. It was the third slip of the same kind, after the two in R-019: a match wider than the entry. The agent's way of avoiding a fourth is to match names exactly, never by prefix, and to list by name what a match would print before printing it.

## Added 2026-10-18, against `38a02a5`: replaced by llama-gw

At Z's word, llama-gw replaces llama-serve: the same server, behind a gateway that keeps a line of requests, in `utils/llama-gw`, with a manual whose *Replacing llama-serve* moves Z's installation over (`llama-gw.md`). llama-serve's files stay in `.tmp/llama-serve`, untracked, until Z removes them.
