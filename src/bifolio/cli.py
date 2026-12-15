"""Command line interface: bifolio init | validate | build | audit | tailor | screen | serve."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
from importlib import resources
from pathlib import Path

from . import __version__
from .audit import audit
from .providers import get_provider
from .render import build
from .resume import ResumeError, errors, load, validate
from .screen import format_screen, load_profile, screen
from .tailor import format_report, tailor


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _provider_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("model (optional)")
    g.add_argument(
        "--provider",
        default="offline",
        choices=["offline", "ollama", "openai"],
        help="offline needs no model (default); ollama runs locally; openai is any OpenAI-compatible endpoint",
    )
    g.add_argument("--model", help="model name, e.g. qwen2.5:7b for Ollama (env BIFOLIO_MODEL)")
    g.add_argument("--base-url", dest="model_url", help="model server URL (env OLLAMA_HOST or OPENAI_BASE_URL)")
    g.add_argument(
        "--api-key-env",
        default="OPENAI_API_KEY",
        help="environment variable that holds your API key (default OPENAI_API_KEY)",
    )


class _InvalidResume(Exception):
    pass


def _load_valid(path: str) -> dict:
    data = load(path)
    problems = validate(data)
    for problem in problems:
        print(f"{path}{problem.path}: {problem.level}: {problem.message}", file=sys.stderr)
    if errors(problems):
        raise _InvalidResume(path)
    return data


def cmd_init(args) -> int:
    target = Path(args.dir)
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name in ("resume.json", "job.txt"):
        dest = target / name
        if dest.exists() and not args.force:
            print(f"! {dest} exists, left as it is (use --force to overwrite)")
            continue
        text = resources.files("bifolio").joinpath("samples", name).read_text(encoding="utf-8")
        dest.write_text(text, encoding="utf-8", newline="\n")
        written.append(dest)
    for path in written:
        print(f"✓ wrote {path}")
    print("Next: edit resume.json with your own details, then run: bifolio build resume.json")
    return 0


def cmd_validate(args) -> int:
    data = load(args.resume)
    problems = validate(data)
    for problem in problems:
        print(f"{args.resume}{problem.path}: {problem.level}: {problem.message}")
    if errors(problems):
        return 1
    print(f"✓ {args.resume} is a valid JSON Resume ({len(problems)} warnings)")
    return 0


def cmd_build(args) -> int:
    data = _load_valid(args.resume)
    files = build(data, args.out, base_url=args.base_url, show_phone=args.show_phone)
    print(f"✓ built {len(files)} files in {args.out}")
    for path in files:
        print(f"  {path.name:<14} {path.stat().st_size:>6} bytes")
    if not args.show_phone and (data.get("basics") or {}).get("phone"):
        print("  phone number left out of the public files (use --show-phone to publish it)")
    report = audit(args.out)
    print(f"✓ audit score {report.score}/100, {len(report.errors)} errors, {len(report.warnings)} warnings")
    return 0 if not report.errors else 1


def cmd_audit(args) -> int:
    report = audit(args.dir)
    if args.format == "json":
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        for finding in report.findings:
            mark = {"error": "✗", "warning": "!", "info": "i"}[finding.level]
            print(f"{mark} {finding}")
        checked = ", ".join(report.checked) or "nothing"
        print(f"score {report.score}/100 · {len(report.errors)} errors · {len(report.warnings)} warnings")
        print(f"checked: {checked}")
    failed = report.errors or (args.strict and report.warnings)
    return 1 if failed else 0


def cmd_tailor(args) -> int:
    data = _load_valid(args.resume)
    job = Path(args.job).read_text(encoding="utf-8-sig")
    provider = get_provider(args.provider, args.model, args.model_url, args.api_key_env)
    result = tailor(data, job, provider, max_highlights=args.max_highlights)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result.resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    report = format_report(result)
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8", newline="\n")
    print(f"tailoring for: {result.job_title}")
    print(f"job terms covered: {result.score_before}% → {result.score_after}%")
    if result.covered:
        print(f"  ✓ {', '.join(result.covered)}")
    if result.missing:
        print(f"  ✗ not in your resume (not added): {', '.join(result.missing)}")
    for line in result.moved:
        print(f"  ↑ {line}")
    if result.model_error:
        print(f"! model not used: {result.model_error}")
    for r in result.rewrites:
        if r.accepted:
            print(f"✓ rewrite {r.id} accepted")
        else:
            print(f"✗ rewrite {r.id} rejected: {'; '.join(r.reasons)}")
    print(f"✓ wrote {out}" + (f" and {args.report}" if args.report else ""))
    return 0


def cmd_screen(args) -> int:
    data = load_profile(args.path)
    job = Path(args.job).read_text(encoding="utf-8-sig") if args.job else None
    provider = get_provider(args.provider, args.model, args.model_url, args.api_key_env)
    result = screen(data, job, provider)
    if args.format == "json":
        print(json.dumps(result.__dict__, ensure_ascii=False, indent=2, default=str))
    else:
        print(format_screen(result), end="")
    return 0


def cmd_serve(args) -> int:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(Path(args.dir)))
    handler.extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".md": "text/markdown"}
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"serving {args.dir} at http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bifolio",
        description="One resume, two readers: build a portfolio that people and AI agents both read correctly.",
    )
    p.add_argument("--version", action="version", version=f"bifolio {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init", help="write a sample resume.json and job.txt to start from")
    s.add_argument("dir", nargs="?", default=".")
    s.add_argument("--force", action="store_true", help="overwrite existing files")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("validate", help="check a JSON Resume file")
    s.add_argument("resume")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("build", help="build the site: HTML + JSON-LD, llms.txt, Markdown, text and JSON")
    s.add_argument("resume")
    s.add_argument("-o", "--out", default="_site", help="output folder (default _site)")
    s.add_argument("--base-url", help="public URL of the site, for absolute links, canonical and sitemap.xml")
    s.add_argument("--show-phone", action="store_true", help="publish basics.phone (left out by default)")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("audit", help="audit any portfolio folder for people, ATS parsers and AI agents")
    s.add_argument("dir")
    s.add_argument("--format", choices=["text", "json"], default="text")
    s.add_argument("--strict", action="store_true", help="fail on warnings too")
    s.set_defaults(func=cmd_audit)

    s = sub.add_parser("tailor", help="reorder (and optionally reword) the resume for one job, adding no facts")
    s.add_argument("resume")
    s.add_argument("--job", required=True, help="text file with the job posting")
    s.add_argument("-o", "--out", default="tailored.json", help="tailored JSON Resume (default tailored.json)")
    s.add_argument("--report", help="write a Markdown report of matches, gaps and rejected rewrites")
    s.add_argument("--max-highlights", type=int, help="keep at most N highlights per entry")
    _provider_args(s)
    s.set_defaults(func=cmd_tailor)

    s = sub.add_parser("screen", help="see what an AI screening agent extracts from your profile")
    s.add_argument("path", help="resume.json or a built site folder")
    s.add_argument("--job", help="text file with a job posting to match against")
    s.add_argument("--format", choices=["text", "json"], default="text")
    _provider_args(s)
    s.set_defaults(func=cmd_screen)

    s = sub.add_parser("serve", help="preview a built site locally")
    s.add_argument("dir", nargs="?", default="_site")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(func=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except ResumeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except _InvalidResume as exc:
        print(f"error: {exc} has errors; fix them and try again (bifolio validate {exc})", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"error: {exc.filename}: file not found", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
