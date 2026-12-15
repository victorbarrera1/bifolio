from __future__ import annotations

import json
from importlib import resources

import pytest


@pytest.fixture
def sample() -> dict:
    text = resources.files("bifolio").joinpath("samples", "resume.json").read_text(encoding="utf-8")
    return json.loads(text)


@pytest.fixture
def job() -> str:
    return resources.files("bifolio").joinpath("samples", "job.txt").read_text(encoding="utf-8")
