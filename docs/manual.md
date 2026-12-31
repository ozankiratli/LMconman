# LMconman manual

LMconman, the Language Model Connection Manager, is a web interface for the language models you run on your own network. It talks to the model servers you have already set up -- an OpenAI-compatible server such as llama.cpp, or Ollama -- and lets every person in your household chat with them from a browser, each with an account and chats of their own.

**LMconman is for a local network or a VPN, and nothing else.** Do not expose it, or the model servers it talks to, to the internet.

This manual grows with LMconman. So far it covers installing LMconman, with its installer or by hand, and removing it; what a connection to a model server needs, and the other settings; signing in with Nextcloud; and some of the features.

## What you need

- **A machine on your network** to run LMconman, which can reach your model servers. The people using LMconman reach LMconman; only LMconman needs to reach the model servers.
- **Python 3.11 or newer**, with its `venv` module.
- **PostgreSQL 16 or newer**, with its `psql` and `pg_dump` clients.
- **A reverse proxy serving HTTPS**, recommended. Browsers allow the microphone only on pages served over HTTPS or from `localhost`, so without it, speaking to a model is not available; uploading a recording still works.

There are two ways to install it. **The installer** does everything on a machine that runs systemd, and leaves LMconman running as a service, under a user of its own that cannot read the database owner's password. It is tested on Debian 13. **By hand**, you do the same steps yourself, in a folder of your choice, on any system or to develop LMconman.

## Installing with the installer

**Install Python and PostgreSQL first**; the installer uses them, and does not install them. On Debian:

```
sudo apt install postgresql python3-venv
```

**Run the installer** from an unpacked copy of LMconman, in any folder of that machine:

```
sudo install/install.sh
```

It checks the machine first, and names everything that is missing. Then it asks its questions, shows what it is about to do, and changes nothing until you say yes. `sudo install/install.sh --check` only checks, and changes nothing at all.

**What it asks.** The address people will type to reach LMconman is the one answer it cannot do without: `https://` and a name, such as `https://lmconman.example.lan`, the one your reverse proxy will serve. Enter accepts the answer shown for everything else. For a password or a secret, Enter has the installer make one, and never shows it. It also asks where people's files and the database's dumps are to be kept, where Python's packages come from, and whether people sign in with Nextcloud.

**Answering in a file instead.** Copy the template, fill it in, and run the installer; it asks only for what is left empty. With `--yes` it does not ask whether to go on.

```
install -m 600 install.config.template install.config
```

What you type is saved in `install.config` too, the passwords included, so the file is readable by you alone. The installer removes it once LMconman is confirmed working.

**If it stops,** it says why and at which step. Put that right and run the same command again: it goes on from there, with the answers and secrets it has. It does not overwrite or delete what it did not make. A folder that is not empty, a database with tables in it, or a user who is there already and can sign in, makes it stop.

**A database on another machine** has to be created there first. Give its address as the database's machine, and the installer stops with the command that creates the database; run that, then the installer again.

**When it is done,** two things are left:

1. Have your reverse proxy serve the address from `http://127.0.0.1:8642`. *Behind Apache* below shows how with Apache.
2. Open the address and make the first account at once. It is the administrator's, whoever makes it.

**Where everything is:**

| What | Where | Who can read it |
|---|---|---|
| LMconman itself | `/opt/lmcm` | everyone; it belongs to the system user `lmcm-update` |
| its settings and secrets | `/opt/lmcm/config/config.yml` | `lmcm-update`, and `lmcm`, the system user LMconman runs as |
| the database owner's name and password | `/opt/lmcm/config/.env` | `lmcm-update` |
| people's files | `/var/lib/lmconman/storage`, unless you chose another folder | `lmcm` |
| the database's dumps | `/var/backups/lmcm`, unless you chose another folder | `lmcm-update` |
| the service, and the refresh with its timer | `lmcm.service`, `lmcm-refresh.service` and `lmcm-refresh.timer` in `/etc/systemd/system` | everyone |

**Keep a copy of `/opt/lmcm/config`** somewhere safe. Without `connections.encryption_key`, the keys of your model servers have to be entered again.

**To change a setting,** edit `config.yml` and restart LMconman:

```
sudoedit /opt/lmcm/config/config.yml
sudo systemctl restart lmcm
```

LMconman may write only to its storage folder. If you change `storage.root_path`, make the new folder for the user `lmcm`, and name it in `ReadWritePaths=` in `/etc/systemd/system/lmcm.service` too, followed by `sudo systemctl daemon-reload`.

**To see how it is doing:**

```
systemctl status lmcm
sudo journalctl -u lmcm
```

The installer is not how LMconman is updated: run again, it says LMconman is already installed, and changes nothing.

## Installing by hand

