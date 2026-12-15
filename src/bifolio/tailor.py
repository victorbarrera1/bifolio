"""Tailor a resume to one job without inventing anything.

Two steps, both safe to run offline:

1. Reorder: highlights, projects and skills that match the job move up.
   Nothing is removed unless you ask for --max-highlights.
2. Rewrite (only with a model): the model may change wording, but every
   rewrite goes through a guard. A rewrite that adds a number, a tool, a
   skill or a name that the original entry doesn't have is rejected and the
   original sentence stays.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from typing import Any

from .match import LEXICON_SET, contains_term, coverage, job_terms, numbers, resume_text, score
from .providers import Provider, ProviderError
from .resume import all_skills

SECTIONS = ("work", "projects", "volunteer")
CAPITAL_RE = re.compile(r"\b[A-Z][A-Za-z0-9+#.]*[A-Za-z0-9+#]")
SYNONYMS = [
    {"postgres", "postgresql"},
    {"golang", "go"},
    {"kubernetes", "k8s"},
    {"javascript", "js"},
    {"typescript", "ts"},
    {"rest api", "rest apis", "restful api", "restful apis"},
    {"llm", "llms", "large language models"},
    {"ci/cd", "continuous integration"},
    {"machine learning", "ml"},
    {"aws", "amazon web services"},
    {"gcp", "google cloud"},
]

SYSTEM_PROMPT = """You edit resumes. You rewrite sentences so they use the vocabulary of a job posting,
but you never add facts. Rules:
- Keep every fact, number and name exactly as given. Do not add numbers, percentages, dates,
  tools, technologies, employers, clients, titles or certifications that the sentence does not already state.
