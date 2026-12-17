#!/usr/bin/env python3
"""Verify a hash-chained JSONL audit buffer (stdlib only).

Usage:
    python3 scripts/verify_buffer.py offline_audit_buffer.jsonl

Exit code 0 = chain valid, 1 = chain invalid or buffer unreadable.
Works on buffers written by oc_edge_node.py and on JSONL exported
from the browser dashboard (identical hash construction).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oc_core import read_jsonl, verify_chain


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("buffer", help="path to the .jsonl audit buffer")
    args = parser.parse_args(argv)

    try:
        entries = read_jsonl(args.buffer)
    except FileNotFoundError:
        print(f"FAIL: buffer not found: {args.buffer}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"FAIL: {args.buffer}: {exc}", file=sys.stderr)
        return 1

    ok, errors = verify_chain(entries)
    actions = {}
    for entry in entries:
        action = entry.get("action", "?")
        actions[action] = actions.get(action, 0) + 1
    summary = ", ".join(f"{name}={count}" for name, count in sorted(actions.items())) or "no entries"
    print(f"entries: {len(entries)} ({summary})")
    if ok:
        print("OK: hash chain valid")
        return 0
    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
