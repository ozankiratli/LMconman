"""Starts LMconman on the address and port of server.host and server.port, until
it is told to stop:

    PYTHONPATH=lib .venv/bin/python -m lmcm

A configuration it cannot run with ends it with an error that says what is wrong.
"""

import sys

import uvicorn

from lmcm import config as configuration
from lmcm.app import create_app

# How long a stop waits for the requests being answered, in seconds.
STOP_WAIT = 10


def main() -> int:
    try:
        config = configuration.load()
    except configuration.ConfigError as e:
        print(f"lmcm: {e}", file=sys.stderr)
        return 1
    uvicorn.run(create_app(config), host=config.server.host, port=config.server.port,
                timeout_graceful_shutdown=STOP_WAIT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
