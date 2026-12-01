#!/usr/bin/env python3
"""Refuse to publish private data.

The check reads what git would publish, not what happens to be on disk:

1. Paths. No path in the index (what the next commit contains), in the working copy of a
   tracked file, or - with --history - in any tree of any commit reachable from any ref lies in
   a private location (private/, reports/, *.local.*, .env).
2. Structure. Every offer/profile-shaped YAML blob declares `synthetic: true`, except the
   packaged templates (placeholders only) and the rule fixtures. Applied to the staged blob,
   the working copy and, with --history, every historical blob.
3. Denylist. Terms from a git-ignored file (default private/denylist.txt, one term per line,
   '#' comments) must not appear in a staged blob, a tracked working-copy file, and - with
   --history - any blob reachable from any ref, any commit author/committer name, e-mail or
   message, any annotated tag's tagger or message, or any ref name. Matching ignores case and
   collapses whitespace, so a term wrapped across lines is still found. The terms never leave
   the private file: this script prints where a match occurred, never the term itself.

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


def git(repo: Path, *args: str, binary: bool = False, inp: bytes | None = None):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True,
                         input=inp)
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


def read_blobs(repo: Path, shas: list[str]) -> dict[str, bytes]:
    """Contents of many blobs through one `git cat-file --batch` call."""
    shas = sorted(set(shas))
    if not shas:
        return {}
    raw = git(repo, "cat-file", "--batch", binary=True, inp=("\n".join(shas) + "\n").encode())
    out: dict[str, bytes] = {}
    pos = 0
    for sha in shas:
        eol = raw.index(b"\n", pos)
        header = raw[pos:eol].decode().split()
        if len(header) < 3:  # "<sha> missing"
            pos = eol + 1
            continue
        size = int(header[2])
        out[sha] = raw[eol + 1:eol + 1 + size]
        pos = eol + 1 + size + 1
    return out


def index_entries(repo: Path) -> list[tuple[str, str]]:
    """(path, blob sha) for every entry of the index, i.e. what the next commit contains."""
    out = []
    for rec in git(repo, "ls-files", "-s", "-z").split("\0"):
        if not rec:
            continue
        meta, _, path = rec.partition("\t")
        mode, sha, _stage = meta.split()
        if mode != "160000":  # skip submodules
            out.append((path, sha))
    return out


def tracked_paths(repo: Path) -> list[str]:
    return sorted({p for p, _ in index_entries(repo)})


def history_entries(repo: Path) -> set[tuple[str, str]]:
    """(path, blob sha) for every file in every commit reachable from any ref."""
    pairs: set[tuple[str, str]] = set()
    for commit in git(repo, "rev-list", "--all").split():
        for rec in git(repo, "ls-tree", "-r", "-z", commit).split("\0"):
            if not rec:
                continue
            meta, _, path = rec.partition("\t")
            mode, kind, sha = meta.split()
            if kind == "blob":
                pairs.add((path, sha))
    return pairs


def _structural(path: str, text: str) -> bool:
    """True when a YAML file looks like a real offer or profile."""
    if not path.endswith((".yaml", ".yml")) or path in TEMPLATE_ALLOW \
            or path.startswith("tests/fixtures/rules/"):
        return False
    return any(rx.search(text) for rx in SHAPE_KEYS) and not SYNTHETIC.search(text)


def _hits(terms: list[str], data: bytes) -> list[int]:
    hay = normalise(data.decode("utf-8", "replace"))
    return [i for i, t in enumerate(terms, 1) if t in hay]


def check(repo: Path, denylist: Path, history: bool) -> list[str]:
    problems: list[str] = []
    terms = load_terms(denylist)
    entries = index_entries(repo)
    if not entries:
        problems.append("no tracked files found - is this the right repository?")
    staged = read_blobs(repo, [sha for _, sha in entries])
    for path, sha in entries:
        if any(rx.search(path) for rx in PRIVATE_PATTERNS):
            problems.append(f"private path is tracked or staged: {path}")
        versions = [(f"staged file {path}", staged.get(sha, b""))]
        f = repo / path
        if f.is_file():
            disk = f.read_bytes()
            if disk != versions[0][1]:
                versions.append((f"working copy of {path}", disk))
        for where, data in versions:
            text = data.decode("utf-8", "replace")
            if _structural(path, text):
                problems.append(f"offer/profile file without 'synthetic: true' ({where})")
            for i in _hits(terms, data):
                problems.append(f"denylist term #{i} found in {where}")
    if history and git(repo, "rev-parse", "--verify", "-q", "HEAD").strip():
        pairs = history_entries(repo)
        for path in sorted({p for p, _ in pairs}):
            if any(rx.search(path) for rx in PRIVATE_PATTERNS):
                problems.append(f"private path in history: {path}")
        blobs = read_blobs(repo, [sha for _, sha in pairs])
        for path, sha in sorted(pairs):
            if _structural(path, blobs.get(sha, b"").decode("utf-8", "replace")):
                problems.append(f"offer/profile file without 'synthetic: true' in history: "
                                f"{path} ({sha[:10]})")
        names: dict[str, str] = {}
        for path, sha in sorted(pairs):
            names.setdefault(sha, path)
        for sha, data in sorted(blobs.items()):
            for i in _hits(terms, data):
                problems.append(f"denylist term #{i} found in history blob {names[sha]} "
                                f"({sha[:10]})")
        meta = git(repo, "log", "--all", "--format=%an%n%ae%n%cn%n%ce%n%B%n")
        tags = git(repo, "for-each-ref", "refs/tags",
                   "--format=%(taggername)%0a%(taggeremail)%0a%(contents)")
        refs = git(repo, "for-each-ref", "--format=%(refname)")
        for label, text in (("commit metadata", meta), ("tag metadata", tags),
                            ("ref names", refs)):
            for i in _hits(terms, text.encode("utf-8")):
                problems.append(f"denylist term #{i} found in {label}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="repository root")
    ap.add_argument("--denylist", default=None, help="denylist file (default private/denylist.txt)")
    ap.add_argument("--history", action="store_true",
                    help="also scan every reachable commit, tree, blob, tag and ref name")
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
    scope = "index, working copy and history" if a.history else "index and working copy"
    print(f"privacy check: {len(problems)} problem(s); {len(tracked_paths(repo))} tracked paths; "
          f"{len(terms)} denylist term(s); scope {scope}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
