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
import contextlib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

try:  # optional: parse YAML properly when PyYAML is installed (it is a package dependency)
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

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


REGULAR_MODES = {"100644", "100755"}
SPECIAL_MODES = {"120000": "symbolic link", "160000": "submodule"}


def index_entries(repo: Path, modes: bool = False) -> list:
    """Every entry of the index, i.e. what the next commit contains: (path, sha), or
    (mode, path, sha) with `modes`."""
    out = []
    for rec in git(repo, "ls-files", "-s", "-z").split("\0"):
        if not rec:
            continue
        meta, _, path = rec.partition("\t")
        mode, sha, _stage = meta.split()
        out.append((mode, path, sha) if modes else (path, sha))
    return out


def tracked_paths(repo: Path) -> list[str]:
    return sorted({p for p, _ in index_entries(repo)})


def history_entries(repo: Path, specials: set | None = None) -> set[tuple[str, str]]:
    """(path, blob sha) for every regular file in every commit reachable from any ref; symbolic
    links and submodules are collected into `specials` as (mode, path)."""
    pairs: set[tuple[str, str]] = set()
    for commit in git(repo, "rev-list", "--all").split():
        for rec in git(repo, "ls-tree", "-r", "-z", commit).split("\0"):
            if not rec:
                continue
            meta, _, path = rec.partition("\t")
            mode, kind, sha = meta.split()
            if mode in SPECIAL_MODES:
                if specials is not None:
                    specials.add((mode, path))
            elif kind == "blob":
                pairs.add((path, sha))
    return pairs


SEPARATORS = re.compile(r"[-_./\\]+")
# zip (also docx/xlsx/jar), gzip, 7z, rar, xz, bzip2, PDF: compressed or encoded content that a
# text scan cannot see into. Such files are refused rather than half-scanned.
OPAQUE_MAGIC = (b"PK\x03\x04", b"\x1f\x8b", b"7z\xbc\xaf\x27\x1c", b"Rar!", b"\xfd7zXZ", b"BZh",
                b"%PDF")


def _path_hits(terms: list[str], path: str) -> list[int]:
    """Terms in a file name or directory name, also when words are joined by - _ . or /."""
    plain = normalise(path)
    spaced = normalise(SEPARATORS.sub(" ", path))
    return [i for i, t in enumerate(terms, 1)
            if t in plain or normalise(SEPARATORS.sub(" ", t)) in spaced]


def _show(path: str, terms: list[str]) -> str:
    """A path as printed in diagnostics: withheld (as a short hash) when it contains a term."""
    if _path_hits(terms, path):
        return f"<path withheld {hashlib.sha256(path.encode()).hexdigest()[:10]}>"
    return path


def _shaped(node: Any) -> bool:
    """True when a parsed document contains an offer or profile not marked synthetic."""
    if isinstance(node, dict):
        offer = isinstance(node.get("compensation"), dict)
        profile = isinstance(node.get("criteria"), dict) and (
            "risk_attitude" in node or "valuation" in node)
        if (offer or profile) and node.get("synthetic") is not True:
            return True
        return any(_shaped(v) for v in node.values())
    if isinstance(node, list):
        return any(_shaped(v) for v in node)
    return False


def _structural(path: str, data: bytes) -> bool:
    """True when a text file holds a real-looking offer or profile anywhere in it (flow style,
    nested or in a list included). Any file whose content is JSON is parsed as JSON, whatever
    its extension; .yaml, .yml, .txt and extensionless files are also parsed as YAML. A
    synthetic root marks the whole file."""
    if path in TEMPLATE_ALLOW or path.startswith("tests/fixtures/rules/"):
        return False
    text = data.decode("utf-8", "replace")
    ext = Path(path).suffix.lower()
    docs = []
    if text.lstrip().startswith(("{", "[")):
        with contextlib.suppress(ValueError):
            docs.append(json.loads(text))
    if ext in (".yaml", ".yml", ".txt", "") and yaml is not None:
        with contextlib.suppress(Exception):  # not YAML
            docs.append(yaml.safe_load(text))
    if not docs and ext in (".yaml", ".yml", ".json"):  # unparsable: fall back to line patterns
        return any(rx.search(text) for rx in SHAPE_KEYS) and not SYNTHETIC.search(text)
    for doc in docs:
        if isinstance(doc, dict) and doc.get("synthetic") is True:
            continue
        if _shaped(doc):
            return True
    return False


