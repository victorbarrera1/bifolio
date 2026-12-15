"""Model providers: none (offline), Ollama, or any OpenAI-compatible endpoint.

bifolio never needs a model. The offline provider makes every command work
without one; a model only rewrites wording, and its answers are checked.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_OLLAMA = "http://localhost:11434"
DEFAULT_OPENAI = "https://api.openai.com/v1"


class ProviderError(Exception):
    """The model could not be reached or did not answer with JSON."""


@dataclass
class Provider:
    name: str = "offline"
    model: str = ""
    base_url: str = ""
    api_key: str | None = None
    timeout: float = 120.0

    @property
    def offline(self) -> bool:
        return self.name == "offline"

    def complete_json(self, system: str, user: str) -> dict:
        """Ask the model and return its answer parsed as a JSON object."""
        if self.offline:
            raise ProviderError("the offline provider does not call a model")
        if self.name == "ollama":
            url = self.base_url.rstrip("/") + "/api/chat"
            payload = {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2},
            }
            body = self._post(url, payload, {})
            text = (body.get("message") or {}).get("content", "")
        else:
            url = self.base_url.rstrip("/") + "/chat/completions"
            payload = {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            }
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            body = self._post(url, payload, headers)
            try:
                text = body["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise ProviderError(f"unexpected answer from {url}") from exc
        return parse_json_object(text)

    def _post(self, url: str, payload: dict, headers: dict) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            raise ProviderError(f"{url} answered {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError(f"could not reach {url}: {getattr(exc, 'reason', exc)}") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{url} did not answer with JSON") from exc


def parse_json_object(text: str) -> dict:
    """Parse a JSON object, tolerating code fences and text around it."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[1] if "\n" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ProviderError("the model did not answer with a JSON object")
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderError(f"the model's JSON is invalid: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise ProviderError("the model did not answer with a JSON object")
    return value


def get_provider(
    name: str = "offline",
    model: str | None = None,
    base_url: str | None = None,
    api_key_env: str = "OPENAI_API_KEY",
) -> Provider:
    name = (name or "offline").lower()
    if name == "offline":
        return Provider()
    if name == "ollama":
        return Provider(
            "ollama",
            model or os.environ.get("BIFOLIO_MODEL", "qwen2.5:7b"),
            base_url or os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA),
        )
    if name in ("openai", "openai-compatible"):
        return Provider(
            "openai",
            model or os.environ.get("BIFOLIO_MODEL", "gpt-4o-mini"),
            base_url or os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI),
            os.environ.get(api_key_env),
        )
    raise ValueError(f"unknown provider '{name}'; use offline, ollama or openai")
