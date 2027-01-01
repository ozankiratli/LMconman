# Sources

LMconman's sources, and who gets the credit for each: the documents its knowledge of servers, protocols and the platform came from, the work its design follows, and the assets and libraries it carries.

**No code from another person's project is in LMconman.** What is taken is knowledge. The rules for that are in `CLAUDE.md`, under *Other people's code*. Libraries Z has approved by name are the one exception: other people's code, carried whole under their own licenses, and listed here with them.

A reference such as R-001 names the entry in `dev/READING-LOG.md` that records what was read from the source, and what was found.

## OpenAI

- **The OpenAI API reference**, by OpenAI, [developers.openai.com/api/reference](https://developers.openai.com/api/reference/overview): the protocol most self-hosted servers speak. R-001, R-006, R-024.
- **OpenAI's guide *Error codes***, by OpenAI, [developers.openai.com/api/docs/guides/error-codes](https://developers.openai.com/api/docs/guides/error-codes). R-020.

## Ollama

- **Ollama's API documentation**, by Ollama, MIT license: `docs/api.md` and `docs/openapi.yaml` in [github.com/ollama/ollama](https://github.com/ollama/ollama), and [docs.ollama.com](https://docs.ollama.com/api/introduction). R-002, R-018, R-021.

## llama.cpp

- **llama.cpp's server README**, by the llama.cpp project, MIT license: `tools/server/README.md` in [github.com/ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp). R-003, R-019, R-022, R-023.

## Hailo

- **Hailo Model Zoo GenAI**, by Hailo, [github.com/hailo-ai/hailo_model_zoo_genai](https://github.com/hailo-ai/hailo_model_zoo_genai): its README, and its list of models, `docs/MODELS.rst`, for the context lengths of the models a Hailo-10H serves. R-036, R-037.

## Design

- **neumorphism**, by Long Do, [github.com/longpdo/neumorphism](https://github.com/longpdo/neumorphism), MIT license: a Jekyll theme, of which Z's website is a fork. LMconman's look follows Z's website. From neumorphism come how raised and pressed elements are drawn, and the motion's timings; the palette and the finer depth are Z's own. R-029, R-030.
- **animate.css**, by Daniel Eden, [github.com/animate-css/animate.css](https://github.com/animate-css/animate.css), MIT license as of its release 3.0.0: the fade-in from 20 pixels above in Z's website, which LMconman's motion follows. R-032, R-033.

## Tabler Icons

- **Tabler Icons**, by Paweł Kuna, [github.com/tabler/tabler-icons](https://github.com/tabler/tabler-icons), MIT license: the interface's icons, of which those it uses are carried unmodified in `lib/web/vendor/tabler-icons/` with the license. R-010, R-013, R-025, R-039.

## Fonts

- **Source Serif Pro**, by Adobe, [github.com/adobe-fonts/source-serif](https://github.com/adobe-fonts/source-serif), SIL Open Font License 1.1, with "Source" as a Reserved Font Name: the title's font, carried unmodified in `lib/web/vendor/source-serif-pro/` with the license. R-026. Its Bold Italic letters, drawn as outlines, are also the favicon's `lib/web/favicon.svg`, and the images made from it.

## Nextcloud

- **Nextcloud's brand and trademark pages**, by Nextcloud, [nextcloud.com/brand](https://nextcloud.com/brand/) and [nextcloud.com/trademarks](https://nextcloud.com/trademarks/): the terms the *Sign in with Nextcloud* button shows Nextcloud's mark under. R-014.
- **Font Awesome Free**, by Fonticons, Inc., [github.com/FortAwesome/Font-Awesome](https://github.com/FortAwesome/Font-Awesome), icons under CC BY 4.0: Nextcloud's mark on that button, carried in `lib/web/vendor/font-awesome/` with its license and attribution, and changed, its frame cropped to the mark without the word, as CC BY 4.0 allows with the change said. R-015, R-027.
- **Nextcloud's administration manual**, by Nextcloud: its *OAuth2* page, [docs.nextcloud.com](https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/oauth2.html), and its section on pretty URLs. R-017.
- **The Nextcloud sign-in of another project of Z's**, Z's own work: the flow LMconman's Nextcloud sign-in follows.

## Libraries in use

What LMconman runs with is installed into `.venv` from `install/requirements.txt`, and the development tools into `dev/.venv` from `dev/requirements.txt`. Each license is as the package's own metadata states it, and each address is the one that metadata gives.

- **PyYAML** 6.0.3, MIT license, [pyyaml.org](https://pyyaml.org/): reads `config/config.yml`.
- **FastAPI** 0.143.0, MIT license, [github.com/fastapi/fastapi](https://github.com/fastapi/fastapi): the web framework.
- **Uvicorn** 0.54.0, BSD-3-Clause, [uvicorn.dev](https://uvicorn.dev/): the server that runs it.
- **python-multipart** 0.0.32, Apache-2.0, [github.com/Kludex/python-multipart](https://github.com/Kludex/python-multipart): form fields and uploaded files, for FastAPI.
- **HTTPX** 0.28.1, BSD license, [python-httpx.org](https://www.python-httpx.org): requests to the model servers and to Nextcloud.
- **psycopg** 3.3.6, with **psycopg-binary** 3.3.6, LGPL-3.0-only, [psycopg.org](https://psycopg.org/): PostgreSQL.
- **cryptography** 50.0.2, Apache-2.0 OR BSD-3-Clause, [cryptography.io](https://cryptography.io/): encrypts the connections' keys.
- **What they bring with them:** annotated-doc 0.0.5, annotated-types 0.8.0, anyio 4.15.1 (also used directly), cffi 2.1.1 (MIT-0), h11 0.16.0, pydantic 2.14.1, pydantic_core 2.50.1 and typing-inspection 0.4.4, MIT; click 8.5.0, httpcore 1.0.9, idna 3.20, pycparser 3.11 and starlette 1.7.0, BSD-3-Clause; certifi 2026.7.22, MPL-2.0; typing_extensions 4.16.0, PSF-2.0; and opentelemetry-api 1.45.1, Apache-2.0, [github.com/open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api), which FastAPI requires.
- **Starlette** 1.7.0, BSD-3-Clause, [github.com/Kludex/starlette](https://github.com/Kludex/starlette), which FastAPI brings: twelve lines of its `starlette/responses.py`, read in a slip and cleared after, on how a streamed response learns that its client has gone; written in `dev/facts/starlette-streaming-disconnect.md`. R-038.
- **ShellCheck** 0.11.0, GNU General Public License version 3, [shellcheck.net](https://www.shellcheck.net): lints the shell scripts in `install/`; a development tool, not part of what LMconman runs. It is installed as the binary inside **shellcheck-py** 0.11.0.1, MIT license, [github.com/ryanrhee/shellcheck-py](https://github.com/ryanrhee/shellcheck-py).

## Find out's audio clip

`lib/lmcm/find_out.wav` is made by `dev/speech/speak.py` with two programs on the developer's machine, development tools that LMconman neither installs nor carries. Each license is as that machine's package metadata states it.

- **eSpeak NG** 1.52.0, GPL-3.0-or-later, [github.com/espeak-ng/espeak-ng](https://github.com/espeak-ng/espeak-ng): speaks the clip, in its en-us voice.
- **FFmpeg** 9.0.2, GPL-3.0-only as built there, [ffmpeg.org](https://ffmpeg.org): makes the clip a WAV of 16 kHz mono 16-bit samples.

## Installing

- **systemd's manual pages**, by the systemd project, [freedesktop.org/software/systemd/man](https://www.freedesktop.org/software/systemd/man/latest/): `systemd.service`, `systemd.exec`, `systemd.timer` and `systemd-analyze`, for the service files and the timer. R-040.
- **Let's Encrypt's documentation**, by the Internet Security Research Group, [letsencrypt.org/docs](https://letsencrypt.org/docs/challenge-types/): *Challenge Types*, for a certificate for a machine the internet cannot reach. R-042.
- **OpenSSL's manual pages**, by the OpenSSL project, [docs.openssl.org](https://docs.openssl.org/3.5/man1/openssl-req/): `openssl-req`, for a certificate authority of one's own. R-042.

## Releases

- **The GNU Privacy Guard's manual**, by the GnuPG project, [gnupg.org](https://www.gnupg.org/documentation/manuals/gnupg/): `gpgv` and OpenPGP key management, for signing a release and checking its signature. R-043.
- **GitHub's documentation**, by GitHub, [docs.github.com](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments): managing environments, for publishing the website from a tag. R-043.
- **action-gh-release**, by Doug Tangren, MIT license, [github.com/softprops/action-gh-release](https://github.com/softprops/action-gh-release): publishes a release on GitHub; the workflows in `.github/workflows/` run it there, and it is not part of LMconman. R-043.

## The browser

- **MDN Web Docs**, [developer.mozilla.org](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts): its pages on secure contexts and on making web apps installable. R-008.
