**Written 2026-10-23, against the tree at `c2c9e39`.**

# Versioning, the reverse proxy and updates: the design under discussion

Nothing here is built. This note records the design as Z and the agent are settling it, before anything is applied. Z, 2026-10-22: *"Don't make any changes yet. Just propose a mechanism. Then we will settle on the design first then apply."*; 2026-10-23: *"Make changes in the plans. We will continue once our plan is finalized."*

## How it started

The reverse proxy was the last item of Z's order of 2026-10-17. Asked to lay out its work, the agent listed what LMconman already assumes, read in the code and not run behind a proxy: `server.public_url` as the one address, the origin check built from it, secure cookies, and no use of the client's address or of `X-Forwarded-*` headers; and what a proxy has to do: HTTPS, streamed replies passed on as they come, read timeouts longer than a connection's answer timeout and a *Find out*, request bodies as large as an upload or an import, `Origin` and `Host` passed unchanged. It asked which proxy, where, and whether to add an `X-Accel-Buffering: no` header and a service file. Z, 2026-10-22: *"1. Apache. 2. LMconman's machine. 3. Both. But I want to move slowly here. I also want to design an update system that can be done from the admin panel. When a new version is published, the admin can easily install the new version. We will start with adding versioning with version 0.0.1."*

The agent then proposed, in four parts: versioning; migrations as an ordered chain of steps; the service file and Apache; and an updater that keeps every version in a folder of its own, under a `current` link, run by a user of its own. It also said that `X-Accel-Buffering` is read only by nginx, and does nothing behind Apache. Z, 2026-10-23:

> 1. Versioning sounds good.
> 2. Migrations sound almost good, but not quite there. Because if someone is upgrading on time it would work, if someone skipped an update it becomes error prone. What we need to do is to figure out what is missing/extra/changed in the previous installed version and apply the rest.
> 3. Sounds good.
> 4. I kind of disagree with this shape at several points.
>   - The way nextcloud handles this is to open a new page to do the updates (web updater), and reopen the home page after the update is completed.
>   - Every release on its own folder sounds like a nightmare for the long-term maintenance, it will just bloat everything. Instead what we need to keep is the current version and the updated from, with an easy (almost one-click) revert to the old version. For whatever reason.
>   - I think we need to make a script like occ (with a proper name instead of occ) to manage some stuff from the command line. (Does not have to be php as well. )
> The flow mostly makes sense.
>
> Remaining decisions.
> Signing: We create a specific GPG key for only this project and sign it with that key.
> Restart rights: A dedicated user or maybe just www-data or something.
> Automatic rollback: Fine.
> Packages from PyPI: I think this one should be on the user, they should be able to choose the shape.
> X-Accel-Buffering keep it, The user can set everything up in the way they want.

Nextcloud and its `occ` are named by Z, as the shape Z wants; nothing of either was read for this design, and neither is its authority.

## 1. Versioning (settled)

- **One source**: a `VERSION` file at the repository's root, `0.0.1` first, read by the backend, the scripts and the updater.
- **A release** is a commit whose `VERSION` names it, tagged `v0.0.1` and signed with the project's key (part 5), published by Z as a GitHub release.
- **Shown** in Administration, and returned by an endpoint for admins, which the updater and its page ask.
- **The database records its version** in a table of one row, written by `install/build_schema.sh` and by every update.
- **`CHANGELOG.md`** holds each version's notes, which the updater shows before installing.
- **Checked** by a test that `VERSION`, the changelog's newest entry and a freshly built database's version agree.

## 2. The schema brought to a version, whatever it was before (revised)

Z's point is that a chain of steps, each from one version to the next, is right only for a database that is where its recorded version says. The agent's reading: a chain does carry a database across skipped versions, as long as every release ships every step, so skipping alone is not what breaks it; what breaks it is a database that is not what its version says, after a change made by hand, a step that half ran, or a dump restored from another version. Either way the updater should look at the database itself, not trust the number. Proposed:

- **The schema's listing.** LMconman's own query of PostgreSQL's catalogs writes the schema as a listing in a fixed order: each table with its columns, their types, defaults and whether they may be empty, its constraints and indexes; each function with its arguments and a hash of its body; and the grants. Every release carries the listing each released version should have, a small text file per version, `db/schema/0.0.1.txt` and on.
- **Before an update**, the updater reads the live listing and finds the released version it matches exactly. If that is the recorded version, it goes on. If it is another released version, it says so and starts from that one. If it is none, it shows what is missing, extra and changed against the nearest one and stops; the command-line tool (part 4) shows the same, and the admin decides.
- **Functions, views and grants are brought to the target whole**: those the target does not have are dropped, and every one it has is created again from its files, whatever version the database came from. No step is written for them.
- **Tables need written steps.** A difference alone cannot say what to do with data: a renamed column looks like one dropped and one added, and dropping it loses what it held; a column that may not be empty needs to know what goes in the rows already there. So a table change is a step, written by hand, from one version to the next, and the updater runs the steps from the version it matched to the target, in order.
- **After the steps**, in the same transaction, the live listing must equal the target's, or everything is rolled back and the update stops, saying where they differ.
- **A fresh install** builds the target at once, as now. Tests check that its listing equals the target's, and that the first version's schema with every step after it ends at the same listing.

**For Z to decide**: whether changes that only add, such as a new table, a new column that may be empty, or a new index, are made from the difference without a written step, leaving written steps for changes that touch data.

## 3. The service and Apache (settled)