Run every command below from LMconman's folder, in this order.

### 1. The Python environment

LMconman's Python packages live in a virtual environment of their own, in the folder `.venv`, which git ignores:

```
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r install/requirements-hashes.txt
```

`install/requirements.txt` lists every package, pinned to the version LMconman is tested with. `install/requirements-hashes.txt` is the same list with the checksum of every file PyPI offers for each, so that `pip` refuses a file that is not the one it should be.

### 2. The configuration files

LMconman's settings and secrets live in the folder `config/`, which git ignores, because what is in it holds secrets. Make the folder, readable by you alone, and copy both templates into it:

```
mkdir -m 700 -p config
cp config.yml.template config/config.yml
cp .env.template config/.env
chmod 600 config/config.yml config/.env
```

- `config/config.yml` holds the settings and the secrets LMconman runs with. *Configuration* below explains each one.
- `config/.env` holds the name and the password of the role that owns the database, and nothing else. Only the scripts that create the database and build its schema use them, and they are read from nowhere else. LMconman itself runs without them, so the user it runs as does not need to be able to read this file.
- **While developing LMconman,** its other secrets can be kept out of `config/config.yml`, so that it can be read and shared safely: one left empty there is read from `config/.env`, as `LMCONMAN_DB_PASSWORD`, `LMCONMAN_STATE_SECRET`, `LMCONMAN_CONNECTION_KEY`, `LMCONMAN_NEXTCLOUD_CLIENT_ID` or `LMCONMAN_NEXTCLOUD_CLIENT_SECRET`. The user LMconman runs as must then be able to read `config/.env`.
- **To keep the configuration somewhere else,** set the environment variable `LMCONMAN_CONFIG_DIR` to that folder. LMconman and the scripts in `install/` then read `config.yml` and `.env` from there instead of from `config/`.

**Make the storage folder,** the one `storage.root_path` names, for the user LMconman runs as. For yourself, and the template's folder:

```
sudo install -d -m 700 -o "$(id -un)" -g "$(id -gn)" /var/lib/lmconman/storage
```

### 3. Making a secret

LMconman needs several secrets: two database passwords, the secret that signs sign-in cookies, and the key that encrypts your model connections' keys. Make each one with this command, which prints a new random secret of 43 characters every time it runs:

```
openssl rand -base64 32 | sed 's/=*$//'
```

or

```
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Run it once for each of these in `config/config.yml`, and paste each result between the quotes:

- `db.password`, the password of the role the backend connects as;
- `auth.state_secret`, which signs the cookies used while someone signs in;
- `connections.encryption_key`, which encrypts your model connections' keys.

And once for `LMCONMAN_DB_ADMINPW` in `config/.env`, the password of the role that owns the database, pasted after the `=`.

`config/.env` takes one `KEY=value` per line, with no spaces around the `=`. Quotes around a value are removed, and nothing else in the file is interpreted; lines starting with `#` are comments.

`nextcloud.client_id` and `nextcloud.client_secret` in `config/config.yml` stay empty until you set up Nextcloud sign-in; Nextcloud gives you both.

Never use the same secret twice, and never paste one anywhere but its file.

### 4. The database

LMconman uses a database, `lmcm_db` by default, and two PostgreSQL roles:

- **the owner**, `lmcm_db_admin` by default, which owns the database and is used to build and update its schema;
- **the app role**, `lmcm_db_app` by default, which the running backend connects as. It cannot change accounts, sessions or roles directly; the database's own functions do that, and check the rules as they do.

**Create them** with `install/create_database.sh`, giving it the options `psql` needs to connect as a PostgreSQL superuser:

```
install/create_database.sh -U postgres
```

It takes the database's name and the app role's name and password from `config/config.yml` (`db.dbname`, `db.user` and `db.password`), and the owner's name and password from `config/.env` (`LMCONMAN_DB_ADMINUSER` and `LMCONMAN_DB_ADMINPW`). It prints none of the passwords, and passes the passwords to `psql` in its environment, never on the command line. Run it as yourself, not through `sudo -u postgres`: it reads `config/`, which only you can read.

The options are `psql`'s own. If PostgreSQL runs on another machine, add `-h` and its address; it must be the server `db.host` and `db.port` name.

**Where PostgreSQL lets in its superuser only as the system user `postgres`,** as it does on Debian, `-U postgres` is refused. Run it like this instead:

```
sudo install/create_database.sh --system-user postgres -d postgres
```

It reads the configuration as root and runs `psql` as `postgres`, which has to be able to read LMconman's `db/` folder; a home folder others cannot open is in its way.

The script creates the two roles and the empty database, owned by the owner role, which only the two roles may connect to. If a name or a password is empty, it stops before connecting, and says which.

It is meant to run once. Run again, it stops at the first role that already exists.

