from bifolio.providers import get_provider
from bifolio.render import build
from bifolio.screen import extract_facts, format_screen, load_profile, screen, unsupported_claims
from fakes import FakeModel


def test_facts(sample):
    facts = extract_facts(sample)
    assert facts["name"] == "Camila Reyes"
    assert facts["current role"] == "Backend Engineer at Tidepool Payments"
    assert facts["location"] == "Valparaíso, CL"
    assert facts["public links"] == 3
    assert facts["years of experience"] > 5


def test_screen_offline_with_job(sample, job):
    result = screen(sample, job)
    assert result.agent is None
    assert 0 < result.match < 100
    assert "kafka" in result.missing
    text = format_screen(result)
    assert "Match for 'Senior Backend Engineer, Payments (Lumen Pay)'" in text
    assert "✗ " in text


def test_screen_without_job(sample):
    result = screen(sample)
    assert result.match is None
    assert "Match for" not in format_screen(result)


def test_missing_facts_are_marked():
    text = format_screen(screen({"basics": {"name": "A"}}))
    assert "headline             — (missing)" in text


def test_load_profile_from_site_folder(tmp_path, sample):
    build(sample, tmp_path)
    assert load_profile(tmp_path)["basics"]["name"] == "Camila Reyes"
    assert "phone" not in load_profile(tmp_path)["basics"]


def test_agent_answer_and_unsupported_claims(sample, job):
    answer = {
        "summary": "Python backend engineer with Kafka and Kubernetes experience.",
        "fit": 72,
        "strengths": ["Payments APIs", "PostgreSQL"],
        "gaps": ["No Kafka"],
        "questions": ["Have you run Kafka consumers?"],
    }
    with FakeModel(answer) as fake:
        result = screen(sample, job, get_provider("openai", "m", fake.url))
    assert result.agent["fit"] == 72
    assert result.unsupported == ["kafka", "kubernetes"]
    sent = fake.requests[0]["body"]["messages"][1]["content"]
    assert "Camila Reyes" in sent and "Lumen Pay" in sent and "5555" not in sent
    text = format_screen(result)
    assert "credited you with skills your profile never mentions: kafka, kubernetes" in text


def test_unsupported_claims_without_job():
    assert unsupported_claims({"strengths": ["Rust expert"]}, "python", "") == ["rust"]


def test_model_error_is_reported(sample):
    provider = get_provider("ollama", "m", "http://127.0.0.1:9")
    provider.timeout = 2
    assert "! model not used" in format_screen(screen(sample, None, provider))
