#!/usr/bin/env python3
"""Copy canonical shared modules into every service (each service builds standalone).

Usage:
    python backend/shared/development-tools/sync_shared.py          # write copies
    python backend/shared/development-tools/sync_shared.py --check  # CI: fail if stale
"""

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
SHARED = BACKEND / "shared"
SERVICES = BACKEND / "services"

# canonical file (relative to backend/shared) -> destination (relative to each service)
FILES = {
    "auth-client/jwt_auth.py": "common/jwt_auth.py",
    "auth-client/test_jwt_auth.py": "tests/test_jwt_auth.py",
}

HEADER = "# GENERATED from backend/shared/{src}. Do not edit; run sync_shared.py.\n"


def expected(src: str) -> str:
    return HEADER.format(src=src) + (SHARED / src).read_text()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    stale = []
    for service in sorted(p for p in SERVICES.iterdir() if (p / "manage.py").exists()):
        for src, dest in FILES.items():
            target = service / dest
            content = expected(src)
            if target.exists() and target.read_text() == content:
                continue
            if args.check:
                stale.append(target.relative_to(BACKEND.parent))
            else:
                target.write_text(content)
                print(f"synced {target.relative_to(BACKEND.parent)}")

    if stale:
        print("Out-of-date shared copies (run sync_shared.py):", *stale, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
