#!/usr/bin/env python3
"""Phase 6: the Web Push delivery worker.

Polls the fan notifications created by the platform (goals and red
cards for followed teams/leagues) and delivers them to each user's
stored Web Push subscriptions via integration/push_delivery.py.

Run modes:
  python3 scripts/push_worker.py --once   # one pass, then exit
  python3 scripts/push_worker.py          # loop every PUSH_POLL_SECONDS

Requires VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY and VAPID_SUBJECT in the
environment (generate a keypair with scripts/generate_vapid_keys.py).
Delivery state lives in a small JSON ledger (PUSH_LEDGER_PATH, default
database/push_deliveries.json): a notification is pushed to a given
subscription at most once per recorded outcome; retryable failures
stay out of the ledger and are retried on the next pass.
"""
import json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'integration' / 'api'))

from integration import push_delivery

LEDGER_PATH = Path(os.getenv('PUSH_LEDGER_PATH', ROOT / 'database' / 'push_deliveries.json'))


def load_ledger() -> dict:
    try:
        data = json.loads(LEDGER_PATH.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {'sent': {}}
    except (OSError, ValueError):
        return {'sent': {}}


def save_ledger(ledger: dict) -> None:
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LEDGER_PATH.with_suffix('.tmp')
    tmp.write_text(json.dumps(ledger, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, LEDGER_PATH)


def one_pass() -> dict:
    import server  # the API module owns connect() and its store config
    ledger = load_ledger()
    summary, ledger = push_delivery.deliver_pending(
        server.connect, ledger,
        public_key=os.environ['VAPID_PUBLIC_KEY'],
        private_key=os.environ['VAPID_PRIVATE_KEY'],
        subject=os.getenv('VAPID_SUBJECT', 'mailto:ops@example.com'))
    save_ledger(ledger)
    return summary


def main() -> int:
    if not push_delivery.vapid_configured():
        print('VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY must be set; '
              'generate them with scripts/generate_vapid_keys.py', file=sys.stderr)
        return 2
    once = '--once' in sys.argv
    interval = max(5, int(os.getenv('PUSH_POLL_SECONDS', '15')))
    while True:
        summary = one_pass()
        print(f"[{time.strftime('%H:%M:%S')}] push pass: {summary}", flush=True)
        if once:
            return 0
        time.sleep(interval)


if __name__ == '__main__':
    raise SystemExit(main())
