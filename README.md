<p align="center">
  <img src="docs/demo.gif" alt="Terminal recording: bifolio builds a portfolio from a JSON Resume with an audit score of 100, shows the generated llms.txt, audits a JavaScript-only portfolio and finds four errors, tailors the resume to a job without adding missing skills, and shows what an AI screener extracts from the profile." width="860">
</p>

<h1 align="center">bifolio</h1>

<p align="center">
  <strong>One resume, two readers.</strong><br>
  Build a portfolio site that people <em>and</em> AI agents read correctly, from one JSON Resume file.
</p>

<p align="center">
  <a href="https://github.com/victorbarrera1/bifolio/actions/workflows/ci.yml"><img src="https://github.com/victorbarrera1/bifolio/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/dependencies-0-brightgreen.svg" alt="No dependencies">
  <a href="https://jsonresume.org/schema"><img src="https://img.shields.io/badge/input-JSON%20Resume-orange.svg" alt="Reads JSON Resume"></a>
</p>

---

Before a recruiter opens your portfolio, software often reads it first: an applicant tracking system, a sourcing tool, or an AI agent asked to "find backend engineers in Chile who know payments". Those readers don't run your JavaScript, don't look at your design and don't guess. If your site is a React app with an empty `<div id="root">`, or your LinkedIn, CV PDF and website say three different things, the agent either skips you or fills the gaps itself.

Some developers now hand-craft `llms.txt`, schema.org JSON-LD and Markdown versions of their personal sites for this. bifolio does it for everyone, from the resume file you may already have:

```text
resume.json (JSON Resume)
      │  bifolio build
      ▼
_site/
├── index.html      the page people read: semantic, accessible, print-ready, no JavaScript,
│                   with schema.org ProfilePage + Person JSON-LD
├── llms.txt        the llmstxt.org index that AI agents look for first
├── llms-full.txt   the whole resume as Markdown, in one request
├── resume.md       Markdown resume
├── resume.txt      single-column plain text for applicant tracking systems
├── resume.json     your JSON Resume, cleaned (phone number left out by default)
└── robots.txt      plus sitemap.xml when you pass --base-url
```

Everything comes from the same data, so the formats can't drift apart. Then three more commands deal with the AI side honestly:

