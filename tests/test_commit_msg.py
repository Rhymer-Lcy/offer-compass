import importlib.util

from conftest import REPO

spec = importlib.util.spec_from_file_location("cm", REPO / "scripts" / "check_commit_msg.py")
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)


def test_accepts_the_convention():
    assert cm.problems("feat(scoring): add a thing\n") == []
    assert cm.problems("docs(docs): describe it\n# a git comment line\n") == []


def test_rejects_each_violation():
    long = "docs(docs): document city fallback, conditional constraints and night hours"
    assert len(long) == 75 and any("75 characters" in p for p in cm.problems(long))
    assert cm.problems("Add stuff") and cm.problems("feat(x): Add stuff")
    assert cm.problems("feat(x): add stuff.")
    assert any("body" in p for p in cm.problems("feat(x): add stuff\n\nmore text\n"))
    assert any("ASCII" in p for p in cm.problems("feat(x): add 中文"))
    assert cm.problems("") == ["empty message"]