**Check that the app role can connect:**

```
psql -h localhost -U lmcm_db_app -d lmcm_db -c 'SELECT current_user;'
```

It asks for the app role's password, and answers `lmcm_db_app`.

### 5. The schema

**Build the schema** in the new database with `install/build_schema.sh`, which connects as the owner role, to `db.host` and `db.port`:

```
install/build_schema.sh --rebuild
```

It destroys everything in the database's schema before building it again, so it never does anything without `--rebuild`, and it asks first:

1. It says which database it is about to change, and how many tables it has.
2. It dumps the whole database into the folder `db.backup_path` names, or, when that is not set, `db/backups/` inside `storage.root_path`. It makes the folder if it is not there, and stops if the dump fails. The dump is readable by you alone. A dump can be restored with `pg_restore`.
3. It asks you to type the database's name, and stops unless it matches. In a script, give the name with `--confirm-db NAME` instead.
4. It builds the schema and seeds it in one transaction, so if anything fails, the schema stays as it was.

Seeding adds what an installation needs: Nextcloud as a way to sign in, and the switch for self sign-up, starting from `auth.allow_auto_signup`. To add what is missing without rebuilding, run `install/build_schema.sh --seed`; it leaves everything already there as it is, so a setting the admin has changed keeps its value.

The owner's name and password are `LMCONMAN_DB_ADMINUSER` and `LMCONMAN_DB_ADMINPW` in `config/.env`.

### 6. The scheduled refresh

LMconman checks every connection every 30 minutes, to keep each server's list of models up to date; the admin can also refresh them at once. The check runs from cron, as the user LMconman runs as. Add this line with `crontab -e`, with LMconman's folder in place of `/path/to/LMconman`:

```
*/30 * * * * /path/to/LMconman/install/refresh_models.sh
```

It prints nothing when all goes well. A server that does not answer is not an error of the refresh: it is recorded as that connection's last check, for the admin to see.

### 7. Starting LMconman

From LMconman's folder:

```
PYTHONPATH=lib .venv/bin/python -m lmcm
```

It listens at the address and port of `server.host` and `server.port`, until it is stopped with Ctrl+C.

Then open the address in `server.public_url` in a browser. The page asks for an account; the first account made is the administrator's. Open LMconman at that address and no other: the backend refuses a change sent from a page at any other address, so a page opened at the bare port, while `public_url` names your reverse proxy's address, shows the sign-in card but cannot sign in.

### 8. As a service

To have systemd start LMconman with the machine, copy the three files in `install/systemd/` into `/etc/systemd/system`. They are written for the installer's folder and user, so in the copies change:

- `/opt/lmcm`, everywhere in `lmcm.service` and `lmcm-refresh.service`, to LMconman's folder;
- `User=` and `Group=`, in both, to the user LMconman runs as and that user's group;
- `ReadWritePaths=`, in `lmcm.service`, to `storage.root_path`;
- `ProtectHome=yes`, in both, to `ProtectHome=read-only`, if LMconman's folder is in a home folder.

Then start them:

```
sudo systemctl daemon-reload
sudo systemctl enable --now lmcm.service lmcm-refresh.timer
```

The timer runs the scheduled refresh, so remove its line from cron.

## Behind Apache

With Apache on LMconman's machine, people reach LMconman over HTTPS at a name of its own, and LMconman itself listens only on that machine. These steps are for Debian. Your network's DNS has to lead the name to the machine, and you need a certificate for it that your household's devices trust.

**1. Turn on the modules it needs:**

```
sudo a2enmod ssl rewrite proxy proxy_http
```

**2. Write the site** into `/etc/apache2/sites-available/lmconman.conf`, with your own name in place of `lmconman.example.lan`, and your certificate's files:

```
<VirtualHost *:80>
    ServerName lmconman.example.lan
    RewriteEngine On
    RewriteRule ^ https://%{SERVER_NAME}%{REQUEST_URI} [END,NE,R=permanent]
</VirtualHost>

<VirtualHost *:443>
    ServerName lmconman.example.lan

    ErrorLog /var/log/apache2/lmconman-error.log
    CustomLog /var/log/apache2/lmconman-access.log combined

    SSLEngine On
    SSLCertificateFile /etc/letsencrypt/live/lmconman.example.lan/fullchain.pem
    SSLCertificateKeyFile /etc/letsencrypt/live/lmconman.example.lan/privkey.pem
    SSLProtocol -all +TLSv1.2 +TLSv1.3

    ProxyPreserveHost On
    ProxyRequests Off
    # In seconds: longer than any connection's answer timeout.
    ProxyTimeout 600

    ProxyPass        / http://127.0.0.1:8642/
    ProxyPassReverse / http://127.0.0.1:8642/
</VirtualHost>
```

