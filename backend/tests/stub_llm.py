"""A local HTTP server that speaks the three provider protocols.

The real SDKs talk to it over a socket, so request building and stream parsing are tested
without network access or credentials.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class StubLLM:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.pieces = ["Hello", " world", " [1]."]
        self.status = 200
        self.redirect_to: str | None = None
        self.stop_reason = "end_turn"
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                stub.requests.append(
                    {
                        "path": self.path,
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                        "body": body,
                    }
                )
                if stub.redirect_to:
                    self.send_response(307)
                    self.send_header("location", stub.redirect_to + self.path)
                    self.send_header("content-length", "0")
                    self.end_headers()
                    return
                if stub.status != 200:
                    self._send(stub.status, "application/json", b'{"error": {"message": "secret"}}')
                    return
                if self.path.endswith("/chat/completions"):
                    self._send(200, "text/event-stream", stub._openai())
                elif self.path.endswith("/messages"):
                    self._send(200, "text/event-stream", stub._anthropic(body["model"]))
                else:
                    self._send(200, "application/x-ndjson", stub._ollama())

            def _send(self, status: int, kind: str, data: bytes) -> None:
                self.send_response(status)
                self.send_header("content-type", kind)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"127.0.0.1:{self._server.server_port}"
        self.url = f"http://{self.address}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _openai(self) -> bytes:
        base = {"id": "c", "object": "chat.completion.chunk", "created": 0, "model": "m"}
        events: list[dict[str, Any]] = [
            {**base, "choices": [{"index": 0, "delta": {"content": p}, "finish_reason": None}]}
            for p in self.pieces
        ]
        usage = {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}
        events.append({**base, "choices": [], "usage": usage})
        lines = [f"data: {json.dumps(event)}\n\n" for event in events]
        return "".join([*lines, "data: [DONE]\n\n"]).encode()

    def _anthropic(self, model: str) -> bytes:
        message: dict[str, Any] = {
            "id": "m", "type": "message", "role": "assistant", "model": model, "content": [],
            "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 1},
        }  # fmt: skip
        block = {"type": "text", "text": ""}
        events: list[dict[str, Any]] = [
            {"type": "message_start", "message": message},
            {"type": "content_block_start", "index": 0, "content_block": block},
            *(
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": piece},
                }
                for piece in self.pieces
            ),
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": self.stop_reason, "stop_sequence": None},
                "usage": {"output_tokens": 4},
            },
            {"type": "message_stop"},
        ]
        return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()

    def _ollama(self) -> bytes:
        events: list[dict[str, Any]] = [
            {"message": {"role": "assistant", "content": p}, "done": False} for p in self.pieces
        ]
        events.append({"message": {}, "done": True, "prompt_eval_count": 13, "eval_count": 5})
        return "".join(json.dumps(event) + "\n" for event in events).encode()
