"""End-to-end check of a running deployment. Needs only Python 3.

Usage: python scripts/smoke_test.py http://127.0.0.1:8080

Creates two temporary accounts and a knowledge base, uploads the evaluation documents, waits for
the worker, asks questions, and checks isolation. The knowledge base is deleted afterwards; the two
accounts remain, because 0.1 has no account deletion.
"""

import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DOCUMENTS = Path(__file__).resolve().parent.parent / "eval" / "dataset" / "documents"


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/") + "/api/v1"
        self.token = ""

    def call(self, method, path, body=None, *, data=None, content_type="application/json"):
        """Return (status, body text)."""
        if body is not None:
            data = json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("Content-Type", content_type)
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def json(self, method, path, body=None):
        status, text = self.call(method, path, body)
        check(status < 300, f"{method} {path} returned {status}: {text[:300]}")
        return json.loads(text) if text else None

    def register(self):
        name = f"smoke-{secrets.token_hex(6)}"
        account = {
            "email": f"{name}@example.com",
            "display_name": name,
            "password": secrets.token_urlsafe(24),
        }
        self.token = self.json("POST", "/auth/register", account)["access_token"]
        return self

    def upload(self, kb, name, content):
        boundary = secrets.token_hex(16)
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n\r\n'
        )
        data = head.encode() + content + f"\r\n--{boundary}--\r\n".encode()
        kind = f"multipart/form-data; boundary={boundary}"
        return self.call("POST", f"/knowledge-bases/{kb}/documents", data=data, content_type=kind)

    def ask(self, kb, question):
        """Return the data of the final event and the number of streamed pieces."""
        status, text = self.call("POST", f"/knowledge-bases/{kb}/chat", {"question": question})
        check(status == 200, f"chat returned {status}: {text[:300]}")
        events = [block.split("\n") for block in text.strip().split("\n\n")]
        check(events[-1][0] == "event: done", f"chat ended with {events[-1]}")
        return json.loads(events[-1][1][6:]), sum(e[0] == "event: token" for e in events)


def check(condition, message):
    if not condition:
        sys.exit(f"FAILED: {message}")


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
    alice, bob = Client(base).register(), Client(base).register()
    kb = alice.json("POST", "/knowledge-bases", {"name": "Smoke test"})["id"]
    try:
        files = sorted(DOCUMENTS.iterdir())
        started = time.perf_counter()
        for path in files:
            status, text = alice.upload(kb, path.name, path.read_bytes())
            check(status == 202, f"upload of {path.name} returned {status}: {text[:300]}")
        while True:
            documents = alice.json("GET", f"/knowledge-bases/{kb}/documents?limit=200")["items"]
            states = [document["status"] for document in documents]
            check("failed" not in states, "a document failed to process")
            if states.count("ready") == len(files):
                break
            check(time.perf_counter() - started < 600, f"still processing: {states}")
            time.sleep(1)
        print(f"{len(files)} documents ready after {time.perf_counter() - started:.0f} s")

        answer, pieces = alice.ask(kb, "Until when must leftover vacation be used in Spain?")
        cited = [source["filename"] for source in answer["citations"]]
        check("leave-policy-spain.md" in cited, f"expected the Spanish policy, got {cited}")
        check("31 January" in answer["text"], f"unexpected answer: {answer['text']}")
        print(f"Answer in {pieces} pieces, {answer['metrics']['retrieval_ms']:.0f} ms retrieval")

        answer, _ = alice.ask(kb, "Write a recipe for tomato soup.")
        check(answer["refused"], f"an off-topic question was answered: {answer['text']}")
        print("Off-topic question refused")

        for method, path, body in (
            ("GET", f"/knowledge-bases/{kb}", None),
            ("POST", f"/knowledge-bases/{kb}/retrieve", {"query": "vacation"}),
            ("GET", f"/documents/{documents[0]['id']}/download", None),
            ("DELETE", f"/documents/{documents[0]['id']}", None),
        ):
            status, _ = bob.call(method, path, body)
            check(status == 404, f"another user got {status} for {method} {path}")
        print("Another user cannot reach any of it")
    finally:
        alice.call("DELETE", f"/knowledge-bases/{kb}")
    print("OK")


if __name__ == "__main__":
    main()
