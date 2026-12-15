# Contributing to bifolio

Thanks for taking the time to help. Bug reports, ideas and pull requests are all welcome.

## Ground rules

- bifolio has no runtime dependencies. Please keep it that way; development tools are fine.
- Every format comes from the same data. A change to one renderer (HTML, JSON-LD, `llms.txt`, Markdown, text) should keep the others in agreement, and `bifolio audit --strict` must still pass on the examples.
- A model may reword, never add facts. Changes to `tailor` must keep the guard's promise: no new numbers, skills or names. Add a test for any new kind of rewrite you allow.
- Never put real people's data in tests, examples or issues. Use invented names, `example.com` addresses and made-up companies.

## Setting up

```bash
git clone https://github.com/victorbarrera1/bifolio
cd bifolio
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before you open a pull request

```bash
python -m pytest
ruff check .
ruff format --check .
bifolio build examples/camila/resume.json -o _site && bifolio audit _site --strict
```

CI runs the same checks on Linux, macOS and Windows with Python 3.10 to 3.13.

Tests never call a real model. Use the fake server in `tests/fakes.py` for anything that talks to a provider.

## Branches

The project follows git flow:

| Branch | Purpose |
|---|---|
| `main` | Released code only. Every merge is tagged (`v0.1.0`). |
| `develop` | Integration branch. Pull requests go here. |
| `feature/<topic>` | New work, branched from `develop`. |
| `fix/<topic>` | Bug fixes, branched from `develop`. |
| `release/<version>` | Release preparation, merged into `main` and back into `develop`. |
| `hotfix/<version>` | Urgent fixes, branched from `main`. |

Branches are merged with `git merge --no-ff` so the history keeps each piece of work together.

## Commit messages

One topic per commit, in the form `type(scope): description`:

```
feat(audit): detectar enlaces rotos en llms-full.txt
fix(render): escapar comillas en la descripción
docs(readme): explicar el proveedor openai
test(tailor): cubrir sinónimos en la guardia
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`. Commit messages may be in English or Spanish.

## Reporting a bug

Open an issue with the command you ran, what you expected and what happened. If it concerns your resume, attach a minimal JSON Resume with invented data that shows the problem. For model output, say which provider and model you used.

## Releasing (maintainers)

1. `git checkout -b release/X.Y.Z develop`
2. Update the version in `pyproject.toml` and `src/bifolio/__init__.py`, and move the `Unreleased` notes in `CHANGELOG.md` under the new version.
3. Merge into `main` with `--no-ff`, tag `vX.Y.Z`, merge back into `develop`.