**3. Turn the site on:**

```
sudo a2ensite lmconman
sudo apache2ctl configtest
sudo systemctl restart apache2
```

**The address must be the one in LMconman's configuration.** `server.public_url` is `https://` and the site's name, with nothing after it, or LMconman refuses to sign anyone in.

**`ProxyTimeout`** is how long Apache waits while LMconman sends nothing, as when a model thinks before its first word, or a reply waits in line. After that it cuts the page off. The reply is not lost: LMconman goes on writing it, and it is there when the conversation is opened again. A connection's answer timeout is 300 seconds unless you change it; if you set a longer one, or requests wait long in line, raise `ProxyTimeout` above it.

**LMconman sends its own security headers,** so the site sets none.

### The certificate

**With a domain of your own,** Let's Encrypt gives certificates that devices trust already. LMconman should not be reachable from the internet, so prove that the domain is yours with the *DNS-01* challenge: the program that asks for the certificate puts a record into the domain's DNS, and nothing on the internet has to reach your machine. It suits a DNS provider with an API, so that the certificate can renew itself. Anyone who gets the API's credentials can change your DNS, so use ones that may change as little as possible. If you already have a certificate for other names of that domain, LMconman's name can be added to it, and the site then names that certificate's files.

**Without one,** make a certificate authority of your own, once, and have it sign LMconman's certificate. Each device must then be told to trust the authority. Do this in a folder only you can read. The first command makes the authority, and asks for a passphrase that protects its key:

```
openssl req -x509 -newkey rsa:3072 -days 3650 -subj "/CN=Home certificate authority" \
  -addext "keyUsage = critical, keyCertSign, cRLSign" -keyout ca.key -out ca.crt
```

The second makes LMconman's certificate, for a year, with your own name in both places, and asks for that passphrase:

```
openssl req -x509 -CA ca.crt -CAkey ca.key -newkey rsa:2048 -noenc -days 365 \
  -subj "/CN=lmconman.example.lan" -addext "subjectAltName = DNS:lmconman.example.lan" \
  -addext "basicConstraints = critical, CA:FALSE" -addext "extendedKeyUsage = serverAuth" \
  -keyout lmconman.key -out lmconman.crt
```

Then put it where Apache finds it:

```
sudo install -D -m 644 lmconman.crt /etc/ssl/lmconman/lmconman.crt
sudo install -D -m 600 lmconman.key /etc/ssl/lmconman/lmconman.key
```

In the site, `SSLCertificateFile` is then `/etc/ssl/lmconman/lmconman.crt`, and `SSLCertificateKeyFile` is `/etc/ssl/lmconman/lmconman.key`. Before the year is over, repeat the last two steps and restart Apache.

**Give each device `ca.crt`,** and have it trust that file as a certificate authority; its system's or browser's settings say how. Never give anyone `ca.key`: whoever has it, and its passphrase, can make a certificate for any site, which those devices would trust.

## Removing LMconman

These commands remove what the installer made, with the names and folders it uses unless you chose others. After installing by hand, use your own in their place.

**This deletes everyone's chats and files.** To keep them, copy the storage folder and `/opt/lmcm/config`, and dump the database:

```
sudo -u postgres pg_dump -Fc lmcm_db > lmcm_db.dump
```

**1. Stop LMconman, and remove its service:**

```
sudo systemctl disable --now lmcm.service lmcm-refresh.timer
sudo rm /etc/systemd/system/lmcm.service /etc/systemd/system/lmcm-refresh.service /etc/systemd/system/lmcm-refresh.timer
sudo systemctl daemon-reload
```

**2. Remove the database and its two roles:**

```
sudo -u postgres dropdb lmcm_db
sudo -u postgres dropuser lmcm_db_app
sudo -u postgres dropuser lmcm_db_admin
```

**3. Remove its files, and the dumps:**

```
sudo rm -r /opt/lmcm /var/lib/lmconman /var/backups/lmcm
```

**4. Remove its two system users:**

```
sudo userdel lmcm
sudo userdel lmcm-update
```

Then take its address out of your reverse proxy, and, if people signed in with Nextcloud, LMconman out of Nextcloud's OAuth 2.0 clients. Python and PostgreSQL stay.

## Settings

### Connections

The admin adds the model servers LMconman uses. A connection has a name, a base URL, a key if the server takes one, and a protocol, which LMconman detects when it is left empty.