- **A service file template** in `install/`: Uvicorn as LMconman's own user (part 6), on `127.0.0.1:8642`, restarted on failure, started after PostgreSQL.
- **The manual's section on Apache**, on LMconman's machine: HTTPS, the proxy to the port, streamed replies passed on as they come, timeouts, and the largest request. Its directives come from Apache's own documentation, proposed as reads in `dev/READING-LOG.md` for Z to clear first.
- **`X-Accel-Buffering: no`** sent with every stream, kept at Z's word for whoever puts nginx in front.

## 4. The command-line tool (new)

A tool of LMconman's own, in Python, run in the installed copy's environment. Its name is Z's to choose: the agent proposes `lmcm`, after the databases `lmcm_db` and `lmcm_scratch_db`, or `lmconmanctl`. Its first commands:

- `version`, and `status`: the version, the database's recorded version and whether its listing matches, and whether maintenance mode is on.
- `update check`, `update install [VERSION]`, `update revert`, `update log`.
- `maintenance on` and `maintenance off`.
- `db check`, the live listing against the expected one; `db backup`; `db migrate`.
- `models refresh`, the scheduled refresh's work.
- `account list`, and `account reset-password`, for an admin who has lost theirs.
- `config check`: which settings are present, missing or empty, never their values.

The updater is the tool's `update` command; the web updater (part 5) asks for it, and an admin can run it by hand. The install scripts there now stay as they are until they are moved into it, one at a time, on Z's word.

## 5. The updater (revised)

**Two copies, not one per release.** The install keeps the copy that runs and the copy it was updated from, `current/` and `previous/`, each with its own environment, and a third, `next/`, only while an update is prepared. When an update succeeds, `previous/` is deleted, `current/` becomes `previous/` and `next/` becomes `current/`. Where the install lives, `/opt/lmconman` or another folder, and the copies' names, are open.

**Revert**, in Administration and as `update revert`, with one confirmation: it swaps `current/` and `previous/`. If that update changed the schema, it also restores the backup taken just before it, and says first what is lost: everything written since the update. If the schema did not change, it swaps the code alone, and nothing is lost. Only the last update can be reverted; a revert is itself an update that can be reverted.

**The web updater**, as Z described: Administration's *Update* opens a page of its own, apart from the chat, which goes through the steps one by one, each marked as it is done: check, maintenance mode, backup, download, signature, prepare, stop, schema, switch, start, and the new version answering. When the update is done, it opens the home page. The page's code is in the browser before LMconman stops, so it goes on while the backend is down: it says LMconman is restarting and asks again until the new version answers, and then shows the whole of the update's log, which the updater writes in the `updates` table and in a file in storage. While the update runs, everyone else sees a page saying LMconman is being updated. Whether Apache should serve the log file during the restart, so that the page can show each step as it happens even then, is open; the agent's default is not, so that the updater needs nothing of the proxy.

**Maintenance mode**, the agent's addition: while it is on, new replies are refused, the replies running are let finish up to a limit, and then the service is stopped. The limit is open.

**The flow**, mostly as proposed before: a check only when the admin asks for one, so nothing leaves the machine unasked; the request written to the `updates` table, which wakes the updater; the release downloaded, its signature checked, `next/` prepared with its packages while LMconman still runs, any failure until then changing nothing; then maintenance, the backup, the stop, the schema (part 2), the switch, the start, and the new version answering; and, if it does not, back to the copy and the backup before it, automatically (Z: *"Automatic rollback: Fine."*). The configuration is never written by the updater: a release that needs a setting with no default stops the update before the switch, naming the setting.

**Signing**, Z's decision: a GPG key made for this project alone signs each release's tag and its archive. Its public key is in the repository, with its fingerprint in the manual. The updater checks the archive with `gpgv` and a keyring holding only that key, so no other key on the machine can pass. A release script builds the archive from the tag and signs it, and Z uploads both to the release; the archives GitHub makes on its own are not signed by the key, and are not used. A new key would come in a release signed by the old one. Where the private key is kept is Z's.

**Packages**, the person setting LMconman up chooses, in the configuration: from PyPI, the default; from an index of their own; or from a folder of packages they provide. Every package is checked against the hashes the release pins, whichever. Releases carry no packages: a bundle would have to be built for every version of Python and every machine, the Raspberry Pi's among them.

## 6. Users and restart rights (open)

Z: *"A dedicated user or maybe just www-data or something."* The agent advises against `www-data`: it is Apache's own user, so everything Apache runs on the machine, other sites and their PHP, a Nextcloud on the same machine among them, would own LMconman's code and its database owner's password. Two shapes remain:

- **One user of LMconman's own** runs it, owns its copies and runs the updater, with the right to restart LMconman's service and nothing else. Simpler; a flaw in LMconman could change its own code.
- **Two**: one runs LMconman and can only read its code; the other owns the copies, holds the owner role's password, runs the updater and may restart the service. The agent's recommendation.

## The order of building, once the design is settled

1. Versioning at 0.0.1 (part 1).
2. The command-line tool, with `version`, `status` and `db check`, and the schema's listing (parts 2 and 4).
3. The service file, `X-Accel-Buffering`, and the manual's Apache section, after its reads (part 3).
4. The install's layout, its users, and an installer that makes them (parts 5 and 6).
5. The project's key and the release script (part 5).
6. The updater as `update`, with maintenance mode and revert.
7. The web updater's page.

## Open, for Z

1. Additive table changes made from the difference, or every table change a written step (part 2).
2. The tool's name (part 4).
3. Where the install lives, and the copies' names (part 5).
4. Whether Apache serves the update's log during the restart (part 5).
5. How long maintenance mode waits for running replies (part 5).
6. One user or two (part 6).

