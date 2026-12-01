"""End to end through the command line, including report determinism."""

import json

from conftest import REPO

from offer_compass.cli import main

EX = REPO / "examples"


def run(args, capsys):
    code = main(args)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_init_creates_private_workspace(tmp_path, capsys):
    ws = tmp_path / "ws"
    code, out, _ = run(["init", "--dir", str(ws)], capsys)
    assert code == 0
    assert (ws / ".gitignore").read_text(encoding="utf-8").strip().endswith("*")
    assert (ws / "profile.yaml").exists() and (ws / "offers" / "offer-a.yaml").exists()
    (ws / "profile.yaml").write_text("changed", encoding="utf-8")
    run(["init", "--dir", str(ws)], capsys)
    assert (ws / "profile.yaml").read_text(encoding="utf-8") == "changed"  # never overwritten
    # the templates the workspace starts from are valid
    code, out, _ = run(["validate", str(ws / "offers" / "offer-a.yaml")], capsys)
    assert code == 0


def test_validate_reports_field_paths(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: x\nname: X\ncity: shanghai\ncompensation: {monthly_base: [3, 1]}\n"
                   "workload: {weekly_hours: 40, typo: 1}\n", encoding="utf-8")
    code, _, err = run(["validate", str(bad)], capsys)
    assert code == 1
    assert "compensation.monthly_base" in err and "workload.typo" in err


def test_validate_examples(capsys):
    files = [str(EX / "profile.yaml")] + [str(p) for p in sorted((EX / "offers").glob("*.yaml"))]
    code, out, _ = run(["validate", *files], capsys)
    assert code == 0 and out.count("ok ") == len(files)


def test_evaluate_examples_is_deterministic_and_matches_committed_report(tmp_path, capsys):
    """The committed example report must be exactly what the current code produces."""
    args = ["evaluate", "--profile", str(EX / "profile.yaml"), "--offers", str(EX / "offers"),
            "--out", str(tmp_path)]
    code, out, _ = run(args, capsys)
    assert code == 0 and "#1" in out
    produced = (tmp_path / "report.md").read_text(encoding="utf-8")
    committed = (EX / "report" / "report.md").read_text(encoding="utf-8")
    assert produced == committed, "examples/report is stale: regenerate it (see examples/README.md)"
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert [r["rank"] for r in data["ranking"]][:1] == [1]
    assert (EX / "report" / "report.json").read_text(encoding="utf-8") == \
        (tmp_path / "report.json").read_text(encoding="utf-8")


def test_profile_command(capsys):
    code, out, _ = run(["profile", "--profile", str(EX / "profile.yaml")], capsys)
    assert code == 0 and "Pessimism coefficient: 0.30" in out and "financial" in out


def test_questionnaire_and_rules(capsys):
    code, out, _ = run(["questionnaire", "--lang", "zh"], capsys)
    assert code == 0 and "摆幅权重" in out
    code, out, _ = run(["questionnaire", "--lang", "en"], capsys)
    assert code == 0 and "swing weights" in out
    code, out, _ = run(["rules"], capsys)
    assert code == 0 and "shanghai" in out and "annual_bonus_separate" in out


def test_errors_exit_2(tmp_path, capsys):
    code, _, err = run(["evaluate", "--profile", str(tmp_path / "missing.yaml"),
                        "--offers", str(EX / "offers"), "--out", str(tmp_path)], capsys)
    assert code == 2 and "cannot read" in err
