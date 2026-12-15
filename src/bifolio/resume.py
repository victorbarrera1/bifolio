"""Load, validate and format a JSON Resume (https://jsonresume.org/schema).

bifolio reads the standard JSON Resume format, so a file you already keep for
another tool works here unchanged. Only the fields bifolio uses are checked.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

DATE_RE = re.compile(r"^\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?$")
URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

LIST_SECTIONS = (
    "work",
    "volunteer",
    "education",
    "awards",
    "certificates",
    "publications",
    "skills",
    "languages",
    "interests",
    "references",
    "projects",
)


class ResumeError(Exception):
    """The file could not be read as JSON."""


@dataclass(frozen=True)
class Problem:
    path: str
    message: str
    level: str = "error"

    def __str__(self) -> str:
        return f"{self.path}: {self.level}: {self.message}"


def load(path: str | Path) -> dict[str, Any]:
    """Read a JSON Resume file (UTF-8, with or without a BOM)."""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ResumeError(f"{p}: file not found") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ResumeError(f"{p}:{exc.lineno}:{exc.colno}: invalid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ResumeError(f"{p}: the top level must be a JSON object")
    return data


def validate(data: dict[str, Any]) -> list[Problem]:
    """Return every problem found. An empty list means the resume can be built."""
    problems: list[Problem] = []

    def err(path: str, msg: str, level: str = "error") -> None:
        problems.append(Problem(path, msg, level))

    basics = data.get("basics")
    if not isinstance(basics, dict):
        err("/basics", "missing; at least basics.name is required")
        basics = {}
    name = basics.get("name")
    if not isinstance(name, str) or not name.strip():
        err("/basics/name", "missing or empty")
    for key in ("label", "summary", "email", "url", "phone", "image"):
        if key in basics and not isinstance(basics[key], str):
            err(f"/basics/{key}", "must be a string")
    if isinstance(basics.get("email"), str) and basics["email"] and not EMAIL_RE.match(basics["email"]):
        err("/basics/email", f"'{basics['email']}' is not an email address")
    if isinstance(basics.get("url"), str) and basics["url"] and not URL_RE.match(basics["url"]):
        err("/basics/url", "must start with http:// or https://")
    if not basics.get("label"):
        err("/basics/label", "no job title; agents and search engines use it as your headline", "warning")
    if not basics.get("summary"):
        err("/basics/summary", "no summary; llms.txt will have no description", "warning")
    for i, prof in enumerate(_as_list(basics.get("profiles"), "/basics/profiles", err)):
        if not isinstance(prof, dict):
            err(f"/basics/profiles/{i}", "must be an object")
            continue
        if prof.get("url") and not URL_RE.match(str(prof["url"])):
            err(f"/basics/profiles/{i}/url", "must start with http:// or https://")

    for section in LIST_SECTIONS:
        items = _as_list(data.get(section), f"/{section}", err)
        for i, item in enumerate(items):
            where = f"/{section}/{i}"
            if not isinstance(item, dict):
                err(where, "must be an object")
                continue
            for key in ("startDate", "endDate", "date", "releaseDate"):
                value = item.get(key)
                if value in (None, ""):
                    continue
                if not isinstance(value, str) or not DATE_RE.match(value):
                    err(f"{where}/{key}", f"'{value}' is not a date like 2024, 2024-03 or 2024-03-15")
            start, end = item.get("startDate"), item.get("endDate")
            if (
                isinstance(start, str)
                and isinstance(end, str)
                and DATE_RE.match(start)
                and DATE_RE.match(end)
                and _pad(end) < _pad(start)
            ):
                err(f"{where}/endDate", f"ends ({end}) before it starts ({start})")
            for key in ("highlights", "keywords", "courses", "roles"):
                if key in item:
                    values = item[key]
                    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                        err(f"{where}/{key}", "must be a list of strings")
            if item.get("url") and not URL_RE.match(str(item["url"])):
                err(f"{where}/url", "must start with http:// or https://")
        if section == "work":
            for i, item in enumerate(items):
                if isinstance(item, dict) and not (item.get("name") and item.get("position")):
                    err(f"/work/{i}", "needs both name (the organization) and position", "warning")
    return problems


def _as_list(value: Any, path: str, err) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        err(path, "must be a list")
        return []
    return value


def _pad(value: str) -> str:
    """Turn 2024 or 2024-03 into a sortable 2024-01-01 / 2024-03-01."""
    parts = value.split("-")
    while len(parts) < 3:
        parts.append("01")
    return "-".join(parts)


def errors(problems: list[Problem]) -> list[Problem]:
    return [p for p in problems if p.level == "error"]


def format_date(value: str | None) -> str:
    """'2024-03' -> 'Mar 2024'; '2024' -> '2024'; '' -> ''."""
    if not value:
        return ""
    parts = value.split("-")
    if len(parts) >= 2 and parts[1].isdigit() and 1 <= int(parts[1]) <= 12:
        return f"{MONTHS[int(parts[1]) - 1]} {parts[0]}"
    return parts[0]


def date_range(item: dict[str, Any]) -> str:
    start = format_date(item.get("startDate"))
    if not start:
        return format_date(item.get("date") or item.get("releaseDate"))
    end = format_date(item.get("endDate")) or "Present"
    return f"{start} – {end}"


def years_of_experience(data: dict[str, Any], today: date | None = None) -> float:
    """Total years covered by work entries, counting overlapping jobs once."""
    today = today or date.today()
    spans = []
    for item in data.get("work") or []:
        if not isinstance(item, dict) or not item.get("startDate"):
            continue
        try:
            start = date.fromisoformat(_pad(item["startDate"]))
            end = date.fromisoformat(_pad(item["endDate"])) if item.get("endDate") else today
        except ValueError:
            continue
        if end > start:
            spans.append((start, end))
    spans.sort()
    total, cur_start, cur_end = 0, None, None
    for start, end in spans:
        if cur_end is None or start > cur_end:
            if cur_end is not None:
                total += (cur_end - cur_start).days
            cur_start, cur_end = start, end
        else:
            cur_end = max(cur_end, end)
    if cur_end is not None:
        total += (cur_end - cur_start).days
    return round(total / 365.25, 1)


def current_work(data: dict[str, Any]) -> dict[str, Any] | None:
    for item in data.get("work") or []:
        if isinstance(item, dict) and item.get("startDate") and not item.get("endDate"):
            return item
    return None


def all_skills(data: dict[str, Any]) -> list[str]:
    """Skill keywords (or the skill name when it has none) and project keywords, without duplicates."""
    seen: dict[str, str] = {}
    for skill in data.get("skills") or []:
        if not isinstance(skill, dict):
            continue
        keywords = [k for k in skill.get("keywords") or [] if isinstance(k, str) and k.strip()]
        for value in keywords or [skill.get("name")]:
            if isinstance(value, str) and value.strip() and value.lower() not in seen:
                seen[value.lower()] = value.strip()
    for project in data.get("projects") or []:
        if isinstance(project, dict):
            for value in project.get("keywords") or []:
                if isinstance(value, str) and value.strip() and value.lower() not in seen:
                    seen[value.lower()] = value.strip()
    return list(seen.values())


def location_text(basics: dict[str, Any]) -> str:
    loc = basics.get("location") or {}
    if not isinstance(loc, dict):
        return ""
    parts: list[str] = []
    for value in (loc.get("city"), loc.get("region"), loc.get("countryCode")):
        if isinstance(value, str) and value and value not in parts:
            parts.append(value)
    return ", ".join(parts)
