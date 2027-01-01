# Changelog

Each version's section here **is** its release notes: `dev/scripts/changelog-section.sh` extracts it, and the release workflows publish it as the body of the GitHub release. What is written above `### Commits` is also what `lmcmctl update` shows.

`dev/scripts/bump-version.sh` opens the section and fills in the commits since the last tag under `### Commits`. Write the prose above that heading, not over it -- the commit list stays as the record of what actually landed.
## [0.0.2] - 2027-01-01

This release makes LMconman easier to install.

The installer's questions are clearer. It asks whether you want sign-in with Nextcloud, and shows how to register LMconman there before it asks for the client ID and secret. Each answer is saved as you give it, so if you quit midway, you can go on from the same question.

New installations keep everything in one data folder, /var/lib/lmcm, with people's files in storage and database backups in backups. If you installed 0.0.1, your folders stay where they are.

The manual now says how to download LMconman, and what to set up before you run the installer.

### Commits

- (87c4372) Installation steps clarified, minor changes in the installer

---

## [0.0.1] - 2027-01-01

This is the first release of LMconman, the Language Model Connection Manager: a web interface for the language models you run on your own network. It connects to the model servers you already have, Ollama or any OpenAI-compatible server such as llama.cpp, and everyone in your household can chat with their models in a browser, each with their own account and chats.

This is an early version. If something does not work, please open an issue.

### Commits

- (b8de0d5) Initial commit
- (f94a72f) Rules for development with AI agent is added
- (e1866f4) Project ready to start
- (440ca41) Initial design decisions settled
- (85b56d4) Design is done
- (b5c2c93) Database, install scripts, development venv created
- (b2b18b1) schema builder, accounts tables, test suite
- (3d1cca2) connections tables, virtual environment packages
- (bd9f11a) conversations tables done, initial database stage complete
- (1974f52) FastAPI backend ground work
- (fdd5bb8) API work: passwords, sessions, accounts
- (05038e0) API work: connections
- (4915cd3) API work: conversations
- (50e7558) llama-serve work prep, project name change prep
- (b4680e1) Project rename
- (97c13c9) llama-serve work complete
- (68a0d39) API work: chat finished
- (a92021c) API work: backend mostly done
- (c2d04f0) UI work: login and sign up pages, loader animation added
- (9a7d811) UI work: chat screen added
- (5b5210e) UI work: audio, image, transcribe
- (79e11a0) UI work: profile and administration pages
- (cea2de0) API work: Nextcloud login added
- (8fa87e6) Documentation housekeeping
- (c2423d5) Large commit, detecting the model capabilities, hailo-gw rework, stop failure bug fix
- (82ff1bb) Model capability detection work completed
- (e8ca67d) User side personal model servers added
- (e2c4e5b) exports are done, minor changes in UI
- (0436e8f) Ticket queue: LMconman side
- (e176450) Ticket queue: hailo side; hailo-gw becomes part of this repository
- (38a02a5) Stop fixes, background chats, animations, find out order fix
- (8450e8a) Ticket queue: llama.cpp side; llama-gw becomes part of the repo.
- (84241c7) Microphone and username flow failure fix
- (623b6d8) Loaded model detection
- (c2c9e39) UI polishing
- (7ccad97) Feature: early versions of the edited prompts are browsable
- (d1e131c) Feature: Files are now browsable and removable
- (a5a1fc6) Feature: Export multiple prompts in a chat or multiple chats together
- (bca0c38) Feature: Search function added
- (c82b6f1) Feature: Theming options added
- (7e17a28) Codebase reorganization
- (7099da4) Install scripts are built
- (269c069) lmcmctl, update system, and website built
- (9283691) Pre-version 0.0.1 commit

---

[0.0.2]: https://github.com/ozankiratli/LMconman/releases/tag/v0.0.2
[0.0.1]: https://github.com/ozankiratli/LMconman/releases/tag/v0.0.1
