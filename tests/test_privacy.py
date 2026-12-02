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
    assert any("denylist term #1 found in staged file doc.md" in p for p in found)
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


def test_staged_content_is_scanned_not_the_working_copy(repo):
    # Review finding F01: stage a term, restore the file on disk without restaging.
    (repo / "README.md").write_text(f"public {SECRET}\n", encoding="utf-8")
    git(repo, "add", "README.md")
    (repo / "README.md").write_text("public\n", encoding="utf-8")
    assert any("staged file README.md" in p for p in problems(repo, history=False))


def test_unstaged_working_copy_is_scanned_too(repo):
    (repo / "README.md").write_text(f"public {SECRET}\n", encoding="utf-8")
    assert any("working copy of README.md" in p for p in problems(repo, history=False))


def test_deleted_private_path_and_real_offer_in_history(repo):
    # Review finding F02: content without a denylist term, committed and deleted again.
    (repo / "reports").mkdir()
    (repo / "reports" / "r.md").write_text("salary 1\n", encoding="utf-8")
    (repo / "o.yaml").write_text("compensation: {monthly_base: 1}\n", encoding="utf-8")
    git(repo, "add", "-f", "reports/r.md", "o.yaml")
    git(repo, "commit", "-q", "-m", "add")
    git(repo, "rm", "-q", "reports/r.md", "o.yaml")
    git(repo, "commit", "-q", "-m", "remove")
    assert problems(repo, history=False) == []
    found = problems(repo, history=True)
    assert "private path in history: reports/r.md" in found
    assert any("without 'synthetic: true' in history blob o.yaml" in p for p in found)


@pytest.mark.parametrize("where", ["tag", "committer", "ref"])
def test_terms_in_tags_committer_and_ref_names(repo, where):
    if where == "tag":
        git(repo, "tag", "-a", "v1", "-m", f"release for {SECRET}")
        label = "tag metadata"
    elif where == "committer":
        (repo / "a.txt").write_text("a\n", encoding="utf-8")
        git(repo, "add", "a.txt")
        git(repo, "-c", f"user.name={SECRET}", "commit", "-q", "-m", "x",
            "--author", "t <t@example.invalid>")
        label = "commit metadata"
    else:
        git(repo, "branch", "acme-hidden-robotics")
        (repo / "private" / "denylist.txt").write_text("acme-hidden-robotics\n", encoding="utf-8")
        label = "ref names"
    found = problems(repo, history=True)
    assert any(label in p for p in found)
    assert all(SECRET.lower() not in p.lower() for p in found)



def test_term_in_a_file_name_is_caught_and_never_printed(repo):
    # Review finding F12 (1): the name carries the term, the content does not.
    (repo / "notes-acme_hidden.robotics.md").write_text("nothing\n", encoding="utf-8")
    git(repo, "add", "notes-acme_hidden.robotics.md")
    found = problems(repo, history=False)
    assert any("found in a file name is tracked or staged: <path withheld" in p for p in found)
    assert all("acme" not in p.lower() for p in found)
    git(repo, "commit", "-q", "-m", "x")
    git(repo, "rm", "-q", "notes-acme_hidden.robotics.md")
    git(repo, "commit", "-q", "-m", "rm")
    found = problems(repo, history=True)
    assert any("found in a file name in history: <path withheld" in p for p in found)
    assert all("acme" not in p.lower() for p in found)


@pytest.mark.parametrize("name,text", [
    ("offer.json", '{"compensation": {"monthly_base": 50000}}'),
    ("offers.json", '{"items": [{"id": "x", "compensation": {"monthly_base": 1}}]}'),
    ("o.yaml", "{compensation: {monthly_base: 50000}}"),
    ("p.yaml", "name: me\nvaluation: {}\ncriteria: {financial: {swing: 100}}"),
])
def test_structured_offers_and_profiles_need_the_synthetic_marker(repo, name, text):
    # Review finding F12 (2): JSON, flow-style and nested data, not only block-style YAML.
    (repo / name).write_text(text + "\n", encoding="utf-8")
    git(repo, "add", name)
    assert any("without 'synthetic: true'" in p for p in problems(repo, history=False))


def test_synthetic_root_and_reports_without_offers_pass(repo):
    (repo / "ok.json").write_text('{"synthetic": true, "compensation": {"monthly_base": 1}}\n',
                                  encoding="utf-8")
    (repo / "report.json").write_text('{"ranking": [{"criteria": {"financial": {}}}]}\n',
                                      encoding="utf-8")
    git(repo, "add", "ok.json", "report.json")
    assert problems(repo, history=False) == []


def test_archives_are_refused(repo):
    import zipfile

    with zipfile.ZipFile(repo / "bundle.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("note.txt", f"about {SECRET} " * 50)
    git(repo, "add", "bundle.zip")
    assert any("archive or compressed document" in p for p in problems(repo, history=False))


@pytest.mark.parametrize("name,data,expect", [
    # Review finding F17: other encodings and structured data in other file types.
    ("notes.txt", f"about {SECRET}\n".encode("utf-16"), "binary or UTF-16/32 file"),
    ("o.yaml", "compensation:\n  monthly_base: 50000\n".encode("utf-16"), "binary or UTF-16/32"),
    ("dump.txt", b'{"compensation": {"monthly_base": 50000}}\n', "without 'synthetic: true'"),
    ("latin.txt", "café\n".encode("latin-1"), "not UTF-8 text"),
    ("data.bin", b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"0" * 64
     + b"\nsize 12\n", "Git LFS pointer"),
])
def test_publication_policy_refuses_what_cannot_be_scanned(repo, name, data, expect):
    (repo / name).write_bytes(data)
    git(repo, "add", name)
    assert any(expect in p for p in problems(repo, history=False))


@pytest.mark.parametrize("mode,label", [("120000", "symbolic link"), ("160000", "submodule")])
def test_symlinks_and_submodules_are_refused(repo, mode, label):
    sha = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
                         input=b"private/offer.yaml", capture_output=True,
                         check=True).stdout.decode().strip()
    if mode == "160000":
        sha = "1" * 40
    git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{sha},special")
    assert f"{label} is tracked or staged: special" in problems(repo, history=False)
    git(repo, "commit", "-q", "-m", "special")
    git(repo, "rm", "-q", "--cached", "special")
    git(repo, "commit", "-q", "-m", "remove")
    assert f"{label} in history: special" in problems(repo, history=True)


def test_utf16_file_removed_from_the_tree_is_still_found_in_history(repo):
    (repo / "n.txt").write_bytes(f"{SECRET}\n".encode("utf-16"))
    git(repo, "add", "n.txt")
    git(repo, "commit", "-q", "-m", "add")
    git(repo, "rm", "-q", "n.txt")
    git(repo, "commit", "-q", "-m", "remove")
    assert problems(repo, history=False) == []
    assert any("binary or UTF-16/32 file" in p and "history blob n.txt" in p
               for p in problems(repo, history=True))
