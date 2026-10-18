#!/usr/bin/env python3
"""A smoke test of llama-gw and the llama.cpp server behind it, run from any machine
that reaches the gateway. Python's standard library only.

    python3 smoke_test.py http://<gateway's address>:<port> --key-file key.txt [--model NAME]

ROOT is the gateway's own address, without /v1. The key is read from a file, so that
it never appears on a command line; the file holds the key on its first line.

It prints what it measured -- statuses, counts, places and the names of fields --
and nothing the model wrote. It exits with 1 when a check fails, and 0 otherwise; a
line marked "info" is a measurement, not a check.

The checks: the health endpoint answers without a key; the model list is refused
without the key and given with it; the server counts a chat request's tokens; and
the line: a second streamed chat, sent with X-Queue-Place: 1 while a first is being
answered, is told its place and then 0 before its reply, which comes once the first
has ended. The measurements: whether a reply stops at max_completion_tokens, which
fields a streamed chunk's delta carries, and the shape of an error for a malformed
request.
"""
import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request

PROMPT = "Count from 1 to 200, the numbers separated by spaces."
LIMIT = 8
LONG_LIMIT = 64

failures = 0


def report(kind, name, detail):
    """One line of the report; a failed check is counted."""
    global failures
    if kind == "fail":
        failures += 1
    print(f"{kind:4}  {name}: {detail}")


def request(method, url, key=None, body=None, timeout=300):
    """The status and body of the answer, the body as bytes. An HTTP error status is
    an answer like any other."""
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def as_json(raw):
    """RAW as JSON, or None when it is not JSON."""
    try:
        return json.loads(raw)
    except ValueError:
        return None


def shape(value):
    """The names of the fields in VALUE, nested ones as a.b, without values."""
    if isinstance(value, dict):
        names = []
        for k, v in value.items():
            inner = shape(v)
            names += [f"{k}.{i}" for i in inner] if inner else [k]
        return names
    return []


