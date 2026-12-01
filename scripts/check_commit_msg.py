#!/usr/bin/env python3
"""Enforce the commit message convention: one line, Conventional Commits, lowercase imperative,
at most 72 ASCII characters, no trailing period, no body.

Usage: check_commit_msg.py MESSAGE_FILE   (the commit-msg hook passes the file path)
"""

from __future__ import annotations

import re
import sys

PATTERN = re.compile(
    r"^(feat|fix|docs|chore|ci|test|refactor|perf|build|style|revert)"
    r"\([a-z0-9-]+\): [a-z0-9][^\n]*[^.\s]$"
)


def problems(message: str) -> list[str]:
    lines = [ln for ln in message.splitlines() if not ln.startswith("#")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return ["empty message"]
    subject, rest = lines[0], [ln for ln in lines[1:] if ln.strip()]
    out = []
    if len(subject) > 72:
        out.append(f"subject is {len(subject)} characters (max 72)")
    if not subject.isascii():
        out.append("subject is not pure ASCII")
    if not PATTERN.match(subject):
        out.append("subject is not 'type(scope): lowercase imperative' without a final period")
    if rest:
        out.append("message has a body; use a single line")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        found = problems(f.read())
    for p in found:
        print(f"commit-msg: {p}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