- **`bifolio audit`** checks any portfolio folder (yours, a template's, a Next.js or Astro export) for what people, parsers and agents will miss, including facts that disagree between formats.
- **`bifolio tailor`** reorders your resume for one job. With a local model it can also reword it, but a guard rejects any rewrite that adds a number, a skill or a name that the original sentence didn't have.
- **`bifolio screen`** shows what an AI screening agent extracts from your profile and how you match a job, and flags skills the agent credits you with that your profile never mentions.

## Why another resume tool?

Resume builders are a crowded space and some are excellent, so here is where bifolio fits:

| | Reactive Resume, OpenResume | RenderCV | Resume-Matcher | bifolio |
|---|---|---|---|---|
| Main output | PDF from a visual editor | PDF from YAML (Typst/LaTeX) | PDF rewritten for each job | Static site plus llms.txt, JSON-LD, Markdown, text and JSON |
| Written for | People | People | ATS filters | People **and** AI agents |
| Uses an AI model | Optional writing help | No | Yes, rewrites your resume | Optional; never required |
| Rejects AI rewrites that add facts | No | n/a | Not documented | Yes, every rewrite is checked |
| Audits an existing site | No | No | No | Yes, any folder |

If you want a beautiful PDF, use RenderCV or Reactive Resume, and keep the same JSON Resume for bifolio.

## Install

```bash
pipx install git+https://github.com/victorbarrera1/bifolio
```

or run it without installing (needs [uv](https://docs.astral.sh/uv/)):

```bash
uvx --from git+https://github.com/victorbarrera1/bifolio bifolio --help
```

bifolio needs Python 3.10 or newer and has no dependencies. It works on Linux, macOS and Windows.

## Quick start

```bash
bifolio init                    # writes a sample resume.json and job.txt (a made-up person)
# edit resume.json with your own details
bifolio build resume.json       # builds _site/ and audits it
bifolio serve                   # preview at http://127.0.0.1:8000
```

Already keep a JSON Resume for another tool? Skip `init` and point `build` at it. Publish `_site/` on GitHub Pages, Netlify, Cloudflare Pages or any static host, and pass the final address so links, the canonical tag and `sitemap.xml` are absolute:

```bash
bifolio build resume.json -o _site --base-url https://yourname.dev
```

## Usage

### `bifolio build`

```text
bifolio build RESUME [-o _site] [--base-url URL] [--show-phone]
```

Validates the resume, writes every format, then runs the audit on the result. The phone number in `basics.phone` stays out of the public files unless you pass `--show-phone`; `references` are never published.

### `bifolio audit`

```text
bifolio audit DIR [--format text|json] [--strict]
```

Works on any folder with an `index.html`. It checks:

| Code | Checks |
|---|---|
| H001–H006 | The page exists, has `lang`, `<title>`, a description and one `<h1>`, and has real text without JavaScript |
| J001–J005 | JSON-LD exists, parses, and contains a schema.org `Person` with a name and job title |
| L001–L004 | `llms.txt` exists, follows [llmstxt.org](https://llmstxt.org), and its links point to files that exist |
| M001 | There is a text version (Markdown, plain text or `llms-full.txt`) |
| R001–R003 | `resume.json` exists and is a valid JSON Resume |
| C001–C004 | Your name, job title, employers, positions and dates agree across the HTML, JSON-LD, `llms.txt`, Markdown and `resume.json` |
| P001 | A phone number is published (information only) |

The score starts at 100 and loses 20 points per error and 5 per warning. The exit code is 1 when there are errors (or warnings, with `--strict`), so it works in CI:

```yaml
- run: pipx run --spec git+https://github.com/victorbarrera1/bifolio bifolio build resume.json -o _site
- uses: victorbarrera1/bifolio@v0.1.0
  with:
    path: _site
    strict: "true"
```

### `bifolio tailor`

```text
bifolio tailor RESUME --job JOB.txt [-o tailored.json] [--report report.md] [--max-highlights N]
               [--provider offline|ollama|openai] [--model NAME] [--base-url URL]
```

Without a model (the default), tailoring is deterministic: the highlights, projects and skills that match the job's terms move up, and the report lists the terms the job asks for that your resume never mentions. bifolio does not add them. If you have that experience, write it in your resume yourself; if you don't, those are the gaps to prepare for.

With a model, bifolio also asks for rewordings in the job's vocabulary and checks each one. For example, with the sample resume:

```text
✓ rewrite work.0.0 accepted
✗ rewrite work.0.1 rejected: adds 'kafka', which this entry never mentions
✗ rewrite basics.summary rejected: adds the number 10; adds 'stripe', which this entry never mentions
```

A rejected rewrite keeps your original sentence. The guard knows common synonyms (Postgres and PostgreSQL, K8s and Kubernetes), so honest rewording passes. Build the tailored version like any other resume: `bifolio build tailored.json -o _site/for/lumen-pay`.

### `bifolio screen`

```text
bifolio screen PATH [--job JOB.txt] [--format text|json] [--provider offline|ollama|openai]
```

`PATH` is a `resume.json` or a built site. Offline, it shows the facts an agent can extract (headline, location, current role, years of experience, top skills, public links) and your match with the job. With a model, it also shows what an AI recruiting assistant writes about you, and warns when it credits you with skills your profile never mentions, which usually means your profile is vague about them.

### Other commands

| Command | What it does |
|---|---|
| `bifolio init [DIR]` | Writes a sample `resume.json` and `job.txt` (never overwrites without `--force`) |
| `bifolio validate RESUME` | Checks the file against the parts of the JSON Resume schema bifolio uses |
| `bifolio serve [DIR] [--port 8000]` | Serves a built site on `127.0.0.1` for preview |

## Models

bifolio never needs a model, and nothing leaves your computer unless you choose a provider that does.

| Provider | Setting | Notes |
|---|---|---|
| `offline` | default | Deterministic; no network |
| `ollama` | `--model qwen2.5:7b` | Runs locally with [Ollama](https://ollama.com). Server from `--base-url` or `OLLAMA_HOST` |
| `openai` | `--model NAME --base-url URL` | Any OpenAI-compatible server: LM Studio, llama.cpp, vLLM, or a hosted API with your own key in `OPENAI_API_KEY` (or the variable named by `--api-key-env`) |

`BIFOLIO_MODEL` sets the default model name. Tailoring sends the job posting, your summary and your highlights; screening sends the public version of your resume (no phone number) and the job posting.

## Configuration

bifolio reads the standard [JSON Resume schema](https://jsonresume.org/schema). The fields it uses:

- `basics`: `name` (required), `label` (your headline), `summary`, `email`, `url`, `phone`, `location`, `profiles`
- `work`, `projects`, `volunteer`: `name`/`position`, dates, `summary`/`description`, `highlights`, `keywords`, `url`
- `education`, `skills`, `certificates`, `awards`, `publications`, `languages`
- `meta.language`: the page's `lang` attribute (default `en`)

Dates are `YYYY`, `YYYY-MM` or `YYYY-MM-DD`; an entry without `endDate` is current. Skills with `keywords` publish the keywords; a skill without keywords publishes its name.

## Examples

- [`examples/camila`](examples/camila): a complete resume and a job posting for a made-up backend engineer.
- [`examples/spa-portfolio`](examples/spa-portfolio): a JavaScript-only portfolio that has drifted out of date, for `bifolio audit`.

Every person and company in this repository is invented.

## Contributing

Bug reports, ideas and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the branch model, commit style and how to run the checks. Please report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © Víctor Barrera
