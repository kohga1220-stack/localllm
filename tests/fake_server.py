"""A stand-in for llama-server: returns scripted replies and records every request."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeServer:
    def __init__(self):
        self.port = free_port()
        self.replies = []  # [(text, finish_reason), ...], consumed in order
        self.requests = []  # [(path, body), ...]
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, body))
                self.send_response(200)
                self.end_headers()
                if self.path == "/tokenize":
                    self.wfile.write(json.dumps({"tokens": list(range(len(body["content"])))}).encode())
                    return
                text, finish = outer.replies.pop(0)
                if body.get("stream"):
                    try:
                        for i in range(0, len(text), 5):
                            chunk = {"choices": [{"delta": {"content": text[i:i + 5]}, "finish_reason": None}]}
                            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
                        end = {"choices": [{"delta": {}, "finish_reason": finish}]}
                        self.wfile.write(("data: " + json.dumps(end) + "\n\ndata: [DONE]\n\n").encode())
                    except OSError:  # the client stopped reading (loop detection)
                        pass
                else:
                    self.wfile.write(json.dumps({
                        "choices": [{"message": {"content": text}, "finish_reason": finish}],
                        "usage": {"completion_tokens": 10, "prompt_tokens": 100},
                        "timings": {"predicted_per_second": 90.0}}).encode())

        self.httpd = HTTPServer(("127.0.0.1", self.port), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def bodies(self):
        return [b for p, b in self.requests if p == "/v1/chat/completions"]

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
