"""Outbound-only pull worker prototype (stdlib HTTP, zero inbound ports needed).

Workers connect OUT to the coordinator to pull jobs and submit results —
compatible with NAT/firewalled home PCs, WSL2 without portproxy, and future
external WAN/Build Club nodes.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import queue
import threading
import urllib.request


class PullCoordinator:
    def __init__(self) -> None:
        self._queue: queue.SimpleQueue[dict] = queue.SimpleQueue()
        self._results: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._event = threading.Event()

    def enqueue(self, job: dict) -> None:
        self._queue.put(job)

    def next_job(self) -> dict | None:
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None

    def submit_result(self, result: dict) -> bool:
        job_id = result.get("job_id")
        if not job_id:
            return False
        with self._lock:
            if job_id in self._results:
                return False  # Reject duplicate completion.
            self._results[job_id] = result
            self._event.set()
            return True

    def get_result(self, job_id: str) -> dict | None:
        with self._lock:
            return self._results.get(job_id)


def start_coordinator_server(coord: PullCoordinator, bind: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: dict) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/next":
                job = coord.next_job()
                self._send(200 if job else 204, job or {})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            if self.path == "/enqueue":
                coord.enqueue(body)
                self._send(202, {"queued": True, "job_id": body.get("job_id")})
            elif self.path == "/result":
                accepted = coord.submit_result(body)
                self._send(200 if accepted else 409, {"accepted": accepted})
            else:
                self._send(404, {"error": "not found"})

        def log_message(self, format, *args):  # noqa: A002
            return

    server = ThreadingHTTPServer((bind, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def run_pull_worker_once(base_url: str, worker_id: str, handler) -> bool:
    """Pull one job OUT from the coordinator, execute handler(job), and POST result."""
    req = urllib.request.Request(f"{base_url}/next", method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status == 204:
            return False
        job = json.loads(resp.read().decode("utf-8"))
    output = handler(job)
    payload = json.dumps({"job_id": job["job_id"], "worker_id": worker_id, "output": output}).encode("utf-8")
    post = urllib.request.Request(
        f"{base_url}/result",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(post, timeout=10) as resp:
        return resp.status == 200
