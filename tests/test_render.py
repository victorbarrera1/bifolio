import json
import re

from bifolio.audit import audit
from bifolio.render import build, json_ld, public_copy, render_llms_txt, render_markdown, render_text


def test_build_writes_every_format(tmp_path, sample):
    files = {p.name for p in build(sample, tmp_path)}
    assert files == {"index.html", "llms.txt", "llms-full.txt", "resume.md", "resume.txt", "resume.json", "robots.txt"}


def test_built_site_passes_audit(tmp_path, sample):
    build(sample, tmp_path)
    report = audit(tmp_path)
    assert report.findings == []
    assert report.score == 100


def test_base_url_adds_sitemap_and_absolute_links(tmp_path, sample):
    build(sample, tmp_path, base_url="https://camila.example.com")
    assert (tmp_path / "sitemap.xml").is_file()
    assert "[Full resume](https://camila.example.com/resume.md)" in (tmp_path / "llms.txt").read_text("utf-8")
    assert '<link rel="canonical" href="https://camila.example.com/">' in (tmp_path / "index.html").read_text("utf-8")


def test_phone_is_private_by_default(tmp_path, sample):
    build(sample, tmp_path)
    for name in ("index.html", "llms.txt", "resume.json", "resume.md", "resume.txt"):
        assert "5555" not in (tmp_path / name).read_text("utf-8"), name
    build(sample, tmp_path, show_phone=True)
    assert "5555" in (tmp_path / "index.html").read_text("utf-8")


def test_public_copy_does_not_touch_input(sample):
    public_copy(sample)
    assert sample["basics"]["phone"]


def test_json_ld_person(sample):
    ld = json_ld(sample)
    person = ld["mainEntity"]
    assert ld["@type"] == "ProfilePage"
    assert person["name"] == "Camila Reyes"
    assert person["jobTitle"] == "Backend Engineer"
    assert person["worksFor"]["name"] == "Tidepool Payments"
    assert person["address"]["addressCountry"] == "CL"
    assert "https://github.com/example-camila" in person["sameAs"]
    assert "Python" in person["knowsAbout"]
    assert len(person["hasOccupation"]) == 2


def test_json_ld_is_embedded_and_cannot_close_the_script(tmp_path):
    data = {"basics": {"name": "</script><b>x", "label": "Dev"}}
    build(data, tmp_path)
    html = (tmp_path / "index.html").read_text("utf-8")
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(block)["mainEntity"]["name"] == "</script><b>x"
    assert "<b>x" not in html.replace(block, "")


def test_html_is_escaped(tmp_path):
    build({"basics": {"name": "A <b>", "summary": "x & y"}}, tmp_path)
    html = (tmp_path / "index.html").read_text("utf-8")
    assert "<h1>A &lt;b&gt;</h1>" in html and "x &amp; y" in html


def test_llms_txt_shape(sample):
    text = render_llms_txt(public_copy(sample))
    lines = text.splitlines()
    assert lines[0] == "# Camila Reyes"
    assert lines[2].startswith("> Backend Engineer.")
    assert "## Resume" in lines and "## Projects" in lines
    assert "Currently Backend Engineer at Tidepool Payments." in text


def test_markdown_and_text(sample):
    md = render_markdown(sample)
    assert md.startswith("# Camila Reyes\n")
    assert "### Backend Engineer · Tidepool Payments" in md
    assert "- Cut p95 checkout latency" in md
    text = render_text(sample)
    assert text.startswith("CAMILA REYES")
    assert "#" not in text and "**" not in text
    assert "EXPERIENCE" in text


def test_minimal_resume_builds(tmp_path):
    build({"basics": {"name": "Solo Name"}}, tmp_path)
    assert "# Solo Name" in (tmp_path / "llms.txt").read_text("utf-8")


def test_files_use_lf_and_utf8(tmp_path, sample):
    build(sample, tmp_path)
    raw = (tmp_path / "index.html").read_bytes()
    assert b"\r\n" not in raw
    assert "Valparaíso".encode() in raw
