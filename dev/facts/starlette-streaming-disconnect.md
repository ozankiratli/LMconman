# Starlette's streamed responses and a client that leaves

**Written 2026-10-17, against the tree at `0436e8f`.** From R-038 in `dev/READING-LOG.md`: twelve lines of `starlette/responses.py`, Starlette 1.7.0, printed in a slip and cleared by Z afterwards. No code is quoted, and nothing here comes from beyond those lines.

- **Where:** Starlette 1.7.0, `starlette/responses.py`, in the class for streamed responses.
- **A body given as an ordinary iterator,** not an asynchronous one, is wrapped so that it is iterated in a thread pool.
- **The ASGI version:** when a streamed response is sent, it reads the version of the ASGI specification that the server gives in the connection's scope, and takes 2.0 when the server gives none.
- **At version 2.4 or later,** a send that fails with an operating-system error is turned into Starlette's exception for a client that has disconnected.
- **Elsewhere in the same method,** a line runs the response's method that listens for a disconnect; the lines read do not show the branch it is in, but it is after the test of the version.
- **Not shown by the lines read, so not known:** what the listening method does when a disconnect comes; which ASGI version Uvicorn 0.54 gives; whether Uvicorn's send fails, or does nothing, once the client has gone; and when an ordinary iterator whose streaming has stopped is closed.
