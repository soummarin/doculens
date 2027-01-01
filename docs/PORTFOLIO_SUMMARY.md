# Portfolio summary

## Title

**DocuLens: turn documents into decisions**

## Short description

A local-first application that reads invoices, receipts, purchase orders, contracts and insurance claims, extracts structured data, and shows a reviewer the exact words behind every value. No paid API, no graphics card, and documents stay on the computer.

## Technical achievements

- One geometric model of a page for digital PDFs and scans, so that classification, extraction and highlighting are written once.
- Extraction in English, French and Arabic, with evidence for every value and a confidence score that is the sum of its stated reasons.
- A reproducible benchmark on about 590 public documents and 550 text lines, with sealed test documents, a comparison with the first version and published mistakes.
- OCR that measures grain, tilt, script and skipped lines before trusting a page, with an optional neural reader for photos.
- A job queue in the database with heartbeats, numbered attempts and a supervisor that replaces crashed or frozen workers.
- A review workspace that links fields and evidence in both directions, usable by keyboard and on a phone.

## Architecture

FastAPI and a supervised worker process share a SQLite or PostgreSQL database. A React interface is served from the same address. Tesseract reads scans. RapidOCR and Ollama are optional. [Diagram and reasons](ARCHITECTURE.md).

## Technologies

Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PyMuPDF, Tesseract, NumPy, Pillow. TypeScript, React, TanStack Query, Tailwind CSS, Recharts, Vite. pytest, Vitest, Playwright, axe-core. SQLite, PostgreSQL.

## Verified results

| What | Result |
| --- | --- |
| API and pipeline tests | 469 passed on SQLite with the photo reader installed. Without it, 462 on SQLite and 461 on PostgreSQL |
| Benchmark, interface and browser tests | 53, 57 and 46 passed. Browser tests in Chromium and in Firefox |
| CUAD, 80 unseen real contracts | F1 0.772, from 0.617 |
| FATURA, 80 generated invoices in unseen layouts | F1 0.875 with Tesseract and 0.903 with the photo reader, from 0.742. The second figure is less independent: a result of the test half led to a correction |
| CORU, 100 unseen photos of Egyptian receipts | F1 0.553 with Tesseract and 0.781 with the photo reader, from 0.377 |
| CORD, 100 unseen photos of Indonesian receipts | F1 0.245 with Tesseract and 0.703 with the photo reader, from 0.000 |
| Speed on an M2 laptop | A digital invoice in 0.03 s, a contract of 106 pages in 1.6 s, a scan in 1 to 3 s |

F1 combines precision and recall on a scale from 0 to 1. Do not quote it as “percent of fields correct”. Details: [benchmark](BENCHMARK_REPORT.md), [feature verification](FEATURE_VERIFICATION.md).

## Limitations

- Accuracy on real supplier invoices, claims and Arabic documents other than receipts is not established.
- Labels are matched against known wordings. A value under another wording is left empty or can be mistaken.
- Confidence scores are heuristics, not calibrated probabilities.
- No accounts and no use over a network. The security review is internal, not an independent audit.
- Fully tested on Apple silicon macOS only. No screen reader session yet, and no export opened in Microsoft Excel.
- Under the AGPL 3.0, because of PyMuPDF. Whoever hosts a changed version must offer its source. See [THIRD_PARTY.md](THIRD_PARTY.md).

## Suggested CV bullet points

Choose two or three. Each can be shown in the repository.

- Built a local-first document intelligence application (FastAPI, React, SQLAlchemy, Tesseract) that extracts data from five document types in three languages and links every value to its place on the page.
- Designed a benchmark on about 590 public documents with sealed test data, and raised F1 on unseen contracts from 0.62 to 0.77 and on photographed Egyptian receipts from 0.38 to 0.78 (the latter with an optional second OCR engine).
- Implemented a crash-tolerant job queue on SQLite and PostgreSQL with heartbeats, retries and a supervised worker. Verified it by killing the worker with 60 documents in the queue: none was lost or read twice.
- Wrote more than 570 automated tests, including browser tests that restart the application, block the network and reopen exported workbooks.

## Suggested GitHub description

> Local-first document intelligence: extract, verify and review data from invoices, receipts, orders, contracts and claims. Evidence for every value. No cloud, no GPU needed.

Topics: `document-processing`, `ocr`, `information-extraction`, `fastapi`, `react`, `local-first`, `tesseract`, `human-in-the-loop`

## Suggested interview talking points

1. **Why rules and not a language model.** Repeatable, explainable, measurable. Then show what a small local model added in the [benchmark](BENCHMARK_REPORT.md), and what it got wrong.
2. **Development figures against test figures.** An F1 of 0.96 became 0.72 for one field. Why the test documents were sealed, and what that says about published numbers.
3. **A table that said “same”.** The photo reader was assumed not to matter for generated invoices. Measured, most totals were wrong, and that led to a fault in a rule for labels. What fixing it gained, what it cost, and why that figure is less independent. Why an untested cell must say “not measured”.
4. **The missing letter.** How ten purchase orders were lost to a plural, and why they no longer count as a test after the fix.
5. **Evidence as a design rule.** What changes when a value without a source may not be stored.
6. **A queue without a broker.** When a database table is enough, and when it stops being enough.
7. **A bug nobody would see.** Deleted text that stayed in the database's journal: how it was found, fixed and tested.
8. **What I would do next.** Real supplier invoices, and a restricted process for opening uploads.
