"""What tests/install/test_install.sh has a person do inside the container, with
Python's standard library alone:

    person.py types COMMAND...    runs COMMAND at a terminal, typing the lines
                                  of standard input, one at each question, and
                                  pressing Ctrl+C for a line that is ^C
    person.py begins              makes the first account, adds the made-up model
                                  server below with a key, uploads an image, and
                                  begins a chat whose reply does not end
    person.py returns             signs in, and prints as JSON what is there
    person.py nextcloud           presses "Sign in with Nextcloud", and prints where
                                  it leads, the client id and the address back
    person.py serves              is the made-up model server, on port 9000

And, with the environment's SITE the address a proxy serves, in Python that trusts
its certificate:

    person.py arrives             begins as above, uploads the largest file and one
                                  a byte larger, and prints as JSON what came back
    person.py streams             reads an endless reply for 4 seconds, as a
                                  browser that takes gzip, and prints in how many
                                  pieces it came
    person.py waits               asks the model that says nothing for 8 seconds,
                                  and prints whether the reply came whole or was
                                  cut, and how it was stored

It talks to LMconman at 127.0.0.1:8642 unless SITE says otherwise, as the page at
https://lmconman.example.lan.
"""

import http.client
import http.server
import json
import os
import pty
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

SITE, ORIGIN = os.environ.get("SITE", "http://127.0.0.1:8642"), "https://lmconman.example.lan"
LARGEST = 25 * 1024 * 1024
ACCOUNT = {"username": "alex", "password": "Correct-Horse-42-Battery!"}
KEY = "made-up-key"
cookie = ""


def types(command: list[str]) -> int:
    lines = [line.rstrip("\n") for line in sys.stdin]
    child, terminal = pty.fork()
    if child == 0:
        os.execvp(command[0], command)
    shown = ""
    while True:
        try:
            read = os.read(terminal, 4096).decode(errors="replace")
        except OSError:
            break
        if not read:
            break
        sys.stdout.write(read)
        sys.stdout.flush()
        shown += read
        if shown.endswith((": ", "[y/N] ")) and lines:
            time.sleep(0.05)
            line = lines.pop(0)
            os.write(terminal, b"\x03" if line == "^C" else (line + "\n").encode())
            shown = ""
    return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])


def ask(method: str, path: str, body=None, raw: bytes | None = None):
    """LMconman's answer to a request, still open."""
    global cookie
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    headers = {"Origin": ORIGIN, "Content-Type": "application/json", "Cookie": cookie}
    if path.endswith("/messages") and method == "POST":
        headers["Accept-Encoding"] = "gzip"
    answer = urllib.request.urlopen(urllib.request.Request(SITE + path, data, headers, method=method), timeout=20)
    if given := answer.headers.get("Set-Cookie"):
        cookie = given.split(";")[0]
    return answer


def asked(*arguments, **more):
    return json.load(ask(*arguments, **more))


def png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0\0\0\0")) + chunk(b"IEND", b""))


def account_and_server() -> None:
    asked("POST", "/api/auth/sign-up", ACCOUNT)
    server = asked("POST", "/api/admin/connections",
                   {"name": "made up", "base_url": "http://127.0.0.1:9000/v1", "protocol": "openai", "api_key": KEY})
    asked("POST", f"/api/connections/{server['connection_id']}/check")


def chat_with(name: str):
    """A new chat with the model NAME, and the answer that streams its reply to
    the first message."""
    model = next(m["model_id"] for m in asked("GET", "/api/models") if m["name"] == name)
    chat = asked("POST", "/api/conversations", {"title": "a chat", "model_id": model})["conversation_id"]
    return chat, ask("POST", f"/api/conversations/{chat}/messages", {"content": "hello", "parent_id": None})


def arrives() -> None:
    page = urllib.request.urlopen(SITE.replace("https:", "http:") + "/", timeout=20)
    account_and_server()
    asked("POST", "/api/files?name=a.png", raw=png().ljust(LARGEST, b"\0"))
    [largest] = [f["size"] for f in asked("GET", "/api/files")]
    try:
        larger = ask("POST", "/api/files?name=b.png", raw=png().ljust(LARGEST + 1, b"\0")).status
    except urllib.error.HTTPError as e:
        larger = json.load(e)["error"]
    print(json.dumps({"page": page.geturl(), "policy": len(page.headers.get_all("Content-Security-Policy")),
                      "largest": largest, "larger": larger}))


