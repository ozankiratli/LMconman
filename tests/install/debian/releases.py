"""What tests/install/test_install.sh has in the place of the project's website
inside the container, with Python's standard library alone: on 127.0.0.1:9001, the
update repository, as dev/tools/build_repo.py makes it, of the archives in
/srv/releases. It writes the headers of every request into /srv/asked."""

import http.server
import json
from pathlib import Path

FILES = Path("/srv/releases")


class Releases(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with open("/srv/asked", "a") as asked:
            asked.write(f"{self.path}\n{self.headers}")
        file = FILES / self.path.removeprefix("/releases/")
        if file.name == "index.json":
            self.answer(200, json.dumps(self.index()).encode())
        elif file.is_file():
            self.answer(200, file.read_bytes())
        else:
            self.answer(404, b"")

    @staticmethod
    def index() -> dict:
        versions = sorted((file.name.removeprefix("lmconman-").removesuffix(".tar") for file in FILES.glob("*.tar")),
                          reverse=True)
        return {"releases": [{"version": version, "notes": "It brings a made-up file."} for version in versions]}

    def answer(self, status: int, body: bytes):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", 9001), Releases).serve_forever()
