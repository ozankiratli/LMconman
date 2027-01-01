# LMconman's release targets, for the developer's machine and for the workflows.
# dev/RELEASING.md says when each is run. Installing and updating LMconman does not
# use this file.

VERSION=$(shell cat VERSION)

# Source of the website's pages, and the tree published to GitHub Pages -- which is also where
# `repo` writes the update repository. See the `site` target.
SITE=site
PAGES=repo

# The pairs of PostgreSQL and Python versions the tests run on.
PAIRS ?= 16:3.11 17:3.12 17:3.13 18:3.14

all:
	@python3 dev/tools/archive.py build

# Everything, on this machine: GitHub runs no tests. Needs Docker, started, and
# dev/.venv. The two parts that use containers run one after the other, since each
# keeps the whole machine busy. The screens are not in it: see dev/RELEASING.md.
test:
	@dev/.venv/bin/shellcheck -x lmcmctl install/*.sh dev/scripts/*.sh \
		tests/*.sh tests/install/*.sh tests/db/*.sh tests/versions/*.sh
	@tests/install/test_units.sh
	@tests/versions/run.sh $(PAIRS)
	@tests/install/test_install.sh
	@echo
	@echo "all the tests passed for $(VERSION)"

# Builds the archive from HEAD and signs it. gpg asks for the key's passphrase.
sign:
	@python3 dev/tools/archive.py sign

# The update repository: index.json, the signed archive and its signature, in repo/.
repo:
	@python3 dev/tools/build_repo.py

# The website, with the manual made into a page of it, built at the root of the same tree
# the repository is built in: see dev/tools/build_site.mjs, which needs Node. GitHub
# Pages serves exactly one artifact per site, so the two have to be published
# together: deploying either on its own takes the other one down with it, and a
# missing index stops every installation from seeing updates.
site:
	@test -f $(SITE)/index.html || { echo "$(SITE)/index.html is not there" >&2; exit 1; }
	@node dev/tools/build_site.mjs $(PAGES)

# What CI uploads to Pages. Sequential, not a plain prerequisite list: the repository
# build wipes its output directory, so a parallel make could copy the page in first and
# watch it be deleted.
pages: repo
	@$(MAKE) --no-print-directory site

clean:
	@rm -rf dist $(PAGES)
	@echo "cleaned"

.PHONY: all clean pages repo sign site test
