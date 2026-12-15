"""Render one JSON Resume into every format people and AI agents read.

The same data goes into each file, so they can't drift apart:

    index.html      the page people see (semantic HTML, print-ready, no JavaScript)
                    with schema.org JSON-LD for search engines and agents
    llms.txt        the llmstxt.org index an AI agent reads first
    llms-full.txt   the whole resume as Markdown, in one request
    resume.md       Markdown resume
    resume.txt      plain text, single column, for applicant tracking systems
    resume.json     the cleaned JSON Resume
    robots.txt      allows crawlers (and sitemap.xml when --base-url is given)
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from . import __version__
from .resume import all_skills, current_work, date_range, location_text

PRIVATE_BY_DEFAULT = ("phone",)


def public_copy(data: dict[str, Any], show_phone: bool = False) -> dict[str, Any]:
    """Copy of the resume without fields that should not go on a public site."""
    clean = json.loads(json.dumps(data))
    basics = clean.setdefault("basics", {})
    if not show_phone:
        for key in PRIVATE_BY_DEFAULT:
            basics.pop(key, None)
    clean.pop("references", None)
    return clean


def build(
    data: dict[str, Any],
    out_dir: str | Path,
    base_url: str | None = None,
    show_phone: bool = False,
) -> list[Path]:
    """Write the site into out_dir and return the files written."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pub = public_copy(data, show_phone=show_phone)
    base = base_url.rstrip("/") + "/" if base_url else ""
    files = {
        "index.html": render_html(pub, base),
        "llms.txt": render_llms_txt(pub, base),
        "llms-full.txt": render_markdown(pub),
        "resume.md": render_markdown(pub),
        "resume.txt": render_text(pub),
        "resume.json": json.dumps(pub, ensure_ascii=False, indent=2) + "\n",
        "robots.txt": "User-agent: *\nAllow: /\n" + (f"Sitemap: {base}sitemap.xml\n" if base else ""),
    }
    if base:
        files["sitemap.xml"] = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <url><loc>{html.escape(base)}</loc></url>\n"
            "</urlset>\n"
        )
    written = []
    for name, content in files.items():
        path = out / name
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(path)
    return written


# ---------------------------------------------------------------- JSON-LD


def json_ld(data: dict[str, Any], base: str = "") -> dict[str, Any]:
    """schema.org ProfilePage whose mainEntity is the Person."""
    b = data.get("basics") or {}
    person: dict[str, Any] = {"@type": "Person", "name": b.get("name", "")}
    if base:
        person["@id"] = base + "#person"
        person["url"] = base
    elif b.get("url"):
        person["url"] = b["url"]
    if b.get("label"):
        person["jobTitle"] = b["label"]
    if b.get("summary"):
        person["description"] = b["summary"]
    if b.get("email"):
        person["email"] = "mailto:" + b["email"]
    if b.get("image"):
        person["image"] = b["image"]
    loc = b.get("location") or {}
    if isinstance(loc, dict) and any(loc.get(k) for k in ("city", "region", "countryCode")):
        address = {"@type": "PostalAddress"}
        for src, dst in (("city", "addressLocality"), ("region", "addressRegion"), ("countryCode", "addressCountry")):
            if loc.get(src):
                address[dst] = loc[src]
        person["address"] = address
    same_as = [p["url"] for p in b.get("profiles") or [] if isinstance(p, dict) and p.get("url")]
    if same_as:
        person["sameAs"] = same_as
    skills = all_skills(data)
    if skills:
        person["knowsAbout"] = skills
    languages = [x["language"] for x in data.get("languages") or [] if isinstance(x, dict) and x.get("language")]
    if languages:
        person["knowsLanguage"] = languages
    current = current_work(data)
    if current and current.get("name"):
        org = {"@type": "Organization", "name": current["name"]}
        if current.get("url"):
            org["url"] = current["url"]
        person["worksFor"] = org
    occupations = []
    for job in data.get("work") or []:
        if isinstance(job, dict) and job.get("position"):
            occ = {"@type": "Role", "roleName": job["position"]}
            if job.get("name"):
                occ["memberOf"] = {"@type": "Organization", "name": job["name"]}
            if job.get("startDate"):
                occ["startDate"] = job["startDate"]
            if job.get("endDate"):
                occ["endDate"] = job["endDate"]
            occupations.append(occ)
    if occupations:
        person["hasOccupation"] = occupations
    schools = [
        {"@type": "EducationalOrganization", "name": e["institution"]}
        for e in data.get("education") or []
        if isinstance(e, dict) and e.get("institution")
    ]
    if schools:
        person["alumniOf"] = schools
    creds = []
    for c in data.get("certificates") or []:
        if isinstance(c, dict) and c.get("name"):
            cred = {"@type": "EducationalOccupationalCredential", "name": c["name"]}
            if c.get("issuer"):
                cred["recognizedBy"] = {"@type": "Organization", "name": c["issuer"]}
            if c.get("url"):
                cred["url"] = c["url"]
            creds.append(cred)
    if creds:
        person["hasCredential"] = creds
    page: dict[str, Any] = {"@context": "https://schema.org", "@type": "ProfilePage", "mainEntity": person}
    if base:
        page["url"] = base
    return page


