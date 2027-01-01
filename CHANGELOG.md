# Changelog

Each version's section here **is** its release notes: `dev/scripts/changelog-section.sh` extracts it, and the release workflows publish it as the body of the GitHub release. What is written above `### Commits` is also what `lmcmctl update` shows.

`dev/scripts/bump-version.sh` opens the section and fills in the commits since the last tag under `### Commits`. Write the prose above that heading, not over it -- the commit list stays as the record of what actually landed.
