"""The privacy guard must catch every planted leak (mutation tests) and pass a clean tree."""

import importlib.util
import subprocess

import pytest
from conftest import REPO

spec = importlib.util.spec_from_file_location("privacy_check", REPO / "scripts" / "privacy_check.py")
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)

SECRET = "Acme Hidden Robotics"  # a made-up term standing in for a real employer name


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "test@example.invalid")
    git(r, "config", "user.name", "test")
    git(r, "config", "core.autocrlf", "false")
    (r / "README.md").write_text("public\n", encoding="utf-8")
    (r / "examples").mkdir()
    (r / "examples" / "offer.yaml").write_text("synthetic: true\ncompensation: {}\n",
                                               encoding="utf-8")
    (r / "private").mkdir()
    (r / "private" / "denylist.txt").write_text(f"# terms\n{SECRET}\n", encoding="utf-8")
    git(r, "add", "README.md", "examples/offer.yaml")
    git(r, "commit", "-q", "-m", "init")
    return r


def problems(repo, history=True):
    return pc.check(repo, repo / "private" / "denylist.txt", history)


def test_clean_repo_passes(repo):
    assert problems(repo) == []


def test_tracked_private_path_is_caught(repo):
    (repo / "private" / "offer.yaml").write_text("x\n", encoding="utf-8")
    git(repo, "add", "-f", "private/offer.yaml")
    assert any("private path" in p for p in problems(repo, history=False))


@pytest.mark.parametrize("name", ["notes.local.md", "reports/report.md", ".env"])
def test_other_private_patterns(repo, name):
    f = repo / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("x\n", encoding="utf-8")
    git(repo, "add", "-f", name)
    assert any("private path" in p for p in problems(repo, history=False))


def test_offer_without_synthetic_flag_is_caught(repo):
    (repo / "examples" / "real.yaml").write_text("compensation: {monthly_base: 1}\n",
                                                 encoding="utf-8")
    git(repo, "add", "examples/real.yaml")
    assert any("without 'synthetic: true'" in p for p in problems(repo, history=False))


def test_denylist_term_wrapped_across_lines_is_caught(repo):
    (repo / "doc.md").write_text("we compared Acme\n  hidden\nROBOTICS today\n", encoding="utf-8")
    git(repo, "add", "doc.md")
    found = problems(repo, history=False)
    assert any("denylist term #1 found in tracked file doc.md" in p for p in found)
    assert all(SECRET.lower() not in p.lower() for p in found)  # never echo the term


def test_denylist_in_history_and_commit_message(repo):
    (repo / "doc.md").write_text(f"{SECRET}\n", encoding="utf-8")
    git(repo, "add", "doc.md")
    git(repo, "commit", "-q", "-m", f"compare with {SECRET}")
    git(repo, "rm", "-q", "doc.md")
    git(repo, "commit", "-q", "-m", "remove")
    assert problems(repo, history=False) == []  # the tree is clean again...
    found = problems(repo, history=True)  # ...but history is not
    assert any("history blob doc.md" in p for p in found)
    assert any("commit metadata" in p for p in found)


def test_require_denylist_flag(repo, capsys):
    (repo / "private" / "denylist.txt").unlink()
    assert pc.main(["--repo", str(repo)]) == 0
    assert pc.main(["--repo", str(repo), "--require-denylist"]) == 1


def test_this_repository_is_clean():
    """Structural checks on the real repository (no denylist in CI)."""
    assert pc.check(REPO, REPO / "nonexistent-denylist.txt", history=False) == []
