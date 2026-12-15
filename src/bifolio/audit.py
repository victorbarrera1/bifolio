"""Audit a portfolio folder for how well people, ATS parsers and AI agents can read it.

Works on any static site folder, not only bifolio's output: point it at the
export of a Next.js, Astro or Hugo site and it checks the same things.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from .resume import ResumeError, errors, load, validate

PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d ()\-.]{7,}\d(?!\w)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


@dataclass
class Finding:
    code: str
    level: str  # error | warning | info
    file: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}: {self.level}: {self.message} [{self.code}]"


@dataclass
class Report:
    root: str
    findings: list[Finding] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)

    def add(self, code: str, level: str, file: str, message: str) -> None:
        self.findings.append(Finding(code, level, file, message))

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "warning"]

    @property
    def score(self) -> int:
        return max(0, 100 - 20 * len(self.errors) - 5 * len(self.warnings))

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "score": self.score,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "checked": self.checked,
            "findings": [asdict(f) for f in self.findings],
        }


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = ""
        self.description = None
        self.h1 = 0
        self.ld_blocks: list[str] = []
        self.text: list[str] = []
        self._in = None
        self._buf: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in, self._buf = "title", []
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.description = a.get("content") or ""
        elif tag == "h1":
            self.h1 += 1
        elif tag == "script":
            if (a.get("type") or "").lower() == "application/ld+json":
                self._in, self._buf = "ld", []
            else:
                self._skip += 1
        elif tag in ("style", "noscript", "template"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title" and self._in == "title":
            self.title = "".join(self._buf).strip()
            self._in = None
        elif tag == "script":
            if self._in == "ld":
                self.ld_blocks.append("".join(self._buf))
                self._in = None
            elif self._skip:
                self._skip -= 1
        elif tag in ("style", "noscript", "template") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in in ("title", "ld"):
            self._buf.append(data)
        elif not self._skip:
            self.text.append(data)

    @property
    def visible_text(self) -> str:
        return " ".join(" ".join(self.text).split())


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w+#.]+", " ", text.lower()).split())


def _contains(haystack: str, needle: str) -> bool:
    return _norm(needle) in _norm(haystack)


def _find_person(node: Any) -> dict[str, Any] | None:
    """Depth-first search for a schema.org Person in a JSON-LD value."""
    if isinstance(node, dict):
        types = node.get("@type")
        types = types if isinstance(types, list) else [types]
        if "Person" in types:
            return node
        for key in ("mainEntity", "@graph", "about", "author"):
            if key in node:
                found = _find_person(node[key])
                if found:
                    return found
    elif isinstance(node, list):
        for item in node:
            found = _find_person(item)
            if found:
                return found
    return None


def audit(root: str | Path) -> Report:
    base = Path(root)
    report = Report(root=str(base))
    if not base.is_dir():
        report.add("B000", "error", str(base), "not a folder")
        return report

    texts: dict[str, str] = {}
    for name in ("index.html", "llms.txt", "llms-full.txt", "resume.md", "resume.txt", "resume.json"):
        path = base / name
        if path.is_file():
            texts[name] = path.read_text(encoding="utf-8", errors="replace")
            report.checked.append(name)

    page = _Page()
    person = None
    if "index.html" not in texts:
        report.add("H001", "error", "index.html", "missing; there is no page for people to read")
    else:
        page.feed(texts["index.html"])
        if not page.lang:
            report.add("H002", "warning", "index.html", "<html> has no lang attribute")
        if not page.title:
            report.add("H003", "error", "index.html", "no <title>; search results and agents show nothing")
        if not page.description:
            report.add("H004", "warning", "index.html", 'no <meta name="description">')
        if page.h1 != 1:
            report.add("H005", "warning", "index.html", f"expected one <h1> with your name, found {page.h1}")
        if len(page.visible_text) < 200:
            report.add(
                "H006",
                "error",
                "index.html",
                f"only {len(page.visible_text)} characters of text without JavaScript; "
                "ATS parsers and agents see an empty page",
            )
        if not page.ld_blocks:
            report.add("J001", "error", "index.html", "no JSON-LD; add a schema.org Person so agents get exact facts")
        for i, block in enumerate(page.ld_blocks):
            try:
                value = json.loads(block)
            except json.JSONDecodeError as exc:
                report.add("J002", "error", "index.html", f"JSON-LD block {i + 1} is not valid JSON: {exc.msg}")
                continue
            person = person or _find_person(value)
        if page.ld_blocks and person is None:
            report.add("J003", "error", "index.html", "JSON-LD has no schema.org Person")
        if person is not None and not person.get("name"):
            report.add("J004", "error", "index.html", "the JSON-LD Person has no name")
        if person is not None and not person.get("jobTitle"):
            report.add("J005", "warning", "index.html", "the JSON-LD Person has no jobTitle")

    llms = texts.get("llms.txt")
    llms_name = None
    if llms is None:
        report.add("L001", "error", "llms.txt", "missing; agents that look for /llms.txt find nothing")
    else:
        lines = [ln for ln in llms.splitlines()]
        first = next((ln for ln in lines if ln.strip()), "")
        if not first.startswith("# "):
            report.add("L002", "error", "llms.txt", "must start with a '# ' heading (llmstxt.org)")
        else:
            llms_name = first[2:].strip()
        if not any(ln.startswith("> ") for ln in lines):
            report.add("L003", "warning", "llms.txt", "no '> ' summary line after the heading")
        for text, target in LINK_RE.findall(llms):
            if "://" in target or target.startswith(("mailto:", "#")):
                continue
            if not (base / target.split("#")[0]).is_file():
                report.add("L004", "error", "llms.txt", f"link '{text}' points to {target}, which does not exist")

    if not any(k in texts for k in ("resume.md", "resume.txt", "llms-full.txt")):
        report.add("M001", "warning", ".", "no text version (resume.md, resume.txt or llms-full.txt) for agents")

    resume = None
    if "resume.json" not in texts:
        report.add("R001", "warning", "resume.json", "missing; tools that read JSON Resume cannot import you")
    else:
        try:
            resume = load(base / "resume.json")
        except ResumeError as exc:
            report.add("R002", "error", "resume.json", str(exc).split(": ", 1)[-1])
        else:
            for problem in errors(validate(resume)):
                report.add("R003", "error", "resume.json", f"{problem.path}: {problem.message}")

    _consistency(report, resume, person, page, texts, llms_name)
    _privacy(report, texts)
    return report


def _consistency(report, resume, person, page, texts, llms_name) -> None:
    """The same facts must say the same thing in every format."""
    names = {}
    if resume and isinstance(resume.get("basics"), dict) and resume["basics"].get("name"):
        names["resume.json"] = resume["basics"]["name"]
    if person and person.get("name"):
        names["JSON-LD"] = person["name"]
    if llms_name:
        names["llms.txt"] = llms_name
    if len({_norm(n) for n in names.values()}) > 1:
        detail = ", ".join(f"{k} says '{v}'" for k, v in names.items())
        report.add("C001", "error", ".", f"your name differs between formats: {detail}")

    if resume and person:
        label = (resume.get("basics") or {}).get("label")
        if label and person.get("jobTitle") and _norm(label) != _norm(person["jobTitle"]):
            report.add(
                "C002",
                "warning",
                "index.html",
                f"JSON-LD jobTitle '{person['jobTitle']}' differs from resume.json label '{label}'",
            )

    if not resume:
        return
    # A page with almost no text already has an error (H006); listing every missing job adds noise.
    has_page = "index.html" in texts and len(page.visible_text) >= 200
    readers = {"index.html": page.visible_text if has_page else None}
    for name in ("resume.md", "llms-full.txt"):
        if name in texts:
            readers[name] = texts[name]
    for i, job in enumerate(resume.get("work") or []):
        if not isinstance(job, dict):
            continue
        for key in ("name", "position"):
            value = job.get(key)
            if not value:
                continue
            for reader, text in readers.items():
                if text is not None and not _contains(text, value):
                    report.add("C003", "warning", reader, f"work/{i}/{key} '{value}' from resume.json is missing here")
        start = (job.get("startDate") or "")[:4]
        if start and readers.get("index.html") is not None and start not in readers["index.html"]:
            report.add("C004", "warning", "index.html", f"work/{i} starts in {start} per resume.json, not shown here")


def _privacy(report, texts) -> None:
    for name in ("index.html", "llms.txt", "llms-full.txt"):
        text = texts.get(name)
        if text is None:
            continue
        if name == "index.html":
            p = _Page()
            p.feed(text)
            text = p.visible_text
        cleaned = re.sub(r"\b(19|20)\d{2}\s*[–-]\s*((19|20)\d{2}|Present)\b", " ", text)
        if PHONE_RE.search(cleaned):
            report.add("P001", "info", name, "a phone number is published; scrapers and agents will index it")
