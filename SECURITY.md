# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private vulnerability reporting on this repository (Security tab, "Report a vulnerability"). You should get an answer within a week.

## What bifolio does with your data

- `build`, `audit`, `validate` and `init` never use the network.
- `tailor` and `screen` call a model only when you pass `--provider ollama` or `--provider openai`. The resume and the job ad are sent to the endpoint you configure and nowhere else.
- API keys are read from an environment variable and never written to disk or to the generated site.
- `build` leaves your phone number out of the public site unless you pass `--show-phone`, and never publishes `references`.
