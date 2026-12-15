"""See your profile the way an AI screening agent sees it.

Recruiting tools now summarize candidates with a model before a person reads
anything. `bifolio screen` shows what such an agent can extract from your
site, how well you match a job, and, with a model, what it would write about
you, flagging any claim it makes that your resume does not support.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .match import LEXICON_SET, contains_term, coverage, job_terms, resume_text, score
from .providers import Provider, ProviderError
from .render import public_copy, render_markdown
from .resume import all_skills, current_work, load, location_text, years_of_experience

SYSTEM_PROMPT = """You are an AI recruiting assistant. You screen candidates for a recruiter using only the
candidate profile given to you. Answer with a JSON object only:
{"summary": "<two sentences about the candidate>", "fit": <0-100 or null if no job>,
 "strengths": ["..."], "gaps": ["..."], "questions": ["<what you would ask the candidate>"]}"""


@dataclass
class Screen:
    facts: dict[str, Any]
    job_title: str | None = None
    match: int | None = None
    covered: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    agent: dict[str, Any] | None = None
    unsupported: list[str] = field(default_factory=list)
    model_error: str | None = None


def load_profile(path: str | Path) -> dict[str, Any]:
    """Accept a resume.json file or a folder that contains one."""
    p = Path(path)
    if p.is_dir():
        p = p / "resume.json"
    return load(p)


def extract_facts(data: dict[str, Any]) -> dict[str, Any]:
    b = data.get("basics") or {}
    current = current_work(data)
    links = [p.get("url") for p in b.get("profiles") or [] if isinstance(p, dict) and p.get("url")]
    return {
        "name": b.get("name", ""),
        "headline": b.get("label", ""),
        "location": location_text(b),
        "current role": f"{current.get('position')} at {current.get('name')}" if current else "",
        "years of experience": years_of_experience(data),
        "top skills": all_skills(data)[:8],
        "public links": len(links) + (1 if b.get("url") else 0),
    }


def screen(data: dict[str, Any], job: str | None = None, provider: Provider | None = None) -> Screen:
    provider = provider or Provider()
    pub = public_copy(data)
    text = resume_text(pub)
    result = Screen(facts=extract_facts(pub))
    if job:
        terms = job_terms(job, extra_vocab=all_skills(pub))
        result.job_title = next((ln.strip(" #") for ln in job.splitlines() if ln.strip()), "job")
        result.match = score(text, terms)
        result.covered, result.missing = coverage(text, terms)
    if provider.offline:
        return result
    user = "CANDIDATE PROFILE (Markdown):\n\n" + render_markdown(pub)
    if job:
        user += "\n\nJOB POSTING:\n\n" + job[:6000]
    try:
        answer = provider.complete_json(SYSTEM_PROMPT, user)
    except ProviderError as exc:
        result.model_error = str(exc)
        return result
    result.agent = answer
    result.unsupported = unsupported_claims(answer, text, job or "")
    return result


def unsupported_claims(answer: dict[str, Any], profile_text: str, job: str) -> list[str]:
    """Skills the agent attributes to the candidate that the profile never mentions."""
    claimed = " ".join(str(x) for x in [answer.get("summary", ""), *(answer.get("strengths") or [])])
    vocab = set(LEXICON_SET) | {t.lower() for t in job_terms(job)} if job else set(LEXICON_SET)
    found = []
    for term in sorted(vocab):
        if contains_term(claimed, term) and not contains_term(profile_text, term):
            found.append(term)
    return found


def format_screen(result: Screen) -> str:
    lines = ["What an AI screener can extract from your profile:", ""]
    width = max(len(k) for k in result.facts)
    for key, value in result.facts.items():
        if isinstance(value, list):
            value = ", ".join(value) or "—"
        lines.append(f"  {key.ljust(width)}  {value if value not in ('', None) else '— (missing)'}")
    if result.job_title is not None:
        lines += ["", f"Match for '{result.job_title}': {result.match}% of the job's terms"]
        if result.covered:
            lines.append(f"  ✓ {', '.join(result.covered)}")
        if result.missing:
            lines.append(f"  ✗ {', '.join(result.missing)}")
    if result.model_error:
        lines += ["", f"! model not used: {result.model_error}"]
    if result.agent:
        a = result.agent
        lines += ["", "What the agent wrote:", ""]
        if a.get("summary"):
            lines.append(f"  {a['summary']}")
        if a.get("fit") is not None:
            lines.append(f"  fit: {a['fit']}")
        for key in ("strengths", "gaps", "questions"):
            values = [str(v) for v in a.get(key) or []]
            if values:
                lines.append(f"  {key}:")
                lines += [f"    - {v}" for v in values]
        if result.unsupported:
            lines += [
                "",
                "! The agent credited you with skills your profile never mentions: " + ", ".join(result.unsupported),
                "  Make your profile say what you do and don't do, so agents stop guessing.",
            ]
    return "\n".join(re.sub(r"\s+$", "", ln) for ln in lines) + "\n"
