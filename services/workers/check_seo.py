#!/usr/bin/env python3
"""Phase 10: verify the checked-in SEO/i18n artifacts.

    python services/workers/check_seo.py            # template-safe checks
    python services/workers/check_seo.py --strict   # reject placeholder hosts

Exits 0 on pass, 1 when any issue is found. Never prints translation content
or secrets, only the failing contract names.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api import seo_verify  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--strict", action="store_true",
                        help="reject kooora.example.com placeholders")
    args = parser.parse_args(argv)
    report = seo_verify.verify_project(args.root, strict=args.strict)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
