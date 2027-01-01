# Portfolio summary

## Title

**DocuLens: turn documents into decisions**

## Short description

A local-first application that reads invoices, receipts, purchase orders, contracts and insurance claims, extracts structured data, and shows a reviewer the exact words behind every value. No paid API and no graphics card. DocuLens sends no document to any outside service. One optional command, off until you start it, [lets an AI assistant read approved documents](../README.md#connect-an-ai-assistant), and that assistant may pass on what it reads.

## Technical achievements

- One geometric model of a page for digital PDFs and scans, so that classification, extraction and highlighting are written once.
- Extraction in English, French and Arabic, with evidence for every value and a confidence score that is the sum of its stated reasons.
- A reproducible benchmark on about 590 public documents and 550 text lines, with sealed test documents, a comparison with the first version and published mistakes.
- OCR that measures grain, tilt, script and skipped lines before trusting a page, with an optional neural reader for photos.
- A job queue in the database with heartbeats, numbered attempts and a supervisor that replaces crashed or frozen workers.
- A review workspace that links fields and evidence in both directions, usable by keyboard and on a phone.
- A read-only MCP server with four tools. An AI assistant gets approved values with their quote and page, and the database itself refuses writes.
- A comparison of rules, a trained model and a hybrid for choosing the type of a document, on receipts from a dataset the model had not learned. The rules stay, and the report says why.
- Split suggestions: the reviewer is told on which page another document seems to start, and why. DocuLens does not divide the file.

## Architecture

FastAPI and a supervised worker process share a SQLite or PostgreSQL database. A React interface is served from the same address. Tesseract reads scans. RapidOCR, Ollama and the MCP server are optional. [Diagram and reasons](ARCHITECTURE.md).

## Technologies

Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PyMuPDF, Tesseract, NumPy, Pillow, MCP Python SDK. scikit-learn for one comparison in the benchmark only. TypeScript, React, TanStack Query, Tailwind CSS, Recharts, Vite. pytest, Vitest, Playwright, axe-core. SQLite, PostgreSQL.

## Verified results

| What | Result |
| --- | --- |
| API and pipeline tests | 469 passed on SQLite with the photo reader installed. Without it, 462 on SQLite and 461 on PostgreSQL |
| Benchmark, interface and browser tests | 53, 57 and 46 passed. Browser tests in Chromium and in Firefox |
| CUAD, 80 unseen real contracts | F1 0.772, from 0.617 |
| FATURA, 80 generated invoices in unseen layouts | F1 0.875 with Tesseract and 0.903 with the photo reader, from 0.742. The second figure is less independent: a result of the test half led to a correction |
| CORU, 100 unseen photos of Egyptian receipts | F1 0.553 with Tesseract and 0.781 with the photo reader, from 0.377 |
| CORD, 100 unseen photos of Indonesian receipts | F1 0.245 with Tesseract and 0.703 with the photo reader, from 0.000 |
| Type of a document, 264 test documents each time, seen before, with receipts from a set the model had not learned | Right with CORU receipts: rules 227, model 255, hybrid 257. With CORD receipts: 195, 261 and 261. Of 35 forms of no known type, the rules left 31 as “other”, the model and the hybrid none |
| Places where another document starts, 120 files composed from development documents | F1 0.906, against 0.491 for splitting at every page. Composed files are easier than real scans. For files with documents of one type, splitting at every page was better: 31 of 40 perfect, against 24 |
| Speed on an M2 laptop | A digital invoice in 0.03 s, a contract of 106 pages in 1.6 s, a scan in 1 to 3 s |

F1 combines precision and recall on a scale from 0 to 1. Do not quote it as “percent of fields correct”. Details: [benchmark](BENCHMARK_REPORT.md), [feature verification](FEATURE_VERIFICATION.md).

## Limitations

- Accuracy on real supplier invoices, claims and Arabic documents other than receipts is not established.
- Labels are matched against known wordings. A value under another wording is left empty or can be mistaken.
- Confidence scores are heuristics, not calibrated probabilities.
- No accounts and no use over a network. The security review is internal, not an independent audit.
- Used by hand on Apple silicon Macs only. On Linux (Ubuntu) the automatic tests pass on GitHub, last for version 1.0.0, but nobody has used it there by hand.
- No screen reader session yet, and no export opened in Microsoft Excel.
- The MCP server was tested with the client of the official SDK, not with a chat assistant. Split suggestions were not tried on real scans that hold several documents.
- Under the AGPL 3.0, because of PyMuPDF. Whoever hosts a changed version must offer its source. See [THIRD_PARTY.md](THIRD_PARTY.md).

## Suggested CV bullet points

Choose two or three. Each can be shown in the repository.

- Built a local-first document intelligence application (FastAPI, React, SQLAlchemy, Tesseract) that extracts data from five document types in three languages and links every value to its place on the page.
- Designed a benchmark on about 590 public documents with sealed test data, and raised F1 on unseen contracts from 0.62 to 0.77 and on photographed Egyptian receipts from 0.38 to 0.78 (the latter with an optional second OCR engine).
- Implemented a crash-tolerant job queue on SQLite and PostgreSQL with heartbeats, retries and a supervised worker. Verified it by killing the worker with 60 documents in the queue: none was lost or read twice.
- Wrote more than 620 automated tests, including browser tests that restart the application, block the network and reopen exported workbooks.

## Suggested GitHub description

> Local-first document intelligence: extract, verify and review data from invoices, receipts, orders, contracts and claims. Evidence for every value. No cloud, no GPU needed.

Topics: `document-processing`, `ocr`, `information-extraction`, `fastapi`, `react`, `local-first`, `tesseract`, `human-in-the-loop`

## Suggested interview talking points

1. **Why rules and not a model.** Repeatable, explainable, measurable. Then show the [comparison with a trained model and a hybrid](BENCHMARK_REPORT.md#why-rules-and-not-a-model): the hybrid met the condition set beforehand, and why it was not adopted. A small local language model was measured too, with what it added and what it got wrong.
2. **Development figures against test figures.** An F1 of 0.96 became 0.72 for one field. Why the test documents were sealed, and what that says about published numbers.
3. **A table that said “same”.** The photo reader was assumed not to matter for generated invoices. Measured, most totals were wrong, and that led to a fault in a rule for labels. What fixing it gained, what it cost, and why that figure is less independent. Why an untested cell must say “not measured”.
4. **The missing letter.** How ten purchase orders were lost to a plural, and why they no longer count as a test after the fix.
5. **Evidence as a design rule.** What changes when a value without a source may not be stored.
6. **A queue without a broker.** When a database table is enough, and when it stops being enough.
7. **A bug nobody would see.** Deleted text that stayed in the database's journal: how it was found, fixed and tested.
8. **What I would do next.** Real supplier invoices, and a restricted process for opening uploads.
