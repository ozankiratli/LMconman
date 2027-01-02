# LMconman manual

LMconman, the Language Model Connection Manager, is a web interface for the language models you run on your own network. It connects to the model servers you already have: Ollama, or any OpenAI-compatible server, such as llama.cpp. Everyone in your household can chat with the models in a browser, each with their own account and chats.

**LMconman is for a local network or a VPN only.** Do not expose LMconman or your model servers to the internet.

| Section | What is in it |
|---|---|
| [Installing](#installing) | requirements, the installer, and installing manually |
| [Updating](#updating) | upgrading and going back |
| [Uninstalling](#uninstalling) | removing LMconman |
| [Settings](#settings) | accounts, model servers, models, and appearance |
| [Signing in with Nextcloud](#signing-in-with-nextcloud) | setting it up and using it |
| [Configuration](#configuration) | every setting in `config.yml` |
| [Features](#features) | chatting, transcribing, searching, files, and exporting |

## Installing

There are two ways to install it: 
- **The installer (Recommended):** It does everything on a machine that runs `systemd`, and creates LMconman running as a service, with a user. It is tested on Debian 13. 
- **Manually:** If you don't use `systemd`, you can install by following the same steps yourself, in a folder of your choice, on any system or to develop LMconman further.

### Prerequisites

- **A machine on your network** to run LMconman, which can reach your model servers. The people using LMconman reach LMconman; only LMconman needs to reach the model servers.
- **Python 3.11 or newer**, with its `venv` module.
- **PostgreSQL 16 or newer**, with its `psql` and `pg_dump` clients.
- **A reverse proxy serving HTTPS**, recommended. Browsers allow the microphone only on pages served over HTTPS or from `localhost`, so without it, speaking to a model is not available; uploading a recording still works. The installer does not set it up: do it yourself first, and have it serve LMconman's address from `http://127.0.0.1:8642`.

#### Install the required packages

On Debian:

```
sudo apt install postgresql python3-venv gpgv curl
```

`gpgv` checks the signature of every update.

#### Apache Server Example

Here is a working example for reverse proxy on Apache.

**1. Turn on the prerequisite modules:**

```
sudo a2enmod ssl rewrite proxy proxy_http
```

**2. Config file** 
Create a file: `/etc/apache2/sites-available/lmconman.conf`, 
Replace the domain name `lmconman.example.lan` with yours, and your certificate's files:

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

**The address must match LMconman's configuration.** Set `server.public_url` to `https://` and the site's name, with nothing after it. Otherwise nobody can sign in.

**`ProxyTimeout`** sets how long Apache waits for LMconman, in seconds. Keep it longer than the answer timeout of every connection (300 seconds by default). If Apache stops waiting, the reply is not lost: open the conversation again to see it.

**Security headers** are sent by LMconman. Do not add any to the site.

##### The certificate

**With a domain of your own:** 
- Let's Encrypt gives certificates that devices trust already. 
- LMconman should not be reachable from the internet, so prove that the domain is yours with the *DNS-01* challenge. 

**Without one:** 
- Make a certificate authority of your own, once, and have it sign LMconman's certificate. 
- Each device must then be told to trust the authority. 
- Do this in a folder only you can read. The first command makes the authority, and asks for a passphrase that protects its key:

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

In the config file, set `SSLCertificateFile` to `/etc/ssl/lmconman/lmconman.crt`, and `SSLCertificateKeyFile` to `/etc/ssl/lmconman/lmconman.key`.

The certificate is valid for a year. Before it ends, repeat the last two steps and restart Apache.

**Install `ca.crt` on each device** as a trusted certificate authority, in the settings of its system or browser.

**Never share `ca.key`.** Anyone who has it and its passphrase can make a certificate for any site, and your devices will trust it.

### Installer (Recommended)

First complete the [Prerequisites](#prerequisites): the required packages and your reverse proxy.

#### 1. Download LMconman

Download the latest release, unpack it, and open its folder:

```
curl -fLO https://github.com/ozankiratli/LMconman/releases/latest/download/lmconman.tar
tar -xf lmconman.tar
cd lmconman-*/
```

The [releases page](https://github.com/ozankiratli/LMconman/releases) shows what is new, and has the earlier versions.

#### 2. Run the installer

Run this in LMconman's folder:

```
sudo install/install.sh
```

The installer checks the machine and lists anything missing. Then it asks the questions below.

#### 3. Answer the questions

Only the first question needs an answer. For the others, press Enter to accept the default.

| Question | What to enter | Default |
|---|---|---|
| Instance address | The address people open in the browser, such as `https://lmconman.example.lan` | none |
| Database address and port | Where PostgreSQL runs | `127.0.0.1`, `5432` |
| Database name | The name of the database to create | `lmcm_db` |
| Database owner and password | The role that creates and updates the database | `lmcm_db_admin`, generated password |
| Database user and password | The role LMconman runs with | `lmcm_db_app`, generated password |
| Cookies secret key | Signs the sign-in cookies | generated |
| Model server key encryption secret | Encrypts the keys of your model servers | generated |
| Data folder | Where LMconman keeps its data: people's files in `storage/`, and database backups in `backups/` | `/var/lib/lmcm` |
| Python package source | `pypi`, an index address, or a folder | `pypi` |
| Enable sign-in with Nextcloud? | `y` to let people sign in with their Nextcloud accounts | no |

Passwords and secrets are not shown while you type them.

Each answer is saved in `install.config`, in the same folder. If you quit midway, run the same command to go on from the question you stopped at. To change an answer, edit the file. To start over, delete it.

If you answer `y` to Nextcloud:

1. Enter your Nextcloud server's address, as you open it in a browser, such as `https://cloud.example.lan`.
2. The installer displays how to register LMconman in Nextcloud, with the redirection URI to paste there. Follow those steps.
3. Enter the client ID and the secret that Nextcloud gives you.

#### 4. Confirm

The installer shows a summary and asks `Install LMconman?`. Type `y` to install. Any other answer stops it, and nothing is installed.

#### 5. Open LMconman

1. Open the address in a browser and create the first account right away. **The first account is the administrator.**
2. Copy `/opt/lmcm/config` to a safe place. It holds your settings, passwords and secrets.

#### Installer options

| Command | What it does |
|---|---|
| `sudo install/install.sh --check` | checks the machine and shows the summary; installs nothing |
| `sudo install/install.sh --yes` | installs without asking for confirmation |
| `install/install.sh --help` | displays help |

**To prepare the answers in a file,** copy the template, fill in `install.config`, and run the installer. It asks only for the empty ones.

```
install -m 600 install.config.template install.config
```

The installer deletes this file after a successful install.

#### If the installer stops

It displays the reason. Fix the problem and run the same command again. It continues with the answers it has.

The installer never overwrites anything it did not create. It stops if it finds:

- a `storage/` or `backups/` in the data folder that is not empty;
- a database that already has tables;
- a user named `lmcm` or `lmcm-update` that can log in.

**If the database is on another machine,** the installer stops and displays the command that creates it. Run that command, then run the installer again.

#### Installed files

| What | Where |
|---|---|
| LMconman | `/opt/lmcm` |
| Settings, passwords and secrets | `/opt/lmcm/config/config.yml` |
| Database owner's name and password | `/opt/lmcm/config/.env` |
| People's files | `/var/lib/lmcm/storage` |
| Database backups | `/var/lib/lmcm/backups` |
| Services | `lmcm.service`, `lmcm-refresh.service` and `lmcm-refresh.timer` in `/etc/systemd/system` |

LMconman runs as the system user `lmcm`. Its program files belong to the system user `lmcm-update`.

#### Changing a setting

Edit the configuration, then restart LMconman:

```
sudoedit /opt/lmcm/config/config.yml
sudo systemctl restart lmcm
```

**To move the folder for files** (`storage.root_path`):

1. Stop LMconman: `sudo systemctl stop lmcm`.
2. Move the folder to its new place. It must still belong to the user `lmcm`.
3. Set `storage.root_path` in `config.yml`.
4. Set the same folder in `ReadWritePaths=` in `/etc/systemd/system/lmcm.service`.
5. Run `sudo systemctl daemon-reload`, then `sudo systemctl start lmcm`.

#### Checking the status

```
sudo /opt/lmcm/lmcmctl status     # shows the status
sudo journalctl -u lmcm           # shows LMconman's log
```

### Manual Install

First complete the [Prerequisites](#prerequisites). Then [download LMconman](#1-download-lmconman) and unpack it where it will stay. Run all commands from LMconman's folder, in this order.

#### 1. Install the Python packages

```
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r install/requirements-hashes.txt
```

The packages go into the folder `.venv`. `pip` checks each one against its known checksum.

#### 2. Create the configuration files

Create the folder `config/` and copy both templates into it:

```
mkdir -m 700 -p config
cp config.yml.template config/config.yml
cp .env.template config/.env
chmod 600 config/config.yml config/.env
```

| File | What it holds |
|---|---|
| `config/config.yml` | LMconman's settings and secrets. See [Configuration](#configuration) |
| `config/.env` | the name and password of the role that owns the database. Only the scripts that create and update the database use them |

Both files hold secrets. Do not share them or commit them to git.

**To keep them in another folder,** set the environment variable `LMCONMAN_CONFIG_DIR` to that folder.

**Create the folder for files,** the one set in `storage.root_path`. It must belong to the user that runs LMconman. To create it for yourself:

```
sudo install -d -m 700 -o "$(id -un)" -g "$(id -gn)" /var/lib/lmcm/storage
```

#### 3. Making a secret

LMconman needs four secrets. This command prints a new random secret each time you run it:

```
openssl rand -base64 32 | sed 's/=*$//'
```

or

```
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set a different secret for each of these:

| Setting | File | What it does |
|---|---|---|
| `db.password` | `config/config.yml` | password of the role LMconman runs with |
| `auth.state_secret` | `config/config.yml` | signs the sign-in cookies |
| `connections.encryption_key` | `config/config.yml` | encrypts the keys of your model servers |
| `LMCONMAN_DB_ADMINPW` | `config/.env` | password of the role that owns the database |

In `config.yml`, paste the secret between the quotes. In `.env`, paste it right after the `=`, with no spaces.

#### 4. Create the database

Check the names in `config/config.yml` and `config/.env` first. The defaults are:

| What | Default |
|---|---|
| Database | `lmcm_db` |
| Owner, which creates and updates the database | `lmcm_db_admin` |
| App role, which LMconman runs with | `lmcm_db_app` |

Then create the database and both roles. On Debian, and wherever only the system user `postgres` can sign in as PostgreSQL's superuser:

```
sudo install/create_database.sh --system-user postgres -d postgres
```

The user `postgres` must be able to read LMconman's `db/` folder. This fails if LMconman is in a closed home folder.

Anywhere else, run it as yourself, with the `psql` options you use to connect as superuser. For a database on another machine, add `-h` and its address:

```
install/create_database.sh -U postgres
```

Run it once. It stops if one of the roles already exists.

**To check the result,** connect with the app role. It asks for the password, and displays `lmcm_db_app`:

```
psql -h localhost -U lmcm_db_app -d lmcm_db -c 'SELECT current_user;'
```

#### 5. Build the tables

```
install/build_schema.sh --rebuild
```

**This deletes everything in the database.** It dumps the database first, then asks you to type its name to confirm. If anything fails, the database is left as it was.

| Option | What it does |
|---|---|
| `--rebuild` | deletes everything and builds the tables again |
| `--rebuild --confirm-db NAME` | does the same without asking, for use in a script |
| `--seed` | adds missing starting values; changes nothing else |

#### 6. Schedule the refresh

The refresh checks every model server and updates its list of models. Run `crontab -e` as the user that runs LMconman, and add this line with your own path:

```
*/30 * * * * /path/to/LMconman/install/refresh_models.sh
```

Skip this step if you run LMconman as a service. The service files include the refresh.

#### 7. Starting LMconman

```
PYTHONPATH=lib .venv/bin/python -m lmcm
```

Press Ctrl+C to stop it.

Open the address set in `server.public_url` and create the first account. **The first account is the administrator.** You cannot sign in at any other address.

#### 8. Run it as a service

1. Copy the three files in `install/systemd/` to `/etc/systemd/system`.
2. Edit the copies of `lmcm.service` and `lmcm-refresh.service`:

   | Find | Replace with |
   |---|---|
   | `/opt/lmcm`, everywhere | LMconman's folder |
   | `User=` and `Group=` | the user that runs LMconman, and its group |
   | `ReadWritePaths=`, in `lmcm.service` only | the folder set in `storage.root_path` |
   | `ProtectHome=yes` | `ProtectHome=read-only`, if LMconman is in a home folder |

3. Start the service and the refresh:

   ```
   sudo systemctl daemon-reload
   sudo systemctl enable --now lmcm.service lmcm-refresh.timer
   ```

4. Remove the refresh from `crontab`, if you added it.

#### For development

To keep secrets out of `config.yml`, leave them empty there and set them in `config/.env`: `LMCONMAN_DB_PASSWORD`, `LMCONMAN_STATE_SECRET`, `LMCONMAN_CONNECTION_KEY`, `LMCONMAN_NEXTCLOUD_CLIENT_ID` and `LMCONMAN_NEXTCLOUD_CLIENT_SECRET`. The user that runs LMconman must then be able to read `.env`.

## Updating

### Updater

If you used the installer, update LMconman with `lmcmctl`. LMconman never updates itself.

| Command | What it does |
|---|---|
| `sudo /opt/lmcm/lmcmctl update` | checks for updates and shows what is new |
| `sudo /opt/lmcm/lmcmctl upgrade` | upgrades to the latest version |
| `sudo /opt/lmcm/lmcmctl revert` | goes back to the previous version |
| `sudo /opt/lmcm/lmcmctl log` | shows the upgrade log |

**To upgrade:**

1. Run `sudo /opt/lmcm/lmcmctl upgrade`. It downloads the latest version, checks its signature, and shows what will change.
2. Type `y` to continue. LMconman stops for a moment and starts again with the new version.

If the new version changes the database, the database is dumped first. Your configuration is not changed. You can skip versions.

**If an upgrade fails,** the previous version is put back automatically.

**If an upgrade is interrupted,** such as by a power cut, LMconman may not start. Run `sudo /opt/lmcm/lmcmctl upgrade`. If the previous version has to be put back, it does that first; run it again to upgrade.

**To go back to the previous version:**

1. Run `sudo /opt/lmcm/lmcmctl revert --check` to see what will change. It changes nothing.
2. Run `sudo /opt/lmcm/lmcmctl revert`.

**Going back can delete data.** If the previous version cannot use the current database, the dump made before the upgrade is restored, and everything written since then is lost. `lmcmctl` warns you before it starts.

### Advanced

#### Updating a manual install

Run these from LMconman's folder:

1. Stop LMconman.
2. [Download](#1-download-lmconman) the new version, and replace LMconman's files with its files. Keep the folders `config/` and `.venv/`.
3. Update the Python packages:

   ```
   .venv/bin/pip install --require-hashes -r install/requirements-hashes.txt
   ```

4. Update the database. This dumps it first, if there is anything to change:

   ```
   ./lmcmctl db migrate
   ```

5. Start LMconman.

LMconman does not start if step 4 is missing.

To list the pending database changes without applying them, run `./lmcmctl db migrate --pending`. It displays nothing if the database is up to date.

### Backup and restore

A full backup has three parts:

- the database: `sudo /opt/lmcm/lmcmctl db backup` dumps it into `/var/lib/lmcm/backups`, and displays the file's name;
- people's files: copy `/var/lib/lmcm/storage`;
- the configuration: copy `/opt/lmcm/config`. Keep it safe, since it holds your secrets.

**To restore the database from a dump:**

```
sudo systemctl stop lmcm
sudo /opt/lmcm/lmcmctl db restore DUMP
sudo systemctl start lmcm
```

Replace `DUMP` with the path of the dump. **Everything written since that dump is lost.** The command asks you to type the database's name to confirm, and dumps the current database first.

## Uninstalling

These commands use the installer's default names and folders. If you chose others, or installed manually, replace them with your own.

**This deletes everyone's chats and files.** To keep them, copy `/var/lib/lmcm/storage` and `/opt/lmcm/config`, and dump the database:

```
sudo -u postgres pg_dump -Fc lmcm_db > lmcm_db.dump
```

**1. Stop LMconman and remove its service:**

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

**3. Remove its files, and the database backups:**

```
sudo rm -r /opt/lmcm /var/lib/lmcm
```

**4. Remove its two system users:**

```
sudo userdel lmcm
sudo userdel lmcm-update
```

**5. Remove what is left elsewhere:**

- LMconman's site from your reverse proxy;
- LMconman from Nextcloud's OAuth 2.0 clients, if you used Nextcloud to sign in.

Python and PostgreSQL stay installed.

## Settings

### Accounts

The administrator manages accounts in *Administration > Users*.

| Action | What it does |
|---|---|
| *Add user* | creates an account with a first password. The person sets their own password at the first sign-in |
| *Reset password* | sets a new password. The person changes it at the next sign-in |
| *Make admin* | makes the person an administrator |
| *Deactivate*, *Reactivate* | blocks the account, and unblocks it |
| *Delete* | deletes the account with all its chats, files and transcripts |
| *Anyone can create an account* | opens or closes sign-up |

An administrator's account cannot be deactivated or deleted. Administrators give up the role in their own profile settings, as long as there is another administrator.

**Passwords** need at least 16 characters, with two or more each of uppercase letters, lowercase letters, digits and symbols, and no spaces.

**If the administrator forgets the password,** reset it on LMconman's machine. The command displays a temporary password:

```
sudo /opt/lmcm/lmcmctl account reset-password USERNAME
```

### Connections

A connection is a model server that LMconman uses. The administrator adds connections for everyone in *Administration > Connections*.

#### Adding a connection

1. Press *Add connection* and fill in the fields below.
2. Press *Check* to test them. It displays the protocol and the models found.
3. Press *Save*.

| Field | What to enter |
|---|---|
| Name | Any name, such as `pi` |
| Base URL | The server's address. See below |
| Protocol | *Detect*, or the protocol if you know it |
| Key | The server's API key. Leave it empty if the server needs none |
| Connect timeout | How long to wait for a connection, in seconds (default: 60) |
| Answer timeout | How long to wait for each answer, in seconds (default: 300). Use more if the server is slow to load models |
| Requests at a time | How many requests to send at once. Leave it empty for no limit |

**Base URL:**

| Server | Base URL | Example |
|---|---|---|
| OpenAI-compatible, such as llama.cpp | the address of its API, usually ending in `/v1` | `http://pi.example.lan:8080/v1` |
| Ollama | its address, without `/v1` | `http://box.example.lan:11434` |
| [hailo-gw](https://github.com/ozankiratli/hailo-gw), for a Hailo-10H | its address, ending in `/v1` | `http://pi.example.lan:8090/v1` |

Ollama also works with `/v1`, but LMconman then cannot read what its models can do.

**Keys** are stored encrypted, and are never displayed again. Each key can be used in one connection only. If `connections.encryption_key` changes, enter all keys again.

**Requests at a time** makes the other requests wait in LMconman, in order. A waiting reply shows *In line* and the number of requests ahead. Waiting does not count toward the timeouts. Each connection has its own line.

**To use one server in more than one connection,** give each connection a different key, or none.

#### Models

LMconman lists the models of each connection when you save it, and again every 30 minutes. Press *Refresh all* to update the lists now. Select a connection to see its models:

| Column | What it sets |
|---|---|
| On | shows the model to people, or hides it |
| Chats | whether the model can chat |
| Reads images | whether the model can read images |
| Transcribes | whether the model can transcribe speech |
| Window | the model's context window, in tokens |

Each value shows where it comes from: *reported* by the server, or *tested* by LMconman. A value you set replaces both.

- **Ollama** reports what each model can do.
- **llama.cpp** reports which models read images, and their windows. A router reports only the models that are loaded.
- **Other servers** usually report nothing. Set the values yourself, or use *Find out*.

**To hide a model,** turn it off. Conversations that use it cannot send messages until it is on again.

**To delete a model that the server no longer has,** press *Remove*. If the server still has it, it comes back at the next refresh. Conversations keep their messages and can continue with another model.

#### Querying model capabilities

*Find out* tests what a model can do. *Find out all* tests every model of the connection, and skips what is already known.

| Test | How it works |
|---|---|
| Chats | asks for a very short reply |
| Reads images | shows two plain pictures and asks for their colors. Both answers must be right |
| Transcribes | sends ten seconds of English speech. At least half of the words must be right |
| Window | sends shorter and longer prompts until it finds the longest one the server accepts |

**Each test loads the model on its server.** This can unload a model that someone is using.

- *Transcribes* and *Window* are tested on OpenAI-compatible servers only.
- The window search starts from your guess (default: 4096 tokens). A guess close to the real window makes it faster. The result can be up to 5% below the real window.
- The window cannot be found if the server shortens long prompts instead of refusing them, or accepts more than a million tokens.
- If the server cannot be reached, or fails, nothing is recorded. Try again later.

#### Personal connections

Anyone can add their own model servers in *Profile settings > Connections*. Only the owner can see and use them. Their models are marked *[Personal]* in the model list.

The administrator sees these servers in *Administration > Connections*, under *Members' own servers*: the owner, address and models, but never the key. The administrator can remove a server, but cannot change it.

To stop people from adding servers, turn off *Members can add their own model servers*. People keep the servers they have. While it is on, anyone with an account can make LMconman's machine send requests to any address they enter.

#### Queue places, for server developers

A server that keeps its own queue can tell LMconman how many requests are ahead. LMconman sends the header `X-Queue-Place: 1` with each chat request on the OpenAI-compatible protocol. The server answers with comment lines in the event stream:

| Line | When to send it |
|---|---|
| `: queue-place 2` | while the request waits, with the number of requests ahead, including the one being answered. Send it when the number changes, and more often than the connection's answer timeout |
| `: queue-place 0` | when the request's turn comes. The reply follows as usual |
| `: queue-error {"status": 400, "error": {"message": "..."}}` | when the request fails after its turn has come |

Servers without a queue ignore the header. Two gateways use it: [llama-gw](https://github.com/ozankiratli/LMconman/tree/main/utils/llama-gw), for llama.cpp, and [hailo-gw](https://github.com/ozankiratli/hailo-gw), for the Hailo-10H. Each has its own manual.

### Appearance

*Profile settings > Appearance* sets the text size and the custom theme.

**Text size** is small, medium, large or huge. It is saved in the browser, so each device can have its own.

**To make a custom theme:**

1. Switch to the theme you want to start from.
2. Turn on *Use a custom theme*.
3. Press a color to change it. Use the sliders, or enter a code such as `#40e0d0`. *More colors* shows the rest.
4. Press *Save*, or *Cancel* to go back.

The colors you do not change adjust to the ones you do, and stay readable. If a color you picked is hard to read, a note says so.

*Reset* restores one color, and *Reset all colors* restores them all. The theme is saved with your account, and turning it off keeps its colors. High contrast is not available with a custom theme.

To start again from another theme, press *Reset all colors*, turn the custom theme off, switch to the other theme, and turn it on again.

## Signing in with Nextcloud

People can sign in with their Nextcloud account, instead of a password or in addition to one.

### Setting it up

1. In Nextcloud, as an administrator, open *Administration settings > Security > OAuth 2.0 clients*.
2. Add a client named `LMconman`. As its redirection URI, enter LMconman's address followed by `/auth/nextcloud/callback`, such as `https://lmconman.example.lan/auth/nextcloud/callback`. It must match exactly.
3. Nextcloud displays a client id and a secret. Set these in `config.yml`:

   | Setting | Value |
   |---|---|
   | `auth.nextcloud_login` | `true` |
   | `auth.state_secret` | a secret, if it is empty. See [Making a secret](#3-making-a-secret) |
   | `nextcloud.instance_address` | your Nextcloud's address |
   | `nextcloud.client_id` | the client id |
   | `nextcloud.client_secret` | the secret |

4. Restart LMconman.

The installer does steps 3 and 4 if you give it your Nextcloud's address.

**If your Nextcloud runs on Apache,** turn on Apache's modules `headers`, `rewrite` and `env`. Without them, signing in fails with the message that Nextcloud did not answer as expected.

### Using it

- **To sign in,** press *Sign in with Nextcloud*. Nextcloud may ask you to allow LMconman.
- **New people** choose a username at their first sign-in, if sign-up is open. Their account has no password; they can add one in *Profile settings*.
- **To connect an existing account,** sign in with its password, then press *Connect to Nextcloud* in *Profile settings*.
- **To disconnect it,** press *Disconnect from Nextcloud*. Set a password first if Nextcloud is the only way to sign in.

**Access to Nextcloud.** When someone signs in, Nextcloud gives LMconman full access to their Nextcloud account, because its OAuth 2.0 has no limited access. LMconman uses this once, to read who signed in, and does not keep it. It only stores the Nextcloud user's id.

## Configuration

All settings are in `config/config.yml`, or `/opt/lmcm/config/config.yml` if you used the installer. Restart LMconman after a change.

To check the configuration, run `sudo /opt/lmcm/lmcmctl config check`. It lists which settings are set, and does not display their values.

**server**

| Setting | What it does | Default |
|---|---|---|
| `host`, `port` | address and port LMconman listens on | `127.0.0.1`, `8642` |
| `public_url` | address people open in the browser. It must match exactly, including `https://` and any port | |

**db**

| Setting | What it does | Default |
|---|---|---|
| `host`, `port` | address and port of PostgreSQL | `127.0.0.1`, `5432` |
| `dbname` | name of the database | `lmcm_db` |
| `user`, `password` | role LMconman runs with | `lmcm_db_app` |
| `backup_path` | folder for database dumps, as a full path | `db/backups` in `storage.root_path` |

A dump holds everything in the database. Keep the folder closed to others.

The role that owns the database is set in `config/.env`, as `LMCONMAN_DB_ADMINUSER` and `LMCONMAN_DB_ADMINPW`. It is not an LMconman account.

**storage**

| Setting | What it does | Default |
|---|---|---|
| `root_path` | folder for people's files. It must exist, and belong to the user that runs LMconman | `/var/lib/lmcm/storage` |
| `max_upload_mb` | largest file people can upload, in megabytes | `25` |

**auth**

| Setting | What it does | Default |
|---|---|---|
| `password_login` | allows signing in with a password. It stays on if Nextcloud sign-in is off | `true` |
| `nextcloud_login` | allows signing in with Nextcloud | `false` |
| `allow_auto_signup` | opens sign-up when LMconman is first installed. After that, change it in *Administration > Users* | `true` |
| `state_secret` | signs the sign-in cookies | |
| `cookie_name` | name of the session cookie | `lmconman_session` |
| `cookie_secure` | sends the session cookie over HTTPS only | `true` |
| `idle_minutes` | ends a session after this many minutes without use | `259200` (180 days) |
| `absolute_hours` | ends a session after this many hours | `4320` (180 days) |

**nextcloud**

| Setting | What it does | Default |
|---|---|---|
| `instance_address` | your Nextcloud's address, as browsers reach it | |
| `client_id`, `client_secret` | given by Nextcloud when you register LMconman | |
| `authorize_url` | sign-in page, opened by the browser | made from `instance_address` |
| `token_url`, `profile_url` | addresses that LMconman's machine calls | made from `instance_address` |
| `redirect_uri` | address Nextcloud sends people back to. It must match the one registered in Nextcloud | made from `public_url` |

- If LMconman's machine reaches your Nextcloud at a different address, set `token_url` and `profile_url`.
- If your Nextcloud does not use pretty URLs, set `authorize_url` and `token_url` with `/index.php` after the address.

**connections**

| Setting | What it does | Default |
|---|---|---|
| `encryption_key` | encrypts the keys of your model servers. If you lose it, enter all keys again | |

## Features

### Chatting

1. Press *New chat*.
2. Choose a model at the top. A green tick marks a model that is already loaded, if the server reports it. An image icon marks a model that reads images.
3. Write a message and press Enter. Shift+Enter starts a new line. On a phone or tablet, press *Send*.

| Button | What it does |
|---|---|
| *Attach images* | adds PNG, JPEG or GIF images to the message, if the model reads images |
| *Dictate* | records your voice and writes it into the message. The recording is not kept. It needs HTTPS |
| *Stop* | stops the reply and keeps what was written |
| *Edit* | changes your last message and sends it again |
| *Regenerate* | writes the last reply again |
| *Retry* | tries again after a reply failed |
| *Conversation settings* | sets the system prompt and the longest reply, in tokens |

*Edit* and *Regenerate* keep the earlier versions. Use the arrows under a message to switch between them.

**Replies continue in the background.** You can open another chat or close the page; the reply is there when you come back. Each chat writes one reply at a time.

**Reasoning** is shown separately from the answer, if the server sends it separately.

**The context meter** shows how much of the model's window the chat uses, in tokens. The count is exact for a llama.cpp server started with one model. For other servers it is an estimate, and is marked as one. If an Ollama model's window is not set, the meter assumes 4096 tokens. If you set the window, LMconman also sends it to Ollama.

### Transcribing

1. Press *Transcribe*.
2. Choose an audio file, or drop one on the page. It can be WAV, FLAC, Ogg, WebM, MP4 or MP3.
3. Choose a speech model. Enter the language, such as `en`, or leave it empty.
4. Press *Transcribe*.

You can copy or download the transcript, or press *Start a chat* to use it in a message. The audio and the transcript are kept in your files.

This needs a model that transcribes, on an OpenAI-compatible server with the `/audio/transcriptions` endpoint. Ollama does not have one.

### Searching

Type in *Search all chats* in the top bar. On a phone, press *Search* above the list of chats.

The search looks in the titles and messages of all your chats, including earlier versions. It finds chats that contain every word you type, in any order; parts of words also match. It lists up to 50 chats, the most recent first. It does not search reasoning.

*another version* marks a message from an earlier version. Open it to switch the chat to that version.

### Files

*Files*, under the list of chats, shows your images, audio files and transcripts. You can filter them, download them, and delete one or several at once.

**Deleting an image** also removes it from your messages. The text stays. **This cannot be undone.**

**Deleting a chat** keeps its images. To delete them too, tick *Also delete its images*. Images used in another chat are always kept.

### Exporting and importing chats

| To export | Press |
|---|---|
| one chat | *Export* next to it in the list of chats |
| one reply, with your message | *Export* under the reply |
| some messages of a chat | *Export*, then *Choose messages* |
| several chats | *Export*, then *Choose chats* |
| all chats | *Your chats* in *Profile settings*, then *Download* |

Choose a format:

| Format | What it contains |
|---|---|
| JSON | every version of every message, with its images. LMconman can import it. *Choose messages* exports only the versions shown |
| Markdown | the messages as shown, for reading. Images are named, not included |

**To import chats,** open *Your chats* in *Profile settings*, press *Import*, and choose a JSON file exported by LMconman. The chats are added as new ones, with their original dates; your other chats do not change.

- An imported chat uses the model with the same name on a connection with the same name. If there is none, choose a model before you continue the chat.
- If the file is larger than the upload limit (`storage.max_upload_mb`), it is refused. Export fewer chats at a time, or ask the administrator to raise the limit.
