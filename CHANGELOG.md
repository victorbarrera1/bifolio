# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-15

### Added

- `bifolio build`: turns one JSON Resume into a static site with semantic HTML and schema.org JSON-LD, `llms.txt`, `llms-full.txt`, Markdown, plain text, cleaned `resume.json`, `robots.txt` and, with `--base-url`, `sitemap.xml`. The phone number stays private unless `--show-phone` is passed.
- `bifolio audit`: checks any portfolio folder for people, ATS parsers and AI agents, including facts that disagree between formats. Text or JSON output, `--strict` mode and a GitHub Action.
- `bifolio tailor`: reorders highlights, projects and skills for a job and lists the terms your resume doesn't cover. With a model, rewrites go through a guard that rejects new numbers, skills and names.
- `bifolio screen`: shows what an AI screening agent extracts from a profile and how it matches a job, and flags skills a model credits you with that the profile never mentions.
- `bifolio init`, `validate` and `serve`.
- Providers: offline (default), Ollama and any OpenAI-compatible endpoint.
- Examples: a complete made-up resume and a JavaScript-only portfolio to audit.

[Unreleased]: https://github.com/victorbarrera1/bifolio/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/victorbarrera1/bifolio/releases/tag/v0.1.0