# ---------------------------------------------------------------- HTML

CSS = """
:root{color-scheme:light dark;--fg:#1d1f24;--muted:#555b66;--bg:#fff;--line:#d9dce1;--accent:#0b5cad}
@media (prefers-color-scheme:dark){:root{--fg:#e8eaee;--muted:#aab0bb;--bg:#15171b;--line:#2c3038;--accent:#7cb4ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.skip{position:absolute;left:-9999px}.skip:focus{left:1rem;top:1rem;background:var(--bg);padding:.5rem}
main{max-width:46rem;margin:0 auto;padding:2.5rem 1.25rem 4rem}
header h1{margin:0;font-size:2rem;line-height:1.2}
.label{margin:.25rem 0 0;font-size:1.15rem;color:var(--muted)}
.contact{list-style:none;padding:0;margin:.75rem 0 0;display:flex;flex-wrap:wrap;gap:.35rem 1.1rem}
a{color:var(--accent)}a:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
h2{font-size:1.05rem;text-transform:uppercase;letter-spacing:.06em;border-bottom:1px solid var(--line);padding-bottom:.3rem;margin:2.2rem 0 .8rem}
h3{font-size:1.05rem;margin:0}
article{margin:0 0 1.3rem}
.meta{color:var(--muted);font-size:.95rem;margin:.1rem 0 .4rem}
ul.items{margin:.3rem 0 0;padding-left:1.2rem}
.tags{list-style:none;padding:0;margin:.4rem 0 0;display:flex;flex-wrap:wrap;gap:.35rem}
.tags li{border:1px solid var(--line);border-radius:999px;padding:.05rem .6rem;font-size:.9rem}
dl.skills{display:grid;grid-template-columns:max-content 1fr;gap:.35rem 1rem;margin:0}
dl.skills dt{font-weight:600}dl.skills dd{margin:0}
footer{margin-top:3rem;color:var(--muted);font-size:.85rem}
@media print{:root{--fg:#000;--muted:#333;--bg:#fff;--accent:#000}main{padding:0;max-width:none}
a{text-decoration:none}footer,.skip{display:none}h2{margin-top:1.2rem}article{break-inside:avoid}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
""".strip()


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _link(url: str, text: str) -> str:
    return f'<a href="{_e(url)}">{_e(text)}</a>'


def _display_url(url: str) -> str:
    return url.split("://", 1)[-1].rstrip("/")


