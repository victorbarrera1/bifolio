import pytest

from bifolio.providers import ProviderError, get_provider, parse_json_object
from fakes import FakeModel


def test_offline_never_calls_a_model():
    provider = get_provider("offline")
    assert provider.offline
    with pytest.raises(ProviderError):
        provider.complete_json("s", "u")


def test_ollama_request_shape():
    with FakeModel({"ok": 1}) as fake:
        provider = get_provider("ollama", "qwen2.5:7b", fake.url)
        assert provider.complete_json("system", "user") == {"ok": 1}
    req = fake.requests[0]
    assert req["path"] == "/api/chat"
    assert req["body"]["format"] == "json" and req["body"]["stream"] is False
    assert req["body"]["messages"][0] == {"role": "system", "content": "system"}


def test_openai_compatible_sends_key_from_env(monkeypatch):
    monkeypatch.setenv("MY_KEY", "sk-test")
    with FakeModel({"ok": 2}) as fake:
        provider = get_provider("openai", "m", fake.url + "/v1", api_key_env="MY_KEY")
        assert provider.complete_json("s", "u") == {"ok": 2}
    assert fake.requests[0]["path"] == "/v1/chat/completions"
    assert fake.requests[0]["auth"] == "Bearer sk-test"


def test_http_error_becomes_provider_error():
    with FakeModel({"x": 1}, status=500) as fake:
        with pytest.raises(ProviderError, match="answered 500"):
            get_provider("ollama", "m", fake.url).complete_json("s", "u")


def test_unreachable_server():
    with pytest.raises(ProviderError, match="could not reach"):
        provider = get_provider("ollama", "m", "http://127.0.0.1:9")
        provider.timeout = 2
        provider.complete_json("s", "u")


def test_parse_json_object_tolerates_fences():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Sure! {"a": 2} hope it helps') == {"a": 2}
    with pytest.raises(ProviderError):
        parse_json_object("no json here")
    with pytest.raises(ProviderError):
        parse_json_object("{broken")


def test_unknown_provider():
    with pytest.raises(ValueError):
        get_provider("magic")
