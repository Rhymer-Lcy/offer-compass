#!/usr/bin/env python3
"""Refuse to publish private data.

Checks, in order:

1. No tracked or staged path lies in a private location (private/, reports/, *.local.*, .env).
2. Every offer/profile-shaped YAML that is tracked declares `synthetic: true`, except the
   packaged templates (which carry placeholders and no personal data).
3. Optional denylist: terms in a git-ignored file (default private/denylist.txt, one term per
   line, '#' comments) must not appear in any tracked file, any blob reachable from any ref
   (--history), or any commit message. Matching ignores case and collapses whitespace, so a
   term wrapped across lines is still found. The terms never leave the private file: this
   script prints only the file and line where a match occurred, never the term itself.

Exit 0 when clean, 1 when something must be fixed, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PRIVATE_PATTERNS = [
    re.compile(r"(^|/)private/"),
    re.compile(r"(^|/)reports/"),
    re.compile(r"\.local\.[A-Za-z0-9]+$"),
    re.compile(r"(^|/)\.env(\..*)?$"),
]
TEMPLATE_ALLOW = {
    "src/offer_compass/data/profile.template.yaml",
    "src/offer_compass/data/offer.template.yaml",
}
SHAPE_KEYS = (re.compile(r"^criteria:", re.M), re.compile(r"^compensation:", re.M))
SYNTHETIC = re.compile(r"^synthetic:\s*true\s*$", re.M)


def git(repo: Path, *args: str, binary: bool = False):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)
    return out.stdout if binary else out.stdout.decode("utf-8", "replace")


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


def load_terms(path: Path) -> list[str]:
    if not path.exists():
        return []
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(normalise(line))
    return terms


def tracked_paths(repo: Path) -> list[str]:
    paths = set(git(repo, "ls-files", "-z").split("\0"))
    paths |= set(git(repo, "diff", "--cached", "--name-only", "-z").split("\0"))
    return sorted(p for p in paths if p)


def check(repo: Path, denylist: Path, history: bool) -> list[str]:
    problems: list[str] = []
    paths = tracked_paths(repo)
    if not paths:
        problems.append("no tracked files found - is this the right repository?")
    for p in paths:
        if any(rx.search(p) for rx in PRIVATE_PATTERNS):
            problems.append(f"private path is tracked or staged: {p}")
    for p in paths:
        if not p.endswith((".yaml", ".yml")) or p in TEMPLATE_ALLOW or p.startswith("tests/fixtures/rules/"):
            continue
        f = repo / p
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if any(rx.search(text) for rx in SHAPE_KEYS) and not SYNTHETIC.search(text):
            problems.append(f"offer/profile file without 'synthetic: true': {p}")
    terms = load_terms(denylist)
    if terms:
        for p in paths:
            f = repo / p
            if f.exists() and f.is_file():
                hay = normalise(f.read_text(encoding="utf-8", errors="replace"))
                for i, t in enumerate(terms, 1):
                    if t in hay:
                        problems.append(f"denylist term #{i} found in tracked file {p}")
        if history and git(repo, "rev-parse", "--verify", "-q", "HEAD").strip():
            msgs = normalise(git(repo, "log", "--all", "--format=%an %ae %s %b"))
            for i, t in enumerate(terms, 1):
                if t in msgs:
                    problems.append(f"denylist term #{i} found in commit metadata")
            objs = git(repo, "rev-list", "--all", "--objects").splitlines()
            seen = set()
            for line in objs:
                sha, _, name = line.partition(" ")
                if not name or sha in seen:
                    continue
                seen.add(sha)
                if git(repo, "cat-file", "-t", sha).strip() != "blob":
                    continue
                hay = normalise(git(repo, "cat-file", "-p", sha, binary=True).decode("utf-8", "replace"))
                for i, t in enumerate(terms, 1):
                    if t in hay:
                        problems.append(f"denylist term #{i} found in history blob {name} ({sha[:10]})")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="repository root")
    ap.add_argument("--denylist", default=None, help="denylist file (default private/denylist.txt)")
    ap.add_argument("--history", action="store_true",
                    help="also scan all reachable blobs and commit metadata")
    ap.add_argument("--require-denylist", action="store_true",
                    help="fail if the denylist is missing or empty")
    a = ap.parse_args(argv)
    repo = Path(a.repo).resolve()
    denylist = Path(a.denylist) if a.denylist else repo / "private" / "denylist.txt"
    try:
        problems = check(repo, denylist, a.history)
    except subprocess.CalledProcessError as e:
        print(f"privacy check: git failed: {e.stderr.decode(errors='replace').strip()}", file=sys.stderr)
        return 2
    terms = load_terms(denylist)
    if a.require_denylist and not terms:
        problems.append(f"denylist missing or empty: {denylist}")
    for p in problems:
        print(f"PRIVACY: {p}", file=sys.stderr)
    scope = "history and tree" if a.history else "tree"
    print(f"privacy check: {len(problems)} problem(s); {len(tracked_paths(repo))} tracked paths; "
          f"{len(terms)} denylist term(s); scope {scope}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