## Added later on 2026-10-23: Z's answers, and two additions

Z:

> Decisions
> 1) Not sure what would be the drawbacks of each.
> 2) lmcmctl
> 3) /opt/lmcm
> 4) No
> 5) Could we stop people from submitting new queries? If so we can wait for the already submitted queries. It might also be a good idea to build a system message tool, that the admin can broadcast a message just below the top bar, the user can dismiss with an "x" button; 3 levels: normal (neutral bg), warning (amber/gold bg), and error (red bg).
> 6) OK it makes sense. Two users.

**Settled by them.** The tool is `lmcmctl`. The install lives in `/opt/lmcm`, with the copies `/opt/lmcm/current/` and `/opt/lmcm/previous/`, names the agent keeps unless Z changes them. Apache does not serve the update's log during the restart. Two users. Their names are the agent's proposal: `lmcm`, which runs LMconman and only reads its code, and `lmcm-update`, which owns `/opt/lmcm`, holds the owner role's password, runs the updater and may restart the service.

**A correction to part 2.** The schema has a trigger, `account_id_fixed` on `accounts`, that runs a function; a function a trigger uses cannot be dropped while the trigger is there. So the objects brought to the target whole are functions, triggers, views and grants together: the triggers dropped first and made again last.

**Question 1, the drawbacks of each**, as the agent sees them. Making additions from the difference saves writing a step for a new table, a column that may be empty, or an index. Its costs: the updater must write SQL from a listing, for every kind of column, default, constraint and index, and that code runs unreviewed on every install's live database, so a fault in it reaches all of them at once; an addition is not always harmless, since a new index locks its table while it is built, and a new foreign key, unique or check fails on rows already there that break it, so what counts as an addition would have to be drawn narrowly; and a release's changes would come from two places, the difference and the steps, which must run in a defined order, such as a column made before a step fills it. Writing every table change as a step costs a step for each, even the plain ones. Its gains: every change to how data is kept is a file in the release's diff, read before it ships; its order is the order written; and a forgotten step is caught by the tests before a release, since the schema built from the steps must end at the target's listing. The listing still tells the updater where a database stands and what is missing, extra or changed. The agent recommends written steps, with a helper for the developer, `lmcmctl db draft-step`, that drafts a step from the difference for a person to read, change and commit, so that the drafting is quick and nothing generated runs on a live database unread. Z's to decide.

**Question 5: stopping new requests.** Yes. While maintenance mode is on, the backend refuses everything that starts work on a model server: sending a message, regenerating, retrying, transcribing, *Find out*, and an import, each with a refusal of its own that the interface says in place of the action, Send disabled with the reason. What is already running goes on: the replies being written, which the reply registry knows, and a *Find out* or transcription under way. The updater waits until none is left, then stops the service. A limit is still needed for a reply that never ends, a stalled server's: after it, the replies still running are stopped as *Stop* stops them, what had arrived kept and marked stopped. The limit's length is open; the agent proposes ten minutes, a setting.

**Broadcast messages, a new part.** The admin writes a message in Administration and chooses its level: normal, on a neutral background; warning, amber; or error, red. Everyone signed in sees it in a band just below the top bar, on every screen, with an *x* that dismisses it. Maintenance mode posts its own, a warning that LMconman is about to be updated, and an error-level one while it is. Open with it:

1. Whether a dismissal is kept for the account, in the database, so that it holds on every device, or for the browser alone.
2. Whether a message ends when the admin takes it down, or at a time set with it, or both.
3. One message at a time, or several stacked.
4. How a page that is already open learns of a new message: when it next asks the backend anything, or by asking every minute or so.
5. Plain text only, the agent's default, so that a message cannot carry markup or links.
6. Whether the sign-in page shows it too.

The colors would come from the palette's tokens in each theme, the high-contrast ones included, so that the band's text keeps its contrast; the red is the error red every theme already has.

**The order of building, with it.** The broadcast messages stand on their own, and maintenance mode uses them, so they would come before the updater: after the service file and the Apache section, and before the install's layout.

## Open, for Z, now

1. Written steps with a drafting helper, or additions made from the difference (above).
2. The maintenance limit, ten minutes proposed (above).
3. The broadcast messages' six questions (above).
4. The users' names, `lmcm` and `lmcm-update`, and the copies' names, `current` and `previous`, if Z wants others.

## Added on 2026-10-23, after: Z's answers, the layout, and the code's folder renamed

Z:

> 1. I think automatically as default. Maybe we can add drafting as a step later.
> 2. 10 mins default correct, we can make it settable to any number of seconds.
> 3.
>   - per browser.
>   - either
>   - Several can be stacked.
>   - next request sounds easier and fine.
>   - Plain text is fine but I think having the option to add bold and italic fonts would help a lot.
>   - Yes, sign in page too.
> 4. user names lmcm and lmcm-update are fine. For folder names, previous is fine. Current should not be a folder, it doesn't make any sense that way. current should just live in /opt/lmcm directly.
>
> I also realized we need to rename lmconman folder to lib, and move the python files inside a subfolder under lib.

**1. Additions made from the difference, by default**, against the agent's recommendation of written steps; a drafting helper perhaps later. What counts as an addition is the agent's proposal: a new table, with its columns, constraints and indexes, which cannot fail since it has no rows; a new column on a table that may be empty, with no default or a constant one, which PostgreSQL 16 adds without rewriting the table; and a new index. The lock an index takes while it is built does not matter here, since the service is stopped while the schema changes. A new foreign key, unique, check or *not empty* on a table that has rows, a changed type, and anything dropped or renamed stay written steps. The order: the additions, then the written steps, so that a step can fill a column just added, then the functions, triggers, views and grants. Any failure rolls the whole of it back.