**Servers of one's own.** Anyone signed in can also add model servers of their own, in profile settings' *Connections* tab, such as a Raspberry Pi at their desk. Each is a connection like the household's, with the same check, models table and *Find out*, which only its owner sees and uses. Its models follow the household's in the owner's model picker, marked *[Personal]*, and are in no one else's list, the admin's included. Names are kept apart within each: two people may each have a *pi*, and so may the household. An account's servers go with it when it is deleted, and the scheduled refresh checks them with the household's. In *Administration*, under *Connections*, *Members' own servers* lists every account's servers with their owner, address and models, never the key, and *Remove* takes one away after asking; the admin cannot change one. Its switch, *Members can add their own model servers*, is on from the start. LMconman's machine is what connects to a server, so while it is on, anyone signed in can have it send requests to an address they type. While it is off, people keep checking, testing, using and removing the servers they have, but cannot add one, try one, or change one's address.

**One server, more than one connection.** A server can be added more than once, by the household and by people as their own, as long as each connection has a key of its own or none; llama.cpp's server takes several keys. A second connection does not make a server answer more at once: how many models it keeps loaded, and how many requests each answers at the same time, are the server's own settings, such as llama.cpp's `--models-max` and `--parallel`.

**The base URL** is what the protocol's paths are added to:

- **an OpenAI-compatible server**, llama.cpp's among them: the address its API is under, which usually ends in `/v1`, such as `http://pi.example.lan:8080/v1`;
- **Ollama**: the server's own address, without `/v1`, such as `http://box.example.lan:11434`. Ollama also serves the OpenAI-compatible API under `/v1`, and an address ending in `/v1` works too, but then LMconman cannot read what each model can do from Ollama's own reports.

**Two timeouts**, in seconds, which the admin sets for each connection: how long LMconman waits for the server to accept a connection, 60 by default, and how long it waits for each answer, 300 by default. A server on a small machine, or one that loads a model before it answers, may need more.

**Requests at a time**, set for each connection by whoever manages it, is how many requests LMconman sends its server at once: chat replies, transcriptions, and Find out's tests. Empty, as it starts, sends every request as it comes. With a number, that many go at once and the rest wait their turn in LMconman, in the order they came; a reply waiting says *In line* and how many requests are ahead of it, the ones with the server included. Each connection has its own line, so a household connection and a personal one to the same server do not wait for each other, and another program using the same server is in neither. The wait does not count against the timeouts, which start when a request is sent. LMconman keeps its lines in its own process, so it runs as one, as *Starting LMconman* shows.

**A server's own line.** A server, or a gateway in front of one, that keeps a line of its own can tell LMconman a reply's place in it. LMconman sends each chat on the OpenAI-compatible protocol with the header `X-Queue-Place: 1`. While the request waits, the server sends a comment line in the event stream, `: queue-place 2`, the number of requests ahead of it, the one being answered included, whenever the number changes and more often than the connection's answer timeout, and `: queue-place 0` when its turn comes; the reply follows as usual. The reply shows the place as it shows LMconman's own, and the wait does not count against the answer timeout, which counts from the turn. An error once the turn has come, the stream having begun, is sent as `: queue-error` and a JSON object, `{"status": 400, "error": {"message": "..."}}`, which LMconman records as it would that status and error. A server that keeps no line ignores the header. LMconman's repository carries two gateways that keep such a line, in `utils/`: llama-gw, in front of llama.cpp's server, and hailo-gw, for a Hailo-10H NPU; each has its manual there.

**A reply is written apart from the page.** Once a message is sent, its reply is written and kept whatever the page does: opening another conversation, a new chat or another screen, or closing the page, leaves it going, and the list marks its conversation until it is done. Opening the conversation again, on any page signed in to the same account, shows the reply as it comes. *Stop* stops a reply, keeping what had arrived, marked as stopped, and deleting its conversation stops it too. A conversation has one reply being written at a time, so its next message waits until the reply is done; other conversations can send meanwhile, and their replies wait in the lines above. A reply is kept even when the session that sent it ends first, by signing out or otherwise, and keeps its model's name when the model is removed while it is written. A reply still being written when LMconman stops is kept as stopped, with what had arrived.

**The key** is sent to the server as a bearer token. LMconman stores it encrypted with `connections.encryption_key`, and never shows it again; it can be replaced or removed. If that secret changes, every saved key has to be entered again. A key can be in one connection only, the household's or anyone's own, whatever address it is given with: one already in use is refused when a connection is added and when a key is changed, and is free again once its connection has another key or is removed. LMconman tells keys apart by a fingerprint it keeps beside each, made with the same secret, without opening them.

**What a model can do**, chat, read images, or transcribe speech, and its context window, come from the server where it says: Ollama reports what each model can do, and llama.cpp which models read images and their windows, for the model a server was started with, or, for a router, for each model it has loaded when the connection is checked. What a server reported stays when a later check finds it says nothing, as a router says nothing of a model it has since unloaded. The admin sets the rest, and can override anything the server reports.

