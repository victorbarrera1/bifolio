from datetime import date

import pytest

from bifolio.resume import (
    ResumeError,
    all_skills,
    date_range,
    errors,
    format_date,
    load,
    location_text,
    validate,
    years_of_experience,
)


def test_sample_is_valid(sample):
    assert validate(sample) == []


def test_name_is_required():
    problems = validate({"basics": {}})
    assert any(p.path == "/basics/name" and p.level == "error" for p in problems)


def test_missing_basics_is_an_error():
    assert errors(validate({}))[0].path == "/basics"


@pytest.mark.parametrize("value", ["2024", "2024-03", "2024-03-15"])
def test_good_dates(value):
    assert not errors(validate({"basics": {"name": "A"}, "work": [{"startDate": value}]}))


@pytest.mark.parametrize("value", ["March 2024", "2024/03", "2024-13", "24-03"])
def test_bad_dates(value):
    problems = errors(validate({"basics": {"name": "A"}, "work": [{"startDate": value}]}))
    assert problems and problems[0].path == "/work/0/startDate"


def test_end_before_start():
    problems = errors(validate({"basics": {"name": "A"}, "work": [{"startDate": "2024-05", "endDate": "2023"}]}))
    assert "ends (2023) before it starts (2024-05)" in problems[0].message


def test_highlights_must_be_strings():
    problems = errors(validate({"basics": {"name": "A"}, "projects": [{"highlights": ["ok", 3]}]}))
    assert problems[0].path == "/projects/0/highlights"


def test_bad_email_and_url():
    problems = errors(validate({"basics": {"name": "A", "email": "nope", "url": "ftp://x"}}))
    assert {p.path for p in problems} == {"/basics/email", "/basics/url"}


def test_warnings_for_missing_label_and_summary():
    problems = validate({"basics": {"name": "A"}})
    assert {p.path for p in problems if p.level == "warning"} == {"/basics/label", "/basics/summary"}


def test_load_reports_line_of_bad_json(tmp_path):
    f = tmp_path / "r.json"
    f.write_text('{\n  "basics": {,\n}', encoding="utf-8")
    with pytest.raises(ResumeError, match=r"r.json:2:\d+: invalid JSON"):
        load(f)


def test_load_accepts_bom(tmp_path):
    f = tmp_path / "r.json"
    f.write_bytes(b'\xef\xbb\xbf{"basics": {"name": "A"}}')
    assert load(f)["basics"]["name"] == "A"


def test_load_missing_file(tmp_path):
    with pytest.raises(ResumeError, match="not found"):
        load(tmp_path / "nope.json")


def test_format_date():
    assert format_date("2024-03") == "Mar 2024"
    assert format_date("2024") == "2024"
    assert format_date(None) == ""


def test_date_range_open_ended():
    assert date_range({"startDate": "2023-04"}) == "Apr 2023 – Present"
    assert date_range({"date": "2024-06"}) == "Jun 2024"


def test_years_counts_overlaps_once():
    data = {
        "work": [
            {"startDate": "2020-01", "endDate": "2022-01"},
            {"startDate": "2021-01", "endDate": "2023-01"},
        ]
    }
    assert years_of_experience(data, today=date(2026, 1, 1)) == 3.0


def test_all_skills_prefers_keywords(sample):
    skills = all_skills(sample)
    assert "Python" in skills and "Backend" not in skills
    assert len(skills) == len({s.lower() for s in skills})


def test_location_drops_repeats():
    assert location_text({"location": {"city": "Lima", "region": "Lima", "countryCode": "PE"}}) == "Lima, PE"
