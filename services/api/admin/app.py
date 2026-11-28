"""Standalone admin console server.

Serves only ``apps/admin`` and proxies API calls to the main gateway. Keeping
this process separate is what guarantees that no admin HTML/JS/CSS is shipped
in the public web bundle. The gateway remains the only authentication authority;
this proxy only refuses obviously unauthenticated admin calls (defence in depth).

Environment:
  PORT          listen port (default 8081)
  API_UPSTREAM  gateway base URL, no trailing slash (default http://127.0.0.1:8080)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from services.api import env as env_config  # noqa: E402

STATIC_ROOT = ROOT / 'apps' / 'admin'
UPSTREAM = os.getenv('API_UPSTREAM', 'http://127.0.0.1:8080').rstrip('/')
PORT = env_config.integer('PORT', 8081, minimum=1, maximum=65535)


class AdminHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_ROOT), **kwargs)

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_GET(self):
        self._route('GET')

    def do_POST(self):
        self._route('POST')

    def _route(self, method):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith('/api/'):
            return self._proxy(method)
        if method != 'GET':
            return self.send_error(405, 'method not allowed')
        return super().do_GET()

    def _send_json(self, payload, status):
        raw = json.dumps(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _proxy(self, method):
        path = urllib.parse.urlparse(self.path).path
        if (path.startswith('/api/admin/') and path != '/api/admin/login'
                and not self.headers.get('Authorization', '').startswith('Bearer ')):
            return self._send_json({'error': 'authentication required'}, 401)
        length = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(length) if length else None
        request = urllib.request.Request(UPSTREAM + self.path, data=body, method=method)
        for header in ('Authorization', 'Content-Type'):
            value = self.headers.get(header)
            if value:
                request.add_header(header, value)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload, status, content_type = response.read(), response.status, response.headers.get('Content-Type')
        except urllib.error.HTTPError as exc:
            payload, status = exc.read(), exc.code
            content_type = exc.headers.get('Content-Type', 'application/json')
        except Exception as exc:
            return self._send_json({'error': f'upstream unavailable: {type(exc).__name__}'}, 502)
        self.send_response(status)
        self.send_header('Content-Type', content_type or 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    env_config.validate()
    server = ThreadingHTTPServer(('0.0.0.0', PORT), AdminHandler)
    server.daemon_threads = True
    print(f'KOOORA PRO admin console on :{PORT} -> {UPSTREAM}', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
