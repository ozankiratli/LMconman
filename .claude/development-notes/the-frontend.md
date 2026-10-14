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