**2. Maintenance mode's limit** is a setting in seconds, 600 by default.

**3. Broadcast messages.** A dismissal is kept by the browser, by the message's id, so that it holds there and nowhere else; where the browser keeps nothing, it lasts until the page is loaded again. A message ends when the admin takes it down or at a time set with it, whichever comes first. Several show at once, stacked; the agent proposes errors first, then warnings, then the rest, the newest first in each. A page learns of them on its next request: every answer of the backend carries a mark that changes with the messages, and the page asks for them when the mark changes. The sign-in page shows them too, so a message is seen by anyone who reaches LMconman's address, signed in or not; the admin's form should say so. The text is plain, with bold and italic: the Markdown subset LMconman already renders for replies, limited to `**bold**` and `*italic*`, drawn as elements and never as markup, with no links.

**4. The layout.** The users are `lmcm` and `lmcm-update`. The copy that runs lives in `/opt/lmcm` itself, and the copy it was updated from in `/opt/lmcm/previous/`; the agent adds `/opt/lmcm/next/`, only while an update is prepared. Its consequences, as the agent sees them:

- **What belongs to a version.** `/opt/lmcm` holds both the version's files and what lasts across versions: `previous/`, `next/`, the configuration in `config/`, and storage if `storage.root_path` is put there (its default is `/var/lib/lmconman/storage`). So each release carries the list of its own top-level entries, and an update moves exactly those, never the rest.
- **The switch is not one step.** With two folders it was two renames; now it is a move of every entry of the version, from `/opt/lmcm` into `previous/` and from `next/` into `/opt/lmcm`. An update interrupted between moves, by a power cut, would leave the two mixed. So the updater writes down each move before it makes it, in a journal of its own, and the next start of `lmcmctl` or of the updater finishes the switch or undoes it before anything else runs.
- **A Python environment that is moved still works when run as `.venv/bin/python -m ...`.** Checked by the agent in its scratchpad on 2026-10-23, with an environment holding only pip: made in a folder `next/`, moved out of it, its `bin/python` found its packages at the new place and `bin/python -m pip` worked, while the `bin/pip` script, and `bin/activate`, still named the old path, and `bin/pip` failed. So the service, `lmcmctl`, the scheduled refresh and the manual's commands run `.venv/bin/python -m uvicorn` and the like, never a script in `.venv/bin`. The manual's start command today, `.venv/bin/uvicorn`, would change. Not yet checked: LMconman's own packages, `cryptography` and `psycopg` among them, moved the same way; to be checked when the layout is built.
- **The owner role's password must not be readable by `lmcm`.** Today `config/.env` holds both the app role's password and the owner role's, `LMCONMAN_DB_ADMINPW`, in one file the running LMconman reads. With two users, the owner's password moves to a file only `lmcm-update` can read; otherwise the second user protects nothing.
- **`lmcmctl` at the top**, `/opt/lmcm/lmcmctl`, the agent's proposal.

**The code's folder renamed.** `lmconman/` becomes `lib/`, with the Python files in a folder under it. The agent proposes `lib/lmconman/`, so that the package keeps its name and no import changes, and `lib/web/` for the interface, which is not Python. What it touches, found by reading: Uvicorn would be given `--app-dir lib` and the backend's tests and the render script `lib` on their path; `app.py` finds the interface beside its own file, `Path(__file__).resolve().parent / "web"`, and would look one folder up; `install/refresh_models.sh` runs `-m lmconman.refresh`; the manual's commands. `CLAUDE.md` names no path under `lmconman/`. The development notes stay as written, being history. **Z's instance on 8642 runs with `--reload --reload-dir lmconman`**, so it stops following the code the moment the folder moves, and Z restarts it with the new folder; the agent does not stop it. The agent proposes the rename as the first step, alone, before versioning, so that 0.0.1 is cut in the layout it keeps.

## Open, for Z, at this point

1. `lib/lmconman/` and `lib/web/` for the folder under `lib`, or other names.
2. The rename first, before versioning.
3. What counts as an addition, as above.
4. The broadcast messages' order, errors first.
5. The owner's password in a file of its own for `lmcm-update`.
6. `lmcmctl` at the top of `/opt/lmcm`.

## Added 2026-10-24: the schema changes as Z means them, and the users made clear

Z:

> 1) lib/lmcm and lib/web
> 2) Rename first
> 3) I completely disagree with your split. I'm trying to pull this in one direction and I feel like you're pulling the other direction. Here is my idea, I'll try to articulate in more detail.
> Automatic, unless the user wants to see what is being done. The idea is to create a tool with decent user experience. Automatic handles most operations. The user can review the database changes beforehand or during the update. For everyday user this is the best user experience.
> Manual updates will be for the users who want to try things out. Every step written into a file before it goes into the database. If the user decides to change the schema design and drift, they have their own fork, which is fine, but it should not be our concern. The update design I proposed handles this problem, and does not lock the user to a single version, when the manual step is in they will be able to reject or change parts of an update, and they can bring it to the next version in full or in part without a problem. This is the vision. But this is not urgent.
> 4) Errors first in the stack.
> 5) I'm confused about the user issue. We need to clarify this before we can continue. Is the user system user or database user? If database user, we don't need a new user we already have lmcm_db_admin. If system user, not sure how the password in a file helps.
> 6) lmcmcl should be at the top.