def render_html(data: dict[str, Any], base: str = "") -> str:
    b = data.get("basics") or {}
    name = b.get("name", "")
    label = b.get("label", "")
    title = f"{name} – {label}" if label else name
    description = b.get("summary") or label or name
    head = [
        "<!doctype html>",
        f'<html lang="{_e((data.get("meta") or {}).get("language", "en"))}">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_e(title)}</title>",
        f'<meta name="description" content="{_e(_first_sentence(description, 300))}">',
        f'<meta name="generator" content="bifolio {__version__}">',
        f'<meta property="og:type" content="profile"><meta property="og:title" content="{_e(title)}">',
        f'<meta property="og:description" content="{_e(_first_sentence(description, 200))}">',
        '<link rel="alternate" type="text/markdown" href="resume.md" title="Resume (Markdown)">',
        '<link rel="alternate" type="application/json" href="resume.json" title="JSON Resume">',
        '<link rel="alternate" type="text/plain" href="llms.txt" title="llms.txt">',
    ]
    if base:
        head.append(f'<link rel="canonical" href="{_e(base)}">')
    ld = json.dumps(json_ld(data, base), ensure_ascii=False, indent=2).replace("</", "<\\/")
    head += [f'<script type="application/ld+json">\n{ld}\n</script>', f"<style>{CSS}</style>", "</head>"]

    body = ["<body>", '<a class="skip" href="#content">Skip to content</a>', '<main id="content">', "<header>"]
    body.append(f"<h1>{_e(name)}</h1>")
    if label:
        body.append(f'<p class="label">{_e(label)}</p>')
    contact = []
    loc = location_text(b)
    if loc:
        contact.append(f"<li>{_e(loc)}</li>")
    if b.get("email"):
        contact.append(f'<li><a href="mailto:{_e(b["email"])}">{_e(b["email"])}</a></li>')
    if b.get("phone"):
        contact.append(f"<li>{_e(b['phone'])}</li>")
    if b.get("url"):
        contact.append(f"<li>{_link(b['url'], _display_url(b['url']))}</li>")
    for prof in b.get("profiles") or []:
        if isinstance(prof, dict) and prof.get("url"):
            text = prof.get("network") or _display_url(prof["url"])
            contact.append(f'<li><a href="{_e(prof["url"])}" rel="me">{_e(text)}</a></li>')
    if contact:
        body.append('<ul class="contact" aria-label="Contact">' + "".join(contact) + "</ul>")
    body.append("</header>")

    if b.get("summary"):
        body += ['<section aria-labelledby="h-about">', '<h2 id="h-about">About</h2>', f"<p>{_e(b['summary'])}</p>"]
        body.append("</section>")

    body += _section_entries(data, "work", "Experience", "position", "name")
    body += _section_entries(data, "projects", "Projects", "name", "entity")
    body += _section_entries(data, "volunteer", "Volunteering", "position", "organization")
    body += _section_education(data)
    body += _section_skills(data)
    body += _section_simple(data, "certificates", "Certificates", "name", "issuer")
    body += _section_simple(data, "awards", "Awards", "title", "awarder")
    body += _section_simple(data, "publications", "Publications", "name", "publisher")
    body += _section_languages(data)

    body += [
        "<footer>",
        '<p>Also available as <a href="resume.md">Markdown</a>, <a href="resume.txt">plain text</a>, '
        '<a href="resume.json">JSON Resume</a> and <a href="llms.txt">llms.txt</a>.</p>',
        "</footer>",
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(head + body) + "\n"


def _section_entries(data: dict[str, Any], key: str, heading: str, title_key: str, org_key: str) -> list[str]:
    items = [i for i in data.get(key) or [] if isinstance(i, dict)]
    if not items:
        return []
    hid = f"h-{key}"
    out = [f'<section aria-labelledby="{hid}">', f'<h2 id="{hid}">{heading}</h2>']
    for item in items:
        title = item.get(title_key) or item.get("name") or ""
        org = item.get(org_key) or ""
        out.append("<article>")
        heading_html = _e(title)
        if org and org != title:
            org_html = _link(item["url"], org) if item.get("url") and key != "projects" else _e(org)
            heading_html += f" · {org_html}"
        elif item.get("url"):
            heading_html = _link(item["url"], title)
        out.append(f"<h3>{heading_html}</h3>")
        meta = [m for m in (date_range(item), item.get("location")) if m]
        if key == "projects" and item.get("url") and org:
            meta.append(_display_url(item["url"]))
        if meta:
            out.append(f'<p class="meta">{_e(" · ".join(meta))}</p>')
        text = item.get("summary") or item.get("description")
        if text:
            out.append(f"<p>{_e(text)}</p>")
        highlights = [h for h in item.get("highlights") or [] if h]
        if highlights:
            out.append('<ul class="items">' + "".join(f"<li>{_e(h)}</li>" for h in highlights) + "</ul>")
        keywords = [k for k in item.get("keywords") or [] if k]
        if keywords:
            label = f"Technologies for {title}"
            out.append(
                f'<ul class="tags" aria-label="{_e(label)}">' + "".join(f"<li>{_e(k)}</li>" for k in keywords) + "</ul>"
            )
        out.append("</article>")
    out.append("</section>")
    return out


def _section_education(data: dict[str, Any]) -> list[str]:
    items = [i for i in data.get("education") or [] if isinstance(i, dict)]
    if not items:
        return []
    out = ['<section aria-labelledby="h-education">', '<h2 id="h-education">Education</h2>']
    for e in items:
        degree = " in ".join(x for x in (e.get("studyType"), e.get("area")) if x)
        inst = e.get("institution", "")
        inst_html = _link(e["url"], inst) if e.get("url") else _e(inst)
        out.append("<article>")
        out.append(f"<h3>{_e(degree) + ' · ' if degree else ''}{inst_html}</h3>")
        meta = [m for m in (date_range(e), e.get("score") and f"Score: {e['score']}") if m]
        if meta:
            out.append(f'<p class="meta">{_e(" · ".join(meta))}</p>')
        courses = e.get("courses") or []
        if courses:
            out.append('<ul class="items">' + "".join(f"<li>{_e(c)}</li>" for c in courses) + "</ul>")
        out.append("</article>")
    out.append("</section>")
    return out


def _section_skills(data: dict[str, Any]) -> list[str]:
    items = [i for i in data.get("skills") or [] if isinstance(i, dict) and i.get("name")]
    if not items:
        return []
    out = ['<section aria-labelledby="h-skills">', '<h2 id="h-skills">Skills</h2>', '<dl class="skills">']
    for s in items:
        value = ", ".join(s.get("keywords") or []) or s.get("level", "")
        out.append(f"<dt>{_e(s['name'])}</dt><dd>{_e(value)}</dd>")
    out += ["</dl>", "</section>"]
    return out


def _section_simple(data: dict[str, Any], key: str, heading: str, title_key: str, by_key: str) -> list[str]:
    items = [i for i in data.get(key) or [] if isinstance(i, dict) and i.get(title_key)]
    if not items:
        return []
    hid = f"h-{key}"
    out = [f'<section aria-labelledby="{hid}">', f'<h2 id="{hid}">{heading}</h2>', '<ul class="items">']
    for item in items:
        title = _link(item["url"], item[title_key]) if item.get("url") else _e(item[title_key])
        extra = [x for x in (item.get(by_key), date_range(item)) if x]
        out.append(f"<li>{title}{' · ' + _e(' · '.join(extra)) if extra else ''}</li>")
    out += ["</ul>", "</section>"]
    return out


def _section_languages(data: dict[str, Any]) -> list[str]:
    items = [i for i in data.get("languages") or [] if isinstance(i, dict) and i.get("language")]
    if not items:
        return []
    out = ['<section aria-labelledby="h-languages">', '<h2 id="h-languages">Languages</h2>', '<ul class="items">']
    for lang in items:
        fluency = f" · {_e(lang['fluency'])}" if lang.get("fluency") else ""
        out.append(f"<li>{_e(lang['language'])}{fluency}</li>")
    out += ["</ul>", "</section>"]
    return out


# ---------------------------------------------------------------- Markdown / text / llms.txt


def _first_sentence(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for mark in (". ", "; "):
        idx = cut.rfind(mark)
        if idx > limit // 2:
            return cut[: idx + 1]
    return cut.rsplit(" ", 1)[0] + "…"


def render_markdown(data: dict[str, Any]) -> str:
    b = data.get("basics") or {}
    lines = [f"# {b.get('name', '')}", ""]
    if b.get("label"):
        lines += [f"**{b['label']}**", ""]
    contact = [x for x in (location_text(b), b.get("email"), b.get("phone"), b.get("url")) if x]
    contact += [f"{p.get('network') or 'Profile'}: {p['url']}" for p in b.get("profiles") or [] if p.get("url")]
    if contact:
        lines += [" · ".join(contact), ""]
    if b.get("summary"):
        lines += ["## About", "", b["summary"], ""]
    for key, heading, title_key, org_key in (
        ("work", "Experience", "position", "name"),
        ("projects", "Projects", "name", "entity"),
        ("volunteer", "Volunteering", "position", "organization"),
    ):
        items = [i for i in data.get(key) or [] if isinstance(i, dict)]
        if not items:
            continue
        lines += [f"## {heading}", ""]
        for item in items:
            title = item.get(title_key) or item.get("name") or ""
            org = item.get(org_key) or ""
            head = f"### {title}" + (f" · {org}" if org and org != title else "")
            lines.append(head)
            meta = [m for m in (date_range(item), item.get("location"), item.get("url")) if m]
            if meta:
                lines.append(f"*{' · '.join(meta)}*")
            lines.append("")
            text = item.get("summary") or item.get("description")
            if text:
                lines += [text, ""]
            for h in item.get("highlights") or []:
                lines.append(f"- {h}")
            if item.get("keywords"):
                lines.append(f"- Technologies: {', '.join(item['keywords'])}")
            if item.get("highlights") or item.get("keywords"):
                lines.append("")
    edu = [e for e in data.get("education") or [] if isinstance(e, dict)]
    if edu:
        lines += ["## Education", ""]
        for e in edu:
            degree = " in ".join(x for x in (e.get("studyType"), e.get("area")) if x)
            lines.append(f"- {degree + ', ' if degree else ''}{e.get('institution', '')} ({date_range(e)})")
        lines.append("")
    skills = [s for s in data.get("skills") or [] if isinstance(s, dict) and s.get("name")]
    if skills:
        lines += ["## Skills", ""]
        for s in skills:
            value = ", ".join(s.get("keywords") or []) or s.get("level", "")
            lines.append(f"- **{s['name']}**: {value}" if value else f"- **{s['name']}**")
        lines.append("")
    for key, heading, title_key, by_key in (
        ("certificates", "Certificates", "name", "issuer"),
        ("awards", "Awards", "title", "awarder"),
        ("publications", "Publications", "name", "publisher"),
    ):
        items = [i for i in data.get(key) or [] if isinstance(i, dict) and i.get(title_key)]
        if items:
            lines += [f"## {heading}", ""]
            for i in items:
                extra = [x for x in (i.get(by_key), date_range(i), i.get("url")) if x]
                lines.append(f"- {i[title_key]}" + (f" ({', '.join(extra)})" if extra else ""))
            lines.append("")
    langs = [x for x in data.get("languages") or [] if isinstance(x, dict) and x.get("language")]
    if langs:
        lines += ["## Languages", ""]
        lines += [f"- {x['language']}" + (f": {x['fluency']}" if x.get("fluency") else "") for x in langs]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_text(data: dict[str, Any]) -> str:
    """Plain text resume: no Markdown, single column, ASCII bullets."""
    md = render_markdown(data)
    out = []
    for line in md.splitlines():
        if line.startswith("### "):
            line = line[4:]
        elif line.startswith("## "):
            line = "\n" + line[3:].upper()
        elif line.startswith("# "):
            line = line[2:].upper()
        line = line.replace("**", "")
        if line.startswith("*") and line.endswith("*") and len(line) > 1:
            line = line.strip("*")
        out.append(line)
    return "\n".join(out).strip() + "\n"


def render_llms_txt(data: dict[str, Any], base: str = "") -> str:
    """llms.txt following https://llmstxt.org: H1, blockquote, then link lists."""
    b = data.get("basics") or {}
    name = b.get("name", "")
    label = b.get("label", "")
    blurb = ". ".join(x for x in (label, _first_sentence(b.get("summary", ""), 240)) if x)
    lines = [f"# {name}", ""]
    if blurb:
        lines += [f"> {blurb.rstrip('.')}.", ""]
    facts = []
    loc = location_text(b)
    if loc:
        facts.append(f"Based in {loc}.")
    current = current_work(data)
    if current and current.get("position") and current.get("name"):
        facts.append(f"Currently {current['position']} at {current['name']}.")
    skills = all_skills(data)[:12]
    if skills:
        facts.append(f"Main skills: {', '.join(skills)}.")
    if facts:
        lines += [" ".join(facts), ""]
    lines += [
        "## Resume",
        "",
        f"- [Full resume]({base}resume.md): experience, projects, education and skills in Markdown",
        f"- [JSON Resume]({base}resume.json): the same data in the jsonresume.org schema",
        f"- [Plain text]({base}resume.txt): single-column text for applicant tracking systems",
        f"- [Everything in one file]({base}llms-full.txt): the full resume for agents that want one request",
        "",
    ]
    profiles = [p for p in b.get("profiles") or [] if isinstance(p, dict) and p.get("url")]
    projects = [p for p in data.get("projects") or [] if isinstance(p, dict) and p.get("url") and p.get("name")]
    if profiles or b.get("url"):
        lines += ["## Profiles", ""]
        if b.get("url"):
            lines.append(f"- [Website]({b['url']})")
        lines += [f"- [{p.get('network') or 'Profile'}]({p['url']})" for p in profiles]
        lines.append("")
    if projects:
        lines += ["## Projects", ""]
        for p in projects:
            desc = _first_sentence(p.get("description", ""), 160)
            lines.append(f"- [{p['name']}]({p['url']})" + (f": {desc}" if desc else ""))
        lines.append("")
    if b.get("email"):
        lines += ["## Contact", "", f"- Email: {b['email']}", ""]
    return "\n".join(lines).rstrip() + "\n"
