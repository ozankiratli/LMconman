# The frontend

**Written 2026-10-13, against the tree at `a92021c`**, which Z committed as *"API work: backend mostly done"*. The backend has accounts, connections, chat with the context meter, files, images in messages, and speech; nothing of the frontend exists, and `/` on the server answers *Not Found*.

Z: *"OK. db rebuilt. Let's start working on the front end."*

## What the design already settled

The screens, their layout and what holds across them are in `the-interface.md`; the four themes, the brand and the depth in `the-palette.md`. From them, the points that decide how the frontend is built:

- **Plain HTML, CSS and JavaScript, with no build step**, one of the five defaults Z accepted (`product-brief.md`).
- **Replies are formatted from a subset of Markdown** (paragraphs, headings, lists, bold and italic, inline code, code blocks, tables) **by a short renderer of LMconman's own, rather than a library**, another accepted default. Everything from a server or a model is untrusted text: it reaches the page as text, never as markup, and the renderer escapes everything first.
- **The page loads nothing from outside the user's network**: no fonts or scripts from a CDN. The approved assets enter the repository: Tabler Icons, Source Serif Pro Bold Italic for the title, unmodified, and Font Awesome's Nextcloud mark, cropped by its frame.
- **Everything is reachable from the keyboard**, with a visible focus ring; the contrast is the palette's.
- **The theme follows the device** until the person picks one, and high contrast is picked in settings; the account keeps the choice.
- **Neumorphic depth**, Z's website's style; errors and refusals as red bands; confirmation dialogs of one form, with *Cancel* holding the focus.
- **Deferred to the polishing:** choosing several messages to export, and text sizes and spacing.

## The agent's proposal, for Z

**Four stages**, each reviewed before the next, as the backend's were:

1. **Groundwork and the way in:** the backend serves the interface at `/`; the themes as CSS, made from `dev/palette/derive.py` so that the palette has one source; the base styles, with the depth, the focus ring, the bands, the buttons and the cards; the approved assets; the page's shell, its address-based navigation and its client of the API; the theme followed or chosen; signing in, signing up with the password checklist, choosing one's own password at first sign-in, and signing out; and the chat's empty state, *"Add an LLM connection to start..."*. The checklist takes the password rules' thresholds from the backend, which adds them to `GET /api/auth/options`, so that the rules are written once.
2. **The chat:** the sidebar's conversations by day, with new, rename and delete; the model picker; the messages, formatted, with the reasoning collapsed, the model's name, copy, regenerate and the failed band with *Retry*; the composer, whose *Send* becomes *Stop* while a reply streams; the context meter; and the conversation's settings.
3. **Images and speech:** attaching images, their thumbnails, the microphone, and the *Transcribe* screen.
4. **Profile settings and administration:** the person's own account, and the admin's users, connections and models, with the button that refreshes every connection.

**Each screen is built for the phone's width as well**, the list opening as a drawer. Export and import, and Nextcloud's sign-in and linking, wait for their backend.

**How each stage is checked, without a library new to the project:**

- **The frontend's own logic**, above all the renderer's escaping, by unit tests run with Node's built-in test runner; Node is installed on Z's machine.
- **What it looks like**, by rendering it: the application served on 127.0.0.1:8644 with the scratch database and the made-up model servers, and the headless Chromium installed on Z's machine, with a profile of its own in the agent's scratchpad, driven through its DevTools protocol over a pipe, not a port, by a short script of the project's own, to take screenshots in the four themes, at a desktop's width and a phone's. Chromium is started and stopped by its process id, as every process the agent starts is.

**Asked of Z:**

1. **Tabler Icons whole, or only the icons the interface uses?** `CLAUDE.md` says an approved library is carried whole. The whole library is several thousand SVG files; the interface uses 36 of them, which R-010 and R-013 checked. Carrying only those, each file unmodified, with the license, would read *whole* as each file whole rather than every file.
2. **The two ways of checking the frontend above**, Node's test runner and headless Chromium driven by the project's own script: may the agent use them?

**The reads:** R-025, R-026 and R-027 in `dev/READING-LOG.md` fetch the three assets, for Z to clear: Tabler's icons at the commit the design was drawn with, Source Serif Pro's file from Adobe's releases, and Font Awesome's mark at the commit R-015 read.

## Added 2026-10-14, against `a92021c`: Z's answers, and stage 1 built

Z: *"Before I forget, when building the UI, let's have animations etc too. We want the experience to be smooth. You can see how I handled animations on my website. 1. We should only ship what we're using it will be lighter. 2. Yes to both. R-025-027 cleared."* So only the icons the interface uses are carried, which `CLAUDE.md` now says beside Tabler's approval, and Node's test runner and headless Chromium check the frontend. The three reads were done (`dev/READING-LOG.md`).

**Z's website.** The theme Z had put in `.tmp/` has no motion in it, and the agent went on building without saying so. Z, while it built: *"You need to check the whole project under Project/GitHub/[Z's website] for the animations. Again reading log does not apply to my own projects."* The agent listed the project's files by name and read Z's own: its reusable animations, preloader, general and landing styles, its script, and the attributes its pages give the scroll animations. It did not open the libraries the site carries, an animate-on-scroll library, particles.js, jQuery and two stylesheets, nor the minified bundles that hold them: they are other people's code, which the rule on it still covers. What Z's website does, and what LMconman takes, written in CSS of its own:

- **Hovers and presses** ease in and out over 0.2 s, as the website's links do.
- **What appears fades in and drops into place from 20 px above**, the website's fade-in-down, over 0.6 s, the duration its pages' scroll animations take, on the curve `cubic-bezier(0.42, 0, 0.58, 1)` its landing page's animations use.
- **The phone's menu slides**, as the website's does: LMconman's drawer slides in from the side on the same curve.
- **A loader of four hexagons going round a square**, as the website's preloader, in the brand's and the palette's colors, shown while the page starts.
- **A device that asks for less motion gets none**, which the website did not do; the agent added it.

**Built:** the backend serves the interface from `lmconman/web/` at `/`, after every API route, and every answer that sets none of its own carries a content security policy and two more headers (`lmconman/app.py`); `GET /api/auth/options` gives the password rules' thresholds, from `passwords.py`'s two constants; `dev/palette/derive.py --css` writes `lmconman/web/themes.css`; `lmconman/web/` holds the page, its styles and icons, its modules, and `vendor/`, the three assets, with `SHA256SUMS`; and `dev/render/shots.py` renders the screens.

**What the agent decided, for Z to keep or change:**

- **The page runs no inline script or style**, which its content security policy forbids, so that text that slipped through as markup still could not run. Text from anywhere is set as text: no module writes `innerHTML`.
- **The page reaches the API at `api/`, relative to itself**, and moves between its views by the address after the `#`, so that it works under whatever path a reverse proxy serves it at.
- **The theme** is the account's, applied once the page knows who is signed in, and kept by the browser, so that the next visit's sign-in card opens in it rather than flashing another theme first; a short script in the page's head applies it before anything is drawn.
- **Icons are drawn as CSS masks** of the files as carried, in the color of the text around them, so that no file is changed; Nextcloud's mark is white in the dark themes and Nextcloud's blue in the light ones, as its brand guide asks (R-014).
- **The checklist counts characters in JavaScript as the backend does in Python**, as far as the two languages' Unicode properties agree, with the backend's thresholds; a test runs both on ten passwords, Greek, accented and Turkish ones among them, and they agree. The backend still decides.
- **Sign-up lowercases the username as it is typed**, since the database takes lowercase alone; **choosing one's own password at first sign-in** greets the person by their display name.
- ***Sign in with Nextcloud* shows only when the backend has Nextcloud's sign-in on**, and leads to `auth/nextcloud`, which the backend serves once Nextcloud's sign-in is built.
- **The chat's frame** is in this stage only as far as the way in needs: the sidebar with the brand and the person, *Sign out*, the drawer on a phone, and the empty state in Z's words when there is no model; the composer is shown and disabled.