**Settled.** The folder is `lib/`, with the Python package in `lib/lmcm/` and the interface in `lib/web/`; the package's name changes with it, from `lmconman` to `lmcm`, so every import, Uvicorn's `lmconman.app:create_app` and the refresh's `-m lmconman.refresh` change too, a mechanical rename. The rename comes first, before versioning. Errors first in the stack of messages. `lmcmctl` at the top of `/opt/lmcm`.

**The schema changes, as Z means them.** The agent had split the changes into two paths, some made from the difference and some written by hand, and Z's direction is one path: every change is worked out by the tool, written into a file, and then applied. By default the file is applied without stopping, and the admin may read it before or during the update. In the manual mode, for whoever wants to try things, the admin reads the file first and may reject or change parts of it, and bring the database to the next version in full or in part. A database whose owner has changed its design is their own fork, and not LMconman's concern. Since each file is worked out from the database as it is, not from the number of its version, a part left out is simply still a difference at the next update. Not urgent.

What the agent called written steps fits inside that path, as the agent now sees it. The difference alone cannot know what was meant in a few cases: a column renamed looks like one dropped and one added, a column that may not be empty needs what goes in the rows already there, and a changed type may need how to convert the values. For those, the release carries what was meant, as data, such as that a column was renamed or how it is filled, and the tool writes the SQL for it into the same file as the rest. So there is still one file, one path and one review. In the automatic mode, a database that does not end at the target's listing is rolled back; in the manual mode, what is left different by the admin's choice is reported instead, and LMconman's own functions may not work against a schema the admin left partly changed, which is the admin's to weigh.

The tool that reads the schema, compares it and writes the file is the largest piece of the whole update system. The agent proposes building it in stages, none of them urgent: the listing and the report of differences, as `lmcmctl db check`; the file written and applied for the common kinds of change; what a release carries for the cases a difference cannot decide; and the manual mode, with its review and its partial updates.

**The users, made clear.** Two kinds were mixed in the agent's last proposal. The database roles exist already and none is added: `lmcm_db_admin`, the owner, which can change the schema, and `lmcm_db_app`, which can only call LMconman's functions. The new ones are system users, accounts on the machine: `lmcm` runs LMconman, and `lmcm-update` owns the files in `/opt/lmcm` and runs the updater, so that LMconman's running process cannot rewrite its own code.

They meet at the passwords. The running LMconman needs only the app role's: checked in the code on 2026-10-24, it never reads `db.adminpw`, which only `install/create_database.sh` and `install/build_schema.sh` use, through `LMCONMAN_DB_ADMINPW`, and which the configuration's loader merely lists among the secrets it knows. Today both passwords sit in `config/.env`, which the account running LMconman reads. Whoever took over LMconman's process could then sign in to the database as the owner and change or drop the schema, past the line the two roles draw. Kept in a file that only `lmcm-update` may read, the owner's password is out of the running LMconman's reach: the machine's file permissions are what make the two roles' separation hold. To check it once built: as `lmcm`, reading that file is refused.

## Added 2026-12-31, against `c82b6f1`: the code moved to `lib/`

At Z's word, *"Next /lib reorganization."*, as settled on 2026-10-24: `lmconman/` is `lib/lmcm/`, the package is `lmcm`, and `lmconman/web/` is `lib/web/`. The folders were moved with `git mv`, and the names in the code, the tests, the scripts, `SOURCES.md` and the manual changed with `sed`, announced first; the lines that needed more than a new name were changed by hand. `config/` is found one folder further up from `config.py`, and the interface beside the package. Uvicorn takes `--app-dir lib`; `install/refresh_models.sh` sets `PYTHONPATH`; the backend's tests get `lib/` from `scratch.py`, so the command that runs them is the same.

**What kept its name**, being no path: the variables `LMCONMAN_*`, the cookie, the browser's stored keys, the export's format, the storage path, and the text in `keys.py` that fingerprints stored keys. The dated notes and the reading log keep the old paths, as history.

**Found on the way.** `.gitignore`, begun from a common template for Python, has a line `lib/`. The files moved by `git mv` stay tracked, but any new file under `lib/` would have been left out of git without a word, so `!/lib/` was added. To check it: `git check-ignore lib/lmcm/new.py` prints nothing.

**Checked.** The web tests, 74; the backend's, 215; the database's; both install scripts' tests, and ShellCheck; the flows, 86; the manual's start command on 8644; `install/refresh_models.sh` from another folder; and the hashes of the vendored files. Not checked: LMconman on 8642 with Z's configuration, which was started from the old folder. The agent also ran `derive.py --help`, which that script reads as the name of a file to write, and left a file `--help` at the root; Z saw it, and it was removed.

## Added 2026-12-31, against `7099da4`: one migration for each update, and releases by tag

Z:

> We need a database migration plan, we should prepare one database migration per update.
>
> Database migrations should be additive and when the app is updated from vX to vY, every migration that were not applied (if someone skipped an update or something) should be applied.
> We can version the first version we are preparing as v0.0.1.

And Z asked the agent to read the workflows of another of Z's projects, where versioning, releases and the website are automated. Nothing below is built; what is not in Z's words is the agent's proposal.

**This replaces part 2** and what followed from it: the listing of the schema, the differences worked out by a tool, and the file it would write. Nobody's database is compared with anything during an update; the migrations that ship with a release say what to do.

**The migrations.**

