from bifolio.match import LEXICON_SET
from bifolio.providers import get_provider
from bifolio.tailor import format_report, guard, tailor
from fakes import FakeModel

VOCAB = set(LEXICON_SET)


def test_guard_accepts_rewording():
    original = "Built the refunds API in Python and FastAPI, now handling 40,000 refunds a month."
    proposed = "Designed and run the Python refunds REST API (FastAPI), handling 40,000 refunds a month."
    context = original + " rest apis"
    assert guard(original, proposed, context, VOCAB) == []


def test_guard_rejects_new_numbers():
    reasons = guard("Cut latency by caching in Redis.", "Cut latency by 65% by caching in Redis.", "", VOCAB)
    assert reasons == ["adds the number 65"]


def test_guard_rejects_new_skills():
    reasons = guard("Built services in Python.", "Built Python services on Kubernetes.", "", VOCAB)
    assert "adds 'kubernetes', which this entry never mentions" in reasons


def test_guard_accepts_synonyms():
    assert guard("Wrote the Postgres schema.", "Wrote the PostgreSQL schema.", "", VOCAB) == []


def test_guard_rejects_new_names():
    reasons = guard("Led a migration.", "Led a migration for Google.", "", VOCAB)
    assert reasons == ["adds the name 'Google'"]


def test_guard_rejects_empty_and_long():
    assert guard("short", "", "", VOCAB) == ["the rewrite is empty"]
    assert "is much longer than the original" in guard("short", "word " * 60, "", VOCAB)


def test_offline_tailor_reorders_without_changing_facts(sample, job):
    result = tailor(sample, job)
    first = result.resume["work"][0]["highlights"][0]
    assert "refunds" in first or "Python" in first
    assert sorted(result.resume["work"][0]["highlights"]) == sorted(sample["work"][0]["highlights"])
    assert result.score_before == result.score_after
    assert {"kafka", "kubernetes"} <= set(result.missing)
    assert result.resume["meta"]["bifolio"]["tailoredFor"].startswith("Senior Backend Engineer")
    assert result.rewrites == []
    assert "meta" not in sample


def test_projects_and_skills_move_up(sample):
    result = tailor(sample, "We want Svelte. Svelte everywhere.")
    assert result.resume["projects"][0]["name"] == "Plaza Board"


def test_max_highlights(sample, job):
    result = tailor(sample, job, max_highlights=2)
    assert all(len(w["highlights"]) <= 2 for w in result.resume["work"])


def test_model_rewrites_go_through_the_guard(sample, job):
    answer = {
        "summary": "Backend engineer building payment APIs in Python, 10 years at Stripe.",
        "highlights": {
            "work.0.0": "Built the Python and FastAPI refunds API, handling 40,000 refunds a month.",
            "work.0.1": "Cut p95 latency from 900 ms to 310 ms using Redis and Kafka.",
            "nope.9.9": "ignored",
        },
    }
    with FakeModel(answer) as fake:
        provider = get_provider("ollama", "m", fake.url)
        result = tailor(sample, job, provider)
    by_id = {r.id: r for r in result.rewrites}
    assert by_id["work.0.0"].accepted
    assert not by_id["work.0.1"].accepted and "adds 'kafka'" in by_id["work.0.1"].reasons[0]
    assert not by_id["basics.summary"].accepted
    assert result.resume["basics"]["summary"] == sample["basics"]["summary"]
    assert "Kafka" not in str(result.resume["work"])
    report = format_report(result)
    assert "1 accepted, 2 rejected by the guard." in report
    assert "## Not in your resume" in report


def test_model_failure_keeps_offline_result(sample, job):
    provider = get_provider("ollama", "m", "http://127.0.0.1:9")
    provider.timeout = 2
    result = tailor(sample, job, provider)
    assert result.model_error and "could not reach" in result.model_error
    assert "No rewrites" in format_report(result)
