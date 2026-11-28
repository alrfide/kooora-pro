#!/usr/bin/env python3
"""Featherweight keep-alive pinger for the free deployment.

Hits ``GET /api/health/ping`` — an endpoint that answers from memory
with no database or provider work — so a sleeping free instance wakes
up and stays warm. Run it from ANY always-on scheduler, e.g.:

* cron (a $0 VPS / home box):  ``*/10 * * * * python3 services/workers/keep_alive.py https://kooora-pro.onrender.com``
* cron-job.org / UptimeRobot: create a monitor for
  ``https://<your-host>/api/health/ping`` every 10 minutes instead —
  no script needed at all (see docs/PROVIDERS.md, "Cold start").

Northflank (the owner's chosen primary host) runs always-on and needs
no pinger; this exists for the Render free backup, which sleeps after
~15 idle minutes.
"""
import json, sys, urllib.request

def ping(base: str) -> dict:
    url = base.rstrip('/') + '/api/health/ping'
    req = urllib.request.Request(url, headers={'User-Agent': 'KOOORA-PRO-keepalive/1.0'})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return {'url': url, 'status': resp.status, **json.loads(resp.read())}

if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8080'
    print(json.dumps(ping(target), ensure_ascii=False))
