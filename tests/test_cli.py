import json

import pytest

from bifolio import __version__
from bifolio.cli import main
from fakes import FakeModel


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    return tmp_path


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert capsys.readouterr().out.strip() == f"bifolio {__version__}"


def test_init_does_not_overwrite(workdir, capsys):
    (workdir / "resume.json").write_text('{"basics": {"name": "Mine"}}', encoding="utf-8")
    assert main(["init"]) == 0
    assert "exists, left as it is" in capsys.readouterr().out
    assert "Mine" in (workdir / "resume.json").read_text("utf-8")


def test_validate(workdir, capsys):
    assert main(["validate", "resume.json"]) == 0
    (workdir / "bad.json").write_text('{"basics": {}}', encoding="utf-8")
    assert main(["validate", "bad.json"]) == 1
    assert "bad.json/basics/name: error" in capsys.readouterr().out


def test_build_and_audit(workdir, capsys):
    assert main(["build", "resume.json", "-o", "site", "--base-url", "https://camila.example.com"]) == 0
    out = capsys.readouterr().out
    assert "✓ built 8 files in site" in out and "audit score 100/100" in out
    assert (workdir / "site" / "sitemap.xml").is_file()
    assert main(["audit", "site"]) == 0
    assert "score 100/100" in capsys.readouterr().out


def test_audit_json_and_strict(workdir, capsys):
    main(["build", "resume.json", "-o", "site"])
    capsys.readouterr()
    assert main(["audit", "site", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["score"] == 100
    (workdir / "site" / "index.html").write_text(
        '<html><head><title>x</title><script type="application/ld+json">{"@type":"Person","name":"Camila Reyes"}'
        "</script></head><body><h1>Camila Reyes</h1>"
        + "<p>Backend Engineer at Tidepool Payments 2023 2021 Cerro Alegre Logistics Software Developer</p>" * 4
        + "</body></html>",
        encoding="utf-8",
    )
    assert main(["audit", "site"]) == 0
    assert main(["audit", "site", "--strict"]) == 1


def test_audit_fails_on_errors(tmp_path):
    assert main(["audit", str(tmp_path)]) == 1


def test_build_refuses_invalid_resume(workdir, capsys):
    (workdir / "bad.json").write_text('{"basics": {"name": ""}}', encoding="utf-8")
    assert main(["build", "bad.json"]) == 1
    assert "/basics/name" in capsys.readouterr().err


def test_bad_json_is_a_clean_error(workdir, capsys):
    (workdir / "broken.json").write_text("{", encoding="utf-8")
    assert main(["build", "broken.json"]) == 1
    assert "invalid JSON" in capsys.readouterr().err


def test_tailor_offline(workdir, capsys):
    assert main(["tailor", "resume.json", "--job", "job.txt", "-o", "out/t.json", "--report", "report.md"]) == 0
    out = capsys.readouterr().out
    assert "not in your resume (not added)" in out
    assert json.loads((workdir / "out" / "t.json").read_text("utf-8"))["meta"]["bifolio"]
    assert (workdir / "report.md").read_text("utf-8").startswith("# Tailoring report")


def test_tailor_with_model(workdir, capsys):
    answer = {"highlights": {"work.0.0": "Mentored two junior engineers on AWS and Kafka."}}
    with FakeModel(answer) as fake:
        code = main(["tailor", "resume.json", "--job", "job.txt", "--provider", "ollama", "--base-url", fake.url])
    assert code == 0
    out = capsys.readouterr().out
    assert "✗ rewrite work.0.0 rejected: adds 'aws', which this entry never mentions; adds 'kafka'" in out


def test_screen_text_and_json(workdir, capsys):
    main(["build", "resume.json", "-o", "site"])
    capsys.readouterr()
    assert main(["screen", "site", "--job", "job.txt"]) == 0
    assert "What an AI screener can extract" in capsys.readouterr().out
    assert main(["screen", "resume.json", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["facts"]["name"] == "Camila Reyes"


def test_missing_file(tmp_path, capsys):
    assert main(["tailor", str(tmp_path / "nope.json"), "--job", "x.txt"]) == 1
    assert "not found" in capsys.readouterr().err