def stream(root, key, model, limit, placed=False, replying=None):
    """A streamed chat asking for a long answer, limited by max_completion_tokens to
    LIMIT, sent with X-Queue-Place: 1 when PLACED, as a dict: its "status"; its
    "events" in order, each ("place", n), ("error", status) or ("reply", None) for
    the first piece of the reply; the names its deltas carried, "fields"; how much
    "content" and "reasoning" came; the "finish" reason; the "usage", or the error
    for an error status; and when the reply began, "replied", and when it "ended".
    REPLYING, an Event, is set at the first piece of the reply."""
    body = {"model": model, "stream": True, "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": PROMPT}], "max_completion_tokens": limit}
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    if placed:
        headers["X-Queue-Place"] = "1"
    req = urllib.request.Request(f"{root}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers=headers, method="POST")
    found = {"status": None, "events": [], "fields": set(), "content": 0, "reasoning": 0, "finish": None,
             "usage": None, "replied": None, "ended": None}
    try:
        response = urllib.request.urlopen(req, timeout=300)
    except urllib.error.HTTPError as e:
        found.update(status=e.code, usage=as_json(e.read()), ended=time.monotonic())
        return found
    with response:
        found["status"] = response.status
        for raw in response:
            line = raw.decode(errors="replace").strip()
            if line.startswith(": queue-place "):
                found["events"].append(("place", int(line.split()[-1])))
                continue
            if line.startswith(": queue-error "):
                error = as_json(line[len(": queue-error "):]) or {}
                found["events"].append(("error", error.get("status")))
                break
            if not line.startswith("data:"):
                continue
            data = line[len("data:"):].strip()
            if data == "[DONE]":
                break
            if found["replied"] is None:
                found["replied"] = time.monotonic()
                found["events"].append(("reply", None))
                if replying is not None:
                    replying.set()
            chunk = as_json(data) or {}
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                found["fields"] |= set(delta)
                if isinstance(delta.get("content"), str):
                    found["content"] += len(delta["content"])
                if isinstance(delta.get("reasoning_content"), str):
                    found["reasoning"] += len(delta["reasoning_content"])
                found["finish"] = choice.get("finish_reason") or found["finish"]
            if isinstance(chunk.get("usage"), dict):
                found["usage"] = chunk["usage"]
    found["ended"] = time.monotonic()
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("root", help="the gateway's address, such as http://gateway.example.lan:8080")
    parser.add_argument("--key-file", required=True, help="a file holding the key on its first line")
    parser.add_argument("--model", help="the model to ask; the first listed when not given")
    args = parser.parse_args(argv)
    root = args.root.rstrip("/")
    with open(args.key_file, encoding="utf-8") as f:
        key = f.readline().strip()

    status, raw = request("GET", f"{root}/health", timeout=30)
    if status == 200:
        report("ok", "health, without a key", f"200, {as_json(raw)}")
    else:
        report("fail", "health, without a key", f"{status}; 503 means a model is still loading, 502 that the "
                                                 "server behind the gateway does not answer")

    status, _ = request("GET", f"{root}/v1/models", timeout=30)
    report("ok" if status == 401 else "fail", "model list, without the key", f"{status}, 401 expected")

    status, raw = request("GET", f"{root}/v1/models", key, timeout=30)
    listing = as_json(raw) or {}
    names = [m.get("id") for m in listing.get("data") or [] if isinstance(m, dict)]
    if status != 200 or not names:
        report("fail", "model list, with the key", f"{status}, {len(names)} models")
        return 1
    report("ok", "model list, with the key", f"{len(names)}: {', '.join(names)}")
    model = args.model or names[0]
    report("info", "model asked", model)

    status, raw = request("POST", f"{root}/v1/chat/completions/input_tokens", key,
                          {"model": model, "messages": [{"role": "user", "content": PROMPT}]})
    count = (as_json(raw) or {}).get("input_tokens")
    if status == 200 and isinstance(count, int):
        report("ok", "token count", f"{count} tokens in the prompt")
    else:
        report("fail", "token count", f"{status}, no count")

    plain = stream(root, key, model, LIMIT)
    if plain["status"] != 200:
        report("fail", f"streamed chat with max_completion_tokens={LIMIT}", f"{plain['status']}, {plain['usage']}")
    else:
        tokens = (plain["usage"] or {}).get("completion_tokens")
        held = "no usage reported" if tokens is None else (
            "the limit held" if tokens <= LIMIT else "the limit was ignored")
        report("info", f"streamed chat with max_completion_tokens={LIMIT}",
               f"{tokens} completion tokens, {held}; finish {plain['finish']}; {plain['content']} characters of "
               f"content, {plain['reasoning']} of reasoning_content; delta fields {sorted(plain['fields'])}")

    replying, first = threading.Event(), {}

    def answer_first():
        first.update(stream(root, key, model, LONG_LIMIT, placed=True, replying=replying))

    thread = threading.Thread(target=answer_first, daemon=True)
    thread.start()
    if not replying.wait(300):
        report("fail", "the line", "the first request's reply did not begin within 300 s")
    else:
        second = stream(root, key, model, LIMIT, placed=True)
        thread.join(300)
        events = second["events"]
        places = [n for kind, n in events if kind == "place"]
        told = events[:len(places) + 1] == [("place", n) for n in places] + [("reply", None)]
        after = first.get("ended") is not None and second["replied"] is not None \
            and second["replied"] >= first["ended"]
        if second["status"] == 200 and places and places[0] >= 1 and places[-1] == 0 and told and after:
            report("ok", "the line", f"the second request was told places {places} before its reply, "
                                     "which began once the first had ended")
        else:
            report("fail", "the line", f"{second['status']}; the second request's events {events}; its reply "
                                       f"{'began after' if after else 'did not begin after'} the first ended; "
                                       "with LLAMA_GW_AT_A_TIME above 1 it does not wait")

    status, raw = request("POST", f"{root}/v1/chat/completions", key, {"model": model, "messages": "not a list"})
    error = as_json(raw)
    message = error.get("error", {}).get("message") \
        if isinstance(error, dict) and isinstance(error.get("error"), dict) else None
    report("info", "a malformed request", f"{status}; fields {shape(error) if error is not None else 'not JSON'}; "
           f"error.message {message!r}")

    print(f"\n{failures} checks failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