def _opaque(data: bytes) -> bool:
    return data.startswith(OPAQUE_MAGIC)


def _unpublishable(data: bytes) -> str | None:
    """Publication policy: a tracked file must be UTF-8 text that this scanner can read. Returns
    the reason a blob violates it (it is then refused, not half-scanned), or None."""
    if data.startswith(b"version https://git-lfs"):
        return "Git LFS pointer (the real content is stored elsewhere)"
    if _opaque(data):
        return "archive or compressed document"
    if b"\0" in data:
        return "binary or UTF-16/32 file"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "not UTF-8 text"
    return None


def _hits(terms: list[str], data: bytes) -> list[int]:
    hay = normalise(data.decode("utf-8", "replace"))
    return [i for i, t in enumerate(terms, 1) if t in hay]


def _content(problems: list[str], terms: list[str], path: str, where: str, data: bytes) -> None:
    reason = _unpublishable(data)
    if reason:
        problems.append(f"{reason} cannot be scanned and is not publishable ({where})")
        return
    if _structural(path, data):
        problems.append(f"offer/profile data without 'synthetic: true' ({where})")
    for i in _hits(terms, data):
        problems.append(f"denylist term #{i} found in {where}")


def _path(problems: list[str], terms: list[str], path: str, where: str) -> None:
    shown = _show(path, terms)
    if any(rx.search(path) for rx in PRIVATE_PATTERNS):
        problems.append(f"private path {where}: {shown}")
    for i in _path_hits(terms, path):
        problems.append(f"denylist term #{i} found in a file name {where}: {shown}")


def check(repo: Path, denylist: Path, history: bool) -> list[str]:
    problems: list[str] = []
    terms = load_terms(denylist)
    entries = []
    for mode, path, sha in index_entries(repo, modes=True):
        if mode in SPECIAL_MODES:
            problems.append(f"{SPECIAL_MODES[mode]} is tracked or staged: {_show(path, terms)}")
        else:
            entries.append((path, sha))
    if not entries:
        problems.append("no tracked files found - is this the right repository?")
    staged = read_blobs(repo, [sha for _, sha in entries])
    for path, sha in entries:
        _path(problems, terms, path, "is tracked or staged")
        shown = _show(path, terms)
        data = staged.get(sha, b"")
        _content(problems, terms, path, f"staged file {shown}", data)
        f = repo / path
        if f.is_file():
            disk = f.read_bytes()
            if disk != data:
                _content(problems, terms, path, f"working copy of {shown}", disk)
    if history and git(repo, "rev-parse", "--verify", "-q", "HEAD").strip():
        specials: set[tuple[str, str]] = set()
        pairs = history_entries(repo, specials)
        for mode, path in sorted(specials):
            problems.append(f"{SPECIAL_MODES[mode]} in history: {_show(path, terms)}")
        for path in sorted({p for p, _ in pairs}):
            _path(problems, terms, path, "in history")
        blobs = read_blobs(repo, [sha for _, sha in pairs])
        seen: set[str] = set()
        for path, sha in sorted(pairs):
            data = blobs.get(sha, b"")
            where = f"history blob {_show(path, terms)} ({sha[:10]})"
            if _structural(path, data):
                problems.append(f"offer/profile data without 'synthetic: true' in {where}")
            if sha in seen:
                continue
            seen.add(sha)
            reason = _unpublishable(data)
            if reason:
                problems.append(f"{reason} cannot be scanned and is not publishable ({where})")
                continue
            for i in _hits(terms, data):
                problems.append(f"denylist term #{i} found in {where}")
        meta = git(repo, "log", "--all", "--format=%an%n%ae%n%cn%n%ce%n%B%n")
        tags = git(repo, "for-each-ref", "refs/tags",
                   "--format=%(taggername)%0a%(taggeremail)%0a%(contents)")
        refs = git(repo, "for-each-ref", "--format=%(refname)")
        for label, text in (("commit metadata", meta), ("tag metadata", tags)):
            for i in _hits(terms, text.encode("utf-8")):
                problems.append(f"denylist term #{i} found in {label}")
        for i in sorted({i for ref in refs.split() for i in _path_hits(terms, ref)}):
            problems.append(f"denylist term #{i} found in ref names")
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
