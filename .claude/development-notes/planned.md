# Planned

**This file is kept current.** It holds where the work stands, what Z has decided on and is not built yet, and what was raised and not taken up, so that nothing decided in conversation is lost between sessions or when the agent's context is compacted. An item leaves this file when it is built or settled, and what it becomes is written in the note it belongs to.

Nothing here is a commitment to build. Each item is what Z decided, with the note that holds the detail.

## Where the work stands

*As of 2026-10-15.*

- **The design is done**: the backbone, the interface and the palette (`the-backbone.md`, `the-interface.md`, `the-palette.md`). Z committed it as *"Design is done"* (`85b56d4`).
- **The database is built**, in four stages (`the-database.md`, 2026-10-12): the rebuild, accounts, connections and models, and conversations, messages and files. Both databases exist: `lmcm_db`, Z's, and `lmcm_scratch_db`, the agent's for tests, configured in `.tmp/scratch/config/`.
- **What exists**: `config.yml.template` and `.env.template` at the root; `config/config.yml` and `config/.env`, Z's, which the agent does not open; `install/common.sh`, shared by the install scripts; `install/create_database.sh`, which runs `db/create_database.sql`; `install/build_schema.sh`, which rebuilds the schema from `db/build_schema.sql` after a dump, and seeds it from `db/seed.sql`; the schema's three parts, `db/accounts.sql`, `db/connections.sql` and `db/conversations.sql`; `tests/install/`, the tests of both scripts, and `tests/db/`, the schema's; `.venv`, with PyYAML and the backend's libraries, from `install/requirements.txt`; `dev/.venv`, with ShellCheck, from `dev/requirements.txt`; `docs/manual.md`, covering setup so far; and `dev/palette/`, the palette's scripts.
- **The backend's groundwork, password accounts, connections, chat and context meter are built** (`the-backend.md`): `lmconman/`, with the configuration's only reader, the database access, refusals as HTTP answers, a health check, the account endpoints, the connection endpoints with checking and the scheduled refresh, the conversations with streamed replies, and the count of a conversation and its draft against the model's window; `install/refresh_models.sh`; and `tests/backend/`. Z committed everything up to the chat and the meter (`4915cd3`), the preparation for llama-serve and the rename (`50e7558`), the rename (`b4680e1`), llama-serve's work (`97c13c9`), the finished chat (`68a0d39`), and speech and files (`a92021c`). The meter changed the schema, and Z rebuilt `lmcm_db` with it on 2026-10-13, and again for images and for speech. LMconman on port 8642, with Z's configuration, was started by the agent at Z's request; on 2026-10-14 Z restarted it with Uvicorn's reload, which restarts it when a Python file under `lmconman/` changes, and it is Z's process now.
- **The chat is finished** (`the-backend.md`, 2026-10-13): a browser going away under Uvicorn stores the reply as stopped, checked by a test that serves the application on 8644; images in a message come with the files.
- **The project is LMconman** (`the-rename.md`, 2026-10-13): the repository, the code, the configurations, the databases and their roles, and the folder are renamed; Z committed it as `b4680e1`.
- **llama-serve runs** (`llama-serve.md`, 2026-10-13): written in `.tmp/llama-serve`, it serves a new llama.cpp instance of Z's to the network, and its smoke test passed there and settled two of R-022's gaps. R-023, read for it, stopped after a slip, on which Z ruled.
- **Speech and files are built** (`the-backend.md`, 2026-10-13), in the three steps Z agreed: one's own files, images in messages, and speech; Z committed them as `a92021c`.
- **The frontend's first stage is built** (`the-frontend.md`, 2026-10-14): the interface served at `/`, the themes' CSS from the palette's script, the assets it uses, signing in and up, the first password, and the chat's frame with its empty state, with the motion taken from Z's website; it is checked by `tests/web/`, `tests/backend/test_web.py` and `dev/render/shots.py`. Z looked at it on 8642, picked the round trip as the loader in place of the one taken from Z's website, and committed both (`c2d04f0`).
- **The frontend's second stage, the chat, is built** (`the-frontend.md`, 2026-10-14): the conversations by day with new, rename and delete; the model picker; the context meter; the conversation's settings; the messages, formatted, with the reasoning folded away, copy, regenerate, edit and the failed band with *Retry*; the line being written holding a reply's place; and the composer, whose *Send* becomes *Stop*. Z committed it (`9a7d811`).
- **The frontend's third stage, images and speech, is built** (`the-frontend.md`, 2026-10-14): images attached to a message and shown as thumbnails; the microphone's dictation, with the press as its recording state; the *Transcribe* screen; and the picker's line about speech models. The microphone shows only once a model is known to transcribe, which for an OpenAI-compatible server waits for the admin's marking. Z committed it (`5b5210e`), and then made the light themes' error red every theme's (`the-palette.md`, 2026-10-14).
- **The frontend's fourth stage, profile settings and administration, is built, and Z committed it (`79e11a0`)** (`the-frontend.md`, 2026-10-14): profile settings; administration's *Users* and *Connections* tabs, where the admin marks what each model can do; and, at Z's word, a light and dark button in the top bar, with the title in the middle of the other screens' top bars on a phone, and the line under the field of *Delete my account*, whose button is gray until the username is typed and red once it is. Linking Nextcloud and export and import are left out until the backend has them. Z's server on 8642 serves the stage as it is.
- **Nextcloud sign-in is built, and Z committed it (`cea2de0`)** (`the-backend.md`, 2026-10-14): signing in through Nextcloud, signing up there with a username, connecting and disconnecting an account in profile settings, and the manual's section on setting it up, from Z's other project's sign-in, read at Z's go-ahead. The template's sessions now last 180 days. Its check against a real Nextcloud is Z's.
- **Finding out what models can do is built, and Z committed it (`c2423d5`)** (`the-backend.md`, 2026-10-15), as Z's A and B: *Find out* beside each of a connection's models, which tests chat and speech where nothing says, and records what a model does; and a check of llama.cpp's router that records the windows of the models it has loaded, and keeps what a server reported before. Two facts about the router that R-031 left open are Z's to settle, with data from Z's router or with a further read. The flows' failures at the microphone and at the username step are not explained. *Stop*'s failure was fixed, and committed with it.
- **A model on, off or removed, and the model table at full width, are built, and not committed** (`the-backend.md`, 2026-10-16). They change the schema, so `lmcm_db` waits on Z's rebuild, which empties it after a dump. The agent offered a one-off migration instead; Z: *"How do I migrate? Did we build that? if not don't build."* None is built until versioning starts (under *Decided, and not built yet*).
- **Find out's image test is built, and not committed** (`the-backend.md`, 2026-10-16): a model is asked the color of two plain pictures. It changes the schema too.
- **Find out's audio test sends a spoken clip, built, and not committed** (`the-backend.md`, 2026-10-16): 30 words, 10.8 s, made by `dev/speech/speak.py`; a transcript with half of its words transcribes, and each line gives its accuracy. The test of describing audio is kept as code, off, at Z's word. The clip has not been sent to a real server.
- **Find out's window test is built, and not committed** (`the-backend.md`, 2026-10-16): Z's search, x6 and /3 to 5%, from a guess the dialog asks for, 4096 unless changed, for models whose window nothing gives; the server's count of the longest prompt taken is recorded as the window, tested. It changes the schema, so `lmcm_db` waits on Z's rebuild. The logo at the top of the sidebar goes home (`the-frontend.md`, 2026-10-16).
- **hailo-gw reads its models from folders** (`hailo-gw.md`, 2026-10-15): `vlm/`, `llm/` and `stt/` under `HAILO_GW_MODEL_DIR`, as Z chose, in `.tmp/hailo-gw`, with its environment file and manual, its key in a file of its own, and its 5.1.1 setup and the way back to it in `HailoRT-5.1.1.md`. Deploying it is Z's. Nextcloud's setup moved to `.tmp/nextcloud-ai`, with its own manual, which sets Nextcloud up for hailo-gw or llama-serve's llama.cpp, one at a time.
- **`SOURCES.md` is credits only**, rewritten at Z's word, and Z committed it with the rest of the housekeeping (`8fa87e6`).
- **Nothing else of the application is built**: no export and import in the backend. Building goes only as far as Z names (`CLAUDE.md`, and the agent's memory).

## Next, on Z's word

1. **The rest of the backend** (`the-backend.md`): export and import, once designed. Its libraries are in `install/requirements.txt` and `.venv`, added at Z's word and under Z's review (`SOURCES.md`).
2. **Serving streamed replies behind a reverse proxy**: the manual's part on deployment will need to say how the proxy passes a stream on as it comes, rather than holding it back.

## Deferred by Z to the polishing

- Choosing several messages to export.
- Text sizes and spacing.

(`the-interface.md`.) Z: *"We should defer last two for after everything is done when we are polishing the app."*

## Deferred by Z to the end of development

Nothing now. The failure at *Stop*, deferred on 2026-10-14, was explained and fixed at Z's word on 2026-10-15 (`the-backend.md`), not committed.

## Decided, and not built yet

- **The gaps in what the servers' documents say** (`the-backbone.md`, 2026-10-12), after R-018 to R-021: Ollama's window is the admin's, or 4096 assumed (decided); llama.cpp's window is its slot's `n_ctx` (answered); Ollama's streams and errors (answered); the values of Ollama's `capabilities` (three known, the rest open); the OpenAI protocol's errors (fields known, shown as `error.message` or as sent, decided); and vLLM, whose documentation could not be read (open). After R-022 (`the-backbone.md`, 2026-10-12, 2026-10-13), llama-serve's smoke test settled two by data: llama.cpp takes `max_completion_tokens`, and streams reasoning in each choice's `delta.reasoning_content`, as the chat already had it; its errors outside a stream carry `error.message`, and how one comes within a stream is still open. Z decides where a fact comes from when the work needs it.
- **HTTPS on a local network**: the manual names the ways to get a certificate the household's devices trust (`the-backbone.md`), when deployment is written.
- **A part of the manual on setting up and serving a model**, secondary to LMconman itself, possibly around a Raspberry Pi 5 with the AI HAT+ 2 (`product-brief.md`).
- **The manual's website**, built from `docs/manual.md`, served on port 8643 while it is written.
- **Two gists, linked from the manual**: llama-serve, and Z's Hailo gateway with its manual rewritten (Z, 2026-10-12, `llama-serve.md`).
- **A screen for each person's files**, where they manage their attachments, recordings, transcripts and exports. Z: *"we'll give the user a way to manage their files."* Not designed.
- **Choosing an earlier version of a message**, which the database keeps as a tree, and supports with `choose_version()` and each message's version and count (`the-database.md`, 2026-10-12). How the conversation shows it is not designed.
- **Export and import**: the format of an exported conversation, and how an import comes in, including whether it keeps the original times. The database takes an imported reply's model name without a model (`the-database.md`, 2026-10-12).
- **No mobile app of any kind** for now (`product-brief.md`).
- **Migrations of the schema**, when LMconman starts versioning; until then a change of the schema is a rebuild. Z, 2026-10-16: *"We will build a migration once we are ready to start versioning. It's just too early."*

## Raised by the agent, and not taken up

Under Z's rule these are not pending. They are listed so that when the work reaches them, the agent asks again rather than assuming either way. Twice, on Ollama's window and on port 8644, Z said afterwards that silence had meant the proposal was plainly right; so when the work reaches one of these, the agent asks again plainly, rather than taking silence either way.

- **`CLAUDE.md`'s line that `SOURCES.md` lists what was learned from each source**, which since Z's rule of 2026-10-15 lives in the reading-log entries `SOURCES.md` points to: whether to change the line to match. Raised 2026-10-15.
