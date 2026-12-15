import json

from bifolio.audit import audit
from bifolio.render import build


def codes(report):
    return {f.code for f in report.findings}


def test_empty_folder(tmp_path):
    report = audit(tmp_path)
    assert {"H001", "L001", "R001", "M001"} <= codes(report)
    assert report.score <= 50


def test_not_a_folder(tmp_path):
    assert codes(audit(tmp_path / "nope")) == {"B000"}


def test_javascript_only_page(tmp_path):
    (tmp_path / "index.html").write_text(
        '<!doctype html><html lang="en"><head><title>Me</title></head>'
        '<body><div id="root"></div><script>render("lots of text here")</script></body></html>',
        encoding="utf-8",
    )
    report = audit(tmp_path)
    assert {"H004", "H006", "J001"} <= codes(report)


def test_bad_json_ld(tmp_path, sample):
    build(sample, tmp_path)
    html = (tmp_path / "index.html").read_text("utf-8")
    html = html.replace('"@type": "ProfilePage"', '"@type": "ProfilePage",,')
    (tmp_path / "index.html").write_text(html, encoding="utf-8")
    assert "J002" in codes(audit(tmp_path))


def test_json_ld_without_person(tmp_path, sample):
    build(sample, tmp_path)
    html = (tmp_path / "index.html").read_text("utf-8").replace('"@type": "Person"', '"@type": "Thing"')
    (tmp_path / "index.html").write_text(html, encoding="utf-8")
    assert "J003" in codes(audit(tmp_path))


def test_person_in_graph(tmp_path, sample):
    build(sample, tmp_path)
    html = (tmp_path / "index.html").read_text("utf-8")
    start = html.index('<script type="application/ld+json">') + len('<script type="application/ld+json">')
    end = html.index("</script>", start)
    person = json.loads(html[start:end])["mainEntity"]
    graph = json.dumps({"@context": "https://schema.org", "@graph": [{"@type": "WebSite"}, person]})
    (tmp_path / "index.html").write_text(html[:start] + graph + html[end:], encoding="utf-8")
    assert not {"J003", "J004"} & codes(audit(tmp_path))


def test_llms_txt_rules(tmp_path, sample):
    build(sample, tmp_path)
    (tmp_path / "llms.txt").write_text("Camila\n\n- [CV](cv.pdf)\n", encoding="utf-8")
    assert {"L002", "L003", "L004"} <= codes(audit(tmp_path))


def test_name_mismatch_between_formats(tmp_path, sample):
    build(sample, tmp_path)
    llms = (tmp_path / "llms.txt").read_text("utf-8").replace("# Camila Reyes", "# Cami R.")
    (tmp_path / "llms.txt").write_text(llms, encoding="utf-8")
    report = audit(tmp_path)
    assert "C001" in codes(report)
    assert "llms.txt says 'Cami R.'" in next(f.message for f in report.findings if f.code == "C001")


def test_stale_page_misses_a_job(tmp_path, sample):
    build(sample, tmp_path)
    data = json.loads((tmp_path / "resume.json").read_text("utf-8"))
    data["work"].append({"name": "Faro Labs", "position": "Tech Lead", "startDate": "2019-01", "endDate": "2020-01"})
    (tmp_path / "resume.json").write_text(json.dumps(data), encoding="utf-8")
    report = audit(tmp_path)
    missing = [f for f in report.findings if f.code == "C003"]
    assert {f.file for f in missing} == {"index.html", "resume.md", "llms-full.txt"}
    assert "C004" in codes(report)


def test_job_title_mismatch(tmp_path, sample):
    build(sample, tmp_path)
    html = (tmp_path / "index.html").read_text("utf-8").replace('"jobTitle": "Backend Engineer"', '"jobTitle": "CTO"')
    (tmp_path / "index.html").write_text(html, encoding="utf-8")
    assert "C002" in codes(audit(tmp_path))


def test_invalid_resume_json(tmp_path, sample):
    build(sample, tmp_path)
    (tmp_path / "resume.json").write_text('{"basics": {}}', encoding="utf-8")
    assert "R003" in codes(audit(tmp_path))
    (tmp_path / "resume.json").write_text("{", encoding="utf-8")
    assert "R002" in codes(audit(tmp_path))


def test_phone_is_reported_as_info(tmp_path, sample):
    build(sample, tmp_path, show_phone=True)
    report = audit(tmp_path)
    assert "P001" in codes(report)
    assert report.score == 100


def test_date_ranges_are_not_phone_numbers(tmp_path, sample):
    build(sample, tmp_path)
    assert "P001" not in codes(audit(tmp_path))


def test_report_dict(tmp_path):
    data = audit(tmp_path).to_dict()
    assert set(data) == {"root", "score", "errors", "warnings", "checked", "findings"}
    assert data["findings"][0]["code"]


def test_example_spa_portfolio_is_flagged():
    from pathlib import Path

    example = Path(__file__).resolve().parent.parent / "examples" / "spa-portfolio"
    report = audit(example)
    assert {"H006", "J001", "L004", "C001"} <= codes(report)
    assert not any(f.code == "C003" and f.file == "index.html" for f in report.findings)
