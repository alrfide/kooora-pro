#!/usr/bin/env python3
"""Generate a VAPID keypair for Web Push (Phase 6).

Prints environment lines for the operator to store as SECRETS (hosting
variables), never in the repository. The public key is safe to expose —
the site serves it at /api/push/vapid-public-key — but the pair is
generated together so both lines come from one run.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.api.push_delivery import generate_vapid_keypair


def main():
    public, private = generate_vapid_keypair()
    print('# Store these as environment secrets (e.g. HF Space Variables and secrets):')
    print(f'VAPID_PUBLIC_KEY={public}')
    print(f'VAPID_PRIVATE_KEY={private}')
    print('VAPID_SUBJECT=mailto:ops@example.com  # replace with a real contact')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