- **One file for each version**, `db/migrations/0.0.2.sql` and on, written with the change that needs it. A version that leaves the database alone has a file that says so, so that a missing file is always a mistake.
- **0.0.1 has none.** It is the schema as it stands when it is released, and every later file starts from it.
- **The database keeps a table of the migrations applied**, one row for each version, with the time. A fresh install builds the whole schema at once, as now, and records every version up to its own.
- **An update applies every file whose version is not in that table**, the oldest first, up to the version installed. From 0.0.1 to 0.0.4 with two skipped, it applies 0.0.2, 0.0.3 and 0.0.4. It dumps the database first, and runs them in one transaction with the rows that record them, so that an update applies whole or not at all.
- **Additive**: new tables, columns, indexes and settings. Nothing that holds data is dropped, renamed or given another type; a column no longer used stays. A new column may be empty or has a default. **Functions are the exception**, since LMconman does everything through them and they hold no data: a migration may replace one, or drop it and make it again.
- **LMconman checks at its start** that its own version's migration is in the table, and says which command to run when it is not.

**Tests**, run before every release: a database built at the tag `v0.0.1`, with rows in it, and brought forward by every migration has the same schema as a fresh one, and its rows are all there; the same from each release between; a migration that drops, renames or retypes something that holds data is refused; and `VERSION`, the newest migration and the changelog agree. The first catches a change made in the schema's files and forgotten in the migration.

**Updating by hand comes first**: `install/update.sh`, run from the unpacked copy of the new version, as `install.sh` is. It stops LMconman, dumps the database, replaces the program and its packages, applies the migrations and starts it again, and puts the old program and the dump back if the new version does not answer. `lmcmctl` and the update from Administration would then call it.

**Versions and releases, taken from Z's other project:**

- `VERSION`, at the root, is the only place the version is written, and Administration shows it.
- A script opens a version: it sets `VERSION`, begins its section in `CHANGELOG.md` with the commits since the last tag, and begins its migration. It commits, tags and pushes nothing.
- The section in the changelog is the release's text. A release stops if there is no section or its summary is not written.
- Z pushes a tag. `v0.0.1` runs the tests, checks that the tag, `VERSION`, the changelog and the migration agree, builds the archive the installer runs from, and publishes the release. `p0.0.2-beta1` does the same as a prerelease.
- A push to `main` that changes the website publishes it on GitHub Pages. There, unlike in that project, the website and the releases do not depend on each other.

**What the workflows would also settle**: the tests can run on PostgreSQL 16, 17 and 18, and on Python 3.11 to 3.14, which nothing here has done yet.

**Open, for Z:**

1. **Functions as the exception** to additive, as above.
2. **The signature.** Z decided on 2026-10-23 that a key made for this project signs every release. A release published by a workflow would need that key on GitHub, or Z signs the finished archive on Z's own machine and adds the signature to the release. The agent recommends the second: the key then never leaves Z's machine.
3. **The website**: the manual alone, or a front page with the manual behind it.

## Added 2026-12-31, against `7099da4`: Z's answers, and the first part built

Z:

> If we have the second [*the database records which migrations it has, and an update runs every missing one*] we don't need database migration files for the updates that don't need migrations.
> 1. I did not mean additive in only adding but not removing, more in the sense of progressive. The changes are applied in a sequential order.
> 2. We should sign the releases and the updater here on my machine. That should be written into prep-version.md or something.
> 3. We should build the github-pages for this repo and we should use the [Z's other project] model. Manual behind. We can put a few screenshots from our work to the front page. It would look nice. The website should use the themes we created for the app.

**What this changes in the section above.** A version that leaves the database alone has no migration file. The agent had read *additive* as adding only, and that was wrong: a migration may drop, rename or retype anything, and the test that would have refused it is not built. Signing is on Z's machine, and the website has a front page with the manual behind it.

**Built, and not committed:** `VERSION`, `CHANGELOG.md` and `dev/release/version.py`, which begins a version and checks it; `dev/release/prep-version.md`, the steps; the table `migrations` and its function, in `db/migrations.sql`; `install/migrate.sh`; the check at LMconman's start; and the version under Administration's tabs. The update script, the workflows and the website are not built.

**How a forgotten migration is caught.** `tests/db/test_upgrade.sh` builds the database of each released version, puts rows in it, migrates it, and compares the listing of its schema with a new database's. There is no release yet, so today it has nothing to start from and says so. To see that it works, the agent ran it from the last commit in a copy: a column added with no migration failed it, the same column with its migration passed, and a migration that deleted the messages failed it. To repeat the first run here: `LMCONMAN_CONFIG_DIR=.tmp/scratch/config tests/db/test_upgrade.sh HEAD`. It leaves out the order of a table's columns, since a column added later always goes last.

**What rests on that test alone**: nothing but `test_upgrade.sh` notices that a version changed the schema and brought no file, now that a missing file is allowed. It has to run before every release.

**Checked:** the backend's tests, 241; the database's; `test_migrate.sh`, `test_build_schema.sh` and the other install scripts' tests; the release script's, 9; the web tests, 74; the flows; ShellCheck; and the installer's in Debian containers, 88, where a version that changes the database keeps LMconman from starting until `migrate.sh` is run as `lmcm-update`. Not checked: PostgreSQL 16 and 17, and Z's `lmcm_db`, which has no `migrations` table yet. It does not need one until there is a migration; `migrate.sh` makes it.

## Added 2026-12-31, against `7099da4`: `lmcmctl` and the update

Z: *"We are not publishing anything yet. Update script and lmcmctl next. Then the workflows. Then Manual [...] Then website."* And, while it was being built: *"the user should only use lmcmctl or a button on admin panel to update the app."*

The agent had been writing `install/update.sh` as a command for the admin. After Z's second message it is the machinery behind `lmcmctl`, no message sends anyone to a script in `install/`, and the button in Administration is to start the same thing.

**`lmcmctl`**, at the top of `/opt/lmcm`: `status`; `version`; `update FOLDER`, `update revert` and `update log`; `account list` and `account reset-password`; `models refresh`; `config check`, which prints no value; and `db backup`, `db restore` and `db migrate`. As root it becomes `lmcm-update`, and stays root only to update.

**How an update goes.** The new version is made ready in `next/`, packages and all, and tried against the configuration, while LMconman runs; a failure until then changes nothing. Then LMconman is stopped, the database dumped and changed if there is anything to change, the files exchanged, and LMconman started and checked. The version that left stays in `previous/`. When anything fails, it is put back, its database too.

**A power cut.** A journal in `/opt/lmcm/.updating` says how far the exchange is, and a copy of the updater is kept in it. `lmcmctl` is replaced in one step and is there at any moment. After a cut, LMconman does not start by itself, since its files may be of two versions, and `sudo /opt/lmcm/lmcmctl update` puts back the one that was running. To check it: `tests/install/test_update.sh` cuts the exchange off at each command that changes a file, and its undoing at each of its own, 765 ways, and every one ends as it began; and in a Debian container the machine is killed while a migration runs.

**Going back** restores the dump made before the update only when the older version cannot use the database as it is, and says first that everything written since is lost. A dump of the newer state is made before.

**Smaller decisions, the agent's:** `config/packages` remembers where Python's packages came from, for the next update; a service file changed by hand is left as it is, and the update says so; what is installed is listed once, in `install/program.txt`; the `updates` table of the earlier design is a file for now, `/opt/lmcm/updates.log`.

**Found by the tests:** the first `restore_database.sh` could not restore any dump, since `pg_dump` lists the schema `public` and leaves out the command that makes it; and a cut just after `previous/` was made would have kept the version from being put back.

**A slip:** the agent changed `tests/backend/test_ctl.py`, a file it had written minutes before, with `sed`, against the rule on editing.

**Checked:** the installer's test, 136 checks in six containers; the backend's, 249; `test_update.sh`, `test_restore.sh`, and the database's, the scripts' and the release's tests; ShellCheck. **Not checked:** an installation made by hand, which `lmcmctl update` does not update.

**Not built:** downloading a release and checking its signature, which wait for the workflows and the key, so that today `update` takes a folder; the button in Administration; and maintenance mode, without which a reply being written when the update begins is kept as far as it got.

## Added 2026-12-31, against `7099da4`: `update` checks, `upgrade` installs, and releases are made by a workflow

Z, on the section above: *"update FOLDER makes no sense. [...] We should build a system to check if there is an update, download it and apply the updates. [...] We won't do automatic updates but when I run lmcmctl, I want it to check if there's an update. Maybe add lmcmctl upgrade to apply it? Following almost apt?"* The agent proposed the commands below, and building them with the release workflow; Z: *"Yes. I like this plan"*.

**This replaces the commands of the section above.** `lmcmctl` alone says how LMconman is doing and whether there is a later version; `update` only checks, and says what each later version brings; `upgrade` checks by itself, downloads, and installs; `revert` and `log` stand alone. `--prerelease` counts prereleases too. No command takes a folder. What happens once the new version is on the machine is as above, and after an upgrade that was cut off it is `lmcmctl upgrade` that puts the old version back.

**Finding a release** is `lib/lmcm/releases.py`, which the button in Administration is to use too. It asks GitHub for the list of this repository's releases only when one of the three commands is run, signed in to nothing, and names itself `LMconman` with no version.

**Trusting one.** The archive's signature is checked with `gpgv` against `install/release-key.gpg` of the installed LMconman, before the archive is opened, and the version inside has to be the one offered. `gpgv` ends well even when the key has expired, which the agent found by running it, so the code asks for its `GOODSIG` line. `gpgv` is now among what the installer needs; plain Debian 13 does not have it.

**One change from what Z was shown:** the archive, about half a megabyte, is downloaded and checked before the question, not after it, so that what the admin reads before saying yes, whether the database changes among it, comes from the signed release.

**Making one.** `.github/workflows/release.yml` runs on a tag: it checks the version, runs the tests, and leaves a draft with the archive. `dev/release/archive.py` builds the archive from the tag, and on Z's machine compares the draft's with the tag, file by file, before it signs. The steps are in `dev/release/prep-version.md`.

**What running the tests on other versions found.** `dev/release/tests/run.sh` runs them in containers, here as on GitHub. PostgreSQL 16 and 17 pass, which was unproven until now. On Python 3.11 to 3.13, where the machine has no list of file types, the title's font was sent as a file of no known type; fixed in `lib/lmcm/app.py`. And `tests/backend/test_app.py` passed only because another file had built the schema before it; it now builds its own.

**A slip, the same again:** the agent changed `lib/lmcm/releases.py`, which it had written a moment before, with a script and not the `Edit` tool.

**Not checked:** anything against GitHub itself. The names of the fields in its list of releases, and the workflow's own syntax, are from the agent's knowledge; R-043 in `dev/READING-LOG.md` asks to read the documentation, and waits for Z. The first prerelease is the real test. To repeat what was checked: `tests/install/test_install.sh failing updated`, where a made-up GitHub serves releases signed by a made-up key, and `python3 -m unittest discover -s tests/release`.

**Not built:** the button in Administration, and maintenance mode.

## Added 2027-01-01, against `7099da4`: releases after the model of Z's other project

Z, on the section above: *"We should run tests on our end, and sign the archive before pushing the tag. Again, for the new versions, I'm not sure why don't we follow the [Z's other project] model here? I directed you there because there is a lot we can imitate. We won't use gh release create... [...] I did a lot of work before, I want to recycle that work. I feel like you are dragging me to another direction, even though I've been trying to pull this on that direction."*

**What had happened.** The agent had read that project's workflows and release guide once, on 2026-12-31, taken the version file, the changelog and the tags from them, and then designed the release workflow and the way an update is found on its own, without going back to them and without saying that it was leaving them. This time it read the whole of that system first, told Z what would differ, and built it at Z's *"Yes rebuild the release."* The guide, `dev/RELEASING.md`, has the shape of the one in a third project of Z's, as Z asked.

**What it replaces in the section above:** the workflow that ran the tests and left a draft; `dev/release/`, with `version.py`, `archive.py` and `prep-version.md`; the question to GitHub's list of releases; and `--prerelease`. The commands of `lmcmctl`, the signature, and everything that happens once a new version is on the machine are as they were.

**How a release goes now.** `bump-version.sh` opens the version; `make test` runs every test on Z's machine; `make sign` signs the archive there; the signature is committed; the tag is pushed, and that publishes it. Z wants no tests on GitHub, as in almost all of Z's projects. The workflow runs `dev/scripts/check-release.sh`, which runs the same on Z's machine beforehand.

**How an update is found.** The project's website carries a folder, `releases/`, with an index of the releases and their notes, the latest archive, and its signature, as that project's website carries the repository its program updates itself from. Website and repository are one site to GitHub Pages, so each of the workflows publishes both. A prerelease is in no index and is offered to nobody.

**What differs from that project:** the signature, which it does not have; no tests on GitHub, where it runs its own; and no separate line of news, since `lmcmctl update` shows what is written in the changelog.

**How the signature gets there before the tag.** Only the signature is committed, in `dev/signatures/`, and GitHub builds the archive again. That needs the same bytes from two machines, so the archive is made from git's tree, dated by the day in the changelog, and not compressed: 1.3 MB in place of 0.5. Git 2.98 here and git 2.43 on Ubuntu 24.04 gave the same file. If they ever do not, the signature does not match and nothing is published.

**Found on the way.** `.gitignore`, begun from a common template, ignored a folder `site` at the top, so the website would have been left out of git without a word, and the check before a release, which looked at the disk, passed. A rehearsal of the guide in a copy, with the workflow's steps run in Ubuntu, failed on it. Git no longer ignores it, the check looks at the last commit, and a test holds both.

**Checked.** `make test` once through: the four pairs of PostgreSQL and Python, ShellCheck, the service files, and the installer's cases passed, except the two that upgrade, whose made-up release the agent had broken with an edit to the test. With that put right, those two cases and one pair ran again and passed. `make test` has not been run again from its beginning. The steps of `release.yml` and `prerelease.yml` ran on tags of a copy in Ubuntu 24.04, signed with a throwaway key, and those of `pages.yml` in `tests/release/`. To repeat it: `make test`.

**Not checked:** anything on GitHub itself: the actions the workflows use, the settings `dev/RELEASING.md` names, which are from the agent's knowledge until R-043 is read, and the real website. The first prerelease tests the signing and the GitHub release, but not the website or the update, which only a release publishes.

**Not built:** the website, without which a release is refused; the button in Administration; and maintenance mode.

## Added 2027-01-01, against `7099da4`: Z's review of the guide and of `lmcmctl`

Z put the tests before the changelog in `dev/RELEASING.md`, and wrote the list of commands at the top of `lmcmctl` anew, in short phrases that begin with what the command does, to be the style for explaining things. The agent made the guide's references to its steps follow, and the rest of `lmcmctl` follow that style.

**`lmcmctl` alone** displays the version and the commands. Until now it said how LMconman was doing and whether there was a later version, which `status` and `update` still do. **`lmcmctl log`** shows the last 100 lines and says where the log is, as Z asked. The agent took the log to be the upgrades', and added a line on where LMconman's own is, which systemd keeps.

**The key** carries Z's name and email, as Z decided. The guide says how to add them to a key made without; the agent ran those commands on a throwaway key, whose fingerprint stayed the same.

**The website by hand.** Z: *"I should be able to manually deploy the pages."* `pages.yml` could be run by hand already, but refused before the first release. It now publishes the website with an empty list of releases then. Run by hand, `release.yml` still publishes nothing from `main`.

**Checked:** `tests/install/test_install.sh failing updated`, the release's tests and ShellCheck. **Not checked:** the workflow on GitHub.

## Added 2027-01-01, against `269c069`: 0.0.0 until 0.0.1 is begun

Z: *"we need to remove the changelog and set the version to 0.0.0 for a second before we can start preparing the version I think."* The section for 0.0.1 had been opened on 2026-12-31 to build the scripts with, and named the version as begun when it was not.

`VERSION` is 0.0.0, and the section is gone from `CHANGELOG.md`. The file stays, with what it says about itself, since `bump-version.sh` writes into it. The test that the version has its section makes an exception of 0.0.0.

**Found on the way.** The installer's test took the tree to be at 0.0.1 and its made-up release to be 0.0.2, so it would have failed at 0.0.0, and again when 0.0.2 was prepared. Its installation is now 9.0.1 and its release 9.0.2, whatever the tree's version.

**Checked:** `tests/install/test_install.sh failing updated`, `tests/release/`, ShellCheck, and `bump-version.sh 0.0.1 --dry-run`, which lists every commit from the first.
