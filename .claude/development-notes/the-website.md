# The website

**Written 2027-01-01, against the tree at `7099da4`.**

Z, 2026-10-11: *"The website should have dark/light modes dark default. It should be mobile friendly."* And on 2026-12-31: *"We should build the github-pages for this repo and we should use the [Z's other project] model. Manual behind. We can put a few screenshots from our work to the front page. It would look nice. The website should use the themes we created for the app."* On 2027-01-01, with the manual done: *"Now the website."*

## What is built

- **A front page**, `site/index.html`, in the shape of Z's model: a hero with a short list of facts and the main buttons, a bar of sections that stays at the top, cards for what it does, numbered steps for installing, and a footer. It adds screenshots and a section on how LMconman is built.
- **The manual as a page**, made from `docs/manual.md` each time the website is built. There is no second copy of its text.
- **The app's four themes**, from `lib/web/themes.css` itself, copied when the website is built, as are the title's font and the two icons.

The text is the agent's, from the manual, in the style Z set for explaining things.

## Where it leaves the model

The model is one page with the manual inside it, no script, and follows the device's light or dark setting. This one has:

- two pages, as Z asked for the manual behind the front page;
- a small script, for the buttons that change the theme, since Z wants dark as the default whatever the device says. Without scripts the page is dark, and the buttons are not shown;
- a build step, `dev/tools/build_site.mjs`, where the model's pages are only copied.

## Decisions of the agent's, for Z to confirm or change

- **The app's own Markdown reader makes the manual's page.** `lib/web/js/markdown.js` is LMconman's own code and read the whole manual without a change, so no library is added. It makes building the website need Node, which the tests need already.
- **A link that leads nowhere stops the build**, so a renamed heading in the manual cannot leave the front page pointing at nothing.
- **The manual is published as it is on `main`**, and a change to it there publishes the website. It can then describe something not released yet. The other way is to take it from the newest release, which would leave corrections to it waiting for the next one.
- **The screenshots are of made-up people, machines and chats**, taken by `dev/render/site.py`, dark and light. The page shows the ones of its own theme.

## Found on the way

- The first picture of the connections said *Not reported* in every field, and the one of the custom theme had no color changed, so neither showed what it was there for. Both were set up again.
- The agent had written on the front page that Administration sets who can use a model. It only turns a model on or off. It was put right before the page was handed over.
- The agent changed the `Makefile`, `pages.yml`, `dev/RELEASING.md` and `tests/release/test_release.py`, and its own new files, with a script in place of the Edit tool, against the rule.

## Checked, and not checked

`dev/render/site.py --look OUT_DIR` renders both pages in the four themes at a desktop's and a phone's width, by the page's own buttons, and stops if a page is wider than the screen or asks for a file that is not there. The agent looked at a part of those pictures, not at all of them. `tests/release/` compares the manual's page with the manual, word by word and code block by code block, and checks that a dead link, a renamed section and a missing picture are each refused. It passes here and on Debian 13.

Not checked: the website on GitHub, where nothing is published yet, and any browser but Chromium.

## Added 2027-01-01, against `7099da4`: the manual in pages

Z, looking at it: *"In the manual each ### header should be a separate page. I like the sidebar make each expandable, and justify it to the left of the screen."*

**Built.** Every `###` of `docs/manual.md` is a page in `manual/`, named by its heading. A `##` has a page too, with what it says before its first `###` and a list of its pages; *Uninstalling* and *Configuration*, which have no `###`, are whole on theirs. The sidebar stands at the left edge of the screen. Its sections open at an arrow, as do the pages with `####` headings in them, and the name beside the arrow leads to the page. The section one is in is open.

**The agent's additions:** the section's name above a page's title, since *Using it* alone does not say of what; links to the page before and the page after; and on a phone, a *Contents* button that shows the sidebar. Opening a section needs no script; the phone's button does, and without scripts the contents stand above the page.

**Changed in the manual:** *"See Apache Server Example above"* became a link, as it is now on another page.

**Checked:** `tests/release/` follows the links from page to page, and finds all of the manual in its order, with one page for each heading. `dev/render/site.py --look` found none of the pages wider than the screen at either width.

## Added 2027-01-01, against `d398c27`: how to get LMconman

Z, installing 0.0.1 by the manual: *"I tried to go through the installation directions it did not work. LOL. We need to download the latest release and untar it first. We need to put that into manual."* The manual said to unpack LMconman, and not where to get it. The installer's test puts the files in its containers itself, so nothing had ever followed the directions from their first line.

**Built.** The manual and the front page have the commands. The agent first wrote them with the version in them; Z: *"wget make it download latest"* and *"maybe we should use curl"*. The agent then had the website carry the latest release a second time as `lmconman.tar`. Z, whom that address answered with a 404 since it was not pushed: *"it should be releases/latest/download or something."* GitHub serves that address for a file whose name is the same in every release, so `release.yml` now attaches the archive a second time as `lmconman.tar`, and the website's copy was taken out before it was committed. 0.0.1 was published before this, so its `lmconman.tar` has to be attached by hand, once.

**Checked.** The directions' own commands, taken from the manual, ran as an ordinary user with `sudo` in a clean Debian 13 container, and LMconman 0.0.1 was installed and answered. The archive came from the GitHub release there, by its name with the version. `tests/release/` checks that the file the directions download is one that `release.yml` attaches. No test that is kept follows the directions yet.

## Added 2027-01-01, against `44440b4`: two deployments of one commit

**Found.** After Z published 0.0.2, the website's `releases/index.json` still listed 0.0.1 alone, so `lmcmctl update` offered 0.0.2 to nobody. The push of `main` had changed the manual, so `pages.yml` ran, before the tag was there, and deployed a list without 0.0.2. The tag's `release.yml` then deployed the right list and reported success, and GitHub Pages went on serving the first. Both deployments were of the same commit. That Pages ignores a second deployment of a commit is the agent's guess, not proven.

**Built**, at Z's word. `pages.yml` begins with a job that asks whether the version on `main` is signed and not tagged yet. If it is, the workflow publishes nothing, and leaves the website to `release.yml`. A prerelease does not hold it back, since `prerelease.yml` does not publish the website, and neither does a run by hand.

**Checked.** Two tests in `tests/release/` run the workflow's steps in a made-up repository. Six copies of the workflow with a rule broken each fail one of them. The workflow itself has not run on GitHub yet. Once it is pushed, this should list 0.0.2 first:

```
curl -s https://ozankiratli.github.io/LMconman/releases/index.json
```

**After Z pushed it**, as `9303b60`, the list had 0.0.2 first and 0.0.1 after it. The first release whose push also changes the website or the manual will show whether the workflow holds back as it should.
