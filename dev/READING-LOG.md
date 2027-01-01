# Reading log

Every read of another person's code, or of documentation published outside the project, is made the same way: named, recorded, cleared and done, in that order. The rule, and what it covers, are in `CLAUDE.md` under *Other people's code*.

This file is where the second and third steps happen:
- An entry is written **before** anything in it is opened.
- **Z writes the *Cleared* line.** The agent never writes it.
- After the read, the agent adds a *Done* line saying what was found and where it went.

Nothing in an entry is rewritten afterwards; an entry only gains lines. The entry ID is what a fact in `dev/facts/` cites.

```
## R-<number>: <source, in a few words>

- **Named:** <date>
- **Task:** <what the read is for>
- **Source:** <file or section>, at <commit, or URL and the date it was read>
- **Facts sought:** <which facts>
- **Not read:** <what stays closed>
- **Cleared:** <written by Z>
- **Done:** <date; what was found, and where it went>
```

## R-001: the OpenAI API reference, three endpoints

- **Named:** 2026-10-11
- **Task:** design, part 1, in `.claude/development-notes/the-backbone.md`: what the OpenAI-compatible protocol says about listing models, chatting and transcribing, so that the backend can relay it and the protocol detection knows what to test for.
- **Source:** the OpenAI API reference, https://platform.openai.com/docs/api-reference, as it reads on the day of the read: the sections on listing models, creating a chat completion, and creating a transcription. If the reference has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - listing models: the path and method, and the fields of a model entry;
  - chat: the request fields a chat needs (the model, the messages and their roles, image parts, the output limit, streaming), the response fields, the token counts a response reports, and how a streamed response is framed and ended;
  - transcription: the path, the form fields (the file, the model, the language, the response format), and the response;
  - how a key is sent, and the shape of an error.
- **Not read:** every other section of the reference, the Responses API among them, and the guides.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11, not read: the source has moved. `https://platform.openai.com/docs/api-reference` answers with a permanent redirect (HTTP 301) to `https://developers.openai.com/api/reference/overview`. Only the response headers were requested. Reported to Z; the new address is named in R-006.

## R-002: Ollama's API documentation

- **Named:** 2026-10-11
- **Task:** design, part 1: what Ollama's own API reports about its models, so that the backend can take capabilities and context windows from it, and what the protocol detection can test for.
- **Source:** `docs/api.md` in github.com/ollama/ollama, on `main` on the day of the read, with the commit recorded under *Done*. That file only. If it has moved, the new place is reported to Z before anything is read.
- **Facts sought:**
  - listing models: the path, and the fields of a model entry;
  - a model's details: what it can do, its context length, and where each sits in the response;
  - chat: the request and response, the token counts it reports, and how a streamed response is framed and ended;
  - an endpoint that answers without a model being named, such as a version endpoint, as a signal for the detection;
  - whether the API counts tokens for a text;
  - whether any endpoint transcribes audio;
  - how an error is reported.
- **Not read:** every other file in the repository, the source code above all.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** `docs/api.md` at commit `eab97e9f92b9a25c2d52d2cc6c1b1c99bd9fae21` (committed 2026-10-09), fetched raw from GitHub. Its headings first, then the endpoint list, *Conventions*, *Generate a chat completion* (parameters, and the streaming, non-streaming and image examples), *List Local Models*, *Show Model Information* and *Version*, and a search of the whole file for errors, token counting and audio. The file opens with a note that Ollama's API docs *"are moving to https://docs.ollama.com/api"*; the file was still at its address, so it was read as cleared.
  - **What was found:** models are listed at `GET /api/tags`; what a model can do is `capabilities` in `POST /api/show`, which also gives the length the model was trained for in `model_info`; chat is `POST /api/chat`, streamed unless turned off; `GET /api/version` needs no model; no endpoint counts the tokens of a text or transcribes audio; the file describes neither its errors nor how a stream's objects are separated, and mentions no key. The detail is in `the-backbone.md`.
  - **Where it went:** `.claude/development-notes/the-backbone.md`, and `SOURCES.md`.

## R-003: the llama.cpp server's README

- **Named:** 2026-10-11
- **Task:** design, part 1: what an OpenAI-compatible llama.cpp server reports beyond the OpenAI protocol, about context size, token counting and images.
- **Source:** `tools/server/README.md` in github.com/ggml-org/llama.cpp, on `master` on the day of the read, with the commit recorded under *Done*. That file only. If it has moved, the new place is reported to Z before anything is read.
- **Facts sought:**
  - which OpenAI-compatible endpoints it serves;
  - what its model list returns beyond the OpenAI fields;
  - how a client learns the context size, and where it sits in the response;
  - whether it counts tokens for a text, and how;
  - whether it says if the loaded model accepts images;
  - whether it transcribes audio;
  - how a key is set on the server and sent by a client;
  - an endpoint that answers without a model being named, as a signal for the detection.
- **Not read:** every other file in the repository, the server's source above all.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** `tools/server/README.md` at commit `5c8854fd88319125125dc4b836c98b1b215b0f23` (committed 2026-10-11), fetched raw from GitHub. Its headings first, then *Multimodal support*, `GET /health`, `POST /tokenize`, `GET /props`, `GET /v1/models`, the opening of `POST /v1/chat/completions` through its multimodal input, the two token-counting endpoints, and the routing part of *Using multiple models* with its `GET /models`; and a search of the whole file for the key option and for audio. The multi-model part was read because the model list section says it has one element on a single-model server, which made the router's list part of what the model list returns.
  - **What was found:** the OpenAI-compatible endpoints it serves, with no transcription among them; a model list carrying `architecture.input_modalities` and `meta.n_ctx_train`; the context the server runs with, in `GET /props`; two ways to count tokens, one of them for a whole chat request; the key options, with examples that send `Authorization: Bearer`; and `GET /health`, which needs no key. The detail is in `the-backbone.md`.
  - **Where it went:** `.claude/development-notes/the-backbone.md`, and `SOURCES.md`.

## R-004: vLLM's OpenAI-compatible server documentation

- **Named:** 2026-10-11
- **Task:** design, part 1: what a vLLM server reports beyond the OpenAI protocol, about context length and token counting, and whether it transcribes.
- **Source:** the vLLM documentation page on its OpenAI-compatible server, https://docs.vllm.ai/en/stable/serving/openai_compatible_server.html, as it reads on the day of the read. That page only. If it has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - which endpoints it serves: models, chat, transcription, token counting;
  - what its model list returns beyond the OpenAI fields, the context length in particular;
  - how a key is set on the server and sent by a client.
- **Not read:** every other page of the documentation, and the source.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11, not read: the page has moved. The address redirects to the same path ending in a slash, and that serves an 804-byte page holding nothing but a redirect to `../online_serving/`, which is `https://docs.vllm.ai/en/stable/serving/online_serving/`. Only the redirect page was fetched; the new address was not opened. Reported to Z; the new address is named in R-007.

## R-005: MDN on secure contexts and installable web apps

- **Named:** 2026-10-11
- **Task:** design, part 1, point 2: what a page served over plain HTTP on a local network cannot do, which the design gave from memory.
- **Source:** two pages of MDN Web Docs, as they read on the day of the read:
  - *Features restricted to secure contexts*, https://developer.mozilla.org/en-US/docs/Web/Security/Secure_Contexts/features_restricted_to_secure_contexts, with its parent page *Secure contexts* for what counts as one;
  - *Making PWAs installable*, https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable.

  If either has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - whether microphone access and service workers are restricted to secure contexts;
  - what counts as a secure context, `localhost` and a local network address over plain HTTP in particular;
  - what a browser needs before it offers to install a web app.
- **Not read:** every other MDN page.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11, not read: two of the three addresses have moved. Both *Secure contexts* pages answer with a permanent redirect (HTTP 301) from `Web/Security/Secure_Contexts/...` to `Web/Security/Defenses/Secure_Contexts/...`. *Making PWAs installable* answers at its address (HTTP 200), but was not read either, since the entry stops when either source has moved. Only the response headers were requested. Reported to Z; the new addresses are named in R-008.

## R-006: the OpenAI API reference at its new address

- **Named:** 2026-10-11
- **Task:** the same as R-001, whose source moved.
- **Source:** the OpenAI API reference, https://developers.openai.com/api/reference/overview, as it reads on the day of the read: the sections on listing models, creating a chat completion, and creating a transcription. `https://platform.openai.com/docs/api-reference` redirects there (R-001).
- **Facts sought:** the same as R-001.
- **Not read:** every other section of the reference, the Responses API among them, and the guides.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** pages fetched from developers.openai.com and read as text. From the overview, its *Authentication* and *Debugging requests* parts. Then *List models* (`/api/reference/resources/models/methods/list`); *Create chat completion* (`/api/reference/resources/chat/subresources/completions/methods/create`) with its *Streaming events* page (`/api/reference/resources/chat/subresources/completions/streaming-events`), read as part of the chat completion section for how a stream is framed; and *Create transcription* (`/api/reference/resources/audio/subresources/transcriptions/methods/create`). On each page, only the part on its endpoint.
  - **What was found:** a key is sent as `Authorization: Bearer`. `GET /models` returns entries with `id`, `created`, `object`, `owned_by` and an optional `shutdown_date`, and nothing about what a model can do or its window. Chat is `POST /chat/completions`; its stream is server-sent events of `chat.completion.chunk` objects ending with `data: [DONE]`; its counts are in `usage`. Transcription is `POST /audio/transcriptions`, with the form fields `file`, `model`, `language` and `response_format` among others, and returns `text`. The format of an error response is not in these sections: the overview points to an error-codes guide, which was not cleared. The detail is in `the-backbone.md`.
  - **Where it went:** `.claude/development-notes/the-backbone.md`, and `SOURCES.md`.

## R-007: vLLM's online serving documentation