**Find out**, a button beside each of a connection's models, tests what the server does not report and the admin has not set, and *Find out all*, at the head of that column, does it for every model: whether a model chats, by asking it for a reply one token long; whether it reads images, by sending it a plain picture of one color, and after it the question which color, twice, with two colors chosen at random; and, on an OpenAI-compatible server, whether it transcribes, by sending it a recording of about ten seconds, a computer voice reading two sentences in English, to transcribe. A model reads images when it names both colors, so the test holds whether a server refuses a picture a model cannot read or drops it. A model transcribes when its transcript has at least half of the words that were spoken, in their order, compared without case or punctuation; that share is the transcript's accuracy. A model known not to chat, or whose chat test fails, is not sent a picture. What a test finds is recorded as tested, and counts where nothing else says: *Yes* when the model does it, and *No* when the server refuses the request, with HTTP 400, 404, 405, 415, 422 or 501, the model names a picture's color wrongly, or its transcript has less than half of the words. A failure that says nothing of the model, a server out of reach, a timeout, a key refused or a server error, records nothing. Each test's line shows what the server answered, what the model said of the picture, or its transcript, and a transcript's line gives its accuracy. *Find out all* tests only what nothing says yet; a model's own *Find out* tests it again, everything its server does not report and the admin has not set, and what it finds replaces what was tested before. The tests run one model after another, every test of a model before the next model's, its window's included, and each loads its model on the server, as any request does, so on a server that holds one model at a time they can push out a model someone is using. After a model's tests, the connection is checked again while that model is loaded, so that a llama.cpp router reports what it knows of it.

**Finding a window.** Last of a model's tests, on an OpenAI-compatible server, Find out searches for its window when it chats and nothing gives the window: not set here, and not reported, even by the check after its tests. The dialog asks for a guess, 4096 tokens unless you change it. Each try is a prompt of plain words, asking for a reply one token long. The first try is as long as the guess; after a prompt the server takes, the next is six times as long, and after one it refuses, a third as long, until one taken and one refused lie on either side of the window. Then each try is halfway between the longest taken and the shortest refused, until the two are less than 5% of the longest taken apart, or one token. A server's refusal with a status in the 400s means a prompt was too long; any other failure, a server error, a timeout or a server out of reach, ends the search, and nothing is recorded. The window recorded is the longest prompt the server took, in the tokens the server counted for it, or, where its answer gives no count, in LMconman's own estimate, a token for every 4 bytes; so it lies within 5% below the real window, give or take how far the estimate is off. It is shown as *tested* in the window's field, and counts where neither you nor the server give one. A server that takes every prompt up to 1,048,576 tokens has no window found, and one that cuts a long prompt short rather than refusing it cannot have its window found this way. Its line gives the window and the number of tries, usually fewer than ten from a guess within four times of the window.

**On, and Remove**, beside each model, are for models no one should use. A model that is off leaves everyone's lists, the model picker and *Transcribe* among them, and a conversation that uses it cannot send until it is on again; a check of the connection keeps it off. *Remove* takes a model out of LMconman, with what was set and found out for it, after asking. Conversations that used it keep their messages, and go on with another model. A check of the connection, or *Refresh all*, adds it again, as a new model, while its server lists it, so *Remove* is for a model a server no longer has, such as one renamed, and *Off* for one it still has.

**The model picker** shows a green tick on each model its server says is loaded, asking the servers each time it opens, a few seconds at most: llama.cpp's router tells, by each model's status in its model list, and so does hailo-gw, by the list of loaded models in its health check. Other servers, Ollama among them, do not, and their models show no tick. A model that reads images shows an image.

**The context meter** shows how many tokens the conversation and the message being written take, out of the model's window. The count is exact for a llama.cpp server started with one model, which counts a request before it is sent; LMconman finds this when it checks the connection. For any other server, and when the server does not answer the count, it is an estimate, a token for every four bytes of text, and is marked as one. For an Ollama model whose window the admin has not set, the meter assumes 4096 tokens and says so; a window the admin sets is sent to Ollama with every request, so that the meter and the server agree. For other servers, a window neither reported nor set is unknown, and the meter shows the count alone.

**A model's reasoning** is kept with its reply and shown apart from the answer when the server sends it apart: Ollama's `thinking`, and llama.cpp's `reasoning_content`. LMconman sends no reasoning options, so the server's own settings decide.

**Speech** is transcribed by a model on a server with the OpenAI-compatible transcription endpoint, `/audio/transcriptions` under its base URL; Ollama has none. A plain OpenAI-compatible server does not say which of its models transcribe, so the admin marks them, or lets Find out test them. A model marked as not transcribing, or on an Ollama connection, is not asked. Audio up to `storage.max_upload_mb` is taken as WAV, FLAC, Ogg, WebM, MP4 or MP3. A file transcribed on the *Transcribe* screen is kept with its transcript among the person's files; a recording made with the microphone in the chat box is transcribed into the message and not kept.

