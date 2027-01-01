<!-- The standing tail of every release body: the part that does not change from
     release to release. The part that does is this version's CHANGELOG.md section,
     which dev/scripts/changelog-section.sh extracts and release.yml puts above this.

     @VERSION@ is substituted by the workflow. This lives in a file rather than inside
     the workflow because it is markdown full of backticks and fenced blocks, which a
     YAML block scalar and a shell heredoc each mangle in their own way.
-->

## Updating

On a machine that has LMconman installed:

```
sudo /opt/lmcm/lmcmctl upgrade
```

It downloads this version, checks its signature, says what it is about to do, and asks. `sudo /opt/lmcm/lmcmctl revert` goes back.

## Installing

`lmconman-@VERSION@.tar` below is LMconman, and `lmconman-@VERSION@.tar.asc` its signature. On Debian 13:

```
tar -xf lmconman-@VERSION@.tar
cd lmconman-@VERSION@
sudo install/install.sh
```

The [manual](https://ozankiratli.github.io/LMconman/manual/) explains what it needs first and how to install it in other ways. This version's own copy is `docs/manual.md`, in the same folder.

LMconman is for a local network or a VPN. Do not expose it to the internet.

The full history, with the commits behind each release, is in `CHANGELOG.md` in the repository.
