"""Find the terms a job description asks for and where a resume covers them.

Deterministic and dependency-free: a tokenizer that keeps tech names whole
(C++, Node.js, CI/CD), a stop-word list, and a lexicon of common skills.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#]*(?:[./-][A-Za-z0-9+#]+)*")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")

STOPWORDS = set(
    """
a about above across after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing done down during each either else etc ever every few for from
further get gets go good great had has have having he her here hers him his how i if in into is it its itself
just keep know least less let like likely made make many may me might more most much must my need needs new no
nor not now of off on once one only or other our ours out over own per plus put rather really role same see
should so some such than that the their them then there these they this those through to too under until up
upon us use used using very via want was way we well were what when where which while who whom why will with
within without work works would year years yet you your yours able across ability etc strong excellent
experience experienced team teams join looking seeking candidate candidates responsibilities requirements
required preferred nice bonus including include includes such day days week weeks help helping build building
ensure ensuring across company product products people world best working environment opportunity apply
""".split()
)

# Multi-word and tricky skill names; single words are matched as tokens.
LEXICON = [
    t.strip()
    for t in """
machine learning, deep learning, data analysis, data engineering, data science, computer vision
natural language processing, large language models, prompt engineering, rest api, rest apis, graphql
microservices, distributed systems, system design, unit testing, test automation, continuous integration
ci/cd, infrastructure as code, site reliability, incident response, accessibility, wcag, user research
product management, project management, agile, scrum, kanban, stakeholder management, technical writing
code review, pair programming, open source, python, java, javascript, typescript, golang, rust, c++
c#, .net, ruby, php, kotlin, swift, scala, elixir, sql, nosql, postgresql, postgres, mysql, sqlite, mongodb
redis, kafka, rabbitmq, elasticsearch, spark, airflow, dbt, pandas, numpy, pytorch, tensorflow, scikit-learn
react, next.js, vue, angular, svelte, astro, node.js, express, django, flask, fastapi, spring, rails
laravel, html, css, tailwind, docker, kubernetes, terraform, ansible, aws, azure, gcp, linux, git
github actions, gitlab, jenkins, prometheus, grafana, opentelemetry, figma, excel, power bi, tableau, looker
seo, llm, llms, rag, ollama, openai, langchain, supabase, firebase, stripe, websockets, oauth, security
networking, tcp/ip, bash, powershell, mobile, ios, android, flutter, react native, english, spanish
portuguese
""".replace("\n", ",").split(",")
    if t.strip()
]
LEXICON_SET = set(LEXICON)
MULTI = sorted((t for t in LEXICON if not t.isalnum()), key=len, reverse=True)


def tokens(text: str) -> list[str]:
    return [t.lower().rstrip(".") for t in TOKEN_RE.findall(text or "")]


def numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in NUMBER_RE.findall(text or "")}


def resume_text(data: dict[str, Any]) -> str:
    """Every piece of text in the resume, as one lowercase string."""
    parts: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                if k not in ("url", "image", "meta") and not k.startswith("$"):
                    walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(data)
    return "\n".join(parts)


def job_terms(job: str, extra_vocab: list[str] | None = None, limit: int = 25) -> list[str]:
    """Terms a job description asks for, most important first.

    Known skills (lexicon plus anything already in the resume) rank above
    ordinary words; ordinary words need to appear at least twice.
    """
    lower = " " + " ".join((job or "").lower().split()) + " "
    vocab = set(LEXICON_SET)
    vocab.update(v.lower() for v in extra_vocab or [] if v)
    multi = sorted({v for v in vocab if not v.isalnum()} | set(MULTI), key=len, reverse=True)
    counts: Counter[str] = Counter()
    for term in multi:
        pattern = r"(?<![\w+#])" + re.escape(term) + r"(?![\w+#])"
        hits = len(re.findall(pattern, lower))
        if hits:
            counts[term] += hits * 3
            lower = re.sub(pattern, " ", lower)
    proper = _proper_nouns(job or "")
    plain: Counter[str] = Counter()
    for tok in tokens(lower):
        if tok in STOPWORDS or len(tok) < 2:
            continue
        if tok in vocab:
            counts[tok] += 3
        elif len(tok) > 3 and not tok.isdigit() and tok not in proper:
            plain[tok] += 1
    for tok, n in plain.items():
        if n >= 2:
            counts[tok] += n
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [t for t, _ in ranked[:limit]]


def _proper_nouns(text: str) -> set[str]:
    """Words that are always capitalized in the text: company and product names."""
    seen: dict[str, bool] = {}
    for word in TOKEN_RE.findall(text):
        key = word.lower().rstrip(".")
        seen[key] = seen.get(key, True) and word[0].isupper()
    return {w for w, always in seen.items() if always}


def contains_term(text: str, term: str) -> bool:
    pattern = r"(?<![\w+#])" + re.escape(term.lower()) + r"(?![\w+#])"
    return re.search(pattern, " ".join((text or "").lower().split())) is not None


def coverage(text: str, terms: list[str]) -> tuple[list[str], list[str]]:
    """Split terms into (covered, missing) for the given text."""
    covered = [t for t in terms if contains_term(text, t)]
    return covered, [t for t in terms if t not in covered]


def score(text: str, terms: list[str]) -> int:
    """Share of job terms covered, 0 to 100."""
    if not terms:
        return 0
    covered, _ = coverage(text, terms)
    return round(100 * len(covered) / len(terms))