### Appearance

The *Appearance* tab in profile settings sets the text size: small, medium, large or huge. It is kept in the browser and not with the account, so a phone and a desktop can differ, and everyone who uses the same browser has the same size. The sizes are measured from the browser's own default text size, so a larger default there makes all four larger.

**A custom theme** is turned on in the same tab, and is kept with the account. It starts as a copy of the theme in use, and every color in it can be changed: eight main ones first, and the rest under *More colors*. A color's square opens its picker: sliders for its hue, saturation and lightness, and its code, such as `#40e0d0`, to type or paste. The page behind shows the color as it is picked; *Save* keeps it, and *Cancel*, or a press outside the picker, goes back. The colors left alone follow the ones changed, and are kept readable; a color picked by hand is never refused, and a line beside it says where it is hard to read. *Reset* beside a color, or *Reset all colors*, goes back to the theme it started from. While the custom theme is on, the light and dark button, which shows the theme in use, goes light, dark, custom, and high contrast is not available in the last. Turning it off keeps its colors for the next time. To start from another theme, reset all the colors, turn it off, choose the theme, and turn it on again.

## Signing in with Nextcloud

People can sign in with their Nextcloud account, instead of a password or as well as one. To set it up:

1. **Register LMconman in your Nextcloud.** As a Nextcloud administrator, in Nextcloud's administration settings under Security, register LMconman as an OAuth 2.0 client, with LMconman's callback address as its redirection address: `server.public_url` followed by `/auth/nextcloud/callback`, such as `https://lmconman.example.lan/auth/nextcloud/callback`. It must match LMconman's `nextcloud.redirect_uri` character for character. Nextcloud gives the client an id and a secret.
2. **Configure LMconman.** Set `nextcloud.instance_address` to your Nextcloud's address, and the client's id and secret as `nextcloud.client_id` and `nextcloud.client_secret`. Make a secret for `auth.state_secret`, as in *Making a secret*, turn on `auth.nextcloud_login`, and restart LMconman.
3. **If your Nextcloud runs behind Apache,** Apache must pass the `Authorization` header on to Nextcloud, which needs its `mod_headers`, `mod_rewrite` and `mod_env`, as Nextcloud's manual on OAuth2 says. Without them, LMconman cannot learn who signed in, and says that Nextcloud did not answer as it expects.

How people use it:

- **On the sign-in card,** *Sign in with Nextcloud* goes to your Nextcloud and back. Nextcloud may ask the person to allow LMconman first; Nextcloud's manual on OAuth2 describes how an administrator lets a trusted application skip that. A person whose Nextcloud account is connected to an account here is signed in.
- **Someone new,** while sign-up is open, chooses a username and has an account with no password, which they can add in profile settings. While sign-up is closed, they are told to ask the administrator for an account.
- **In profile settings,** anyone signed in can connect their account to their Nextcloud account, and disconnect it again, unless Nextcloud is the account's only way in. Profile settings show the Nextcloud user it is connected to. An administrator cannot connect someone else's account.
- **What LMconman keeps:** the Nextcloud user's id. A token from Nextcloud's OAuth 2.0 is not limited in what it may do: it gives full access to the person's Nextcloud account, which is why Nextcloud's manual advises against using Nextcloud to sign in to other services. LMconman uses the token once, to learn who signed in, and keeps nothing of it.

### Configuration

`config/config.yml` explains each setting where it is set. In short:

- **server:** the address and port the backend listens on, behind your reverse proxy (8642 by default); and `public_url`, the address people type to reach LMconman. It must be exactly the address in the browser's bar, scheme, host and port: LMconman refuses a change sent from a page at any other address.
- **db:** where PostgreSQL is, the database's name (`dbname`), and the app role (`user`, `password`). The role that owns the database is not here but in `config/.env`, as `LMCONMAN_DB_ADMINUSER` and `LMCONMAN_DB_ADMINPW`; it is not an LMconman admin account. `backup_path` is the folder the dumps `install/build_schema.sh` makes go into, as a full path; the template leaves it commented out, and they then go into `db/backups/` inside `storage.root_path`. A dump holds everything in the database, so keep that folder where only the person who maintains the database can read it.
- **storage:** `root_path`, the folder where people's files are kept: attached and imported images, audio files sent to be transcribed, and transcripts. Each account gets a folder inside it, named by the account's id. The folder must exist, and the user LMconman runs as must be able to write to it. `max_upload_mb` is the largest file one may upload, in megabytes, 25 when it is not set; a larger one is refused as it arrives. Images are taken as PNG, JPEG or GIF, recognized by their content rather than their names.
- **auth:**
  - `password_login` and `nextcloud_login` turn each way of signing in on or off. If both are off, password sign-in is turned on anyway, so that nobody is locked out. With Nextcloud sign-in on, password sign-in may be turned off.
  - `allow_auto_signup` is whether people may create their own accounts. It is only the starting value: once LMconman runs, the admin changes it in Administration.
  - `state_secret` signs the short-lived cookies used while someone signs in.
  - the session cookie's name, whether it is sent over HTTPS only (it should be), and how long a session lasts: 180 days, with or without use, by default.