- **Named:** 2026-10-11
- **Task:** the same as R-004, whose source moved.
- **Source:** the vLLM documentation page https://docs.vllm.ai/en/stable/serving/online_serving/, as it reads on the day of the read. That page only. The page R-004 named redirects there.
- **Facts sought:** the same as R-004.
- **Not read:** every other page of the documentation, and the source.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11, not read: the site refused. `https://docs.vllm.ai/en/stable/serving/online_serving/` answered HTTP 429 with a *"Just a moment..."* challenge page, to `curl` twice (the second time with a browser's user agent) and to the WebFetch tool once. No documentation reached the agent. Reported to Z.

## R-008: MDN on secure contexts and installable web apps, at the new addresses

- **Named:** 2026-10-11
- **Task:** the same as R-005, two of whose sources moved.
- **Source:** MDN Web Docs, as they read on the day of the read:
  - *Features restricted to secure contexts*, https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts/features_restricted_to_secure_contexts, with its parent page *Secure contexts*, https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts, for what counts as one;
  - *Making PWAs installable*, https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable, unchanged from R-005.
- **Facts sought:** the same as R-005.
- **Not read:** every other MDN page.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** the three pages, fetched and read as text. On *Features restricted to secure contexts*, its list and the methods named after it; on *Secure contexts*, *When is a context considered secure?* and *Potentially trustworthy origins*; on *Making PWAs installable*, from *Installability* through *HTTPS, localhost, or loopback are required*, and *Installing sites as apps*.
  - **What was found:** service workers are available only in secure contexts, and `getUserMedia()`, which the microphone needs, requires one. A page is a secure context over HTTPS, from `localhost` or a loopback address, or from a file; `http://example.com` is listed as not secure. A browser promotes installing a web app only when the app has a manifest and is served over HTTPS or from `localhost` or `127.0.0.1`; a service worker is not required. The page also says that Chrome on desktop and Android, Safari on desktop and Edge on desktop let a user install any website as an app, regardless of the manifest criteria; it does not say whether that holds over plain HTTP. The detail is in `the-backbone.md`.
  - **Where it went:** `.claude/development-notes/the-backbone.md`, and `SOURCES.md`.

## R-009 to R-012: four icon libraries, for a comparison

These four entries share a task and a method, given once here; each entry names its source.

- **Task:** the design of the interface, `.claude/development-notes/the-interface.md`: Z asked for icon libraries to be proposed. The icons AIconman needs are drawn from each library side by side, in the four themes, so that Z can choose one to approve by name.
- **Method:** fetch the library's license file and the SVG files of the icons below, by name, from its repository at the commit current on the day of the read, recorded under *Done*. The SVG files are used only to draw a comparison image in the agent's scratchpad, and none is copied into the repository. If the repository's layout differs from the one named, the new place is reported to Z before anything is read.
- **Icons:** send, stop, microphone, image, plus, menu, settings, trash, pencil, copy, refresh, download, upload, sun, moon, contrast, user, log out, server or plug, chevron down, check, close, warning, and an audio file or waveform. Where a library has no icon for one of these, the comparison says so.
- **Facts sought:** the license; and for each icon, whether the library has it and how it is drawn: outline or filled, stroke width, grid size.
- **Not read:** any code, build script or documentation page of the libraries.

## R-009: Lucide

- **Named:** 2026-10-11
- **Source:** github.com/lucide-icons/lucide: `LICENSE`, and `icons/<name>.svg`.
- **Cleared:** Not cleared
- **Done:**

## R-010: Tabler Icons

- **Named:** 2026-10-11
- **Source:** github.com/tabler/tabler-icons: `LICENSE`, and `icons/outline/<name>.svg` with `icons/filled/<name>.svg` where a filled version exists.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** at commit `a4ce1404bc6d24d3c365afe7b258d6bf6f48d62d` (committed 2026-10-05) on `main`, fetched raw from GitHub: `LICENSE`, and for each icon on the list the outline SVG and, where one exists, the filled SVG, tried by name. The names used: `send`, `player-stop`, `microphone`, `photo`, `plus`, `menu-2`, `settings`, `trash`, `pencil`, `copy`, `refresh`, `download`, `upload`, `sun`, `moon`, `contrast`, `user`, `logout`, `server`, `plug`, `chevron-down`, `check`, `x`, `alert-triangle`, `file-music`, `wave-sine`.
  - **What was found:** the license is MIT, copyright Paweł Kuna, 2020 to 2026. Every icon on the list exists in outline. Six have no filled version: `refresh`, `upload`, `logout`, `server`, `plug` and `wave-sine`; and for the icons that are lines only, such as `plus`, `check` and `x`, the filled version is drawn the same as the outline. An outline icon is drawn on a 24 pixel grid with a 2 pixel stroke, rounded caps and joins, in `currentColor`, so it takes the color of the text around it.
  - **Where it went:** a comparison image of the icons in the four themes, outline and filled and on raised and pressed buttons, in the agent's scratchpad; `the-interface.md`; and `SOURCES.md`. No SVG file was copied into the repository.

## R-011: Phosphor

- **Named:** 2026-10-11
- **Source:** github.com/phosphor-icons/core: `LICENSE`, and `assets/regular/<name>.svg` with `assets/fill/<name>-fill.svg`.
- **Cleared:** Not cleared
- **Done:**

## R-012: Material Symbols

- **Named:** 2026-10-11
- **Source:** github.com/google/material-design-icons: `LICENSE`, and the Rounded style of each icon under `symbols/web/<name>/`, outlined and filled.
- **Cleared:** Rejected
- **Done:**

## R-013: more Tabler icons, for the account screens

- **Named:** 2026-10-11
- **Task:** the design of the sign-in, sign-up and admin screens, `.claude/development-notes/the-interface.md`: the icons those screens need, drawn on the cards in the four themes so that Z can see the screens whole. Tabler Icons is approved by name (`CLAUDE.md`), and R-010 fetched the icons of the chat screens.
- **Source:** github.com/tabler/tabler-icons, at the commit current on the day of the read, recorded under *Done*: `icons/outline/<name>.svg`, with `icons/filled/<name>.svg` where one exists, for these names: `cloud`, `login-2`, `lock`, `key`, `eye`, `eye-off`, `user-plus`, `users`, `circle-check`, `circle-x`. If a name does not exist, a near one is reported to Z before it is fetched.
- **Method:** as for R-009 to R-012: the SVG files are used only to draw a comparison image in the agent's scratchpad, and none is copied into the repository.
- **Facts sought:** whether each icon exists, and how it is drawn.
- **Not read:** anything else in the repository.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** at commit `a4ce1404bc6d24d3c365afe7b258d6bf6f48d62d`, the same as R-010, the outline SVG of each of the ten names, and the filled SVG where one exists.
  - **What was found:** all ten exist in outline, drawn as in R-010. Four have no filled version: `login-2`, `eye-off`, `user-plus` and `users`.
  - **Where it went:** a rendering of the sign-in, sign-up, first-password and no-connection screens in the four themes, in the agent's scratchpad; `the-interface.md`; and `SOURCES.md`. No SVG file was copied into the repository.

## R-014: Nextcloud's brand and trademark pages

- **Named:** 2026-10-11
- **Task:** the *Sign in with Nextcloud* button, `.claude/development-notes/the-interface.md`: Z decided that it shows Nextcloud's logo. What Nextcloud says about showing its logo, and where its own logo file is.
- **Source:** two pages of Nextcloud's website, as they read on the day of the read: https://nextcloud.com/brand/ and https://nextcloud.com/trademarks/. Both answered HTTP 200 to a request for their headers on 2026-10-11; nothing in them was read. And the logo file the brand page offers, if it offers one.
- **Facts sought:**
  - which logo files Nextcloud offers, in which formats and colors;
  - how the logo may be shown: its colors on dark and light backgrounds, the space around it, its smallest size, and changes that are not allowed;
  - whether another project may show it to say that it signs in with Nextcloud, and on what terms.
- **Method:** the logo file, if fetched, is used only to draw the account screens in the agent's scratchpad, and is not copied into the repository until Z decides where it comes from.
- **Not read:** every other page of Nextcloud's website.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** both pages as they read on the day, fetched and read as text: on the brand page, its *Nextcloud marks guide* and *Logo guide*, and the list of its colors; on the trademarks page, the passages on what the marks cover, on links and logos, and on *Apps, product and service names and compatibility references*. And the two logo files the brand page links to: `https://nextcloud.com/c/uploads/2022/11/logo_nextcloud_blue.svg` and `logo_nextcloud_white.svg`, in the same folder. The brand page's *Logo resources* link leads to the press page, which this entry does not cover, and was not followed.
  - **What was found:**
    - **The files:** the brand page links two SVG files, the logo in blue and in white. Both are the full logo, the mark with the word "Nextcloud" beneath it. The guide says logos without the text exist, and that the mark alone is *"Only to be used when there is no space for text due to size"*; those files are behind the press page's link.
    - **How it may be shown:** blue `#0082C9` on white, white on blue or on images; a clear space of half the mark's height on all sides; a minimum width of 50 pixels on the web; *"Do NOT alter or overlap the logo with other logos."*
    - **Fair use:** *"We acknowledge and support your right to make "fair use" of the Nextcloud marks, and do not mean to suggest with these guidelines that our permission is required in such cases."*
    - **Compatibility:** under *Apps, product and service names and compatibility references*, a project must not put a Nextcloud mark in its own name, and *"We also recognize that the Nextcloud Community needs some way to identify projects, products, and services that are compatible with Nextcloud. This is only allowed for non-commercial purposes."* Elsewhere the page asks that no use imply endorsement by the Nextcloud community.
  - **Where it went:** `the-interface.md` and `SOURCES.md`; the logo files only into a rendering in the agent's scratchpad.

## R-015: Font Awesome's Nextcloud icon

- **Named:** 2026-10-11
- **Task:** the same as R-014: Z asked whether Font Awesome's drawing of the Nextcloud logo could be used instead.
- **Source:** github.com/FortAwesome/Font-Awesome, on its default branch `7.x` at the commit current on the day of the read, recorded under *Done*: `LICENSE.txt`, and `svgs/brands/nextcloud.svg`. Both answered HTTP 200 to a request for their headers on 2026-10-11; nothing in them was read. GitHub's own reading of the repository's license is *"NOASSERTION"*, so the license file is the source for it.
- **Facts sought:** the license that covers the icon, and what it requires, attribution among it; anything the license file says about brand icons and their owners' trademarks; and how the icon is drawn.
- **Method:** the SVG file is used only to draw the account screens in the agent's scratchpad, and is not copied into the repository.
- **Not read:** any other file of the repository.
- **Cleared:** 2026-10-11
- **Done:** 2026-10-11.
  - **What was read:** at commit `14c65a3747d0f3b751f15831fc719236aea8729d` (committed 2026-07-15) on `7.x`, fetched raw: `LICENSE.txt`, whole, and `svgs/brands/nextcloud.svg`.
  - **What was found:** the license file is Font Awesome Free's. Icons packaged as SVG are under CC BY 4.0, fonts under the SIL Open Font License 1.1, and the code under MIT. Attribution is required, and the files carry it in an embedded comment that Font Awesome asks not to be removed. On brand icons: *"All brand icons are trademarks of their respective owners. [...] Please do not use brand logos for any purpose except to represent the company, product, or service to which they refer."* The icon is drawn in `currentColor` on a 640 by 512 grid, carries the attribution comment for Font Awesome Free 7.3.1, and is the full logo, the mark with the word "Nextcloud", like Nextcloud's own files.
  - **Where it went:** `the-interface.md` and `SOURCES.md`; the icon only into a rendering in the agent's scratchpad.

## R-016: Nextcloud's logo resources on its press page

- **Named:** 2026-10-11
- **Task:** the *Sign in with Nextcloud* button: the logo without the word "Nextcloud", which R-014 found the brand guide mentions but does not link. At the size of a button, the full logo's word cannot be read.
- **Source:** the logo resources section of Nextcloud's press page, https://nextcloud.com/press/#logo-resources, which the brand page's *Logo resources* link leads to, as it reads on the day of the read; and the file of the mark alone, in blue and in white, if the section offers them.
- **Facts sought:** which logo files the section offers, the mark alone among them, and any terms it attaches to them.
- **Method:** a file fetched is used only to draw the account screens in the agent's scratchpad, and is not copied into the repository.
- **Not read:** the rest of the press page.
- **Cleared:** Not cleared. Not necessary.
- **Done:**

## R-017: Nextcloud's OAuth2 addresses, and `/index.php/`

- **Named:** 2026-10-12
- **Task:** the default sign-in addresses in `config.yml.template`, which are made from `nextcloud.instance_address`. Do the authorize and token paths need `/index.php/` in front of `/apps/oauth2/...` to work on every Nextcloud, or only on one whose web server does not rewrite addresses? The paths in the template came from Z's other project, where they work against Z's Nextcloud. The agent's belief that `/index.php/` matters is from memory, not from a read.
- **Source:** Nextcloud's administration manual, as it reads on the day of the read: the OAuth2 page, https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/oauth2.html, and the section on pretty URLs, https://docs.nextcloud.com/server/latest/admin_manual/installation/source_installation.html#pretty-urls. If either has moved, the new address is reported to Z before anything is read.
- **Facts sought:** the authorize and token addresses as the OAuth2 page gives them; whether an address without `/index.php/` works only where pretty URLs are set up; and whether an address with it works either way.
- **Not read:** the rest of the manual; Nextcloud's source code; anything on the profile address, `/ocs/v2.php/cloud/user`, which has its own entry point and waits until Nextcloud sign-in is built.
- **Cleared:** 2026-10-12
- **Done:** 2026-10-12.
  - **What was read:** both addresses answered HTTP 200 to a request for their headers, so neither had moved. Both pages were fetched and turned into text. The OAuth2 page was read whole; its title names the *Nextcloud 36 Administration Manual*. Of the installation page, its headings were listed to find the section, and only *Pretty URLs* was read.
  - **What was found:**
    - **The addresses:** the OAuth2 page gives *"Authorization endpoint: https://cloud.example.org/apps/oauth2/authorize"* and *"Token endpoint: https://cloud.example.org/apps/oauth2/api/v1/token"*, without `/index.php/`, and then: *"Note that you must include index.php if pretty URL is not configured - i.e. https://cloud.example.org/index.php/apps/oauth2/api/v1/token."* The agent had remembered the page as giving the addresses with `/index.php/`; it gives them without, and the note covers the other case.
    - **Pretty URLs:** *"Pretty URLs remove the index.php-part in all Nextcloud URLs"*. They need the web server's `mod_env` and `mod_rewrite`, two settings in Nextcloud's `config.php` (`overwrite.cli.url` and `htaccess.RewriteBase`), and an `occ` command that updates `.htaccess`.
    - **Left open:** neither section says whether an address with `/index.php/` still works where pretty URLs are configured. The third fact sought is not in what was cleared. It goes to Z.
    - **Also on the OAuth2 page**, for when Nextcloud sign-in is built: *"Nextcloud supports only confidential clients."* A token *"has full access to the complete account including read and write permission to the stored files"*, since scopes are not supported, and the page says: *"Without scopes and restrictable access it is not recommended to use a Nextcloud instance as a user authentication service."* Apache strips the `Authorization` header by default, so a Nextcloud behind Apache needs `mod_headers`, `mod_rewrite` and `mod_env` for a bearer token to reach it. And a trusted application can skip the confirmation shown before login, through `occ config:app:set oauth2 skipAuthPickerApplications`.
  - **Where it went:** this entry and `SOURCES.md`. The template's default addresses are unchanged until Z decides.

## R-018: Ollama's documentation, for the gaps the connections and chat need

- **Named:** 2026-10-12
- **Task:** the backend's connections and chat, for Ollama's own API: gaps 1, 3 and 4 in `.claude/development-notes/the-backbone.md`, and a check of what R-002 found against the documentation Ollama now publishes, since `docs/api.md` said its API docs were moving.
- **Source:** docs.ollama.com, as it reads on the day of the read: the API's introduction, https://docs.ollama.com/api/introduction; its pages on chat, https://docs.ollama.com/api/chat, streaming, https://docs.ollama.com/api/streaming, and errors, https://docs.ollama.com/api/errors; the page on a model's details, at the address the introduction's list of pages gives; and https://docs.ollama.com/context-length. On 2026-10-12 only the headers of these addresses were requested: each answered HTTP 200, `/api` redirected to the introduction, and `/api/show` was not found.
- **Facts sought:** the context window a model runs with when the request does not set `num_ctx` (gap 1); how the objects of a stream are separated, and how an error is reported, in a stream and outside one (gap 3); the values a model's `capabilities` can take (gap 4); and what the chat endpoint takes for images and for the output limit, and what the model list and a model's details give, to check against R-002.
- **Not read:** the rest of the site; Ollama's source code.
- **Cleared:** 2026-10-12
- **Done:** 2026-10-12.
  - **What was read:** the introduction, chat, streaming, errors and context-length pages, fetched and turned into text. The chat page folds the parts of its request and reply under *Show child attributes*, which the text did not contain; they are in the page's own data, and were read there, for the fields named below. The introduction's list of the API's pages has no page for a model's details, so that page was not read; the model list has a page, `/api/tags`, which the entry did not name, so it was not read either.
  - **What was found:**
    - **Streams:** *"These responses are provided in the newline-delimited JSON format (i.e. the application/x-ndjson content type)"*, one object per line; the last has `"done": true` and a `done_reason`. With `"stream": false` the reply is one `application/json` object.
    - **Errors:** a JSON body `{"error": "..."}`, with the status codes 400, 404 (*"model doesn't exist, etc."*), 429, 500 and 502. *"If an error occurs mid-stream, the error will be returned as an object in the application/x-ndjson format with an error property. Since the response has already started, the status code of the response will not be changed."*
    - **The context window (gap 1):** *"Ollama defaults to the following context lengths based on VRAM: < 24 GiB VRAM: 4k context; 24-48 GiB VRAM: 32k context; >= 48 GiB VRAM: 256k context"*. The server's owner can set it with `OLLAMA_CONTEXT_LENGTH`, and `ollama ps` shows the context allocated to a loaded model. A request can set it with `options.num_ctx`, *"Context length size (number of tokens)"*. So the window in use is the server's, unknown to a client from these pages, unless the request sets it.
    - **Chat:** roles `system`, `user`, `assistant` and `tool`; a message's `images` is *"Optional list of inline images for multimodal models"*, each *"Base64-encoded image content"*; the output limit is `options.num_predict`, *"Maximum number of tokens to generate"*. A reply's `message` has `role` (*"Always assistant"*), `content`, `thinking` (*"Optional deliberate thinking trace when think is enabled"*) and `images`; the reply carries `done`, `done_reason`, `prompt_eval_count`, `prompt_eval_cached_count`, `eval_count` and durations in nanoseconds. `think` takes true, false, null, or a name the model defines, which *"/api/show"* lists.
    - **Also, from the introduction:** a local Ollama server also serves the OpenAI-compatible API, at `http://localhost:11434/v1`.
    - **Left open:** the values of `capabilities` (gap 4), since no page for a model's details is listed; and what the model list gives now, since its page was not named.
  - **Where it went:** `.claude/development-notes/the-backbone.md` and `SOURCES.md`.

## R-019: llama.cpp's server README, on the context window and its slots

- **Named:** 2026-10-12
- **Task:** the backend's connections and chat, for llama.cpp: gap 2 in `.claude/development-notes/the-backbone.md`, what the `n_ctx` a server reports means for one request; and a check of the fields R-003 found, at the current commit.
- **Source:** `tools/server/README.md` in github.com/ggml-org/llama.cpp, on `master` on the day of the read, with the commit recorded under *Done*: the rows of its table of options for the context size (`--ctx-size`), the number of slots (`--parallel`) and a unified cache (`--kv-unified`), if the table has them; and its sections on `GET /props`, `GET /slots`, `GET /v1/models` and `POST /v1/chat/completions/input_tokens`. On 2026-10-12 only the headers of the file's address were requested: HTTP 200.
- **Facts sought:** the window one request gets, and how several slots share the context; whether `/props` or `/slots` gives the window per slot; and the fields of the model list and of `/props` that R-003 found.
- **Not read:** the rest of the README; the server's source code.
- **Cleared:** 2026-10-12
- **Done:** 2026-10-12.
  - **What was read:** `tools/server/README.md` at commit `358a420ec4ed59b6b0be08b1d1f71dd478b99a99` (committed 2026-10-12), fetched raw: its headings, to find the sections; the three option rows; and the sections on `GET /props`, `GET /slots`, `GET /v1/models` and `POST /v1/chat/completions/input_tokens`.
  - **Two slips:** the search for the option `--kv-unified` also printed the row below it, `--kv-unified-per-slot`, which was not named; and the lines printed for `GET /slots` ran on into the next section, `GET /metrics`, its heading, its two opening sentences and its table of metrics. Neither was cleared. Both were reported to Z, and nothing in them is used until Z rules.
  - **What was found:**
    - **The options:** `-c, --ctx-size N`, *"size of the prompt context (default: 0, 0 = loaded from model)"*; `-np, --parallel N`, *"number of server slots (default: -1, -1 = auto)"*; `-kvu, --kv-unified`, *"use single unified KV buffer shared across all sequences (default: enabled if number of slots is auto)"*.
    - **`GET /slots`** lists each slot with its `id`, `n_ctx`, `is_processing` and `params` (`n_predict`, `max_tokens` among them); the example has two slots of `n_ctx` 65536 each. It is on by default, `--no-slots` turns it off, and `?fail_on_no_slot=1` makes it answer 503 when no slot is free.
    - **`GET /props`** gives `default_generation_settings`, which has a slot's fields, `id` and `n_ctx` (1024 in the example) among them, and is *"the default generation settings for the /completion endpoint"*; `total_slots`, *"defined by --parallel option"*; `modalities`, `{"vision": false}` in the example; `model_path`, `chat_template` and `is_sleeping`.
    - **The window (gap 2):** one request runs in a slot, and each slot reports its own `n_ctx`. The sections read do not say how `--ctx-size` and `--parallel` make a slot's `n_ctx`.
    - **`GET /v1/models`:** *"The returned list always has one single element. The meta field can be null (for example, while the model is still loading)."* `architecture.input_modalities` *"always has text, plus each media type that the model supports"*. `output_modalities` is `["text"]` by default, and *"This default is for compatibility only. It does not mean that the model can generate text."*; `decisions` in it marks *"a native decision model"*, served at `/v1/systemone`. Older servers can leave `architecture` out. The router gives the same `architecture` at `GET /models`. The `id` is the model file's path unless `--alias` sets one. `meta` has `vocab_type`, `n_vocab`, `n_ctx_train`, `n_embd`, `n_params` and `size`.
    - **`POST /v1/chat/completions/input_tokens`** takes a chat completion's body and answers `{"object": "response.input_tokens", "input_tokens": 11}`; *"This is not an official OAI endpoint"*.
  - **Where it went:** `.claude/development-notes/the-backbone.md` and `SOURCES.md`.

## R-020: OpenAI's guide to its error codes

- **Named:** 2026-10-12
- **Task:** the backend's chat, for the OpenAI-compatible protocol: gap 5 in `.claude/development-notes/the-backbone.md`, how a server reports an error, so that the conversation can show it.
- **Source:** the guide *Error codes*, https://developers.openai.com/api/docs/guides/error-codes, as it reads on the day of the read. Its old address, https://platform.openai.com/docs/guides/error-codes, answers with a permanent redirect (HTTP 301) to it; on 2026-10-12 only headers were requested.
- **Facts sought:** the shape of an error response's body, and of an error that arrives within a stream, where the guide gives them.
- **Not read:** the rest of the guide's site.
- **Cleared:** 2026-10-12
- **Done:** 2026-10-12.
  - **What was read:** the page, fetched and turned into text. It carries the whole site's navigation; only the guide's own text was read, from its opening sentence to its end.
  - **What was found:** the guide lists errors by HTTP status, 400, 401, 403, 429, 500 and 503, with causes, and refers to an error's fields by name: `error.message`, `error.type` (such as `invalid_request_error`, `rate_limit_error`, `service_unavailable_error`), `error.code` (such as `slow_down`, `server_is_overloaded`) and `error.param`. It advises following a `Retry-After` header when there is one.
  - **Left open:** the guide does not show an error's body whole, and says nothing of an error that arrives within a stream. Gap 5 is answered only as far as the fields' names.
  - **Where it went:** `.claude/development-notes/the-backbone.md` and `SOURCES.md`.

## R-021: Ollama's API description, on models

- **Named:** 2026-10-12
- **Task:** the backend's connections, for Ollama: gap 4 in `.claude/development-notes/the-backbone.md`, the values a model's `capabilities` can take, which R-018 left open; with what the model list and the list of loaded models give, the second for the window a loaded model runs with, which bears on gap 1.
- **Source:** `docs/openapi.yaml` in github.com/ollama/ollama at commit `04730395aff8ec47287977d50a631671d0e636d5`, `main` on 2026-10-12, the description of Ollama's API that docs.ollama.com is built from: its entries for `/api/show`, `/api/tags` and `/api/ps`, and the schemas those entries name. If it does not list the values of `capabilities`, then the section *Show Model Information* of `docs/api.md` at the same commit. On 2026-10-12 only GitHub's list of the names in `docs/` and the headers of the two files' addresses were requested; both answered HTTP 200.
- **Facts sought:** the values of `capabilities`; where a model's context length appears in its details; the fields of the model list; and whether the list of loaded models gives the context a loaded model runs with.
- **Not read:** the rest of `docs/openapi.yaml` and `docs/api.md`; Ollama's source code.
- **Cleared:** 2026-10-12
- **Done:** 2026-10-12.
  - **What was read:** `docs/openapi.yaml` at the commit named, fetched raw: the entries for `/api/tags`, `/api/ps` and `/api/show`, each printed from its first line to the line before the next entry, found first; and the four schemas they name, `ListResponse`, `PsResponse`, `ShowRequest` and `ShowResponse`, printed the same way. The schemas these name in turn, `ModelSummary`, `Ps` and `Thinking`, were not read. Since the description does not list the values of `capabilities`, the section *Show Model Information* of `docs/api.md` at the same commit was searched for them, within its own bounds, found first.
  - **What was found:**
    - **`capabilities`** is `type: array`, `items: type: string`, *"List of supported features"*, with no list of values. The description's example has `completion`, `thinking` and `vision`; `docs/api.md`'s has `completion` and `vision`.
    - **A model's details** (`/api/show`, a POST with `model`, and `verbose` for *"large verbose fields"*) give `capabilities`, `parameters` (*"Model parameter settings serialized as text"*, `"temperature 0.7\nnum_ctx 2048"` in the example), `model_info` (*"Additional model metadata"*, with `gemma4.context_length: 131072` beside `general.architecture: "gemma4"` in the example), `details`, `template`, `license`, `modified_at`, and `thinking`, which in the example has `values: [false, true]` and `default: true`.
    - **The model list** (`/api/tags`, a GET) gives `models`, each, in the example, with `name`, `model`, `modified_at`, `size`, `digest` and `details` (`format`, `family`, `families`, `parameter_size`, `quantization_level`), as R-002 found.
    - **The running models** (`/api/ps`, a GET, *"Models currently loaded into memory"*) give, in the example, each model's `name`, `model`, `size`, `digest`, `details`, `expires_at`, `size_vram` and `context_length`, 4096 there. So a loaded model's window is known; a model not loaded is not in the list.
    - **Left open:** the full set of values `capabilities` can take (gap 4). Three are known: `completion`, `thinking` and `vision`.
  - **Where it went:** `.claude/development-notes/the-backbone.md` and `SOURCES.md`.

## R-022: llama.cpp's server README, on chat completions

- **Named:** 2026-10-12
- **Task:** the backend's chat, for llama.cpp: which field of a chat request limits the length of the reply, since the OpenAI reference (R-006) names `max_completion_tokens` and calls `max_tokens` deprecated; and how a streamed reply carries a model's reasoning, which the OpenAI reference does not give and the interface shows apart from the answer.
- **Source:** `tools/server/README.md` in github.com/ggml-org/llama.cpp, on `master` on the day of the read, with the commit recorded under *Done* (`master` was at `cbe28bb3cb0758f0c566a9a3561766821aeb0748` when this entry was written): the section on `POST /v1/chat/completions`, found by its heading and printed only to its own end.
- **Facts sought:** the fields that limit a reply's length, and which of them the server takes; the field a streamed chunk carries a model's reasoning in, and any option that controls it; and how an error is reported, in a stream and outside one, if the section says.
- **Not read:** the rest of the README; the server's source code.
- **Cleared:** 2026-10-12
- **Done:** 2026-10-12.
  - **What was read:** `tools/server/README.md` at commit `cbe28bb3cb0758f0c566a9a3561766821aeb0748`, `master` on 2026-10-12 and the same commit as when the entry was written, fetched raw. A script found the section's heading and the next heading of the same level, outside code blocks, and printed only those two lines, 1338 and 1471; the section was then printed from line 1338 to 1470, its own end, and nothing else of the file was printed.
  - **What was found:**
    - **The length of a reply:** the section names no field for it. For its options it points to OpenAI's Chat Completions documentation, and says that llama.cpp's own `/completion` features, *"such as `mirostat`"*, are also supported, without listing them.
    - **Reasoning:** *"The server supports parsing and returning reasoning via the `reasoning_content` field, similar to Deepseek API."* The section does not say where in a streamed chunk the field sits. Four options bear on it: `reasoning_format`, *"If set to `none`, it will output the raw generated text."*; `reasoning_effort`, *"If `none`, reasoning/thinking is disabled. Otherwise, the value is made available to the jinja template."*; `chat_template_kwargs`, with `{"enable_thinking": false}` as its example; and `reasoning_control`, which arms ending the reasoning early through `/v1/chat/completions/control`, off by default. Reasoning sent back in the history is supported *"by some specific templates"*.
    - **Errors:** the section says nothing of them.
    - **Also in the section, not sought, and not used:** a response carries a `timings` object (`cache_n`, `prompt_n`, `predicted_n`, and durations) and a standard `usage` object (`completion_tokens`, `prompt_tokens`, `total_tokens`, and `prompt_tokens_details.cached_tokens`), and *"The total number of tokens in context is equal to `prompt_n + cache_n + predicted_n`"*. The multimodal input R-003 read now also lists `input_video`.
  - **Left open:** whether llama.cpp takes `max_completion_tokens`, the field the OpenAI reference (R-006) names; where `reasoning_content` sits in a streamed chunk; and how an error is reported.
  - **Where it went:** `.claude/development-notes/the-backbone.md`, `.claude/development-notes/the-backend.md` and `SOURCES.md`.

## R-023: llama.cpp's server README, on its options, at the build Z runs

- **Named:** 2026-10-12
- **Task:** llama-serve, the framework that runs llama.cpp's server as a service serving models to the network (`.claude/development-notes/llama-serve.md`): its environment file and systemd unit, and what its manual says about them.
- **Source:** `tools/server/README.md` in github.com/ggml-org/llama.cpp at commit `f072b1037`, the commit Z's `llama-server --version` reports (build 11058), with the full hash recorded under *Done*: the rows of its table of options for the options named below, and its section on serving several models from one server, if it has one; each found first by its heading or its option, and printed only to its own end. On 2026-10-12 only the headers of the file's address at that commit were requested; it answered HTTP 200. If Z prefers, the source is instead the output of `llama-server --help` on that build, which Z runs and pastes.
- **Facts sought:** for each option, its name, what it takes, its default, and the environment variable that sets it, where the table gives one: the address and port the server listens on; the model it serves, or, for several, where it finds them, how it names them, and how many it keeps loaded; the API key and a file holding it; the context size and the number of slots (R-019 read these at another commit); the threads; the chat template and the reasoning format; turning off the server's own web page; and what it logs, and whether that includes prompts.
- **Not read:** the rest of the README; the server's source code.
- **Cleared:** 2026-10-13
- **Done:** 2026-10-13, in part; stopped after a slip.
  - **What was read:** `tools/server/README.md` at commit `f072b103714dfa1eee531f80b24512faf38e3dd2`, the full hash GitHub's API gave for `f072b1037` when asked for the hash alone, fetched raw. A script printed only the rows of its tables, outside code blocks, whose first cell names a sought option exactly, or an option whose name begins with `--models`, `--log` or `--webui`; nothing else of the file was printed. The router section was not read.
  - **The slip:** the prefixes were wider than the entry. `--log` also matched `--logit-bias` (line 150), a sampling option, and `--webui` matched the rows of `--webui-config`, `--webui-config-file` and `--webui-mcp-proxy` (lines 201 to 203), which set the web page's defaults and an experimental proxy rather than turning the page off. Those four rows were printed and are beyond what was cleared. The read stopped there, and nothing from them is used until Z has ruled. Z, on the slip, 2026-10-13: *"We record the mishap. We always try to do better. I think the likelihood of no mishaps is 0. Our goal is to demonstrate transperancy when it happens and try avoiding it."* Nothing from the four rows is used.
  - **What was found:**
    - **Listening:** `--host` (default `127.0.0.1`; an address ending in `.sock` binds a UNIX socket), `LLAMA_ARG_HOST`; `--port` (default 8080), `LLAMA_ARG_PORT`.
    - **One model:** `-m, --model FNAME`, the model's path, `LLAMA_ARG_MODEL`; `-a, --alias`, names for the model as the API shows it, comma-separated, `LLAMA_ARG_ALIAS`.
    - **Several models**, for the router: `--models-dir PATH`, a directory of models (default off), `LLAMA_ARG_MODELS_DIR`; `--models-preset PATH`, an INI file of model presets (default off), `LLAMA_ARG_MODELS_PRESET`; `--models-max N`, how many it loads at once (default 4, 0 for no limit), `LLAMA_ARG_MODELS_MAX`; `--models-autoload` and `--no-models-autoload`, whether it loads models by itself (default on), `LLAMA_ARG_MODELS_AUTOLOAD`. How it names the models in a directory, and the INI file's form, would be in the router section, not read.
    - **The key:** `--api-key KEY`, several comma-separated (default none), set by `LLAMA_API_KEY`, without `ARG`; `--api-key-file FNAME`, a file of keys, one per line, lines beginning with `#` comments, `LLAMA_ARG_API_KEY_FILE`.
    - **Context and slots:** `-c, --ctx-size N`, default 0, which takes it from the model, `LLAMA_ARG_CTX_SIZE`; `-np, --parallel N`, the number of slots, default -1 for automatic, `LLAMA_ARG_N_PARALLEL`.
    - **Threads:** `-t, --threads N`, for generation, default -1, `LLAMA_ARG_THREADS`; `-tb, --threads-batch N`, for batches and prompts, default the same as `--threads`, with no variable given.
    - **Chat template and reasoning:** `--jinja` and `--no-jinja`, the Jinja template engine for chat (default on), `LLAMA_ARG_JINJA`; `--chat-template`, a template of one's own, else the model's own, `LLAMA_ARG_CHAT_TEMPLATE`; `--reasoning-format`, one of `none` (thoughts left in `message.content`), `deepseek` (thoughts in `message.reasoning_content`), `deepseek-legacy` (both), default `auto`, set by `LLAMA_ARG_THINK`.
    - **The web page:** `--ui`, `--webui`, `--no-ui` and `--no-webui`, whether the page is served (default on), `LLAMA_ARG_UI`.
    - **Logging:** `--log-disable`; `--log-file FNAME`, `LLAMA_ARG_LOG_FILE`; `--log-jsonl`, JSON lines on standard output; `--log-colors`; `--log-prefix`; `--log-timestamps`; `-v, --verbose`, every message; `-lv, --verbosity N`, 0 to 5 from generic to debug, default 3, `LLAMA_ARG_LOG_VERBOSITY`; and `--log-prompts-dir PATH`, which writes prompts to a directory, *"only used for debugging, default: disabled"*, with no variable given. Whether `--verbose` includes prompts is not said.
  - **Left open:** what value an environment variable takes to turn a switch off, such as the web page or Jinja; the router's naming of models and its presets' form, in the section not read.
  - **Where it went:** `.claude/development-notes/llama-serve.md` and `SOURCES.md`.

## R-024: OpenAI's API reference, on the parts of a chat message

- **Named:** 2026-10-13
- **Task:** the backend's images in messages (`.claude/development-notes/the-backend.md`, speech and files, step 2): how an OpenAI-compatible request carries a person's text and images in one message. R-006 recorded only that a user message's `content` is *"a string or a list of parts: text; `image_url`, whose `url` is a link or base64 image data, with a `detail`"*, and R-022 that llama.cpp reads an image part as `type` `image_url` with `image_url.url`; neither records the fields of a text part.
- **Source:** the OpenAI API reference, *Create chat completion*, https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create, the page R-006 read, as it reads on the day of the read: the definition of a user message's `content` when it is a list, and of its text part and its image part, each found first by its name and printed only to its own end.
- **Facts sought:** the fields of a text part and of an image part, with their names and types; what an image part's `url` takes for base64 data, and in what form; and `detail`, its values, its default, and whether it may be left out.
- **Not read:** the rest of the page and of the reference.
- **Cleared:** 2026-10-13
- **Done:** 2026-10-13.
  - **What was read:** the page, fetched on 2026-10-13 and turned into 1,632 lines of text, scripts and styles left out. A search printed only the line numbers of five type names: the user message from line 599, the assistant message from 673, and within the user message the text part at 609, the image part at 619 and the audio part at 638. Lines 599 to 608 were then measured by their lengths alone, which put the user message's `content` at line 601. Lines 601 to 637 were printed: the content, the text part and the image part, up to the line before the audio part. Nothing else of the page was printed.
  - **What was found:**
    - **A user message's `content`** is a string, or an array of content parts *"with a defined type. Supported options differ based on the model being used to generate the response. Can contain text, image, or audio inputs."*
    - **A text part** is an object with `text`, a string, and `type`, `"text"`; and an optional `prompt_cache_breakpoint`.
    - **An image part** is an object with `image_url`, an object of `url` and `detail`, and `type`, `"image_url"`; and an optional `prompt_cache_breakpoint`. `url` is a string, *"Either a URL of the image or the base64 encoded image data."*, of the format `uri`. `detail` is optional, one of `"auto"`, `"low"`, `"high"` and `"original"`, *"Specifies the detail level of the image. Learn more in the Vision guide."*
  - **Left open:** `detail`'s default, which is in the Vision guide, not read; and the form base64 data takes in `url` beyond its being a URI, which llama.cpp's README gives as a `data:image/...;base64,` URI (R-022).
  - **Where it went:** `.claude/development-notes/the-backend.md` and `SOURCES.md`.

## R-025: Tabler Icons, carried into the repository

- **Named:** 2026-10-13
- **Task:** the frontend (`.claude/development-notes/the-frontend.md`): Tabler Icons, approved by Z by name, enters the repository unmodified, under its MIT license and credited.
- **Source:** github.com/tabler/tabler-icons at commit `a4ce1404bc6d24d3c365afe7b258d6bf6f48d62d`, the one R-010 and R-013 read, so that the icons are those the design was drawn with: `LICENSE`, and for each of the 36 names R-010 and R-013 used, `icons/outline/<name>.svg`, with `icons/filled/<name>.svg` where those reads found one. If Z decides that the library is carried whole, the source is instead `LICENSE` and the whole `icons/` folder at that commit.
- **Facts sought:** none beyond what R-010 and R-013 found; the files are fetched to be carried as they are, and their names, sizes and hashes are recorded.
- **Not read:** anything else in the repository.
- **Cleared:** 2026-10-14
- **Done:** 2026-10-14. Z decided the library is not carried whole: *"We should only ship what we're using it will be lighter."*
  - **What was fetched:** at the commit named, raw: `LICENSE`, the 36 outline icons, and the 26 filled ones that exist, 63 files and 32,742 bytes in all, into the agent's scratchpad; each stage of the frontend carries into the repository the icons it uses, unmodified. Their SHA-256 hashes are recorded beside the scratchpad's copy, and each file carried is checked against them.
  - **What was found:** what R-010 and R-013 found: the license is MIT, and every outline icon draws in `currentColor`.

## R-026: Source Serif Pro, the font file

- **Named:** 2026-10-13
- **Task:** the frontend's title, set in Source Serif Pro Bold Italic, approved by Z by name and shipped unmodified (`the-palette.md`). Its license was read from the copy installed on Z's machine, version 1.007, which no package installed; the file the repository carries needs a source of its own.
- **Source:** github.com/adobe-fonts/source-serif: the list of its releases, by name, version and file names only; then, from the newest release that still names the family Source Serif Pro, the release's archive, of which only the Bold Italic file in the first of WOFF2, WOFF and TTF that it holds, and the license file it carries, are kept.
- **Facts sought:** which release is the newest of Source Serif Pro; the file's format, version and size; and the license the release carries, against what the installed copy said (the SIL Open Font License 1.1, with "Source" as a Reserved Font Name).
- **Not read:** the repository's sources, and the rest of the archive.
- **Cleared:** 2026-10-14
- **Done:** 2026-10-14.
  - **What was read:** the releases' list, through GitHub's API, printed as each release's tag, name, date and file names; the archive of release `3.001R`, `source-serif-pro-3.001R.zip`, 8,654,426 bytes, its member names listed by a filter on "boldit" and "license", which also matched the names of the Semibold Italic files; and from it, `WOFF2/TTF/SourceSerifPro-BoldIt.ttf.woff2` and `LICENSE.md`, kept, the rest of the archive left unread.
  - **What was found:**
    - **The newest release of Source Serif Pro is 3.001**, published 2019-10-11. Adobe's releases from 4.004 on name the family Source Serif 4.
    - **The release holds the Bold Italic in WOFF2 twice**, with TrueType outlines (61,484 bytes) and with PostScript outlines (82,724 bytes). The agent took the first, `SourceSerifPro-BoldIt.ttf.woff2`: smaller, and of the TrueType outlines the palette's renders used. Its family is Source Serif Pro, its version 3.001; its SHA-256 is `67a0a3074c30b89fd192c3e73d44fae4e96cea589a1b305df20a490d5e276ff8`.
    - **The license**, `LICENSE.md`, SHA-256 `80c6ab285b3ee07cfd7ee0c4d682a79d250240925ebe6af74bb929736cab0b87`: *"Copyright 2014-2019 Adobe (http://www.adobe.com/), with Reserved Font Name 'Source'."*, under the SIL Open Font License 1.1, as the installed copy said. Each copy, bundled with software, must carry the copyright notice and the license; a modified version may not use the reserved name.
  - **Where it went:** `.claude/development-notes/the-frontend.md` and `SOURCES.md`.

## R-027: Font Awesome's Nextcloud icon, carried into the repository

- **Named:** 2026-10-13
- **Task:** the frontend's *Sign in with Nextcloud* button, which shows Font Awesome's Nextcloud mark, cropped to the mark by its frame, as Z decided (`the-interface.md`).
- **Source:** github.com/FortAwesome/Font-Awesome at commit `14c65a3747d0f3b751f15831fc719236aea8729d`, the one R-015 read: `svgs/brands/nextcloud.svg` and `LICENSE.txt`, fetched to be carried, the SVG's `viewBox` cropped to the mark with every path and its attribution comment left as they are, and the change said beside the attribution and in `SOURCES.md`.
- **Facts sought:** none beyond what R-015 found.
- **Not read:** anything else in the repository.
- **Cleared:** 2026-10-14
- **Done:** 2026-10-14.
  - **What was fetched:** at the commit named, raw: `svgs/brands/nextcloud.svg`, 3,504 bytes, SHA-256 `de9249a05912e4cadac8e70365430f5a441c5ffae8e1bd8e9c6cc6bbae06be9f`, and `LICENSE.txt`, 7,427 bytes, SHA-256 `20c6f40715a567c97b80f6944beb8bb325835cab47ea7dcab89ee3b8e077eced`. The SVG opens with Font Awesome Free 7.3.1's attribution comment, and has a `viewBox` of `0 0 640 512`.
  - **What was found:** rendered and measured, the mark's ink lies from y 46.25 to 337.75 across the whole width, and the word's from 381.5 to 465.8, as R-015's render found. Cropped with 4 units around the mark, the `viewBox` becomes `-4 42 648 300`.

## R-028: OAuth 2.0 and Nextcloud's documentation, for Nextcloud sign-in

- **Named:** 2026-10-14
- **Task:** Nextcloud sign-in in the backend (`planned.md`): what LMconman sends to Nextcloud and gets back, from the browser's trip to Nextcloud's authorize address to knowing who signed in; and, for the manual, how LMconman is registered in Nextcloud. R-017 settled the authorize and token addresses and left the profile address out.
- **Source:**
  - RFC 6749, *The OAuth 2.0 Authorization Framework*, https://www.rfc-editor.org/rfc/rfc6749: sections 4.1, the authorization code grant; 2.3.1, a client's password; and 10.12, cross-site request forgery and `state`.
  - Nextcloud's developer manual, as it reads on the day of the read: its page on the OCS API, https://docs.nextcloud.com/server/latest/developer_manual/client_apis/OCS/ocs-api-overview.html, only where it covers the signed-in user's own profile (`/ocs/v2.php/cloud/user`), the headers an OCS request needs, and its JSON format.
  - Nextcloud's administration manual, the OAuth2 page R-017 read, https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/oauth2.html, again: how a client is registered, and anything it says about the token request or its answer.
  - The addresses are checked by asking for their headers alone, as R-017 did. If one has moved, or the developer manual does not cover the signed-in user's profile, that is reported to Z before anything else is read.
- **Facts sought:**
  - the authorization request's parameters, and what the redirect back carries, on success and on an error;
  - the token request: its method, its content type and parameters, and how a confidential client gives its id and secret; the token answer's fields, and whether Nextcloud adds the user's id to it;
  - the signed-in user's profile: its address, the headers it needs, the shape of its answer, which field is the user's unchanging id, and which is the name to show;
  - how `state` guards the flow;
  - the steps an administrator takes to register a client in Nextcloud, and what Nextcloud gives back.
- **Not read:** the rest of the RFC and of both manuals; PKCE (RFC 7636); OpenID Connect; Nextcloud's source code.
- **Cleared:** Not cleared, not needed.
- **Not done:** 2026-10-14. The facts sought came from the Nextcloud sign-in of Z's other project, Z's own work, read at Z's go-ahead (`.claude/development-notes/the-backend.md`, 2026-10-14), all but a name to show, and Z chose to show the Nextcloud user id instead: *"Nextcloud user id can be shown in profile settings "Connected to Nextcloud as: userid" or something."*

## R-029: neumorphism, the design Z's website is a fork of

- **Named:** 2026-10-14
- **Task:** the design credit in `SOURCES.md`. Z's website, whose theme LMconman's look follows, is a fork of this project (Z, 2026-10-14), and its entry there names the project's license and author as the project gives them.
- **Source:** github.com/longpdo/neumorphism, as it reads on the day of the read: its license file, and the top of its README, at the commit its default branch is at, recorded with the read. If the repository has moved, that is reported to Z before anything is read.
- **Facts sought:** the license's name, and the copyright line or author's name the project gives.
- **Not read:** its code, the rest of its README, and anything else in the repository.
- **Cleared:** 2026-10-14
- **Done:** 2026-10-15.
  - **What was read:** the repository answered at its address, with `longpdo/neumorphism` as its name, so it had not moved; its default branch, `master`, was at commit `1b59a4a860c1f4e0d9cab1a73780b595ae26e866`. At that commit, raw: `LICENSE`, 1,074 bytes, SHA-256 `8901a9122f791ca46d6ec8616798455afdfd049c72f9aac18eb4b4fdba74959f`, read whole; and `README.md`, 7,810 bytes, SHA-256 `fc605fe98a54ca3657c730b87f387f88d64f96a3aac0d1bb5fb38d372c843dff`, whose headings were listed to find the top's end, and of which only lines 1 to 17 were read, up to its first second-level heading.
  - **What was found:** the license is the MIT License, *"Copyright (c) 2020 Long Do"*; GitHub reports it as MIT too. The README's top describes the project as a *"Neumorphism designed Jekyll theme for personal websites, portfolios and resumes."*
  - **Where it went:** `SOURCES.md`, under *Design*.

## R-030: neumorphism's design, compared with Z's website

- **Named:** 2026-10-15
- **Task:** the design credit in `SOURCES.md`, written honestly. Z, 2026-10-15: *"For design, I think I'll let you read the original project's design compare it to my website and write it honestly. Because I took the idea and made a lot of changes. Some of the design is purely mine."* So the credit says which of the parts LMconman follows came from neumorphism and which are Z's own: the neutral colors, the raised and pressed depth, and the motion.
- **Source:** github.com/longpdo/neumorphism at commit `1b59a4a860c1f4e0d9cab1a73780b595ae26e866`, the one R-029 read: its list of files, by name; then, of those, only the stylesheets that define its colors, its raised and pressed shadows, and its transitions and animations, and any script that animates, read for those definitions. Z's website, Z's own work, is read for the same parts at Z's request; it is outside this log's rule and named only in the project log.
- **Facts sought:** the colors the theme defines, by value; how a raised and a pressed element are drawn: the shadows' offsets, blur and colors, and the fill's gradient and angle; and its transitions and animations: durations, curves, what appears fading in, the preloader, and the menu on a phone.
- **Not read:** the theme's pages and their content, its layouts and includes except where they define those parts, its images, its build configuration, the rest of its README, and anything else in the repository.
- **Cleared:** 2026-10-15
- **Done:** 2026-10-15.
  - **What was read, of neumorphism:** its list of files at the commit, by name, images and fonts left out. Its own design is in two files; the rest is its pages, data, and the libraries it carries, AOS, particles.js and jQuery, which were not opened. Fetched raw at the commit: `_sass/main.scss`, 14,737 bytes, SHA-256 `b05ce0c42d66f5118a0062e04c4898aceb2ae8fb6d9c178963799ba1831b039f`, of which a search printed the lines defining colors, shadows, gradients, transitions and animations, and lines 14 to 30 and 104 to 200 were read, its colors, its raised and pressed elements and its preloader; and `_js/app.js`, 2,986 bytes, SHA-256 `87774bf9281b84250541892086933d513b7a8171c096796b9f31fb35a79a72b9`, read whole. Of its layout and includes, fetched raw, only their `data-aos` attributes were printed.
  - **What was found, of neumorphism:** a dark theme alone: the page `rgba(43, 45, 47, 1)`, white text, and `#ff073a` as the primary color. A raised button is a 145-degree gradient, from `rgba(100, 100, 105, 0.15)` at 15% to `rgba(33, 33, 33, 0.4)` at 80%, with a light shadow up and to the left, `-4px -3px 2px rgba(250, 250, 250, 0.13)`, and a dark one down and to the right, `4px 4px 2px rgba(0, 0, 0, 0.4)`. Pressed, the gradient runs the other way at 150 degrees, with shadows outside and inside. Cards have inset shadows, and a large card outer ones of 5 px. Links ease over `0.2s ease-in-out`; the landing page's icons animate on `cubic-bezier(0.42, 0, 0.58, 1)`; the preloader is four squares going round a square on `spin 2s ease infinite`; and AOS animates on scrolling, `duration: 600` and `easing: 'ease-in-sine'`, with `fade-down` on one element and zooms on the rest.
  - **What was read, of Z's website, at Z's request:** its files listed by name; `_sass/_variables.scss`, `_sass/_theme.scss`, `_sass/_animations.scss` and `_sass/_preloader.scss` whole; the lines of `_sass/_general.scss`, `_sass/_menu.scss` and `_sass/_landing.scss` defining transitions and animations; and `AOS.init` and the preloader in `_js/app.js`.
  - **What was found, of Z's website:** the palette is Z's own: the dark blue page `rgba(37, 42, 52, 1)`, the grays and blues `#485266`, `#6c7b99` and `#90a4cc`, the off-whites `#eaeaea` and `#aeaeae`, the yellow `#ffd166`, and greens and blues of Z's choosing; none of neumorphism's colors is in it. The depth keeps neumorphism's construction, the 145-degree raised fill and the 150-degree pressed one, the light shadow up and to the left and the dark one down and to the right, with Z's colors and a far finer recipe: shadows one pixel out with a one-pixel blur, in black and translucent light blue, over fills of translucent grayblue and darkblue. The links' `0.2s ease-in-out`, the landing page's curve, and AOS's settings are neumorphism's, unchanged. Not in neumorphism, and added in Z's website: keyframes for a fade-in from 20 px above, a drop and a slide, with an `.animated` class; a menu that slides down; and the preloader's squares made hexagons in Z's colors. Where the keyframes come from was not read; the agent's recollection, not a read, is that their names follow the library animate.css, which goes to Z.
  - **Where it went:** `SOURCES.md`, under *Design*.

## R-031: llama.cpp's server README, on the router and on images

- **Named:** 2026-10-15
- **Task:** finding out what a model can do, which Z chose on 2026-10-15 (*"A + B is the right design."*, `.claude/development-notes/the-backend.md`): what llama.cpp's router reports for each model it serves, and what the server answers when a request carries an image for a model that reads none, so that a test with an image counts only where it can fail. R-023 left the router's section unread.
- **Source:** `tools/server/README.md` in github.com/ggml-org/llama.cpp at commit `f072b103714dfa1eee531f80b24512faf38e3dd2`, the build Z runs, which R-023 read: its headings, listed to find the sections; then only the section on serving several models with the router, and the section on multimodal input, each printed to its end and no further.
- **Facts sought:** in router mode, what `GET /v1/models` gives for each model, `architecture.input_modalities` and `meta` among it, for a model loaded and one not; whether `GET /props`, or another address, gives a model's context window when the server serves several; how the router names a model; and what the server answers to a chat request with an image for a model that reads none.
- **Not read:** the rest of the README; the server's source code.
- **Cleared:** 2026-10-15
- **Done:** 2026-10-15.
  - **What was read:** `tools/server/README.md` at the commit named, fetched raw, 106,112 bytes, SHA-256 `57e27013809e4976e71a76fe83a5930779634401d6dbdf2d941fd5432889eb9e`: its headings, listed; *Multimodal support*, lines 337 to 346, to its end; and of *Using multiple models*, lines 1649 to 2052, its introduction, *Model sources*, *Model presets*, *Routing requests* and *GET `/models`*, lines 1649 to 1881, which held the facts sought; its subsections on loading, unloading, events, downloading and deleting models were not read.
  - **What was found:**
    - **The router** is `llama-server` started without a model; it forwards each request to the model's own instance. A model is named by its id, such as `ggml-org/gemma-3-4b-it-GGUF:Q4_K_M`, from the cache, a directory of models, or a section of a preset file.
    - **Routing:** a POST names the model in its body's `model`; a GET such as `/props` names it in the query, `GET /props?model=` and the URL-encoded name. A model not loaded is loaded for the request, unless the server runs with `--no-models-autoload`, or the request adds `?autoload=false`.
    - **`GET /models`** lists every model with its `id`, `path` and `status`, whose `value` is `loaded`, `unloaded`, `loading`, `sleeping` or `downloading`, with the instance's `args` and, after a failure, `failed` and `exit_code`. Its example, a loaded model, carries `architecture.input_modalities` and `output_modalities`. *"When the model is loaded, the info from `/v1/models` is forwarded to router's `/v1/models`. This includes metadata about the model and the runtime instance."*
    - **Multimodal support** is experimental, in the OpenAI-compatible chat endpoint among others; the section refers to `docs/multimodal.md` for more.
  - **Left open:** whether a model not loaded carries `architecture` in either list; what `GET /props?model=` with `autoload=false` answers for a model not loaded; and what the server answers to an image for a model that reads none, which neither section says.
  - **Where it went:** `.claude/development-notes/the-backend.md`, 2026-10-15.

## R-032: animate.css, for the fade-in in Z's website

- **Named:** 2026-10-15
- **Task:** the design credit in `SOURCES.md`. R-030 found in Z's website an `.animated` class and the keyframes of a fade-in from 20 px above, `fadeInDown`, which are not in neumorphism, and whose naming the agent recalls, not from a read, as the library animate.css's. Z: *"If name and the code matches enough the credit can go."* So this read compares them, and the credit goes to animate.css if they match.
- **Source:** github.com/animate-css/animate.css, as it reads on the day of the read: its tags, listed by name; then, in the stylesheet of the earliest tag of each major version, only its `.animated` rule and its `fadeInDown` keyframes; and the license file at the tag whose rule and keyframes match Z's website's, if one does. If the repository has moved, that is reported to Z before anything is read.
- **Facts sought:** whether a release's `.animated` rule and `fadeInDown` keyframes match Z's website's, by name and by value: the duration, the fill mode, and the fade from 20 px above; which release that is; and its author and license.
- **Not read:** any other animation, and anything else in the repository.
- **Cleared:** 2026-10-15
- **Done:** 2026-10-15.
  - **What was read:** the repository answered at its address as `animate-css/animate.css`, so it had not moved; GitHub reports its license as `NOASSERTION`. Its tags, listed by name; the earliest of each major version are `v2.0`, `3.0.0` and `4.0.0.alpha-1`. Fetched raw at each, `animate.css`: at `v2.0`, 59,138 bytes, SHA-256 `6adbd3bd9509de6c8d53d9ce6892efdb165d3dc0a62ab4161326505873059c7d`; at `3.0.0`, 56,860 bytes, SHA-256 `66697924ef413db0d80cf411cac71b0e125651ae9c34a4d7b7b6eb35b13a7707`; at `4.0.0.alpha-1`, nothing at that path. A script printed only the `.animated` rule and the unprefixed `fadeInDown` keyframes of each. The files at `3.0.0` and at `v2.0` were then listed by name, to find a license file.
  - **What was found:** at `v2.0` and at `3.0.0` alike, `.animated` sets `animation-duration: 1s` and `animation-fill-mode: both`, and `fadeInDown` runs from `opacity: 0` at `translateY(-20px)` to `opacity: 1` at `translateY(0)`: the names and values of Z's website's, whose prefixes, `-webkit-` beside the unprefixed property, are those of `3.0.0`. They match. Neither release has a license file.
  - **Left open:** the license and author of the release matched, which goes to Z; R-033 proposes reading what the release itself states of them.
  - **Where it went:** `SOURCES.md`, under *Design*, without a license or author until R-033.

## R-033: animate.css 3.0.0, the license and author it states

- **Named:** 2026-10-15
- **Task:** the credit to animate.css in `SOURCES.md`. R-032 found that Z's website's fade-in matches releases `v2.0` and `3.0.0`, neither of which has a license file.
- **Source:** github.com/animate-css/animate.css at tag `3.0.0`: the opening comment of `animate.css`, the lines before its first rule; and the lines of `README.md` that name a license, a copyright or an author, found by a search that prints those lines only.
- **Facts sought:** the license the release states, and its author or copyright holder.
- **Not read:** the rest of the stylesheet and of the README, and anything else in the repository.
- **Cleared:** 2026-10-15
- **Done:** 2026-10-15.
  - **What was read:** of `animate.css` at `3.0.0`, the copy R-032 fetched, the line numbers where its comments open and close and its rules start were listed first; its first line is `@charset "UTF-8";`, and its opening comment, lines 4 to 15, was read, up to the first rule, on line 17. `README.md` at `3.0.0` was fetched raw, 2,389 bytes, SHA-256 `d9d9bc2ef8ec67ed5d5bf79c54920fda19e9fb40afb586d9be6db8997c0984e7`, and a search printed only its lines naming a license, a copyright or an author: lines 61 and 62.
  - **What was found:** the stylesheet's comment names *"Animate.css - http://daneden.me/animate"*, says *"Licensed under the MIT license"*, and gives *"Copyright (c) 2013 Daniel Eden"* with the MIT License's text. The README's section *License* says *"Animate.css is licensed under the MIT license."* It names no author.
  - **Where it went:** `SOURCES.md`, under *Design*.

## R-034: the OpenAI API reference, the audio part of a message

- **Named:** 2026-10-16
- **Task:** Find out's audio test, as Z set it on 2026-10-16 (*"For audio, we should use a 30 second paragraph. Starts with: "Summarize this:" If the model transcribes it close to same, it transcribes. If it instead explains it, then the model can describe audio."*): how an OpenAI-compatible chat request carries audio in a user message, so that a model can be sent the clip in a chat. R-024 found that a user message's content parts *"Can contain text, image, or audio inputs"*, and stopped at the audio part, unprinted.
- **Source:** the OpenAI API reference, *Create chat completion*, https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create, the page R-006 and R-024 read, as it reads on the day of the read: the definition of the user message's audio content part, found by its name and printed only to its own end.
- **Facts sought:** the audio part's `type`, its fields, their names and types; the form its audio data takes; the formats it names, and whether WAV is among them.
- **Not read:** the rest of the page and of the reference, the audio output parameters among it.
- **Cleared:** 2026-10-16
- **Done:** 2026-10-16.
  - **What was read:** the page, fetched on 2026-10-16, 2,025,162 bytes, SHA-256 `4cedc1e581403625e74e23a620f9d00afc63f1f47411ba429bce90f1d2b4b719`, and turned into 2,000 lines of text, scripts and styles left out. A search printed only the line numbers and lengths of the lines naming the message and part types: the user message at 620, its text part at 630, its image part at 644, its audio part at 667, and the assistant message at 716; a second search, of lines 668 to 715 for the next part's name, put the file part's first line at 689. Lines 667 to 688 were printed, the audio part to its end. Nothing else of the page was printed.
  - **What was found:** the audio part, `ChatCompletionContentPartInputAudio`, is an object of `input_audio`, `type` and an optional `prompt_cache_breakpoint`. `input_audio` is an object of `data`, a string, *"Base64 encoded audio data."*, and `format`, `"wav"` or `"mp3"`, *"Currently supports "wav" and "mp3"."* `type` is always `"input_audio"`.
  - **Where it went:** `.claude/development-notes/the-backend.md`, 2026-10-16.

## R-035: llama.cpp's documentation on multimodal input, on audio

- **Named:** 2026-10-16
- **Task:** Find out's audio test, as in R-034: whether llama.cpp's server takes audio in a chat message, and how, so that a model it serves can be sent the clip. R-031 read the server README's *Multimodal support*, which refers to `docs/multimodal.md` for more, unread.
- **Source:** `docs/multimodal.md` in github.com/ggml-org/llama.cpp at commit `f072b103714dfa1eee531f80b24512faf38e3dd2`, the build Z runs, which R-023 and R-031 read: its headings, listed first, then only the parts about audio input and about the server, each printed to its end.
- **Facts sought:** whether the server takes audio input in a chat request, in what part and format; which models it takes it for, and how a model loaded for it says so, `input_modalities` among it, if the document says.
- **Not read:** the rest of the document; the server's source code.
- **Cleared:** 2026-10-16
- **Done:** 2026-10-16.
  - **What was read:** `docs/multimodal.md` at the commit named, fetched raw, 145 lines, 5,053 bytes, SHA-256 `2c4089673241d6a6cccc4bd577c9d282976ea61596948b13db3f5decd60788bb`. Its lines beginning with `#` were listed: its own headings are *Multimodal*, *Pre-quantized models* and *Finding more models:*, and the rest are comments in its code blocks. A search listed only the numbers and lengths of the lines naming audio or the server. Printed: lines 1 to 20, the opening; 25 to 33, its usage with the server; 44 to 54, the start of *Pre-quantized models*, up to its list of vision models; and 103 to 141, its lists of audio models and of mixed ones. Not printed: the usage with the command line, the vision models' list, and *Finding more models:*.
  - **What was found:**
    - **The server takes audio** through `libmtmd`: *"llama-server via OpenAI-compatible `/chat/completions` API"*, and *"Currently, we support **image**, **audio** and **video** input."*
    - **A model takes it** when it is loaded with `-hf` and a supported model, or with `-m model.gguf` and `--mmproj file.gguf`, its multimodal projector; `--no-mmproj` turns it off.
    - **Audio models** listed: Ultravox 0.5, Mistral's Voxtral Mini 3B, Qwen3-ASR 0.6B and 1.7B; Qwen2-Audio has no pre-quantized GGUF. **Mixed modalities**, audio and vision input: Qwen2.5 Omni, Qwen3 Omni, and Gemma 4 E2B and E4B.
  - **Left open:** the part and format a chat request carries audio in, which the document does not say, beyond the OpenAI-compatible API; and whether a model loaded for audio says so in the model list, `input_modalities` among it.
  - **Where it went:** `.claude/development-notes/the-backend.md`, 2026-10-16.

## R-036: Hailo's listing of its generative models, their context lengths

- **Named:** 2026-10-16
- **Task:** the windows of the models hailo-gw serves, at Z's question, *"For Hailo models can we find the information online?"*: for hailo-gw's manual, and for the window an admin sets for them in LMconman. Z's smoke tests of 2026-10-10 found 2048 tokens for five of them, and did not cover Qwen2.5-Coder-1.5B-Instruct.
- **Source:** the README of github.com/hailo-ai/hailo_model_zoo_genai, Hailo's model zoo for generative models, at the head of its default branch on the day of the read, the commit recorded under *Done*: its listing of models alone. If that address does not exist, or the README gives no context lengths, nothing more is read, and Z is told where it points.
- **Facts sought:** for Qwen3-VL-2B-Instruct, Qwen2-VL-2B-Instruct, Qwen3-1.7B-Instruct, DeepSeek-R1-Distill-Qwen-1.5B, Llama3.2-1B-Instruct and Qwen2.5-Coder-1.5B-Instruct, on the Hailo-10H: the context length Hailo gives, in tokens; whether it counts the input and the output together; and the HailoRT version it is given for.
- **Not read:** the repository's code and other files, and any page the README links to.
- **Cleared:** 2026-10-16
- **Done:** 2026-10-16.
  - **What was read:** the default branch, `main`, was at commit `187484184ff8bdfb04f035b30d6be2bbf4fcb57f`, as `git ls-remote` gave it. `README.md` does not exist there; GitHub's API for a repository's README named `README.rst`, whose name, size and hash alone were printed. `README.rst` at that commit, fetched raw, 246 lines, 9,084 bytes, SHA-256 `0cb90cfe92ffe2c684ba76ab67c5207f18f688022776b89b92d29f1172c3d2b2`. Its section titles were listed, with the line numbers of any line naming context or tokens, of which there are none. Printed: lines 35 to 38, its section *Models*.
  - **What was found:** the README gives no context lengths. Its *Models* section points elsewhere: *"For a detailed list of supported models, including download links and relevant information, visit the `models <docs/MODELS.rst>`__ page."* Nothing more was read.
  - **Where it went:** R-037, written for Z to clear; `.claude/development-notes/the-backend.md`, 2026-10-16.

## R-037: Hailo's list of its generative models, `docs/MODELS.rst`

- **Named:** 2026-10-16
- **Task:** as R-036, whose README points here for its models: the windows of the models hailo-gw serves.
- **Source:** `docs/MODELS.rst` in github.com/hailo-ai/hailo_model_zoo_genai at commit `187484184ff8bdfb04f035b30d6be2bbf4fcb57f`, the commit R-036 read: its section titles, listed first, then only the rows or passages about the six models named below. If it gives no context lengths, nothing more is read, and Z is told where it points.
- **Facts sought:** as R-036: for Qwen3-VL-2B-Instruct, Qwen2-VL-2B-Instruct, Qwen3-1.7B-Instruct, DeepSeek-R1-Distill-Qwen-1.5B, Llama3.2-1B-Instruct and Qwen2.5-Coder-1.5B-Instruct, on the Hailo-10H: the context length Hailo gives, in tokens; whether it counts the input and the output together; and the HailoRT version it is given for.
- **Not read:** the rest of the file, the repository's code and other files, and any page the file links to.
- **Cleared:** 2026-10-16
- **Done:** 2026-10-16.
  - **What was read:** `docs/MODELS.rst` at the commit named, fetched raw, 240 lines, 8,623 bytes, SHA-256 `14e6d96913d3066be56483e93bd7fe3e7602a72da94e5ce9ecb8018b86cf9af5`. Its section titles were listed, *Model Properties*, *Technical, Performance & Accuracy* and *Qwen-VL (Image Encoders only)*, with the line numbers of the lines naming context, tokens or one of the six models. Both tables are lists of rows; the start of each row was listed by its model's name. Printed: each table's header, lines 1 to 13 and 105 to 117, and the rows of the six models, from lines 14, 21, 49, 56, 63 and 70, and from 118, 126, 158, 166, 174 and 182.
  - **What was found:**
    - *Model Properties* gives each model's description, source, license, parameters, size and *Version Compatibility*, and no context length; its lines naming tokens or context are descriptions, *"token by token step"* and *"contextualized outputs"*.
    - *Technical, Performance & Accuracy* has a column *Context Length*: **2048** for each of the six, DeepSeek-R1-Distill-Qwen-1.5B, Llama3.2-1B-Instruct, Qwen2.5-Coder-1.5B-Instruct, Qwen3-1.7B-Instruct, Qwen2-VL-2B-Instruct and Qwen3-VL-2B-Instruct. Each row's compiled model links to a file under `dev-public.hailo.ai/v5.4.0/`, so the lengths are given beside the 5.4.0 files.
    - **Left open:** whether the length counts the input and the output together, which the file does not say.
  - **Where it went:** `.claude/development-notes/the-backend.md` and `hailo-gw.md`, 2026-10-16.

## R-038: Starlette's `responses.py`, read in a slip, not named and not cleared

- **Named:** not named before the read; this entry was written after it, on 2026-10-17, to record it.
- **Task:** the second stage of the line, hailo-gw's tickets (`the-backend.md`, 2026-10-17). A check in the agent's scratchpad found that a client leaving the gateway's line, by closing its stream, did not leave a place for the request behind it within 5 seconds. To see how the gateway's server learns that a client has gone, the agent searched the installed source.
- **Source:** `.venv/lib/python3.14/site-packages/starlette/responses.py`, Starlette 1.7.0, as installed in LMconman's `.venv`, on 2026-10-17 at 15:45, by `grep -n` for `spec_version`, `listen_for_disconnect`, `async def __call__`, `iterate_in_threadpool`, `OSError` and `ClientDisconnect`.
- **Facts sought:** none named.
- **The slip:** the search printed twelve lines of the file, 23, 25, 165, 238, 244, 259, 267, 269, 272, 273, 282 and 343: two imports, the line that wraps a streamed body's iterator, the name of a method that listens for a disconnect, three `__call__` definitions, and the lines in which a streamed response reads the ASGI version a server gives, and either turns a write that fails into a client disconnect or listens for the disconnect beside the stream. The same check's test output also quoted lines of HTTPX's, HTTPcore's and Python's own source in its tracebacks, where the test's client failed as the server stopped. None of it was named or cleared. The agent stopped at the search, reported it to Z, and uses nothing of what the lines show until Z has ruled.
- **Cleared:** 2026-10-17
- **Done:** 2026-10-17. What the twelve lines show, and what they leave unknown, is written in `dev/facts/starlette-streaming-disconnect.md`, quoting no code. Nothing was read beyond them.

## R-039: two more Tabler icons, for the arrows between versions

- **Named:** 2026-12-31
- **Task:** the arrows between a message's versions (`.claude/development-notes/the-frontend.md`, 2026-12-31), which are the down chevron turned by CSS; Z's browser draws a line at the edge of a turned icon. Tabler Icons is approved by name (`CLAUDE.md`).
- **Source:** github.com/tabler/tabler-icons at commit `a4ce1404bc6d24d3c365afe7b258d6bf6f48d62d`, the one R-025 fetched from: `icons/outline/chevron-left.svg` and `icons/outline/chevron-right.svg`, raw.
- **Facts sought:** none; the two files are fetched to be carried unmodified, and their SHA-256 hashes recorded in `lmconman/web/vendor/SHA256SUMS`.
- **Not read:** anything else in the repository.
- **Cleared:** 2026-12-31
- **Done:** 2026-12-31. The two files were fetched raw at that commit, `chevron-left.svg`, 408 bytes, and `chevron-right.svg`, 401 bytes, and are carried unmodified in `lmconman/web/vendor/tabler-icons/outline/`, their hashes in `SHA256SUMS`. Nothing else was read.

## R-040: systemd's manual pages, for the service and the timer

- **Named:** 2026-12-31
- **Task:** the installer (`.claude/development-notes/the-installer.md`): the unit files that start LMconman and run the scheduled refresh every 30 minutes.
- **Source:** systemd's published manual pages, `systemd.service`, `systemd.exec`, `systemd.timer` and `systemd-analyze`, at https://www.freedesktop.org/software/systemd/man/, on the day of the read. If a page has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - the service: the type that fits a program that stays in the foreground, restarting it after a failure and the limit on restarts, how long a stop waits, and waiting for the network and for a PostgreSQL on the same machine;
  - the service's reach: the settings that make the file system read-only but for the storage folder, hide home folders, and take away new privileges and unneeded devices; for each, what it breaks and the systemd version it came in;
  - the timer: running every 30 minutes, what happens to a run missed while the machine was off, and that a run does not start while the last one is going;
  - the check: how `systemd-analyze` verifies a unit file without installing it.
- **Not read:** the other manual pages, unit files other projects ship, and systemd's source.
- **Cleared:** 2026-12-31
- **Done:** 2026-12-31.
  - **What was read:** the four pages, to which the address named leads on, in its folder `latest/`, reported to Z before they were opened. SHA-256: `systemd.service` `a0a3e03ae7957eda5887b8ed2c79314b40ef9deb0180e22c9d6a51d38803134a`, `systemd.exec` `e9a758bbb00ad1341ee80e9939ad79bc3efc0aa4e4ef447dba32c6331184d9e4`, `systemd.timer` `196b3f53bc8e8e910857bf7666cf504ed5a77c1f21e1bb48f6b16c3294bbf8aa`, `systemd-analyze` `e7ba421fa898457f34017bf265cadad70ce3e6ffc62a54a0b54283c8808f90f9`. Their settings were listed by name, and the passages on the facts sought printed.
  - **What was found:**
    - **The service.** `Type=exec` is recommended for a program that stays in the foreground: a missing user or program then fails the start. `Restart=on-failure` is recommended for a long-running service; ending by SIGTERM counts as clean. `RestartSec=` is 100 ms unless set. Restarts stop at the start limit, 5 starts in 10 seconds unless set. A stop sends SIGTERM, and SIGKILL after `TimeoutStopSec=`. A one-shot has no time limit unless `TimeoutStartSec=` gives one.
    - **Its reach.** `ProtectSystem=strict` makes everything read-only but `/dev`, `/proc` and `/sys`, and `ReadWritePaths=` (231) excepts folders. `ProtectHome=` empties `/home`, `/root` and `/run/user`. `PrivateTmp=` gives it temporary folders of its own, `PrivateDevices=` (209) no physical devices, and `NoNewPrivileges=` (187) no way to gain privileges. `MemoryDenyWriteExecute=` (231) breaks programs that make code as they run. The newest used are `ProtectProc=` (247), `ProtectClock=` (245) and `ProtectKernelLogs=` (244). `RestrictAddressFamilies=` (211) and `SystemCallFilter=@system-service` (187) are lists of what is allowed, and `RestrictNamespaces=` has no effect on ARM. Where the machine or a container lacks what a setting needs, most are left out without an error.
    - **The timer.** `OnBootSec=` with `OnUnitActiveSec=` runs a service at regular intervals, and at once when the time after boot is already past. A service still running when its timer is due is left to finish. `Persistent=` catches up on a missed run, for `OnCalendar=` alone.
    - **The check.** `systemd-analyze verify` names unknown settings and commands not found, and, with `--recursive-errors=` (250), ends with an error. `security --offline=yes` (250) rates a file that is not installed.
    - **Left open:** how to wait for the network and for PostgreSQL. These pages refer to `systemd.unit` and `systemd.special`, which were not named. `network-online.target`, `postgresql.service`, `Wants=` and `After=` in the unit files are from the agent's own knowledge, for the tests in containers to prove.
  - **Where it went:** `install/systemd/`, and `.claude/development-notes/the-installer.md`, 2026-12-31.

## R-041: Apache's documentation, for the proxy in front of LMconman

- **Named:** 2026-12-31
- **Task:** the manual's section on Apache, on LMconman's machine (`.claude/development-notes/versioning-and-updates.md`, part 3).
- **Source:** the Apache HTTP Server 2.4 documentation, at https://httpd.apache.org/docs/2.4/, on the day of the read: `mod/mod_proxy.html`, `mod/mod_proxy_http.html`, `mod/mod_ssl.html`, `mod/mod_deflate.html`, and in `mod/core.html` the directives `LimitRequestBody`, `TimeOut` and `VirtualHost`; and `/usr/share/doc/apache2/README.Debian.gz` of Debian 13's package `apache2`, in a container. If a page has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - passing every request to `http://127.0.0.1:8642`, and the `Host` and `Origin` headers with it; which modules that needs, and what keeps Apache from being an open proxy;
  - streamed replies: whether Apache holds them back, and the setting that passes each piece on as it comes; whether compression holds them back;
  - how long Apache waits for LMconman to send something, and how that is set for one site, since a reply may be silent for as long as a connection's answer timeout, or longer in a line;
  - the largest request body Apache takes unless told otherwise, and how it is changed;
  - HTTPS: the fewest directives for one site with a certificate and its key, and sending HTTP on to HTTPS;
  - on Debian: where a site's file goes, and the commands that turn a site and a module on.
- **Not read:** the other modules and guides, the configuration files Debian's package ships, Apache's source, and other projects' example configurations.
- **Cleared:** 2026-12-31
- **Done:** 2026-12-31, not read, and no longer needed: the section is written from Z's own Apache configuration, and what that left open was measured in a container (`.claude/development-notes/the-installer.md`).

## R-042: ways to a certificate the household's devices trust

- **Named:** 2026-12-31
- **Task:** as R-041: the part of the section that says where the certificate comes from.
- **Source:** Let's Encrypt's documentation, the page *Challenge Types*, https://letsencrypt.org/docs/challenge-types/; and OpenSSL's manual pages `openssl-req` and `openssl-x509`, https://docs.openssl.org/, for the version Debian 13 has; on the day of the read. If a page has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - whether a certificate can be had for a machine that nothing on the internet can reach, what that takes, and what it makes public;
  - how to make a certificate authority of one's own and a certificate signed by it, for one name, that current browsers accept: the commands and the extensions.
- **Not read:** the rest of both sites, and any client's documentation, Certbot's among them. How each kind of device is told to trust an authority of one's own is left open: it is different for each, and Z decides whether the manual says it.
- **Cleared:** 2026-12-31
- **Done:** 2026-12-31.
  - **What was read:** the three pages, OpenSSL's for version 3.5, which Debian 13 has. SHA-256: *Challenge Types* `9f6484fdbc7a676e49b09b341be7695a03e2cec510e11a5c4db1716d10b9e835`, `openssl-req` `78f012e6d706bb2a65d2899e23a95bfc5a1d809b1e3de6a0f351c62b92a26709`, `openssl-x509` `47659ebd2721f96e469dbb558e230e3197467af99a4217a7cac13da4a86cd653`. Printed: of the first, its sections on HTTP-01 and DNS-01, and a few lines of the TLS ones; of the second, its options; of the third, nothing, since the second was enough.
  - **What was found:**
    - **Let's Encrypt.** HTTP-01 needs the machine reachable from the internet on port 80. DNS-01 needs a TXT record under the domain, `_acme-challenge.`, and works for names whose web servers are not exposed to the internet. It only makes sense with a DNS provider whose API lets the renewal be automated, and keeping full credentials for that API on the web server is a risk.
    - **OpenSSL.** `req -x509` makes a certificate in one step, and with `-CA` and `-CAkey` signs it with an authority's key; `-addext` adds an extension, `-noenc` leaves the key without a passphrase, and `-days` is 30 unless set.
    - **Left open:** what a certificate from Let's Encrypt makes public, which the page does not say.
  - **Where it went:** `docs/manual.md`, *The certificate*, whose commands `tests/install/test_install.sh` runs.

## R-043: GnuPG's signatures, and publishing to GitHub Pages from a tag

- **Named:** 2026-12-31, and cut down 2027-01-01, before anything was read: LMconman no longer asks GitHub's API or runs `gh release create`, and its workflows follow those of another project of Z's.
- **Task:** signing a release and checking its signature, and the settings `dev/RELEASING.md` tells Z to make on GitHub (`.claude/development-notes/versioning-and-updates.md`).
- **Source:** GnuPG's manual, https://www.gnupg.org/documentation/manuals/gnupg/, its pages on `gpgv` and on `gpg`'s commands for making and exporting a key; of GitHub's documentation, https://docs.github.com/en, the page *Managing environments for deployment*, its part on which branches and tags may deploy; and the README of `softprops/action-gh-release`, https://github.com/softprops/action-gh-release; on the day of the read. If a page has moved, the new address is reported to Z before anything is read.
- **Facts sought:**
  - `gpgv`: the keyring it reads, its exit status, and what it does with a key that has expired or been revoked; `gpg`: making a key that only signs, and exporting its public half;
  - how an environment lets a tag deploy as well as a branch, and what the `github-pages` environment allows from the start;
  - the action's license, for `SOURCES.md`, and its inputs `files`, `body_path`, `prerelease` and `fail_on_unmatched_files`.
- **Not read:** the rest of each site, the action's source, and GnuPG's.
- **Cleared:** 2027-01-01
- **Done:** 2027-01-01.
  - **What was read:** GnuPG's pages `gpgv` and *OpenPGP Key Management*, GitHub's page on managing environments, at https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments, and the action's README on its `master` branch. SHA-256, in that order: `4176bbdfe34edf55dc9e327639b1b00606fb74fba10747bf2e583780c76ba8e5`, `cf239679cd9d125106efc2e9c7ef1325758778ec7bc7044aee1ce6e12c232f59`, `5a579eae4a64545ec4b1db24f45120fa59ccf054c49841ae2af9840dbc7a03a9`, `c1eb6be3a2fd042e61f12b36a6e02d43a0f3e00cffbd4fb54a1c8b5dcf9decfe`. Printed: `gpgv` whole; of the second, the commands that make a key and add a user id to it; of the third, the lines with a branch or a tag in them; of the README, its headings, the lines that name the four inputs and a few around them, on other inputs too. The README does not give the action's license; the repository's front page, which shows the README, was searched for that one line.
  - **What was found:**
    - **`gpgv`** takes every key in its keyring as good, and checks neither expiry nor revocation. With `--keyring`, it looks at no other keyring. It gives 0 when all is well, 1 when a signature is bad, and other codes for other errors.
    - **`gpg --quick-gen-key`** with an algorithm and a usage makes the primary key alone, without questions; `never` leaves out the expiry. `--quick-add-uid` takes the new name as it is written, and `--quick-set-primary-uid` puts it first.
    - **An environment** is limited under *Selected branches and tags*, where each rule has a ref type, *Branch* or *Tag*, and a pattern of its own. One made by a workflow's first run has no rules.
    - **The action**, under the MIT license: `files` takes patterns, one on a line; `body_path` a file with the text; `fail_on_unmatched_files` is off unless set. With `prerelease: true` the prerelease is published first and its files attached after, and if that fails, a second run fails too while it is there.
    - **Left open:** the rules the `github-pages` environment starts with when it is made by turning Pages on.
  - **Where it went:** `dev/RELEASING.md` and `SOURCES.md`.