**How it was checked.**

- `node --test tests/web/`: 8 tests of the checklist and the addresses.
- `tests/backend/test_web.py`, 7 tests: the page and its files served by their types with the headers, the API not shadowed; `themes.css` exactly what `derive.py` writes; the vendored files as carried, by their hashes; every icon carried drawn and used; and the checklist against the backend.
- The options test gained the thresholds. A test in `test_app.py` that adds a route after the application is made had its route answered by the interface's files, mounted last; the test now puts its route first. All 127 backend tests, the schema's 272 checks, both install tests and ShellCheck pass.
- Five copies with a rule broken each fail the tests for it: `themes.css` edited by hand, a vendored icon changed, an icon carried and unused, digits counted as symbols in the checklist (which Node's test and the agreement test both catch), and the headers not set.
- **Rendered:** `dev/render/shots.py` took 44 screenshots, sign-in, a refused sign-in, sign-up with the checklist half met, the first password, the empty chat, and on a phone the drawer open, in the four themes at a desktop's width and a phone's, and the agent looked at each sheet of four. Every screen reads in every theme; a doubt about the main button's text in light HC, which looked dark at half size, was settled by the pixels: it is white, as the palette has it.
- **Driven:** `--flows` signed alex in and out, signed jamie up with the username typed in capitals, took sam through a first password to the chat, and checked that what appears takes 0.6 s, and none when the device asks for less motion; every step passed.

**Slips and corrections on the way, each found before handing over:**

- The fetch of R-025's icons first ran a loop over a variable that zsh does not split into words, a trap `platform-traps.md` already records; it fetched only the license, and was run again under bash.
- Finding no motion in the theme in `.tmp/`, the agent went on building without telling Z, who pointed it to the website's project.
- To see whether Chromium had left processes behind after a failed run, the agent counted them with `pgrep -f`, which `CLAUDE.md` rules out; it listed and stopped nothing. It counted two. One is the agent's own shell, whose command line holds the text of the command it runs, the pattern included; whether the other was a Chromium still exiting or another copy of the shell, the record does not settle. A listing by `ps` of the tool's profile path, 24 seconds later, found none. The checks now list that way, and the tool starts Chromium in a process group of its own and stops that group, which holds nothing else.
- The tools that write files turned `\u` escapes in two test files into the characters themselves, as they had before, and did it again in `platform-traps.md`, in the entry on that trap; the ASCII check found each. A script wrote them back as escapes, since the tools would write them as characters again. `CLAUDE.md` asks for such a change to be announced first; the agent named it only in the command's description.
- `psql -c` does not fill in `:'variable'`s, which broke the tool's setting of sam's theme; the statement now goes in as a script.
- **Corrected before handing over:** this section's first draft said that Z had been asked where the animations are, that the `pgrep -f` count matched the agent's own shell and not a Chromium, and that the escapes were written back by an announced replacement. The session record shows that Z wrote unasked, settles only the first half of the second, and shows no announcement; the passages above now say what it shows. A first check of the shell's part, by `ps`, filtered out the very shell it was looking for, since the shell's command line held the filter's own text; the shell's command line, read from `/proc`, settled it.

**Not checked:** a browser other than Chromium, a screen reader, the *Sign in with Nextcloud* button, which the scratch configuration has off, and a real phone. Z's server on 8642 shows this stage after a restart, which waits on Z's word.

## Added 2026-10-14, against `a92021c`: the loader, to be replaced

Z restarted the server on 8642 with Uvicorn's reload, after Claude Code's permission check had blocked the agent's attempt to stop it (`01-project-log.md`), and looked at the stage. Z: *"Everything looks great. Except the loader is too much copy paste from my website. Let's come up with a new idea."* Z asked for three, and the agent proposed:

1. **Round trip.** Two dots joined by a hairline, the brand's LM color on the left and its con color on the right. A spark crosses from the left dot to the right one and comes back in the right one's color, as a request and its reply, about 1.6 s a lap. Without motion: the two dots and the line.
2. **A line being written.** Three short rounded bars, like words, grow in one after another along a line, with a caret in the LM color ahead of them; then the line clears and starts again, about 2.4 s a line. Without motion: the line written, the caret still. In the chat, the same line could hold a reply's place until its first token arrives.
3. **Press.** A round button of the interface's own depth sinks in and rises again, about 2 s a breath, with a dot of the LM color at its center. The flat high-contrast themes have no depth, so there its border thickens and thins instead. Without motion: raised and still.

The agent recommended the second, as the one sign of waiting for a model across the interface, at the start and in the chat.

## Added 2026-10-14, against `a92021c`: the loaders chosen

Z asked to see the three moving, and the agent made a page of them in its scratchpad, in the four themes, with a view frame by frame and one with less motion. Z: *"Option 1 for the loader looks really good. Option 2 for reply's place looks great too. And don't discard Option 3 yet maybe we can use it for something else. Let's apply these."*

- **The round trip is the loader**, in `ui.js` and `app.css`, in place of the hexagons.
- **The line being written holds a reply's place** until its first word. The agent decided to build it with the chat, the second stage, where a reply first exists, since only what the interface uses is shipped.
- **The press is kept** for another use, not yet found.

**How it was checked.** A script in the agent's scratchpad, reusing `dev/render/shots.py`, served the application on 8644 with the scratch database and drew the real `loader()` in headless Chromium: eight copies paused across its 1.6 s cycle and one running, in the four themes, with motion and with less. With motion, the spark leaves the LM dot, the con dot swells as it arrives, and the spark comes back in the con color; with less, the eight are alike, the two dots and the line. `node --test tests/web/` (8) and `tests/backend/test_web.py` (7) pass. Not checked: a browser other than Chromium.

## Added 2026-10-14, against `c2d04f0`: stage 2, the chat, started

Z committed the first stage and the loader, and: *"Frontend stage 2."* The stage is the chat as `the-interface.md` draws it, with the line being written holding a reply's place. Its checklist, as the agent set it at the start:

1. Carry the icons the chat uses from R-025's fetch, each checked against its recorded hash.
2. Format replies with the agreed subset of Markdown, by a parser of LMconman's own whose output holds nothing but the subset's elements, with tests of what it must not let through.
3. Read the reply's events as they stream, with tests.
4. The chat: the conversations by day, with new, rename and delete behind a confirmation; the model picker; the context meter; the conversation's settings; the messages, with the reasoning collapsed, the model's name, copy, regenerate, the failed band with *Retry*, and editing the last message; and the composer, whose *Send* becomes *Stop*.
5. Render every new screen in the four themes at a desktop's and a phone's width, and go through sending, stopping, regenerating, retrying, editing, renaming and deleting by the page's own controls, against made-up model servers.
6. A pass over every comment the stage added.
7. The records: the log, this note, `planned.md`, `SOURCES.md` and the reading log.

## Added 2026-10-14, against `c2d04f0`: stage 2 built

**Built:** the chat in `lmconman/web/js/views/chat.js`, with the messages in `thread.js`, the model picker in `picker.js` and the conversation's settings in `settings.js`; the formatting of replies, the parser in `markdown.js` and the elements in `format.js`; the reading of a streamed reply's events in `events.js`, which `api.js`'s `stream()` uses; the day groups in `days.js` and the meter's words in `meter.js`; the dialogs' one form, copying, and the line being written in `ui.js`; `#/chat/ID` in `routes.js`; and in `app.js`, the chat following its own address without the page being drawn again. The eleven icons the chat uses were carried from R-025's fetch, each checked against its recorded hash; `SOURCES.md` names none by name, so it needed no change.

**What the agent decided, for Z to keep or change:**

- **A new conversation is made when its first message is sent**, so that opening *New chat* and leaving makes nothing; its model and settings wait in the page until then.
- **The picker lists the models known to chat, and those not known either way unless they are known to transcribe**, so that a model whose server says nothing about it can still be tried, and its failure shows in the band.
- **Opening another conversation while a reply streams stops that reply**, which is kept as stopped, with what had arrived.
- **A line break within a reply's paragraph is kept**, where Markdown would join the lines.
- **Links are formatted besides the agreed subset**, as the design's chat shows one; a link leads only to an http, https or mailto address and opens in a new tab, and any other keeps its text alone. **A pipe splits a table's cell even inside backticks**, unless escaped.
- **A reply's headings are h3 to h6**, below the page's own.
- **Enter sends, as designed, except on a device with a coarse pointer**, where Enter starts a new line and the Send button sends.
- **Copy uses the clipboard on a secure page, and a selected text area otherwise**, since a page served over plain HTTP on the local network has no clipboard API.
- **Edit is on the last message alone, and Regenerate on the last reply alone**, the accepted defaults; *Retry* on a failed reply regenerates it. A message left with no reply, as when Stop is pressed before the first word, shows a band with *Retry*, and the composer waits until it is answered or edited.
- **The meter** is counted again 0.4 s after typing stops, and is hidden for a new conversation, which has nothing stored to count against.
- **A model's name is shown as its server gives it**, a file path included.
- **Not built yet:** a reply's export, which waits for the backend's export, and the picker's line saying speech models are under *Transcribe*, which waits for the third stage.

**How it was checked.**

- `node --test tests/web/`: 28 tests, 20 of them new: the formatting (10), with what must not get through; a stream's events cut at every size from 1 to 40 characters (3); the day groups (2); the meter's words (4); and a conversation's address (1).
- Eight copies of the frontend, each with one rule broken, each fail the Node tests: links to any address; emphasis opened before a space, or closed after one; an `_` opened inside a word; a stream's pieces not joined; the estimate's mark; yesterday; and a conversation's address taking more than digits.
- `dev/render/shots.py` serves the application with made-up model servers of its own besides the tests', so that no request leaves its process, and rendered 128 screens: the conversation, its reasoning unfolded, its last message being edited, the list as a drawer on a phone, the picker open, the settings, deleting, a failed reply, a new conversation, a reply waiting for its first word, and one halfway, in the four themes at a desktop's width and a phone's. The agent looked at each sheet of four.
- `--flows` goes through 16 steps, the six of the first stage and ten of the chat, each checked against what the backend stored: sending with Enter, Regenerate, Edit, the meter, Stop, a failed reply's *Retry* with another model, the settings, a reply of markup and a script's address, Rename, and Delete with *Cancel* holding the focus.
- A copy of the interface whose formatter writes markup fails the flows at the step for markup: the reply held an `img` and a `script` element. The page's title did not change, since the content security policy kept even that copy from running anything.
- All 127 backend tests pass, the agreement test now covering the eleven icons. The schema's and the install tests were not run: nothing in this stage touches them.

**Found by rendering, and fixed:**

- A conversation opened at its top: it was scrolled to its end before it was on the page. It is now scrolled once it is drawn.
- Long titles in the list ran past the sidebar and hid their buttons: the list's grid column grew to the longest title. The column can now shrink, and a title ends in an ellipsis.
- The failed band's icon took half its width: a rule meant for the band's text matched the icon too, which is also a span. The text has a class of its own now, and so has the edit bar's, which had the same rule.

**Slips and corrections on the way:**

- The file tools turned one of the tests' escapes, `\u202e`, into its character, as `platform-traps.md` warns; the ASCII check found it, and a script announced first wrote it back. The same happened once more in this bullet, the character being a right-to-left override, which can turn the rest of a line around; it was found and written back the same way.
- The table test first expected a pipe inside backticks to stay in its cell; the parser splits there, and the test was rewritten to say so.
- The emphasis tests could not first tell whether each side's check mattered, since either check alone kept their inputs as text; four inputs that depend on one check each were added before the broken copies were run.
- The first run of the broken copies counted only added lines, so the copy that deletes one showed no change while its test failed; the count now takes both.
- Two scripts of the flows declared the same constant in the page's global scope, which stopped the first run at the settings step; they are now in blocks.
- A search of the notes for the names of Z's other projects first printed the status of the command after its pipe rather than the search's, the trap `platform-traps.md` records; run again with the search's own status, it found none.

**Not checked:** a browser other than Chromium, a real phone, a screen reader; Copy, which was rendered and never pressed; the picker's keys; the meter at its high and over levels; reasoning arriving live; and Z's server on 8642, which serves the new files as they are, without a restart.

## Added 2026-10-14, against `9a7d811`: stage 3, images and speech, started

Z looked at the chat on 8642, with the configuration for the bare port, and in a demo the agent served on 8644 at Z's word, then: *"You can stop the demo. Committed. Stage 3 next."* The stage is images and speech as `the-interface.md` and `the-backend.md` draw them. Its checklist, as the agent set it at the start:

1. Carry the icons the stage uses from R-025's fetch, each checked against its recorded hash.
2. Images in messages: the image button, while the model is not known not to read images; images chosen, anything but PNG, JPEG and GIF converted in the browser, uploaded, and shown as chips that can be removed; sent with the message, an image alone included; and thumbnails in the person's messages.
3. The microphone, while a model known to transcribe exists: a recording transcribed into the composer as a dictation, keeping nothing; unavailable, with its reason, on a page that is not secure.
4. The *Transcribe* screen at `#/transcribe`, from the sidebar's foot: an audio file chosen or dropped, the speech model and the language; the transcript, with *Copy*, *Download* and *Start a chat*. The picker's line saying speech models are under *Transcribe*.
5. Render the new screens in the four themes at both widths, and go through attaching, removing, sending, dictating with Chromium's made-up microphone, transcribing and starting a chat, by the page's own controls, against made-up servers.
6. A pass over every comment the stage added.
7. The records: the log, this note, `planned.md` and `SOURCES.md`.

**What a check knows of speech:** an OpenAI-compatible server says nothing of whether a model chats or transcribes, and only Ollama's models are known not to transcribe (`the-backend.md`). So until the admin marks a model as transcribing, which the fourth stage's screens do, no model is known to, and the microphone does not show.

## Added 2026-10-14, against `9a7d811`: stage 3 built

**Built:** the images attached to a message in `lmconman/web/js/views/attachments.js`; the microphone in `views/microphone.js`; the *Transcribe* screen in `views/transcribe.js`; what the chat knows of images and sound in `media.js`; in `chat.js`, the composer's image button and microphone, the attachments sent with a message, *Transcribe* at the sidebar's foot and its screen at `#/transcribe`; thumbnails in `thread.js`; the picker's line about speech models; a raw upload in `api.js`; and the refusals' words. The six icons the stage uses were carried from R-025's fetch, each checked against its recorded hash.

**What the agent decided, for Z to keep or change:**

- **The image button shows while the model is not known not to read images**, as the backend sends images to a model whose reading is unknown.
- **An image that is not PNG, JPEG or GIF is converted to PNG in the browser**, at its own size; one the browser cannot open is refused, in words.
- **An image uploaded for a message and removed, or left in a draft that is dropped**, by opening another conversation or *Transcribe*, starting an edit, or signing out, **is deleted from one's files**; an earlier message's images, attached again to edit it, are never deleted.
- **An image may be sent alone**, as the backend allows.
- **A message the backend refuses before adding it goes back into the composer**, its images still attached.
- **Sending waits for a switch of model still being stored.** The flows found the race: a model picked and Enter pressed at once could send to the model before.
- **The microphone shows only while a model is known to transcribe**, as the design has it; for an OpenAI-compatible server, that waits for the admin to mark one. A dictation uses the model last chosen on *Transcribe* while it is still listed, or else the first known to transcribe, and the language last chosen there, both kept in the browser.
- **On a page that is not secure, the microphone looks disabled and, pressed, says why**, rather than being disabled, so that its reason can be read.
- **While it records, the microphone is the press**, the third loader Z kept for another use, at the agent's proposal.
- ***Transcribe* lists the models known to transcribe, then, under a heading of their own, those not known either way**, since an OpenAI-compatible server does not say. Its link is always at the sidebar's foot; with no model to transcribe with, the screen says so.
- ***Start a chat* opens a new conversation with the transcript in its composer**, to be sent as it is or added to.
- **Images are attached by the button alone**, as designed; dropping or pasting them into the composer is not built.

**How it was checked.**

- `node --test tests/web/`: 34 tests, 6 of them new: what the chat knows of images and sound (5), and the address of *Transcribe* (1).
- Four copies of the stage's helpers, each with one rule broken, fail the Node tests: images sent only to a model known to read them; models known not to transcribe listed as unknown; the last recording format taken; and a *Transcribe* address with more after it.
- `dev/render/shots.py` now gives Chromium its made-up microphone, chooses files as a person chooses them, and can make a page say it is not secure. It rendered 168 screens; the new ones are a message with an image, two images being attached, the microphone recording, and *Transcribe* before and after, each in the four themes at both widths. The agent looked at each sheet of four.
- `--flows` goes through 22 steps, 6 of them new, each checked against what the backend stored: two images attached, one removed and its file deleted, the other sent and shown; an image refused for a model that reads none and kept in the composer, then sent alone; a dictation written into the composer and kept nowhere; the microphone saying why on a page that is not secure; a transcription kept with its audio, downloaded, and used to start a chat; and a failed transcription, which says why and keeps nothing.
- Three copies of the stage's views, each with one rule broken, fail the flows at the step for it: a removed image's file kept; the images dropped before the backend took the message; and the microphone recording on a page that is not secure.
- All 127 backend tests pass, the agreement test now covering the six icons.

**Found by rendering, and fixed:** *Transcribe*'s speech model sat lower than its language, the row's grid stretching the shorter cell; and on a phone, a long model name in the composer's placeholder broke onto a second line, cut off. The placeholder now keeps to one line, cut where it meets the field's edge; a rule meant to end it with an ellipsis did nothing in Chromium, and was taken out.

**Slips and corrections on the way:**

- The test of the recording format could not tell the first format from the last, since no case had more than one; the broken copy that takes the last passed it. Two cases with several formats were added, and the copy now fails.
- A line that did nothing was left in the flows while writing them, and taken out before they ran.
- The tool's page first said it was secure whatever it was told: a script added for new documents runs only once the page's domain is enabled in the DevTools protocol, which a test in the agent's scratchpad showed.

**Not checked:** a browser other than Chromium, Safari above all, whose recordings are MP4; a real microphone, phone or speech server; an image the browser must convert, since only PNGs were chosen; and the upload of a large image.

## Added 2026-10-14, against `5b5210e`: stage 4, profile and administration, started

Z committed images and speech, changed the error red (`the-palette.md`), and: *"Stage 4."* The stage is profile settings and the admin's screens, as `the-interface.md` draws them. Its checklist, as the agent set it at the start:

1. Carry the icons the stage uses from R-025's fetch, each checked against its recorded hash.
2. Profile settings, opened from one's own name at the sidebar's foot: the account, with its username, display name, role and ways in; the password, with the checklist; the theme; signing out here and everywhere else; giving up admin; and deleting one's own account behind its confirmation.
3. Administration, for an admin, in two tabs. *Users*: the sign-up switch, creating an account with a first password, and the accounts with their role, ways in and status, made admin, reset, deactivated and deleted. *Connections*: the connections with their last check, *Refresh* for every one, a connection's editor with *Check* and *Save*, removing one behind its confirmation, and its models, with what each can do and its window, as the server reported them or as the admin sets them.
4. What the backend does not have yet is left out, and said so in this note: linking Nextcloud, and exporting and importing chats.
5. Render every new screen in the four themes at both widths, and go through each action by the page's own controls, against made-up servers.
6. A pass over every comment the stage added.
7. The records: the log, this note, `planned.md`, `the-interface.md` where the design is followed differently, and `SOURCES.md`.

## Added 2026-10-14, against `5b5210e`: stage 4 built

**Built:** profile settings in `lmconman/web/js/views/profile.js`; administration in `views/admin.js`, with its *Connections* tab in `views/connections.js`, whose *Refresh all* checks every connection at once, as Z decided on 2026-10-12 (`the-interface.md`); how these screens put things in words in `describe.js`; in `chat.js`, the screens at `#/profile`, `#/admin`, `#/admin/users` and `#/admin/connections` beside the list, and the sidebar's foot with *Administration* for an admin and one's own name opening profile settings; `panelOf` in `routes.js`, which names every screen beside the list; a switch, a settings section and a line saying what an action did in `ui.js`; drawing the view again in `app.js`; and the refusals' words. The four icons the stage uses were carried from R-025's fetch, each checked against its recorded hash. `SOURCES.md` needed no change, as it names no icon.

Z, while it was built: *"We also need a light dark theme button at the top."* So the stage also has a light and dark button in the top bar, with the button's theme in `theme.js` and the sun and moon icons carried as the others were. After the first renders, Z: *"align the theme button to right and display the Text "Administration" etc centered."*, and then: *"Only the phone screens were a problem I think"*. On a phone, the top bar of *Transcribe*, profile settings and administration now has the menu button at its left, the title in its middle and the light and dark button at its right edge; at a desktop's width it is as it was, the title at the left and the button at the right.

**What the agent decided, for Z to keep or change:**

- **The light and dark button** is a sun in a dark theme and a moon in a light one: in the chat's top bar beside the conversation settings, and at the right of the other screens' top bars. It switches the account's theme between dark and light and keeps high contrast; following the device, it gives the theme the device is not showing, and the account then keeps that theme instead of following the device.
- **Profile settings** has a display name beside the username, which the backend allows and the design did not draw, and an *Administrator* section, for an admin, holding *Give up admin*, which the design had no place for. Linking Nextcloud, and exporting and importing chats, are left out until the backend has them.
- **A username is lowercased as it is typed**, in profile settings and when the admin creates an account, as on the sign-up screen.
- **Changing the password says the other sessions are signed out**, as the backend does.
- **Make admin asks first**, in a dialog of the confirmations' form saying what the role does and that only they can give it up; it is offered for an active member. The design's *edit* is not built: the backend has no route for an admin to change another account.
- **One's own row in the accounts list links to profile settings** in place of actions; another admin's row offers only *Reset password*, as the database refuses deactivating or deleting an admin account.
- **A connection's *Check* tries the editor's values and records nothing; *Save* saves them and checks the connection**, so that its models are listed at once.
- **A key typed replaces the saved one, and a box removes it.** The key is never shown.
- **What each model can do is a choice of three:** what the server reported (*Yes, reported*, *No, reported* or *Not reported*), *Yes* or *No*. The window is a number, its placeholder the window reported. Each change is saved as it is made, each after the one before it, as the backend takes all four values at once.
- **Leaving administration after a change that may change the models draws the chat again**, so that the picker lists the models as they now are.
- **Administration, opened by one who is not an admin, is profile settings**, the address changed to match.

**How it was checked.**

- `node --test tests/web/`: 40 tests, 6 of them new: the light and dark button's theme (2), and how these screens put things in words (4). The test of *Transcribe*'s address became one of every screen beside the list.
- Eight copies of the stage's helpers, each with one rule broken, fail the Node tests, each at the test for its rule: high contrast dropped by the button; the device's setting ignored; a tab after a screen other than administration; *models* for one model; a deactivated account shown as having to change its password; the change left out of a model's settings; the server's yes and no swapped; and a model left to its server shown as set to *No*.
- `dev/render/shots.py` renders 248 screens; the new ones are profile settings at its top and at its end, deleting one's account, giving up admin as the only admin, the users at their top and at the accounts, resetting a password, the connections, a connection's models, and removing a connection, each in the four themes at both widths. The agent looked at each sheet of four.
- `--flows` goes through 37 steps, 15 of them new, each checked against what the backend stored: the light and dark button; the display name and the username; the theme chosen in profile settings; a wrong current password refused and the password changed, ending the other sessions; *Sign out everywhere else*; giving up admin as the only admin refused; the sign-up switch, and two accounts created; a weak reset refused and a strong one set, and *Make admin*; an account deactivated, reactivated and deleted; *Check* unreachable and then found, and *Save*; two changes to a model at once, and the picker after leaving administration; *Refresh all*, and a connection removed; a key the server refuses, the key saved and removed; giving up admin with another admin, after which administration opens profile settings; and deleting one's own account.
- Seven copies of the stage's views, each with one rule broken, fail the flows at the step for it: a model's changes not waiting for each other; the chat not drawn again after administration; administration shown to one who is not an admin; giving up admin as the only admin not refused; *Delete my account* enabled before the username is typed; the theme chosen in profile settings not stored; and a key never removed.
- All 127 backend tests pass, the agreement test now covering the six icons.

**Found by rendering, and fixed:**

- The connection editor's two timeouts were uneven, the rule for an even row overridden by the general one, which came later in the file with the same weight.
- A model's choices were clipped at a desktop's width, *As the server says: not known* cut to *As the serve*, and squeezed to nothing on a phone. The choices now read *Yes, reported*, *No, reported* and *Not reported*, and keep their width; on a phone the table scrolls sideways.
- The accounts list sized its columns row by row, so the role chips did not line up and *Must change password* broke onto a second line. The rows now share the list's columns.
- In one theme of four, a shot was taken a frame before its scroll was drawn; the tool now waits two frames after a scroll.

**Found by reading, and fixed before anything ran:** two changes to a model made in quick succession could each be built from the model as it was before either, the second undoing the first. Changes now wait for each other. The flow first made its two changes in two round trips, which could never show the race; it now makes them at once, and the copy without the wait fails it.

**Found while checking, and not explained:** of the twelve runs of the flows during this stage, the copies with a rule broken included, one failed at the second stage's *Stop*: the page said the reply stopped, and the conversation as stored did not hold the stopped reply. The page reads the conversation again up to eight times, 250 ms apart, before saying so, so the backend took longer than that to store it, or did not store it. The next run passed. Repeated 70 times, 40 in new conversations and 30 in one whose model was switched before each, as the flow does, every stopped reply was stored within 24 to 602 ms and shown. Nothing was changed for it. The script that repeats it is in the agent's scratchpad.

**Slips and corrections on the way:**

- The flows as first written, before they ran, shared one session between the page and the checks, so the steps that end the other sessions would have ended the checks' own; took the theme before the button was pressed to be dark; reloaded the page where the step was to show the chat drawn again without one; and named a constant that did not exist. Each was fixed before the first run.
- Reading the users tab again after an action wiped the line saying what the action did; only the accounts list is read again now.

**Not checked:** a browser other than Chromium; an account signed in through Nextcloud, whose ways in the screens draw; a real model server's models, or more models than the made-up servers list; and scrolling the models table sideways by touch.

**Raised again, plainly:** the agent proposed on 2026-10-11 a line under the field of *Delete my account* saying what enables the button, such as *Type alex to enable*, so that the button's state does not rest on its look alone, which in dark HC is nearly that of an enabled button. It is not built.

## Added 2026-10-14, against `5b5210e`: the delete dialog's line and button, and the *Stop* failure deferred

Z: *"Type alex to enable is a good idea. How about "delete profile" gray when disabled and red when enabled. Let's defer the failure to end of development? It doesn't look like it will affect the other parts."*

**Built:** the field of the dialog that deletes one's own account has the line *Type alex to enable.* under it, with the account's own username, tied to the field as its description. A destructive button while disabled now takes a gray of its own, `--disabled-danger-fill` with `--disabled-danger-text`, and is red once enabled. Only this dialog has a destructive button that can be disabled. In the standard themes the gray is the disabled control's, which was gray already; in high contrast it is new, and its values are in `the-palette.md`.

**How it was checked:** the web tests, among them the one that holds `themes.css` to what the palette script writes, pass. `dev/render/shots.py` renders the dialog before and after the username is typed, now 256 screens; the agent looked at both in the four themes at both widths: the line under the field, the button gray in each theme, red once the name is typed. `--flows` checks that the field's description is the line with the account's username, and goes through all 37 steps; a copy of the view without the line fails at that step.

**Deferred by Z to the end of development:** the failure at *Stop* recorded above, not reproduced and not explained.

## Added 2026-10-14, against `79e11a0`: Nextcloud sign-in's screens

The page that finishes signing in through Nextcloud, at `#/nextcloud`, and the *Nextcloud* section of profile settings were built with Nextcloud sign-in, and are recorded with it in `the-backend.md`, 2026-10-14.

## Added 2026-10-15, against `8fa87e6`: the *Stop* failure

The failure at *Stop* recorded above was the backend's: a reply stopped while the response was handing over one of its pieces was stored only when the garbage collector closed it. It is explained, and fixed in the backend, in `the-backend.md`, 2026-10-15. The page's own reading of the conversation after *Stop* was not changed.

## Added 2026-10-16, against `c2423d5`: the logo goes home

Z: *"can we add a link to the logo at the top right that takes the user to home screen (From a UI experience stand point it just feels logical)."* The only logo in the chat's frame is at the top of the sidebar, on the left, so the agent read *"top right"* as that one and asked Z about it. Home is `#/chat`, a new chat, where *New chat* goes too. The logo is now a link there, with the title *Home*, and closes the drawer on a phone as the sidebar's other links do; it keeps the logo's look, with no underline on hover, and its area is the logo's width. A flow step opens the drawer from *Transcribe*, presses the logo, and checks that a new chat shows and the drawer is closed; a copy with the logo as plain text fails it. The flows' 50 steps pass.

Z, asked: *"Top right is correct right now."*

## Added 2026-10-17, against `82ff1bb`: servers of one's own, and profile settings in tabs

Z, after reviewing the database and backend stage (`the-backend.md`, 2026-10-17): *"OK. I reviewed the work. We can move on to developing the UI."*

**What was built.**

- **The connections view takes a scope**, `admin` or `own`, and with it the paths of its list, defaults, adding, trying and checking all; the paths of one connection or model are the same for both. One's own sit under a card, *Your model servers*, with a line on what they are. While adding is closed, *Add a connection* is left out, the card says so, and no empty editor is opened; with none and adding closed, the view is nothing, and the tab says adding is turned off. Removing one's own says its models leave one's list, not everyone's.
- **The picker groups models by connection**, not by its name, so that a household *pi* and one's own *pi* stay apart; one's own come after the household's, as `models()` orders them. The label is `connectionLabel`, in `describe.js`, used by the picker's groups, its button and *Transcribe*'s list. It first read *pi, yours*; Z: *"Instead of yours it should maybe say [Personal]"*, and it reads *pi [Personal]*.
- **Administration's Connections tab** has, under the household's connections, *Members' own servers*: the switch, *Members can add their own model servers*, and a table of every account's servers, member, server, address and models, with *Remove*, which asks first.
- **Profile settings are in two tabs.** The section of one's servers was first placed in the page's column of 640 pixels, its list, editor and models stacked. Z then asked, while the agent worked: *"Can you render the tabs of profile settings?"* The agent took it for a request to look at the page, said profile settings had no tabs, and rendered it, which showed the models table cut off at the column's edge, its *On*, *Find out* and *Remove* behind a sideways scroll. Z: *"They look good but I don't see the buttons to switch them on these."* The agent read *"switch them"* as the models' *On* and tried to let the section run wider than the column, which instead stretched every card of the page past its right edge, and reverted it. Z: *"The same design with the admin page would be nice"*, and the agent read the three together as tabs, as administration has. *Account* holds what profile settings held, at `#/profile` and `#/profile/account`; *Model servers*, at `#/profile/servers`, holds one's servers laid out as administration's Connections tab, the list beside the editor and the models table at full width. Both tabs are at administration's width, 1100 pixels, as its two are. `panelOf` gives a profile tab as it gives an admin one; leaving profile settings after a change to one's servers draws the chat again, as leaving administration does.
- **The manual's** *Connections* has *Servers of one's own*: where they are added, who sees and uses them, how names are kept apart, the admin's list and removal, and the switch, with the fact that while it is on anyone signed in can have LMconman's machine send requests to an address they type.

**How it was checked.** Node's tests, 46, cover the label and the profile tabs' addresses. Two flow steps, 53 in all: jamie opens the *Model servers* tab, adds a server named *pi*, as a household one is, sees its models, and finds them in the picker's last group, *pi [Personal]*, apart from the household's *pi*; then alex sees it among members' servers, turns adding off, jamie's tab then saying so without *Add*, turns it on again, and removes it after asking. The screens, 312, add *profile-servers* and *admin-members* in every theme and at both widths; alex's own server shows in the picker's screens. Copies that fail: the picker grouping by name, which merged the two *pi* groups; adding never shown closed; profile settings without tabs; and the mark left off. The flows' server was renamed from *attic* to *pi* so that the first of these could show.

**Not checked:** profile settings in tabs against any browser but the machine's headless Chromium.

## Added later on 2026-10-17, against `82ff1bb`: a session gone under an open page, and *null* in the sidebar

Z: *"Your model servers -> Personal model servers. Other than that good so far. One bug I found, when a page is open and the db is rebuilt and reseeded the user should be automatically sent to login screen, but it does not."* The card reads *Personal model servers*.

**The session, measured first.** A scratch script served the interface on 8644 with the render script's own server and browser, signed alex in, opened a screen, rebuilt and seeded the scratch database under it, and then used the page, one way at a time, each from a fresh sign-in:

| Use after the rebuild | Before | After |
| --- | --- | --- |
| left alone for 5 s | stayed | stayed |
| the page seen again, a focus event | (not tried) | signing in |
| a conversation opened | signing in | signing in |
| a conversation renamed | signing in | signing in |
| another model chosen for a new chat | stayed | stayed |
| a message sent | signing in | signing in |
| profile settings' name changed and saved | (not tried) | signing in |
| the theme chosen | stayed, *"You were signed out. Sign in again."* | signing in |
| a tab of administration opened | signing in | signing in |
| *Transcribe* opened | stayed | stayed |

Only sending and opening a screen went to signing in before: each other use showed the refusal in its own place, or nothing. Every refusal of a lost session is `session_invalid`; `api.js` now makes every refusal in one place, and on that key calls what the page set with `onSessionLost`, which, while someone is signed in, forgets them and goes to `#/sign-in`. The two places that went there themselves now leave it to that. When the page is seen again, on focus or on becoming visible, it asks the backend who is signed in, so that a session ended meanwhile sends it to signing in. What stays is what asks the backend nothing: a page left alone, choosing a model for a chat not started, and opening *Transcribe*. The agent did not add a check on a timer, and told Z why: every check marks the session as used, so a timer would keep an open page's session from ever ending for idleness.

**null in the sidebar.** Z: *"One more thing in a non admin account there between transcribe and profile buttons it displays "null". It should not display anything at all."* The sidebar's foot was drawn with the browser's `replaceChildren`, given `null` for *Administration* when the account is not an admin, which the browser draws as the text *null*; `h` skips a null, `replaceChildren` does not. A scan of every `replaceChildren`, `append` and `prepend` given an argument that can be null found one more: Nextcloud's refusal that cannot be tried again drew *null* before *Back to signing in*. `dom.js` has `replace`, which replaces an element's children as `h` adds them, and both use it.

**How it was checked.** Node's tests, 48: `api.test.mjs`, with a made-up `fetch`, finds the page told of a lost session from `api`, `upload` and `stream`, and not of a wrong password, a refusal for not being an admin, an answer, or no answer. A flow step, 54 in all: jamie's session ended by another sign-in's *Sign out everywhere else* while profile settings are open, and a focus event sends the page to signing in; signed in again and ended again, choosing a theme does. Two flow checks: a member's sidebar holds *Transcribe* and their name and nothing between, and Nextcloud's refusal holds no *null*. Copies that fail: the page never told, in Node's tests; no check when the page is seen again, at the new step; and each *null* drawn again, at its check, the second showing *"...an account.nullBack to signing in"*.

**Left unexplained.** Run through the agent's scratch runner, which applies one change to a copy and runs the flows from Python's `subprocess`, the flows failed at the microphone's dictation five times since the session change, with and without the runner's narrowed environment; run directly in a shell, the same copies passed that step every time, three runs, and the copies with one change failed where their change was. The flows' failures at the microphone, unexplained since 2026-10-15, are still open.

**Not checked:** the screens were not rendered again after the card's name changed; the flows read it.

## Added later on 2026-10-17, against `e8ca67d`: export and import, the interface

After the database and the backend (`the-backend.md`, the same day), Z: *"Let's move on with the interface."*

**What was settled before** (`the-interface.md`, 2026-10-11): under a reply, copy, regenerate and export; in profile settings, *Your chats*, exporting everything as JSON or as Markdown, and importing JSON; and choosing several messages to export, left for the polishing. Z's four answers for the backend hold here too: every version in the JSON with its images, the path shown in the Markdown, the times kept, and the file downloaded at once.

**What the agent decided.** *Export* in a conversation's row as well, between *Rename* and *Delete*, for the whole conversation, which the design named without giving it a place. One dialog serves a conversation and a reply: it asks for the format, JSON chosen first, each with a line saying what it holds, and has *Download*, so that its foot keeps *Cancel* and one action as every dialog does. The page fetches the file and hands it to the browser to save under the name the backend gives, so that a refusal is said in the dialog or the section instead of arriving as a file. *Your chats* is on the Account tab after *Theme*, where the design had it, with *Export as JSON*, *Export as Markdown* and *Import*; after an import the list is drawn again, and a line says how many came in. An import's refusals have words of their own: a rule of the database the file broke reads as a file that is not LMconman's, an image in it that is none says so, and a refusal not about the file keeps its words. A person's own message has no *Export*: the backend exports one alone, and the interface does not offer it.

**The list's titles are shorter.** The third button takes about 32 px from every title in the list, so that *Recipe for lentil soup* reads *Recipe for lenti...* at a desktop's width. The buttons keep their room while hidden, which on a desktop is until the row is pointed at. Measured by comparing `chat-thread-dark-desktop.png` from this render with the one rendered for servers of one's own, the same morning.

**The page itself scrolled.** The renders showed profile settings shifted up, with a gap under them. Measured with a probe in the agent's scratchpad, on the render script's server: the page itself, not its settings pane, scrolled by 708 px on the Account tab, and by 568 px on administration's Connections tab, which had shown it in `admin-members` since the members' servers were added and gone unnoticed; with the hidden inputs removed, by 0 on both. The file input of *Your chats* and the switch's input of *Members' own servers* are absolutely positioned with no positioned ancestor, and so are placed against the window, below its bottom, which makes the page longer than the window. With the settings pane positioned, both scroll by 0. A first try at the fix, a style added to the page as a `<style>` element, left the pane `static`; set on the element itself, it applied. A flow step now checks the Account tab.

**Copies of the secrets, found in the scratchpad.** The copy of the working tree in the agent's scratchpad, where changed copies of the code are run, held copies of `config/.env` and `config/config.yml`: every sync of the tree into it since 2026-10-15 17:09 left out `.git`, `.venv` and `.tmp`, and not `config/`. The copies were never opened, and every run in the copy was given the scratch configuration. `cmp` found them the same as the originals, printing neither, and they were deleted; the sync now leaves out `config/`.

**How it was checked.** Node's tests, 51, 3 new: a download under the name its answer gives, else the one asked for, and a refused download telling the page its session is gone, in `api.test.mjs`; an import's refusals in their words, in `messages.test.mjs`. Flows, 58, 4 new: *Export* in the list downloads `greetings.json`, holding the backend's own export of the conversation, a stopped and a failed reply among its versions, and `greetings.md`, the path shown, with the stopped reply and without the failed one; *Export* under the last reply downloads it with the message it answers; the conversation, deleted, comes back from its JSON in profile settings with every message, its fields and its tree the same, and is listed, and the page itself does not scroll; the Markdown file is refused in the import's words and adds nothing; and *Export as JSON* downloads every conversation. Screens, 328, 16 new: the dialog and *Your chats* in the four themes at both widths. Looked at: the dialog dark at a desktop's width and light at a phone's, *Your chats* light at a desktop's width and dark with high contrast at a phone's, the list, and administration's connections and members' servers after the fix. Copies that fail: the name from the answer ignored, a refused download not telling the page, an import's refusals in their usual words, and no words for an image that is none, in Node's tests; the format chosen ignored, a reply exported as its whole conversation, the list not drawn again after an import, and the pane not positioned, each at its flow step.

**Not checked:** an import over the upload limit through the page, which the backend's tests refuse; browsers other than Chromium; and an export of many conversations with images, which the page holds whole before it is saved.

## Added later on 2026-10-17, against `e8ca67d`: the list's buttons on pointing, *Transcribe* under *New chat*, and the microphone's failures

Z, after the export's interface: *"This looks fine and gives me some ideas: Let's hide those three buttons until someone hovers on the button. Can we also move Transcribe button below New chat button?"*

**What was built.** The list's three buttons lie over the end of their row, on a fade from the row's color, hidden until the row is pointed at or holds the focus, the open conversation's too; a title has its row's whole width, and its end is covered only while the buttons show. On a touch screen, which points at nothing, the open conversation's buttons show and no other's: the agent's decision, as Z's words name only pointing. *Transcribe* is a link under *New chat*, marked while its screen is shown; the foot holds *Administration*, for an admin, and one's own name. The links' class, `foot-link`, is now `side-link`.

**The render script given a mouse.** Measured with a probe in the agent's scratchpad: headless Chromium reports no hover, `(hover: none)` matching, so every desktop screen so far was drawn as a touch screen's, the list's buttons on every row; emulating the media feature through the DevTools protocol changed nothing. Launched with Blink settings for a mouse, it reports hover, and a mouse moved over a row shows that row's buttons; with touch emulated at a phone's size, it reports no hover again. The script now launches Chromium so; `Page.size` turns touch emulation on at a phone's size and off otherwise, and `Page.point` moves the mouse. A screen of a row pointed at is drawn at a desktop's width.

**The microphone's failures explained.** The first two runs of the flows with these changes failed at the microphone, both in an output folder used before. Tested before anything was edited: the microphone step alone, with and without the mouse setting and the touch call, passed 8 times of 8; the flows through the chat's, each in a fresh folder, passed it with the setting and without; in the folder used before, they failed it again, the band saying the made-up server crashed. The dictation goes to the speech model *Transcribe* last remembered, kept in the browser's storage as `lmconman.speech`, and the flows' last *Transcribe* step chooses `broken-model`, whose made-up server answers HTTP 500. The browser's profile is in the output folder, so a run in a folder used before starts with the run before's remembered id; the scratch database is rebuilt for each run and its connections checked at once, so the id can name another model from run to run. In the failing run it was 4, `broken-model`. The scratch runner ran its flows in one folder every time, which may account for the failures seen through it since 2026-10-15 (above, the session gone under an open page); that is not tested. Not fixed: the flows' failures are the third item in Z's order (`planned.md`). The username step's failure is not explained.

**How it was checked.** Flows, 59, 1 new, in a fresh folder: with the mouse at the window's corner, no row's buttons show, the open one's included, and every title is its row's width; pointed at, a row's show and no other's; at a phone's size, touched, the open row's show and no other's; and *Transcribe*, the link after *New chat*, opens its screen marked, and is no longer marked after *New chat*. The flow check that a member's foot holds nothing between its links now reads their name alone. Screens, 332, 4 new, the row pointed at in the four themes at a desktop's width. Looked at: the row pointed at, dark and light with high contrast; the list at rest, light; the phone's list, dark; and *Transcribe* marked, dark. Copies that fail, each at the new step, each run in a fresh folder and passing the microphone's: a row pointed at showing nothing, no buttons on a touch screen, the buttons taking the title's room, the open row's buttons always shown, and *Transcribe* never marked.

**Not checked:** a real mouse, a real touch screen, and a device with both.

## Added later on 2026-10-17, against `e176450`: replies that go on when the page leaves them

Z's report, and the three answers that shape the page, are in `the-backend.md`, under today's entry of the same name: coming back shows the reply as it arrives, the list marks a conversation with a reply on its way, and a conversation takes one reply at a time.

**What was built.** Leaving a reply, by opening another conversation, a new chat or a screen beside the list, now only stops the page following it; the backend goes on writing it. *Stop* asks the backend to stop the reply, and is disabled until it answers; the stream then ends with `done` stopped, by which time the reply is stored, so the conversation is read once after a reply, where it had been read up to eight times, a quarter second apart, waiting for a stopped reply to be stored. Opening a conversation whose reply is being written follows it, from its first event, showing the path up to the message it answers and the reply under it, its place in a line while it waits, with *Stop* in place of *Send*. A reply that ends between the conversation being read and the page following it is refused as `no_such_reply`; the page then shows the conversation as stored, with no band. Each row of the list whose conversation has a reply being written carries a dot after its title, in the brand's blue, which slowly fades in and out unless the device asks for less motion, with *a reply is being written* for a screen reader and as its tooltip; while any row has one, the list is read again every 3 seconds. `stream` in `api.js` gets when it is given no body. One reply at a time in a conversation needed nothing new in the page: *Send* was already *Stop* while the open conversation's reply streams.

**How it was checked.** `node --test tests/web/`, 52 tests, 1 new: a stream is posted its body, or got with none. Flows, 63, 2 new, in a fresh folder: a reply from drafter-4b, held a third of the way, going on when *New chat* is clicked, its row marked, while a new conversation sends to another model and is answered, the backend saying the first is still `replying`; and its row clicked, the page showing the reply as it comes with *Stop*, the reply ending when the model server is released, stored complete, and the mark gone. The first run failed at a later step, which counted links in every reply on the page, and the reply the new steps let finish has one; that check now looks at the reply it is about, and the second run passed every step. The *Stop* step, unchanged, now goes through the backend's stop. Screens, 348, 8 new, the list with a marked row while a new chat is open, in the four themes at both widths, the script waiting for the mark to go once the reply ends, which only reading the list again can do; looked at: dark at a desktop's width, and light with high contrast at a phone's. Copies that fail at the flows, each at its step: leaving that stops the reply, a conversation opened without following its reply, no mark, and *Stop* that only stops following.

**Found, not changed.** Two races at a message's sending, each as before this change, by a reading of the code and not run: a page that leaves before the backend's first event, the one saying it added the person's message, deletes the images uploaded for it, which the stored message then names, and puts the message's text back into the composer of whatever it opened. The window is the time between *Send* and that first event.

**Not checked:** a real browser's tab closed or reloaded mid-reply, and two devices following one reply.

## Added 2026-10-18, against `e176450`: the press marks a row whose reply is being written

Z: *"do you remember the third animation we had a small filled circle inside a neumorphic circle? I asked you to keep it in case we need to use it? I found where. The chats whose responses are being prepared in the background. The current animation is only a small filled circle slowly changing colors. If the original 3rd animation is still there I'd like to use that."* The third was the press (above, 2026-10-14: a round button of the interface's own depth sinking in and rising again, about 2 s a breath, with a dot of the LM color at its center), kept for another use and since the microphone's recording state. The preview page of the three, in an earlier session's scratchpad, is gone; the press's keyframes are in `app.css`, the microphone's.

**What was built.** The row's mark is the press at 18 px, on those keyframes: raised, sinking in, rising again, every 2 s, with a dot of the LM color at its center; in the flat high-contrast themes its ring thickens and thins, as the microphone's does. While it was being looked at, Z: *"The middle circle can still change color."* The dot keeps the fade the mark had, down to a quarter and back, now timed to the press's 2 s, where it had been 1.6 s, the agent's choice, so that the two move together. Without motion: raised and still, the dot whole.

**How it was checked.** A page in the agent's scratchpad, loading the interface's own `themes.css` and `app.css`, holds the mark at rest, halfway and pressed, in the four themes, drawn by headless Chromium at three times the size; looked at: dark, light and light with high contrast before the dot's fade, and dark and dark with high contrast after it. Screens, 348, in a fresh folder, taken with less motion, so at rest; looked at: the marked row, light, at a desktop's width.

## Added later on 2026-10-18, against `8450e8a`: the flows' failures at the microphone and at the username, explained and fixed

Z, after committing llama-gw: *"Microphone and username flow failures next."* Both failures were the render script's, and both are fixed there; the interface is unchanged.

**The username.** On 2026-10-15 a run failed at the step that saves the username twice in profile settings, the name not stored back; 30 repeats of the step then never failed, and it did not recur (`the-backend.md`, 2026-10-15). The cause: *Save* is disabled while its request runs, and between the two saves the script waited only until the backend held the first name, which can come before the page has had the answer to its own request. A click on *Save* in that moment does nothing. The display name's save, just before, did not have the gap, since the script also waits there for the list's foot to show the name, which the same handler writes. The October probe recorded whether *Save* was disabled at "the second click", in a step with three. Tested directly with a probe in the agent's scratchpad (`username_probe.py`), the step repeated 10 times under each of four conditions, the page handling the answer to `PUT me/username` at once or 500 ms after it arrived, by a wrapper around `fetch` in the page, and the step as the flows take it or with a wait for no busy button before each change of the field:

| The page handles the answer | As the flows take it | With the wait |
|---|---|---|
| at once | stored back, 10 of 10 | stored back, 10 of 10 |
| 500 ms late | *Save* disabled, not stored back, 10 of 10 | stored back, 10 of 10 |

**The fix:** the step waits for no busy button after each of the two saves, as the script waits before each account the admin creates since 2026-10-15. The wait after the second save also keeps the next step, the theme chosen in profile settings, from starting while the answer to the username's save is on its way.

**The microphone.** Explained on 2026-10-17 (above): a run in an output folder used before inherits the run before's browser profile, whose remembered speech model can name `broken-model` in the rebuilt scratch database. Found now: whether the choice survives into the next run depends on Chromium writing its storage to disk before the script stops it. A completed run's profile, copied, held no remembered model on disk, and a run in it passed every step; after that run, the same profile held `{"model_id":4,"language":""}`, and the next run in it failed at the microphone, the composer never holding the dictation. That is why the failure came and went. **The fix:** the script empties the profile's folder before Chromium starts, as it already emptied the downloads' folder before each run's first download; its docstring says so. `dictationChoice` was read first: it takes a remembered model only while it is among the speech models, so the interface's own handling was not at fault.

**How it was checked**, with the flows themselves, a wrapper in the agent's scratchpad (`flows_with_hold.py`) running them from a given checkout with the answer to `PUT me/username` held when asked:

| Run | Script | Output folder | Answer | Steps |
|---|---|---|---|---|
| B | without the emptying | reused, no model remembered on disk | at once | 63 of 63 |
| B2 | without the emptying | reused, model 4 remembered | at once | failed at the microphone, after 24 |
| A | as changed | a copy of B2's, model 4 remembered | held 500 ms | 63 of 63 |
| C | without the two waits | fresh | held 500 ms | failed at the username stored back, after 41 |

**Found, not changed:** the page takes the whole account from each answer it handles, its theme among it. So an answer to a username's save that arrives after a theme chosen meanwhile has been applied would put the older theme back on the page, while the account keeps the new one. By a reading of the code, not run; it needs a theme chosen within the time a username's save takes to answer.

## Added later on 2026-10-18, against `84241c7`: the loaded models in the picker

Z, after the router's loaded models were taken from its own list: *"Can we show the loaded models on the picker?"* The agent asked three questions, each with a recommendation. Z's answers:

- **Which servers tell.** Z did not choose an option, and pasted hailo-gw's answer, the shape of its `/healthz`, `{"status", "loaded", "default"}`, under the command for its `/v1/models`: *"llama-cpp from each model, hailo shows differently."* The agent took it as both, each in its own shape. Ollama, in the recommended option by its `/api/ps`, was left out: R-021's record names the fields of each running model but not the key their list sits under, so it would rest on a guess; and Z named the two others.
- **When:** *"As the picker opens"*, as recommended.
- **How it looks:** *"Recommended Loaded chip but it might be a green tick in a small square or something. Images chip can be changed to an image icon too."*

**What was built.** `GET /api/models/loaded` gives the ids of the models one may use that their servers say are loaded, asking each connection's server once, all at once, through `model_access` for one of its models, so through one's own session, with no change to the database. `servers.loaded` asks, within 3 seconds to connect and to answer, `GET <root>/models`, and takes the models whose status is `loaded`, as the check does since today; when that gives no status, `GET <root>/healthz`, and takes its list `loaded`. A server that says neither, or does not answer in time, or whose key cannot be read, marks none of its models; Ollama is not asked. In the picker each model has a tick in a square, in the brand's green, `--brand-con`, hidden until the answer comes, and shown on each model the answer names, *Loaded* for a screen reader and as its tooltip; the chip *images* is now the `photo` icon, *Reads images*. Both icons were carried already. The timeout of 3 seconds is the agent's, so that a server out of reach does not hold the ticks for the connection's answer timeout.

**The made-up gateway** in `fake_servers.py`, a transcription model beside a chat model, as hailo-gw has, now also answers `GET /healthz` in the shape Z's hailo-gw did, naming both loaded; its model in the picker carries the tick in the flows and the screens.

**How it was checked.** `tests/backend/test_connections.py`, one new, 32 passing: the router's two loaded models and the gateway's two by its list, and a member's own router's two, given to that member alone; the vision server, which says nothing, asked both and marking none; a model the router loads after the check given at once; and nothing loaded by the asking. The whole backend suite, 210, and the web tests, 52, pass. Flows, 64, one new: the picker opened, the tick on the gateway's `qwen3-4b` alone, and the image on each listed model the backend says reads images. Screens, 348, the picker's taken once its ticks have come; looked at: dark and light with high contrast at a desktop's width, and light at a phone's. Copies that fail: any status taken as loaded, hailo-gw's list never asked, every model of a server that tells marked, each at the new test; and the tick never shown, the tick on every model, and no image, each at the new step.

**Not checked:** a real server's answer through the endpoint, and the timeout, which the made-up servers, answering at once in the test's own process, cannot reach.

**Added later on 2026-10-18: the picker's marks rearranged.** Z: *"In the picker, let's get rid of the selected checkmark, move the loaded model checkmark to the left. Let's draw a border for the selected model in high contrast mode. The other need no change."* The chosen model's checkmark is gone; the loaded tick takes its place before the name, in a slot of its own width, so that the names stay in line whether it shows or not; and in the two high-contrast themes the chosen model has a border in `--accent`, as the chosen tab and connection have, while the other themes show it pressed in, as before. A probe in the agent's scratchpad (`picker_probe.py`) opened the picker in each theme with the focus moved off the chosen model and measured its border: transparent in dark and light, `rgb(64, 224, 208)` in dark with high contrast and `rgb(15, 91, 83)` in light with high contrast; looked at: dark with high contrast and light. The flows, 64, pass. No check in the flows would fail if the border or the tick's place were wrong; the probe is what measured them.