- **nextcloud:** for signing in with Nextcloud. `instance_address` is your Nextcloud's address, as people's browsers reach it. The three sign-in addresses, `authorize_url`, `token_url` and `profile_url`, are made from it, and the template leaves them commented out; uncomment one only to change it. Browsers open `authorize_url`, and LMconman's machine calls the other two, so if that machine reaches your Nextcloud at a different address, set those two. If your Nextcloud is not set up with pretty URLs, uncomment `authorize_url` and `token_url` and add `/index.php` after your Nextcloud's address in both. `client_id` and `client_secret` come from registering LMconman as an OAuth 2.0 client in your Nextcloud. `redirect_uri`, the address Nextcloud sends people back to, is `server.public_url` followed by `/auth/nextcloud/callback`, and is the redirect address to register there; the template leaves it commented out, and if you uncomment it to change it, it must match the registered address character for character. *Signing in with Nextcloud*, above, describes the registration.
- **connections:** `encryption_key` encrypts the keys of your model connections in the database, so that a dump or backup of the database alone does not hold them. If you lose it, every connection's key has to be entered again.

## Features

### Searching

*Search all chats*, in the middle of the top bar, or *Search* in the list of conversations on a phone or in a narrow window, looks through every one of a person's own conversations: their titles, and every message in them, in every version. A conversation is found when its title, or one of its messages, holds every word typed, in any order, in capitals or not; a part of a word counts, and a model's reasoning is not searched. The 50 most recently changed are listed, each with up to three of the messages found. *another version* marks a message the conversation does not show now, because it was edited or regenerated since; opening it switches the conversation to that version. The search runs on LMconman's own database, and what is typed is not written to the server's log of requests.

### Files

*Files*, under the list of conversations and in profile settings, lists a person's own files, newest first: the images attached to their chats or imported with them, the audio files they transcribed, and the transcripts. It gives their number and size together, and filters them by kind, or to the images no chat uses. *Download* and *Delete* are beside each file, and *Delete selected* deletes the ones ticked.

**Deleting a file** asks first, and says when messages use it. A message that held a deleted image keeps its text, and one that held nothing else says *Image deleted*. The image is gone from every version of the messages it was in, and is not sent to a model again. Neither the file nor its place in a message can be brought back.

**Deleting a chat** keeps its images, unless *Also delete its images* is ticked in the dialog that asks. It is offered when the chat has images no other chat uses, in any version of its messages; an image another chat uses is kept either way.

### Exporting and importing chats

*Export*, beside *Rename* and *Delete* in the list of conversations, which show on a conversation pointed at, or on a touch screen on the open one, downloads that conversation; *Export* under a reply downloads the reply with the message it answers; and *Your chats*, in profile settings, downloads every conversation at once. *Choose messages*, in the export of a conversation or a reply, lists the conversation's questions, each with its reply, to search and tick, and *Choose chats*, in the export of a conversation and in *Your chats*, lists the conversations by title the same way; what is ticked stays ticked while the search hides it, and is downloaded in one file. Each export comes in two forms:

- **JSON** holds every version of every message, the edited and regenerated ones too, each with its time, the names of its model and connection, its reasoning, and its images, inside the file. It is the form LMconman imports.
- **Markdown** holds what the conversation shows: its title, and each message on the path shown, under who wrote it and when, in UTC, a reply's reasoning quoted before it. An image is named, not included.

**Import**, in *Your chats*, takes a JSON file LMconman exported, here or on another LMconman, and adds each conversation in it to one's own as a new one; nothing already there is changed. The conversations and their messages keep their times, and are listed by when they last changed. Each conversation takes the model of the same name on a connection of the same name, the household's before one's own, when there is one; otherwise it has none until one is chosen in it. Replies keep the names of the models that wrote them. A reply's export comes back as a conversation of two messages, and chosen messages as one conversation, each following the one chosen before it. An export of chosen messages holds only the versions shown. A file is imported whole or not at all.

**The upload limit**, `storage.max_upload_mb`, applies to an import, and an image takes a third more room in a JSON export than on disk. An export of everything with many images can be larger than the limit, and is then refused. Conversations exported one at a time make smaller files, and a larger limit lets a larger file in.
