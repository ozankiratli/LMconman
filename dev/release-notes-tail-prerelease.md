<!-- The standing tail of every prerelease body. As dev/release-notes-tail.md, but for
     builds that go to testers: this version is NOT published to the update repository,
     so no installation is offered it.

     @VERSION@ is substituted by prerelease.yml.
-->

## This is a test build

It is **not** published to the update repository, so `lmcmctl` offers it to nobody. Try it on a machine, or a virtual machine, that has no LMconman on it yet. On Debian 13:

```
tar -xf lmconman-@VERSION@.tar
cd lmconman-@VERSION@
sudo install/install.sh
```

The [manual](https://ozankiratli.github.io/LMconman/manual/) explains what it needs first. This version's own copy is `docs/manual.md`, in the same folder, and has what is new in it.

The next release supersedes it: `sudo /opt/lmcm/lmcmctl upgrade` installs that over this one, as over any earlier version.

LMconman is for a local network or a VPN. Do not expose it to the internet.

## If something is wrong with it

Open an issue at <https://github.com/ozankiratli/LMconman/issues> with the version you are running and what `sudo journalctl -u lmcm` says. Take out anything about your network, or about what anyone wrote, before you post it.

The full history, with the commits behind each release, is in `CHANGELOG.md` in the repository.
