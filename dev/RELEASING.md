# Releasing LMconman

Steps 1 to 6 happen on this machine, and nothing leaves it. Step 7 pushes the tag, and **pushing the tag is the release.**

The tests run here, and the archive is signed here, before the tag exists. GitHub runs no tests. It builds the archive again from the tag, checks it against the signature, and publishes it.

`VERSION` is the only place the version is written down. A release is `0.0.2`, tagged `v0.0.2`. A prerelease is `0.0.2-beta1`, tagged `p0.0.2-beta1`, and sorts before its release.

---

## Once, before the first release

### The key

Releases are signed with a key made for this project alone. It stays on this machine.

```
gpg --quick-gen-key "<your name> (LMconman) <<your email>>" ed25519 sign never
gpg --list-keys LMconman
gpg --export <fingerprint> > install/release-key.gpg
```

The first command makes the key, in your name and email, which are public from then on. The second prints the fingerprint. The third writes the public half into the repository, and every LMconman installed from then on accepts releases signed by that key and no other. Commit it.

To add your name and email to a key made without them, and export it again:

```
gpg --quick-add-uid <fingerprint> "<your name> (LMconman) <<your email>>"
gpg --quick-set-primary-uid <fingerprint> "<your name> (LMconman) <<your email>>"
gpg --export <fingerprint> > install/release-key.gpg
```

The key and its fingerprint stay the same.

**Keep a copy of the private key somewhere else**, with the revocation certificate GnuPG puts in `~/.gnupg/openpgp-revocs.d/`. Without the key, no installed LMconman can be upgraded again with `lmcmctl`.

To change the key later: one release, still signed by the old one, adds the new public half at the end of `install/release-key.gpg`. The releases after it have the new one first. `make sign` signs with the first key in the file.

### GitHub

In the repository's settings:

 - **Actions > General** -- allow actions
 - **Pages** -- *Source* is *GitHub Actions*
 - **Environments > github-pages** -- under *Selected branches and tags*, two rules: `main`, with the ref type *Branch*, and `v*`, with the ref type *Tag*. `release.yml` deploys from the tag, and a `v*` rule of the type *Branch* does not cover it

The first release also needs the website: `site/index.html` has to be there, because the website and the updates are published as one.

## 1. Write the migration, if the database changed

When anything in `db/accounts.sql`, `db/connections.sql` or `db/conversations.sql` changed since the last version, write `db/migrations/<new-version>.sql`, as `db/migrations/README.md` describes. When nothing did, there is no file to write.

```
git diff $(git describe --tags --abbrev=0) -- db/
```

A prerelease that changes the database has a migration of its own, `0.0.2-beta1.sql`. It stays when the release comes, since a database may have it already. **A released migration is never edited**: databases have it, and it does not run twice.

A file or folder added at the top of the repository, which LMconman needs once installed, goes into `install/program.txt`. That is the list of what the archive, the installer and an upgrade copy.

Commit everything that belongs to the version before going on.

## 2. Bump the version

```
dev/scripts/bump-version.sh <new-version> --dry-run
dev/scripts/bump-version.sh <new-version>
```

It writes `VERSION`, and opens the version's section in `CHANGELOG.md` with every commit since the last tag. Run it again after more commits: it brings the list and the day up to date, and leaves your notes alone.

To abandon it before committing:

```
git restore VERSION CHANGELOG.md
```

## 3. Run every test

Start Docker, then:

```
make test
```

It takes about eight minutes, and stops at the first part that fails:

 - ShellCheck on every script, and systemd's own check of the service files
 - the whole suite on PostgreSQL 16 with Python 3.11, 17 with 3.12 and 3.13, and 18 with 3.14, in containers. In it, `test_upgrade.sh` brings a database from every released version to this one, which is how a forgotten migration is found
 - the installer, upgrades that work, upgrades that fail or are cut off, and going back, in Debian containers

It touches no database and no port of this machine. **Its last line must be `all the tests passed for <new-version>`.**

Then the screens, which it does not run. They need port 8644 free and the scratch database:

```
LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py .tmp/shots --flows
```

If anything has to change, change it, commit, and start this step again. Run `bump-version.sh` once more first, so that the fix is in the commit list.

## 4. Write the CHANGELOG

- `bump-version.sh` already generated the commit list under `### Commits`.
- **Write the release notes ABOVE that heading.**
- Do not remove `### Commits`. They demonstrate the work.

The notes are read in two places: as the body of the GitHub release, and in a terminal by whoever runs `lmcmctl update`. Write them for someone who runs LMconman. They owe that reader, beyond the commits:

- anything they have to *do*, such as a new setting to fill in,
- anything that behaves differently, and
- anything that is gone.

Then look at what will be published:

```
dev/scripts/changelog-section.sh <new-version>            # the release body
dev/scripts/changelog-section.sh <new-version> --notes    # what lmcmctl update shows
```

Commit. The signature is of what is committed:

```
git add -A && git commit -m "Version <new-version>"
```

## 5. Sign the archive

```
make sign
```

It builds the archive from the last commit, signs it, and checks the signature the way `lmcmctl upgrade` will. gpg asks for the passphrase. It refuses while any of LMconman's files have changes that are not committed, since those would have been tested and not signed.

The signature goes into `dev/signatures/`, and is committed. The archive itself, in `dist/`, is not: GitHub builds the same one, byte for byte.

```
git add dev/signatures && git commit -m "Sign <new-version>"
```

**From here on, any change to LMconman's files, its `CHANGELOG.md` among them, makes the signature worthless.** After a change to the changelog alone, go back to step 4. After any other, go back to step 3.

## 6. Check the release

This is exactly what the workflow runs first. Failing it here costs a commit, failing it there costs the tag:

```
dev/scripts/check-release.sh v<new-version>
```

It refuses a tag that is not this version's, notes not written, a migration that does not fit, a signature that is missing or not good, and, for a release, a missing website. For a prerelease, give it `p<new-version>`.

To see what would be published, the website and the update repository together, in `repo/`:

```
make pages
```

## 7. Finish the release

```
git push origin main
git tag v<new-version>
git push origin refs/tags/v<new-version>
```

`release.yml` fires on `v*`. It runs `check-release.sh`, publishes the website with the update repository on GitHub Pages, and attaches the archive and its signature to a GitHub release, with this version's CHANGELOG section as its body and `dev/release-notes-tail.md` after it. Nothing to assemble by hand.

It attaches the archive a second time as `lmconman.tar`. The manual's download command gets that file from `releases/latest/download/`, so the command stays the same for every version.

Watch it at <https://github.com/ozankiratli/LMconman/actions>. When it is green, look at what it published, before telling anyone:

```
curl -s https://ozankiratli.github.io/LMconman/releases/index.json | head -5
```

The new version is the first one in it. From then on `lmcmctl update` finds it on every installation, and `sudo /opt/lmcm/lmcmctl upgrade` installs it. Nothing is installed by itself.

### A prerelease

The same steps, with the other tag:

```
git push origin main
git tag p<new-version>
git push origin refs/tags/p<new-version>
```

`prerelease.yml` fires on `p*`, and on `<new-version>-pre`. It attaches the archive and its signature to a GitHub prerelease, and touches neither the website nor the update repository, so `lmcmctl` offers it to nobody. Testers install it with `install/install.sh` on a machine that has no LMconman yet, and get the release later with `lmcmctl upgrade`.

---

## The website and the updates are one

GitHub Pages serves one site, and a deployment replaces the whole of it. Publishing the website alone would take the update repository down, and every installation would stop seeing updates.

So `make pages` builds both, and `pages.yml`, which fires when `site/` or `docs/manual.md` changes on `main`, rebuilds the update repository from the newest `v*` tag before it publishes. Editing the website can therefore never publish an unreleased LMconman.

When the version on `main` is signed and not tagged yet, `pages.yml` publishes nothing, and `release.yml` publishes the website once the tag is pushed. A prerelease does not hold it back, and neither does running it by hand.

The website is built from three places:

| What | From |
|---|---|
| the pages and the screenshots | `site/` |
| the manual's page | `docs/manual.md` |
| the themes, the title's font and the icons | `lib/web/`, the same files the app uses |

The build stops if a link leads nowhere. It needs Node.

**The manual is published as it is on `main`.** If it describes something that is not released yet, push it together with the release.

To look at the website on this machine, build it and open <http://127.0.0.1:8643>:

```
make site
python3 -m http.server 8643 --bind 127.0.0.1 --directory repo
```

To take the screenshots again after a screen changes, and to render every page in the four themes, see `dev/render/site.py`.

To publish the website by hand: **Actions > Publish the website > Run workflow**, on `main`. It publishes the website as it is on `main`, with the newest release beside it. It works before the first release too, with no release beside it.

## What to do when a step fails

**Before the tag is pushed**, nothing has been published. Fix it, commit, and start again from step 3: what was tested and what is signed have to be the same files.

**When the workflow fails**, read which step. If it was `check-release.sh`, step 6 was skipped or something was pushed after it. Nothing was published. Delete the tag in both places, fix it, and go back to step 3:

```
git push origin --delete refs/tags/v<new-version>
git tag --delete v<new-version>
```

If it failed after that, while publishing, the files are good: run the failed jobs again from the Actions page. For a prerelease, delete it on GitHub's Releases page first, and keep the tag: it is published before its files are attached, and a second run fails while it is there.

**When a published release turns out to be broken**, do not move its tag. Installations may have it already. Release the next version with the fix, and say so in its notes. Until they have it, `sudo /opt/lmcm/lmcmctl revert` puts people back.

**Do not work around a gate.** If it found something, fix that. If the gate is wrong, fix the gate, and add the case that would have caught what it missed.
