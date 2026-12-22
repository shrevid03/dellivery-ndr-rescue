"""Runs the stand-in TMS as a server, for working without the real sandbox.

  python scripts/local_tms.py 9000 path/to/ndr_events.jsonl
  TMS_BASE_URL=http://127.0.0.1:9000 uvicorn app.asgi:app
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.mock_tms import MockTMS  # noqa: E402

tms = MockTMS(p_500=0.1, p_lost=0.2)
if len(sys.argv) > 2:
    for line in open(sys.argv[2], encoding="utf-8"):
        n = json.loads(line)
        tms.add(n["awb"])
        tms.ndrs[n["awb"]] = {**n, "status": "open"}
else:
    for i in range(60):
        tms.add(f"LOCAL{i:03}")


class Handler(BaseHTTPRequestHandler):
    def _go(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            res = tms.handle(httpx.Request(self.command, f"http://tms{self.path}", content=body, headers=dict(self.headers)))
        except httpx.ReadTimeout:
            self.close_connection = True
            return
        self.send_response(res.status_code)
        for name, value in res.headers.items():
            if name.lower() not in ("content-length", "transfer-encoding"):
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(res.content)))
        self.end_headers()
        self.wfile.write(res.content)

    do_GET = do_POST = _go

    def log_message(self, *_):
        pass


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 9000), Handler).serve_forever()
