# DocuLens

**Turn documents into decisions.**

DocuLens is a local-first document intelligence application. It reads invoices, receipts, purchase orders, contracts and insurance claims, extracts structured data from them, and shows a reviewer the exact words on the page behind every value. A person then corrects, approves or rejects the result.

It runs on an ordinary laptop: no API key, no paid service, no graphics card. DocuLens sends no document to any outside service. One optional command, off until you start it, [lets an AI assistant read approved documents](#connect-an-ai-assistant), and that assistant may pass on what it reads.

## Demo

![An invoice is uploaded, read, checked against the page, corrected and approved. A scan, an Arabic invoice and the export follow.](docs/demo/demo.gif)

The application on one laptop, at normal speed, with fictional documents only. An invoice is uploaded and read. Choosing the total highlights it on the page, then a field is corrected and the document approved. A scanned claim form and an Arabic invoice, read beforehand, show the same, and the approved record is exported to Excel. [Try it with the samples](#try-the-samples).

> **Status:** a portfolio project, version 1.1.0. It is built and tested for one person on one computer. It is not a production service: accuracy is [measured only for some kinds of documents](#results), and [several checks are still open](#still-to-be-verified).

## Contents

[Engineering at a glance](#engineering-at-a-glance) · [Features](#features) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Results](#results) · [Architecture](#architecture) · [Configuration](#configuration) · [Try the samples](#try-the-samples) · [Connect an AI assistant](#connect-an-ai-assistant) · [Testing](#testing) · [API](#api) · [Privacy and security](#privacy-and-security) · [Limitations](#known-limitations) · [Still to be verified](#still-to-be-verified) · [Roadmap](#roadmap) · [Screenshots](#screenshots) · [Author](#author) · [Licence](#licence)

| Read next | For |
| --- | --- |
| [Case study](docs/CASE_STUDY.md) | The story: decisions, problems, results |
| [Benchmark report](docs/BENCHMARK_REPORT.md) | Every accuracy figure, with ranges and mistakes |
| [Architecture](docs/ARCHITECTURE.md) | Processes, data, recovery and reasons |
| [Demonstration](docs/DEMO_SCRIPT.md) | Five minutes, step by step |
| [Feature verification](docs/FEATURE_VERIFICATION.md) | Every feature with its evidence and status |
| [Changelog](CHANGELOG.md) | What changed in each version |
| [Security review](docs/SECURITY_REVIEW.md), [accessibility report](docs/ACCESSIBILITY.md) | What was checked, by the developer, and what remains |

## Engineering at a glance

Small companies retype documents by hand. Most tools that automate this send each document to a paid service and return values without saying where they came from. DocuLens treats *checking* as the real task. That led to these parts:

| Area | What was built | Where |
| --- | --- | --- |
| **Document ingestion** | Files are streamed to disk, hashed, checked by content and stored under generated names. Duplicates, damaged, protected and scripted files are caught | [`services/ingestion`](backend/app/services/ingestion) |
| **OCR** | Pages are cleaned, turned and straightened. The script on the page decides the language model, and skipped lines are found and read again. Two engines: Tesseract, and an optional reader for photos | [`services/ocr`](backend/app/services/ocr) |
| **Structured extraction** | One geometric model of a page for digital PDFs and scans. Finders for labels, tables, dates and amounts serve five document types in English, French and Arabic | [`services/layout.py`](backend/app/services/layout.py), [`services/extraction`](backend/app/services/extraction) |
| **Evidence traceability** | Each extracted value keeps its quote, page and position. A value that cannot be pointed to is not stored | [`services/extraction`](backend/app/services/extraction), [`features/review`](frontend/src/features/review) |
| **Human review** | Fields and page side by side, linked in both directions, with corrections, decisions and a complete history | [`services/review.py`](backend/app/services/review.py), [`features/review`](frontend/src/features/review) |
| **Benchmarking** | About 590 public documents, split into development and test before any rule was changed. Independent scoring, 95% ranges, published mistakes | [`evaluation`](evaluation) |
| **Reliability** | A job queue in the database with heartbeats and numbered attempts. A supervisor replaces a crashed or frozen worker | [`workers`](backend/app/workers) |
| **Testing** | Real database, real migrations, real OCR and real browsers. [Results below](#testing) | [`backend/tests`](backend/tests), [`frontend/e2e`](frontend/e2e) |
| **Assistant access** | A read-only MCP server over standard input and output. It gives approved values with their quote and page, and the database itself refuses writes | [`mcp_server`](backend/app/mcp_server) |
| **Local-first design** | Binds to this computer, bundles its fonts and scripts, and is tested with the network blocked | [Privacy and security](#privacy-and-security) |

## Features

- **Upload** PDF, PNG, JPG and TIFF files, several at a time, by browsing or dropping them on any page. Files are checked by content, not by name, and duplicates are caught.
- **Read** the text inside digital PDFs directly. Scans and photos go through local OCR, which also straightens tilted and rotated pages. An optional second reader handles photographed receipts.
- **Classify** each document into one of five types, or "other", and show the cues that led there.
- **Suggest** the pages where another document seems to start in the same file, with the reasons. DocuLens does not divide the file.
- **Extract** typed fields, tables and clauses in English, French and Arabic.
- **Explain** every value: a confidence score with the reasons behind it, and the words on the page it was read from.
- **Validate** required fields, dates, currencies and arithmetic, such as a total that does not match its lines.
- **Review** side by side. Choose a field to jump to its evidence, or choose a passage to jump to its field. Correct, save, approve, reject, reopen or process again.
- **Export** approved records to Excel, CSV or JSON, one row per document or one row per line item.
- **Follow** the work through an overview, analytics and a complete history of who changed what.
- **Control** formats, limits, retention and a full workspace wipe from Settings.

## Quick start

You need macOS or Linux, Python 3.11 or newer, and Node.js 22.12 or newer. It is developed on an Apple silicon Mac. On Linux (Ubuntu) the installation and the tests run automatically on GitHub, but nobody has used it there by hand yet. Intel Macs are supported by the script but not verified.

```bash
git clone https://github.com/soummarin/doculens.git && cd doculens
```

```bash
./doculens setup
```

```bash
./doculens ocr-setup
```

```bash
./doculens start
```

Then open <http://127.0.0.1:8000>. Stop with Ctrl+C. To try it with sample documents, run `./doculens demo` first.

- **`setup`** creates a Python environment, installs both sets of packages, builds the interface and creates the database.
- **`ocr-setup`** installs Tesseract with English, French and Arabic in `.tools/` inside this folder (about 140 MB) and changes nothing else on your computer. Skip it if you only have digital PDFs. DocuLens also finds a Tesseract on your `PATH`, for example from `brew install tesseract tesseract-lang`. That route was not tested.
- **`ocr-setup --photos`** adds the optional photo reader: up to 110 MB more to download, and up to 1.2 GB of memory while reading. **Install it if you have photographed receipts.** It is much better at those: see [Results](#results). `DOCULENS_PHOTO_OCR=off` switches it off again.

| Command | What it does |
| --- | --- |
| `./doculens setup` | Install, build and create the database |
| `./doculens ocr-setup` | Install Tesseract with English, French and Arabic. `--photos` adds the reader for photos |
| `./doculens start` | Run the application on port 8000 |
| `./doculens demo` | Add eight fictional documents and read them |
| `./doculens mcp` | Let an AI assistant read approved documents. [Read this first](#connect-an-ai-assistant) |
| `./doculens dev` | Run with live reload on <http://localhost:5173> |
| `./doculens worker` | Run only the document worker |
| `./doculens migrate` | Bring the database up to date |
| `./doculens samples` | Create the fictional sample files again |
| `./doculens test` | Lint, type checks, API tests, benchmark tests and interface tests |
| `./doculens e2e` | Browser tests against the real application |
| `./doculens screenshots` | Take the pictures in `docs/screenshots` again |
| `./doculens benchmark` | Measure accuracy on public documents |

If port 8000 is taken: `DOCULENS_PORT=8010 ./doculens start`.

## How it works

```mermaid
flowchart LR
  A[Upload] --> B{Content check}
  B -- refused --> X[Reason shown]
  B -- accepted --> C[(Stored locally)]
  C --> D{Text inside<br/>the PDF?}
  D -- yes --> E[Read text and positions]
  D -- no --> F[Straighten page,<br/>local OCR]
  E --> G[Classify]
  F --> G
  G --> H[Extract fields<br/>with evidence]
  H -. optional .-> M[Local model fills gaps]
  M -.-> I
  H --> I[Validate and score]
  I --> J[Human review]
  J --> K[Approved record]
  K --> L[Excel, CSV, JSON]
```

**Reading.** Each PDF page is checked for usable text. If it has some, the words and their positions are taken directly. If not, the page is rendered, cleaned, straightened and read by Tesseract, with the language packs that fit the script on the page. A missing language pack is reported on the document, so Arabic is never read silently as English. Both routes produce the same structure: words with coordinates. Nothing later in the process needs to know which route was used, except to lower the score of uncertain OCR.

**Understanding.** There is no paid service and no large model behind this. A document is classified with weighted cues, where a word in the title counts more than the same word in a footer. Fields are found the way a person scans a form: locate a label such as "Invoice no." in any of the three languages, then look beside it or below it for a value of the right kind. Tables are read from their column headings. Amounts are cross-checked against each other.

**Scores.** A confidence score starts from how the value was found and moves with evidence that can be named: the label was specific, the amounts add up, several values compete, OCR was unsure. The parts add up to the score and are shown to the reviewer. **These are heuristic estimates, meant to show what to check first. They are not calibrated probabilities.** A value that is not found is left empty. The rules can still pick a wrong value, and the benchmark counts how often.

**Evidence.** Every value keeps the words it came from, their page and their place. A value that cannot be pointed to is not stored. When a person changes a value, the original stays in the history.

**Optional local model.** If [Ollama](https://ollama.com) is installed and you switch it on in Settings, a model on your computer may suggest a type or a missing field. A value is dropped unless the model quotes the words of the document that contain it. It is marked as coming from the model, and its score is capped. DocuLens works the same without it. The only model tested, `gemma3:1b`, [did not help](docs/BENCHMARK_REPORT.md#optional-local-language-model).

## Results

Measured on public documents that were set apart before any rule was changed. Each dataset is a different problem, so there is no overall figure.

| Test documents | Reader for scans | Precision | Recall | F1 | F1 of the first version |
| --- | --- | ---: | ---: | ---: | ---: |
| **CUAD**: 80 real US contracts, digital PDFs | Tesseract | 84.7% | 70.9% | 0.772 | 0.617 |
| | Photo reader | 84.7% | 70.9% | 0.772 | |
| **FATURA**: 80 *generated* invoices, unseen layouts, small pictures | Tesseract | 89.7% | 85.3% | 0.875 | 0.742 |
| | Photo reader | 89.4% | 91.3% | 0.903 | |
| **CORU**: 100 phone photos of Egyptian receipts | Tesseract | 75.1% | 43.8% | 0.553 | 0.377 |
| | Photo reader | 87.4% | 70.5% | 0.781 | |
| **CORD**: 100 phone photos of Indonesian receipts | Tesseract | 53.8% | 15.9% | 0.245 | 0.000 |
| | Photo reader | 77.9% | 64.0% | 0.703 | |

- **Precision**: of the values DocuLens filled in, the share that is right. **Recall**: of the values printed on the documents, the share that was read correctly.
- **F1** combines the two on a scale from 0 to 1. It is *not* the percentage of fields read correctly.
- **“Tesseract” is the normal installation.** The photo reader is optional.
- **One figure is less independent than the others.** FATURA with the photo reader had an F1 of 0.815 until a fault in the label rules was fixed. The rules were changed with development documents, but a figure of the test half led to the search. The correction also left 8 invoice dates empty that used to be right. [The whole story](docs/BENCHMARK_REPORT.md#a-fault-this-benchmark-found).

What this covers, and what it does not:

| Documents | Measured on unseen public documents | Not established |
| --- | --- | --- |
| Contracts | 80 in English | French and Arabic contracts |
| Invoices | 80 generated ones in English, and 4 real PDFs, too few to count | **Invoices from real suppliers**, in any language |
| Receipts | 200 phone photos | Receipts from other countries, office scans |
| Purchase orders | None. Ten generated ones in one layout were used for development | Accuracy on any real purchase order |
| Insurance claims | None. Only a fictional sample and tests | **Accuracy on any real claim** |
| Arabic | Egyptian receipts, 15 of them labelled as Arabic, and 198 single lines | **Arabic invoices, contracts, orders and claims** |

**Why rules and not a model?** A small trained model, and a hybrid of rules and model, were compared with the rules for choosing the type of a document. Receipts came from a country the model had not seen.

| Test documents, seen before | Rules | Hybrid |
| --- | ---: | ---: |
| Right, receipts learned from CORD and asked from CORU | 227 of 264 | 257 of 264 |
| Right, receipts learned from CORU and asked from CORD | 195 of 264 | 261 of 264 |
| Forms of none of the five types, rightly left as “other” | 31 of 35 | 0 of 35 |

The hybrid files more receipts correctly, but it calls visa and grant applications receipts too. “Other” is what sends an unfamiliar document to a person, so the rules stay. [Figures, mistakes and what speaks against this](docs/BENCHMARK_REPORT.md#why-rules-and-not-a-model).

**Where does another document start in one file?** Measured on 120 files composed from development documents, which are easier than real scans. DocuLens only suggests, and a person decides.

| Composed files | Never split | Split at every page | DocuLens |
| --- | ---: | ---: | ---: |
| Precision of the places | – | 32.6% | 97.4% |
| Recall of the places | 0.0% | 100.0% | 84.8% |
| Files split perfectly | 40 of 120 | 72 of 120 | 92 of 120 |

For a stack of single receipts, splitting at every page is better. [How it was measured](docs/BENCHMARK_REPORT.md#where-a-file-could-be-divided).

The [benchmark report](docs/BENCHMARK_REPORT.md) has every field, the 95% ranges, OCR error rates, evidence checks and examples of mistakes. [evaluation/README.md](evaluation/README.md) explains the method and how to measure your own documents.

## Architecture

```mermaid
flowchart TB
  subgraph Computer["Your computer"]
    UI["Web interface<br/>React, TypeScript"]
    API["API<br/>FastAPI"]
    W["Worker<br/>supervised process"]
    DB[("SQLite<br/>or PostgreSQL")]
    FS[["Files<br/>originals, page images"]]
    T["Tesseract"]
    O["Ollama<br/>optional"]
  end
  UI <--> API
  API <--> DB
  API <--> FS
  W <--> DB
  W <--> FS
  W --> T
  W -.-> O
```

Uploads return at once. The worker takes jobs from a table in the database, so a queue survives a restart, and a job interrupted by a crash is picked up again. A supervisor replaces a worker that crashes or hangs.

| Part | Technology |
| --- | --- |
| API | Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Documents | PyMuPDF, Tesseract through pytesseract, Pillow, NumPy. Optional: RapidOCR with PaddleOCR models on ONNX Runtime |
| Interface | React, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts, Lucide |
| Database | SQLite by default, PostgreSQL by configuration |
| Tests | pytest, Vitest, React Testing Library, Playwright, axe |

The database keeps nine tables: `documents`, `document_pages`, `processing_jobs`, `extraction_results`, `extracted_fields`, `reviews`, `audit_logs`, `workspace_preferences` and `worker_heartbeats`. Each processing attempt has its own result, and each field keeps both the value that was read and the value a person corrected. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the diagram and the reasons behind the design.

```text
backend/app      API routes, services (reading, OCR, extraction, review, export), worker, MCP server
backend/tests    API and pipeline tests
frontend/src     Pages, features, shared components, API client
frontend/e2e     Browser tests
evaluation       Benchmark: sources, labels, scoring and results
samples          Fictional documents and the script that makes them
docs             Reports, case study, demonstration, screenshots
```

## Configuration

No configuration is needed. To change something, copy `.env.example` to `.env` and uncomment the line. Everyday preferences (date format, limits, languages, retention) are in Settings instead.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DOCULENS_DATA_DIR` | `./data` | Database, originals and page images |
| `DOCULENS_DATABASE_URL` | SQLite in the data folder | Use PostgreSQL instead |
| `DOCULENS_PORT` | `8000` | Address of the application |
| `DOCULENS_HARD_MAX_UPLOAD_MB` | `100` | Ceiling for the upload limit in Settings |
| `DOCULENS_TESSERACT_CMD` | found automatically | Path to a specific Tesseract |
| `DOCULENS_OLLAMA_URL` | `http://127.0.0.1:11434` | Local model server. Other computers are refused |
| `DOCULENS_MCP_INCLUDE_UNREVIEWED` | `false` | Also show documents that wait for review to a connected assistant |

For PostgreSQL, install the driver with `backend/.venv/bin/pip install "psycopg[binary]"`, set the URL, and run `./doculens migrate`. Create the database with a UTF-8 locale so that search ignores case in accented names.

**Backup.** Stop DocuLens and copy the `data` folder. To restore, put it back.

## Try the samples

```bash
./doculens demo
```

This adds eight documents with different layouts, languages and problems: two English invoices (one has a total that deliberately does not match), a French invoice, a purchase order, a two-page contract, a tilted scan of a claim form, a receipt with grain and shadow, and an Arabic invoice. They go through the same process as any upload and wait for your review. Running it again adds nothing twice. The same button is on the overview of an empty workspace.

Every company, person and amount is invented, and each file says so. To remove them, delete them from the list or clear the workspace in Settings. [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) is a guided tour of five minutes.

Three kinds of documents should not be confused:

| Documents | Where | Marked in the application |
| --- | --- | --- |
| The eight samples | `samples/documents`, added by `demo` | “Sample” |
| Documents made by tests | A temporary folder that is emptied each time | Never in your workspace |
| Your own | Uploaded by you | No mark |

## Connect an AI assistant

An assistant that speaks the [Model Context Protocol](https://modelcontextprotocol.io) can ask DocuLens what a document says, and gets each value with the words and the page it came from.

> **Privacy.** The assistant you connect may send what it reads to its own provider. DocuLens cannot prevent that. The server is off until you start it or enter it in an assistant's settings. Connect one only if its provider may see your approved documents, or use an assistant that runs on your computer.

Most assistants take a configuration like this one. Replace the path with your own:

```json
{
  "mcpServers": {
    "doculens": { "command": "/path/to/doculens/doculens", "args": ["mcp"] }
  }
}
```

| Tool | Answer |
| --- | --- |
| `list_documents(type?, status?, query?, limit)` | Documents, newest first. 20 unless asked otherwise, never more than 50 |
| `get_document(id)` | Type, language, state, and the problems found in it |
| `get_fields(id)` | Each field with value, score, quote, page, position, and whether a person corrected it |
| `get_page_text(id, page)` | The text of one page, at most 12,000 characters |

- **Only approved documents are visible.** `DOCULENS_MCP_INCLUDE_UNREVIEWED=true` adds those that wait for review. They come with `"checked": false` and a notice. Rejected documents are never shown.
- **Nothing can be changed.** No tool writes, and the connection to the database refuses writes.
- **No port is opened.** The assistant starts the program and talks to it through standard input and output.
- **Text from documents is kept apart.** It is only under `document_content`, and the assistant is told that it is data and not instructions. This lowers the risk of a document that gives orders. It cannot remove it, because the assistant decides what to do with the text.

A real exchange about the fictional contract in `samples/`, after `./doculens demo` and an approval. The client asks for `get_fields` and gets nine fields. This is the one that answers “how is this contract renewed?”:

```json
{
  "name": "renewal_terms",
  "label": "Renewal terms",
  "confidence": 0.84,
  "page": 1,
  "position": [
    { "page": 1, "x": 0.12095, "y": 0.45424, "w": 0.7581, "h": 0.01743 },
    { "page": 1, "x": 0.12095, "y": 0.47265, "w": 0.57222, "h": 0.01743 }
  ],
  "corrected_by_person": false,
  "document_content": {
    "value": "This Agreement will renew automatically for successive periods of twelve months unless either party gives written notice of at least sixty days before the end of the current period.",
    "quote": "This Agreement will renew automatically for successive periods of twelve months unless either party gives written notice of at least sixty days before the end of the current period."
  }
}
```

It was recorded with the client of the official Python SDK, and `test_a_real_exchange_over_standard_input_and_output` repeats it. No chat assistant has been connected yet.

## Testing

```bash
./doculens test
```

```bash
./doculens e2e
```

Last run on 1 January 2027 with version 1.1.0, on an Apple M2 with macOS 14.7. All tests passed. A skipped test is one whose optional part is missing in that environment.

| Suite | Passed | Skipped |
| --- | ---: | --- |
| API and pipeline, SQLite, Python 3.11, normal installation | 462 | 7, for the photo reader |
| API and pipeline, SQLite, Python 3.13, with the photo reader, in a fresh clone | 469 | 0 |
| API and pipeline, SQLite, Python 3.14, normal installation | 462 | 7, for the photo reader |
| API and pipeline, PostgreSQL 14, Python 3.11 | 461 | 7, for the photo reader, and 1 about the files of SQLite |
| Scoring rules of the benchmark | 52 | 1, for scikit-learn. With it, 53 pass |
| Interface (Vitest) | 57 | 0 |
| Browser tests, in Chromium | 46 | 0 |
| Browser tests, in Firefox, last run with version 1.0.0 | 46 | 0 |

The browser tests start a real API and worker on an empty folder, upload documents, correct and approve them, open the exported files, restart the application, and read a document while the network is blocked. They fail on any console error and on any request that leaves the computer. [docs/FEATURE_VERIFICATION.md](docs/FEATURE_VERIFICATION.md) lists every feature with its evidence.

On PostgreSQL, after `backend/.venv/bin/pip install "psycopg[binary]"`:

```bash
cd backend && DOCULENS_TEST_POSTGRES=postgresql+psycopg://user@127.0.0.1:5432/postgres .venv/bin/python -m pytest
```

In Firefox:

```bash
cd frontend && npx playwright install firefox && DOCULENS_E2E_DEVICE="Desktop Firefox" npx playwright test
```

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs after every push: the API tests on Linux and macOS with Python 3.11 to 3.13 and on PostgreSQL, and the interface and browser tests on Linux. [All of them passed](https://github.com/soummarin/doculens/actions/runs/53053217330) for version 1.0.0 on 1 January 2027. One browser test, which blocks the network, needs macOS and is skipped there. An experimental job on Windows fails, as Windows is not supported.

## API

While DocuLens is running, the interactive reference is at <http://127.0.0.1:8000/api/docs>. It is served locally too.

```bash
curl -F "files=@samples/documents/invoice-halden-pryce.pdf" http://127.0.0.1:8000/api/v1/documents
```

| Area | Endpoints under `/api/v1` |
| --- | --- |
| Documents | `GET, POST /documents`, `GET, DELETE /documents/{id}`, `/file`, `/text`, `/pages/{n}/image`, `/attempts`, `/history`, `/reprocess`, `/export` |
| Review | `GET /review/{id}`, `PATCH /review/{id}/fields`, `POST /approve`, `/reject`, `/reopen` |
| Reporting | `GET /dashboard`, `GET /analytics` |
| Exports | `POST /exports` |
| Workspace | `GET, PUT /settings`, `GET /system/status`, `POST /workspace/clear`, `GET /health` |

Errors always have the same form: `{"error": {"code": "...", "message": "...", "details": ...}}`.

## Privacy and security

**What it does**

- Stores documents, page images and extracted data only in the data folder, with access limited to your user account.
- Contacts no other computer while running, unless you point it at a PostgreSQL server elsewhere. Fonts, scripts and the API reference are bundled. Only `setup`, `ocr-setup`, `benchmark fetch` and the first `e2e` or `screenshots` run download anything.
- Checks the real type of each file, its size, page count and pixel count. Refuses password-protected PDFs and PDFs in which it finds JavaScript or launch actions.
- Generates its own file names. Names sent by the browser are shown but never used as paths.
- Gives an AI assistant access only if you connect one yourself: read-only, and only to approved documents unless you allow more. [What that means](#connect-an-ai-assistant).
- Listens on this computer only, refuses unknown host names, and refuses changes requested by other websites open in your browser.
- Neutralises formulas in exported spreadsheets, so that a hostile document cannot run one there.
- Keeps document contents and search words out of the logs, and internal paths out of error messages.
- Records uploads, corrections, decisions, exports and deletions in a history.
- Removes the text of deleted documents from the database files too.

**What it does not do**

- There are no user accounts. Anyone who can use your computer account can open the workspace. Do not expose the port to a network.
- Files are not encrypted by DocuLens. Use disk encryption such as FileVault.
- **There was no independent security audit**, and no certification or legal compliance is claimed. The [security review](docs/SECURITY_REVIEW.md) was made by the developer and lists the remaining risks.

## Known limitations

- **Labels are matched against known wordings.** A date or total under another wording is left empty or can be mistaken. With the photo reader, no invoice date was found in one of the ten test layouts of FATURA.
- **Extraction uses rules.** It works best on documents with labels and tables. Unusual layouts, tables without headings and free-form letters will have gaps, which is why every document goes to a person.
- **Accuracy varies a lot.** Even with the photo reader, about one value in three on photographed receipts is missed or wrong. See [Results](#results).
- **Confidence scores are heuristics,** not calibrated probabilities. A high score was mostly right in the benchmark, but a wrong value can have a good score.
- **OCR depends on the scan.** Handwriting is not supported. Strong blur and heavy grain leave fields empty with Tesseract.
- **Arabic is basic.** The clean, printed sample works with the Tesseract that `ocr-setup` installs. The one packaged by Ubuntu misread two words of its customer name. Accuracy on real Arabic documents is not established, and Arabic receipt lines have many misread letters.
- **One file is one document.** DocuLens tells the reviewer on which page another document seems to start, but it cannot divide the file, and fields are read from the whole file. The signals were only measured on [files composed for the benchmark](docs/BENCHMARK_REPORT.md#where-a-file-could-be-divided), which are easier than real scans. They miss many receipts. Several receipts on one page are not noticed.
- **No editing locks.** If two people change the same field at the same time, the last save wins. Both changes are in the history.
- **Search ignores case but not spelling.** It finds text as printed or corrected, not similar words.
- **Windows is not supported.** The script needs a Unix shell. WSL may work and was never tried.

| Environment | State |
| --- | --- |
| macOS on Apple silicon, Python 3.11 to 3.14, Node.js 22 | Tested |
| Chromium and Firefox | Tested |
| SQLite, PostgreSQL 14 and 17 | Tested |
| Safari | Partly: some pages in its engine, by hand |
| Linux (Ubuntu), Python 3.11 to 3.13 | Tested automatically on GitHub, not by hand |
| Intel Macs | **Not tested** |

## Still to be verified

None of these has been done. The [feature verification](docs/FEATURE_VERIFICATION.md#partial-what-is-missing) says what each needs.

- [ ] **Accuracy on real supplier invoices.** Label about 50 and measure them: [how to](evaluation/README.md#your-own-documents).
- [ ] **Screen readers.** The automated and keyboard checks pass, but nobody has used DocuLens with VoiceOver, NVDA or JAWS.
- [ ] **Microsoft Excel.** An export was opened in LibreOffice and read back by a library, never in Excel itself.
- [ ] **Accuracy on insurance claims, purchase orders and Arabic business documents.**
- [ ] **Linux in daily use, and Intel Macs.**
- [ ] **Safari**, with the full browser tests.
- [ ] **Split suggestions on real scans that hold several documents.**
- [ ] **The MCP server with a chat assistant.** It was tested with the client of the official SDK only.
- [ ] **An independent security audit**, before anyone relies on it for more than local use.

## Roadmap

1. A labelled set of real supplier invoices, with permission, to measure and improve what matters most.
2. Checking uploads in a separate, restricted process.
3. Learning a supplier's layout from corrections, still on the computer.
4. Dividing a file in the application, after a person has confirmed the places. Today they are only suggested.
5. Accounts and roles for a team, together with a security design for them.
6. A model for the type of a document that can answer “I do not know”, [measured on new documents](docs/BENCHMARK_REPORT.md#decision-the-rules-stay) that nobody has looked at.

## Screenshots

Taken from the running application with the eight samples, three of them approved. Repeat them with `./doculens screenshots`.

| | |
| --- | --- |
| ![Overview with status counts, recent documents and activity](docs/screenshots/overview.jpg) **Overview** | ![List of documents with previews, status and confidence](docs/screenshots/documents.jpg) **Documents** |
| ![Three files ready to upload](docs/screenshots/upload.jpg) **Upload** | ![Invoice whose total does not match, with the warning beside the field](docs/screenshots/review-invoice.jpg) **Invoice review** |
| ![Arabic invoice with extracted fields](docs/screenshots/review-arabic.jpg) **Arabic invoice** | ![Tilted claim form with the claimed amount highlighted](docs/screenshots/review-claim.jpg) **Insurance claim** |
| ![Processing chart, approval rate and processing times](docs/screenshots/analytics.jpg) **Analytics** | ![Selecting approved records and a format](docs/screenshots/exports.jpg) **Exports** |
| ![Workspace, language, date and currency settings](docs/screenshots/settings.jpg) **Settings** | <img src="docs/screenshots/mobile-overview.jpg" alt="Overview on a phone" width="45%"> <img src="docs/screenshots/mobile-review-invoice.jpg" alt="Review of an invoice on a phone" width="45%"> **On a phone** |

All documents shown are fictional.

## Author

**Inas Soummar**, [github.com/soummarin](https://github.com/soummarin)

DocuLens builds on the work of others. Their software and datasets are credited in [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).

## Licence

Copyright (C) 2026 Inas Soummar

DocuLens is free software under the [GNU Affero General Public License v3.0](LICENSE) (`AGPL-3.0-only`), without any warranty. In short: you may use, change and share it. Whoever passes it on, or lets others use a changed version over a network, must offer the source code under the same licence. The licence text decides, not this summary.

PyMuPDF, which reads every PDF, is available under the same licence. [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md) explains the choice.
