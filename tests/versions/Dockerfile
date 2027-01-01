# The machine tests/versions/run.sh tests LMconman on: one version of PostgreSQL, its
# server and its clients, and one of Python.

ARG POSTGRES PYTHON
FROM python:${PYTHON}-slim-trixie AS python
FROM postgres:${POSTGRES}-trixie
COPY --from=python /usr/local /usr/local
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates git gpg gpg-agent gpgv libffi8 libsqlite3-0 make nodejs sudo \
    && rm -rf /var/lib/apt/lists/* && ldconfig && useradd -m tester
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /venv && /venv/bin/pip install --quiet --disable-pip-version-check -r /tmp/requirements.txt
COPY inside.sh /inside.sh
