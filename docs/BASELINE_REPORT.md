# Baseline before the final phase

The state of DocuLens on 31 December 2026, before any change of the validation phase. All commands were run on the unchanged code, on a MacBook Air M2 with 8 GB and macOS 14.

## Test runs

| Check | Result |
| --- | --- |
| API and pipeline, SQLite, Python 3.11 | 325 passed |
| API and pipeline, PostgreSQL 14.21, Python 3.13 | 325 passed |
| Interface (Vitest) | 57 passed |
| Browser tests, Chromium | 29 passed in 23 s |
| Browser tests, Firefox | 29 passed in 31 s |
| Types, ESLint, Prettier, Ruff | No problems in the application. One finding in `samples/generate.py`, which was not part of the check |
| Migrations | Match the models, and can be reversed (`test_migrations.py`) |

No test failed, so nothing had to be sorted into regressions and environment problems. The tests were not wrong, but they were incomplete: the next section lists what they did not see.

## Accuracy, measured afterwards with the same old code

The first version of DocuLens had no accuracy figure at all. Once the benchmark existed, the unchanged code was run on the test documents. See the column “F1 at the start” in the [benchmark report](BENCHMARK_REPORT.md).

## What the audit found

| Area | State at the start | What was needed |
| --- | --- | --- |
| Extraction | Tested on eight samples and generated documents | Labelled public documents, kept apart for development and test |
| OCR | Generated scans only. Pages with little text or a tilt above 5° were not read | Real photos, forms and a grid of controlled damage |
| Arabic | One clean generated page | Real lines and receipts, with an honest limit |
| Photos | Tesseract only | A second reader, if it measurably helps |
| Local model | `gemma3:1b` tried by hand | A comparison with and without it on the same documents |
| Worker | One process. A crash or a hang stopped all reading | Supervision and replacement |
| Uploads | The same file sent twice at once was stored twice | One step for check and save |
| Security | Tests, but no written review | Threat model, dependency audit, damaged-file test |
| Accessibility | Automated checks only | Focus, descriptions, enlargement |
| Analytics | “Typical” 49 ms next to “average” 759 ms | Name the median, and separate scans from digital documents |
| Platforms | Apple silicon macOS | A CI configuration for others |
| Documentation | README, architecture, verification | Case study, demonstration script, security and benchmark reports |