def streams() -> None:
    asked("POST", "/api/auth/sign-in", ACCOUNT)
    chat, reply = chat_with("slow")
    pieces, end = 0, time.monotonic() + 4
    try:
        while time.monotonic() < end and reply.read1():
            pieces += 1
    except TimeoutError:
        pass
    print(reply.headers.get("Content-Encoding", "plain"), pieces)
    asked("POST", f"/api/conversations/{chat}/stop")


def waits() -> None:
    asked("POST", "/api/auth/sign-in", ACCOUNT)
    chat, reply = chat_with("silent")
    try:
        came = "whole" if b"event: done" in reply.read() else "cut"
    except (http.client.HTTPException, OSError):
        came = "cut"
    for _ in range(40):
        if not asked("GET", f"/api/conversations/{chat}")["replying"]:
            break
        time.sleep(0.5)
    last = asked("GET", f"/api/conversations/{chat}/messages")[-1]
    print(came, last["state"], last["content"])


def begins() -> None:
    account_and_server()
    asked("POST", "/api/files?name=a.png", raw=png())
    _, reply = chat_with("slow")
    while b"word" not in reply.readline():
        pass
    print("a reply is being written", flush=True)
    try:
        while reply.readline():
            pass
    except OSError:
        pass


def returns() -> None:
    asked("POST", "/api/auth/sign-in", ACCOUNT)
    server = asked("GET", "/api/admin/connections")[0]
    checked = asked("POST", f"/api/connections/{server['connection_id']}/check")["connection"]
    chat = asked("GET", "/api/conversations")[0]["conversation_id"]
    print(json.dumps({"files": len(asked("GET", "/api/files")), "models": len(asked("GET", "/api/models")),
                      "check": checked["check_error"],
                      "messages": [[m["role"], m.get("state")] for m in asked("GET", f"/api/conversations/{chat}/messages")]}))


def nextcloud() -> None:
    connection = http.client.HTTPConnection(SITE.removeprefix("http://"), timeout=20)
    connection.request("GET", "/auth/nextcloud")
    there = urllib.parse.urlsplit(connection.getresponse().getheader("Location"))
    asks = urllib.parse.parse_qs(there.query)
    print(there.hostname, *asks["client_id"], *asks["redirect_uri"])


class Server(http.server.BaseHTTPRequestHandler):
    def answer(self, path: str, kind: str) -> bool:
        """Begins the answer to a request for PATH; whether it was one, with
        the key."""
        allowed = self.headers.get("Authorization") == f"Bearer {KEY}"
        status = 401 if not allowed else 200 if self.path.endswith(path) else 404
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.end_headers()
        return status == 200

    def do_GET(self):
        if self.answer("/v1/models", "application/json"):
            self.wfile.write(json.dumps({"object": "list", "data": [
                {"id": "slow", "object": "model"}, {"id": "silent", "object": "model"}]}).encode())

    def do_POST(self):
        model = json.loads(self.rfile.read(int(self.headers["Content-Length"]))).get("model")
        if self.answer("/chat/completions", "text/event-stream"):
            word = b'data: {"choices": [{"index": 0, "delta": {"content": "word "}}]}\n\n'
            if model == "silent":
                time.sleep(8)
                self.wfile.write(word + b"data: [DONE]\n\n")
                return
            while True:
                self.wfile.write(word)
                self.wfile.flush()
                time.sleep(0.2)


if __name__ == "__main__":
    match sys.argv[1]:
        case "types":
            sys.exit(types(sys.argv[2:]))
        case "begins":
            begins()
        case "returns":
            returns()
        case "nextcloud":
            nextcloud()
        case "arrives":
            arrives()
        case "streams":
            streams()
        case "waits":
            waits()
        case "serves":
            http.server.ThreadingHTTPServer(("127.0.0.1", 9000), Server).serve_forever()