- If the original sentence cannot use the job's words truthfully, return it unchanged.
- Keep each sentence about as long as the original. Use plain English, no buzzwords.
Answer with a JSON object only: {"summary": "...", "highlights": {"<id>": "<sentence>", ...}}"""


@dataclass
class Rewrite:
    id: str
    original: str
    proposed: str
    accepted: bool
    reasons: list[str] = field(default_factory=list)


@dataclass
class TailorResult:
    resume: dict[str, Any]
    job_title: str
    terms: list[str]
    score_before: int
    score_after: int
    covered: list[str]
    missing: list[str]
    moved: list[str] = field(default_factory=list)
    rewrites: list[Rewrite] = field(default_factory=list)
    model_error: str | None = None


def _equivalents(term: str) -> set[str]:
    for group in SYNONYMS:
        if term in group:
            return group
    return {term}


def _context_has(context: str, term: str) -> bool:
    return any(contains_term(context, t) for t in _equivalents(term.lower()))


def guard(original: str, proposed: str, context: str, vocab: set[str]) -> list[str]:
    """Reasons to reject a rewrite. Empty list means the rewrite is safe.

    context is the text the rewrite may draw on (the original entry for a
    highlight, the whole resume for the summary). vocab is the set of skill
    terms to watch for (lexicon, the job's terms and the resume's skills).
    """
    reasons: list[str] = []
    proposed = " ".join((proposed or "").split())
    if not proposed:
        return ["the rewrite is empty"]
    allowed_numbers = numbers(context) | numbers(original)
    for num in sorted(numbers(proposed) - allowed_numbers):
        reasons.append(f"adds the number {num}")
    for term in sorted(vocab):
        if contains_term(proposed, term) and not _context_has(context, term) and not _context_has(original, term):
            reasons.append(f"adds '{term}', which this entry never mentions")
    allowed = context + "\n" + original
    context_lower = " ".join(allowed.lower().split())
    sentence_starts = {m.end() for m in re.finditer(r"(^|[.!?:;]\s+|\n)", proposed)}
    for m in CAPITAL_RE.finditer(proposed):
        word = m.group(0)
        if m.start() in sentence_starts or word.lower() in context_lower or _context_has(allowed, word.lower()):
            continue
        if word.lower() in {"i", "a", "the"} or word.lower() in vocab:
            continue
        reasons.append(f"adds the name '{word}'")
    if len(proposed) > max(2 * len(original), len(original) + 120):
        reasons.append("is much longer than the original")
    seen: list[str] = []
    return [r for r in reasons if not (r in seen or seen.append(r))]


def _entry_context(item: dict[str, Any]) -> str:
    return resume_text({k: v for k, v in item.items() if k not in ("url",)})


def _job_title(job: str) -> str:
    for line in (job or "").splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line[:120]
    return "job"


def tailor(
    data: dict[str, Any],
    job: str,
    provider: Provider | None = None,
    max_highlights: int | None = None,
) -> TailorResult:
    provider = provider or Provider()
    vocab_skills = all_skills(data)
    terms = job_terms(job, extra_vocab=vocab_skills)
    before = score(resume_text(data), terms)
    out = copy.deepcopy(data)
    moved: list[str] = []

    def relevance(text: str) -> int:
        return sum(1 for t in terms if _context_has(text, t))

    for section in SECTIONS:
        items = [i for i in out.get(section) or [] if isinstance(i, dict)]
        for idx, item in enumerate(items):
            highlights = [h for h in item.get("highlights") or [] if isinstance(h, str)]
            if not highlights:
                continue
            ranked = sorted(highlights, key=lambda h: -relevance(h))
            if ranked != highlights:
                moved.append(f"{section}/{idx}: highlights reordered for the job")
            if max_highlights:
                ranked = ranked[:max_highlights]
            item["highlights"] = ranked
    projects = [p for p in out.get("projects") or [] if isinstance(p, dict)]
    if projects:
        ranked = sorted(projects, key=lambda p: -relevance(_entry_context(p)))
        if ranked != projects:
            moved.append("projects: most relevant first")
        out["projects"] = ranked
    skills = [s for s in out.get("skills") or [] if isinstance(s, dict)]
    for s in skills:
        if s.get("keywords"):
            s["keywords"] = sorted(s["keywords"], key=lambda k: -relevance(k))
    if skills:
        ranked = sorted(skills, key=lambda s: -relevance(_entry_context(s)))
        if ranked != skills:
            moved.append("skills: matching groups first")
        out["skills"] = ranked

    result = TailorResult(out, _job_title(job), terms, before, before, [], [], moved)
    if not provider.offline:
        _rewrite(out, job, terms, provider, result, vocab_skills)

    after_text = resume_text(out)
    result.score_after = score(after_text, terms)
    result.covered, result.missing = coverage(after_text, terms)
    meta = out.setdefault("meta", {})
    meta["bifolio"] = {"tailoredFor": result.job_title, "jobTerms": terms}
    return result


def _rewrite(out, job, terms, provider, result, vocab_skills) -> None:
    targets: dict[str, tuple[dict[str, Any], int, str]] = {}
    for section in SECTIONS:
        for i, item in enumerate(out.get(section) or []):
            if not isinstance(item, dict):
                continue
            for j, h in enumerate(item.get("highlights") or []):
                targets[f"{section}.{i}.{j}"] = (item, j, h)
    basics = out.get("basics") or {}
    request = {
        "job_posting": job[:6000],
        "job_terms": terms,
        "summary": basics.get("summary", ""),
        "highlights": {k: v[2] for k, v in targets.items()},
    }
    try:
        answer = provider.complete_json(SYSTEM_PROMPT, json.dumps(request, ensure_ascii=False))
    except ProviderError as exc:
        result.model_error = str(exc)
        return
    vocab = set(LEXICON_SET) | {t.lower() for t in terms} | {s.lower() for s in vocab_skills}
    whole = resume_text(out)
    proposed_summary = answer.get("summary")
    if isinstance(proposed_summary, str) and basics.get("summary") and proposed_summary.strip() != basics["summary"]:
        reasons = guard(basics["summary"], proposed_summary, whole, vocab)
        result.rewrites.append(Rewrite("basics.summary", basics["summary"], proposed_summary, not reasons, reasons))
        if not reasons:
            basics["summary"] = " ".join(proposed_summary.split())
    highlights = answer.get("highlights") if isinstance(answer.get("highlights"), dict) else {}
    for key, proposed in highlights.items():
        if key not in targets or not isinstance(proposed, str):
            continue
        item, j, original = targets[key]
        if " ".join(proposed.split()) == original:
            continue
        reasons = guard(original, proposed, _entry_context(item), vocab)
        result.rewrites.append(Rewrite(key, original, proposed, not reasons, reasons))
        if not reasons:
            item["highlights"][j] = " ".join(proposed.split())


def format_report(result: TailorResult) -> str:
    lines = [f"# Tailoring report: {result.job_title}", ""]
    lines.append(f"Job terms covered: {result.score_before}% before, {result.score_after}% after.")
    lines.append("")
    if result.covered:
        lines += ["## Covered", "", ", ".join(result.covered), ""]
    if result.missing:
        lines += [
            "## Not in your resume",
            "",
            "The job asks for these and your resume never mentions them. bifolio will not add them for you. "
            "If you have the experience, add it to your resume yourself; if not, these are the gaps to talk about.",
            "",
        ]
        lines += [f"- {t}" for t in result.missing]
        lines.append("")
    if result.moved:
        lines += ["## Reordered", ""] + [f"- {m}" for m in result.moved] + [""]
    if result.model_error:
        lines += ["## Model", "", f"No rewrites: {result.model_error}", ""]
    if result.rewrites:
        accepted = [r for r in result.rewrites if r.accepted]
        rejected = [r for r in result.rewrites if not r.accepted]
        lines += ["## Rewrites", "", f"{len(accepted)} accepted, {len(rejected)} rejected by the guard.", ""]
        for r in rejected:
            lines += [f"- **{r.id}** rejected: {'; '.join(r.reasons)}", f"  - kept: {r.original}"]
            lines.append(f"  - model wrote: {r.proposed}")
        for r in accepted:
            lines += [f"- **{r.id}** accepted", f"  - was: {r.original}", f"  - now: {r.proposed}"]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
