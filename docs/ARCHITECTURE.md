# Architecture

DocuLens is a web API, a supervised worker, one web interface and one database, all on the same computer.

```mermaid
flowchart LR
  UI["Interface<br/>React, in the browser"] <-->|"HTTP on 127.0.0.1"| API["API process<br/>uvicorn, FastAPI"]
  API <--> DB[("Database<br/>documents and job queue")]
  API <--> FS[["data/files<br/>data/derived"]]
  SUP["Supervisor process<br/>workers/supervisor.py"] -->|"starts, watches, replaces"| W["Reading process<br/>workers/runner.py"]
  W <--> DB
  W --> FS
  W --> T["tesseract<br/>one process per reading"]
  W -.-> P["Photo reader<br/>optional, in the same process"]
  W -.->|"127.0.0.1:11434"| O["Ollama<br/>optional"]
  A["AI assistant<br/>optional, started by the user"] -.->|"standard input and output"| M["MCP server<br/>mcp_server"]
  M -.->|"only reads"| DB
```

The browser never talks to the worker. The API and the worker share nothing but the database and the data folder. The MCP server is a separate program that runs only while an assistant uses it.

## From upload to export

| Step | Where | What happens |
| --- | --- | --- |
| Receive | `services/ingestion` | The file is streamed to disk while it is hashed and counted, then checked by content, size, pages and pixels. It gets a generated name. A job is added to the queue and the request returns. |
| Claim | `workers`, `repositories/jobs.py` | A worker takes the oldest job with a guarded update, so two workers can never take the same one. |
| Read | `services/pdf_extraction`, `services/ocr` | Each page gives words with positions, from the PDF itself or from OCR after the page is prepared. |
| Arrange | `services/layout.py` | Words become lines, segments and blocks. Arabic is put in reading order. This one model feeds everything after it. |
| Classify | `services/classification` | Weighted cues choose a type. The cues are stored. |
| Suggest | `services/splitting.py` | Notes the pages where another document seems to start, as a warning for the reviewer. Nothing is divided. |
| Extract | `services/extraction` | One module per document type, built on shared finders for labels, tables, dates and amounts. |
| Assist | `services/local_llm` | Optional. Fills gaps, only with values that exist in the document. |
| Validate | `services/validation` | Required fields, formats, arithmetic and date order. The same rules run on corrections. |
| Review | `services/review.py` | Corrections, approval, rejection and reopening, each recorded. |
| Export | `services/export` | CSV, JSON and XLSX from approved records. |

## Data

```mermaid
erDiagram
  documents ||--o{ document_pages : has
  documents ||--o{ processing_jobs : "is read by"
  processing_jobs ||--o| extraction_results : produces
  documents ||--o{ extraction_results : has
  extraction_results ||--o{ extracted_fields : contains
  documents ||--o{ reviews : "is decided in"
  documents |o--o{ audit_logs : "is recorded in"
  documents {
    string id
    string original_filename
    string stored_filename
    string processing_status
    string document_type
  }
  processing_jobs {
    int attempt_number
    string status
    string stage
    string worker_id
  }
  extraction_results {
    json classification
    float overall_confidence
    text raw_extracted_text
  }
  extracted_fields {
    string field_name
    json original_value
    json field_value
    float confidence
    json boxes
    bool is_corrected
  }
```

Two more tables stand alone: `workspace_preferences` and `worker_heartbeats`.

A document moves through `uploaded`, `queued`, `processing`, and then `needs_review` or `failed`. A person moves it to `approved` or `rejected`, and can reopen it.

## Reading a scan

`services/ocr/engine.py` prepares each picture before Tesseract sees it. Every step was kept only because it helped on development documents or on the grid of controlled damage in the [benchmark report](BENCHMARK_REPORT.md).

1. **Contrast** is stretched, and uneven light is evened out.
2. **Grain** is measured and smoothed only as much as needed. Clean pages lose detail when they are smoothed.
3. **Direction and script** come from Tesseract's own detection. A sideways page is turned.
4. **Tilt** up to 10° is measured in steps of 1°, 0.5° and 0.1°, and removed.
5. **Language packs** follow the script on the page, because mixing Arabic and Latin models makes both worse. If the reading is very uncertain, it is repeated with all packs.
6. **Skipped lines** are looked for: ink that no word covers and that is shaped like a line. They are read again one by one, and kept only when the reading is certain enough.

The reviewer sees the straightened page, so highlights fit it exactly. The original file is kept unchanged and can be downloaded. A missing language pack is reported on the document. Arabic is never read silently with an English model.

**The photo reader** (`services/ocr/photo.py`) is an optional second engine: PaddleOCR's models, run by RapidOCR on the processor. It is much better on photographed receipts and uses more memory. When it was first measured on generated invoices it brought out a fault in the label rules, which is fixed: see the [benchmark report](BENCHMARK_REPORT.md#a-fault-this-benchmark-found). Once installed, it reads every scan and photo, unless `DOCULENS_PHOTO_OCR=off` is set. Pages with much Arabic are read by both engines, and the reading that is sure of more text is kept. Without it, or when it finds nothing, Tesseract does the work. Its model files are checked against known checksums and never downloaded while DocuLens runs.

## Workers and recovery

| Event | What happens |
| --- | --- |
| Two workers want the same job | A guarded update lets one of them have it. A unique index allows one active job per document |
| The reading process crashes | The supervisor starts a new one. The job becomes a new, numbered attempt |
| It makes no progress for ten minutes | The supervisor ends it and starts a new one. The limit is longer than the time limits for OCR and the local model |
| The same document crashes it again and again | After two recoveries the document is marked as failed, and the queue goes on |
| It cannot start at all | The supervisor gives up after three tries and reports it |
| The supervisor or the terminal disappears | The reading process notices and stops |
| DocuLens is stopped and started again | Waiting jobs are still in the database |
| A worker comes back after losing its job | It cannot write its result |

Times: a heartbeat every 5 seconds, and a job counts as abandoned after 45 seconds without one, or at once when its process is known to be gone. Tests are in `test_worker.py` and `test_reliability.py`.

## Decisions

**A queue in the database, not a message broker.** One table gives a queue that survives restarts, with nothing else to install. A unique index allows only one active job per document. Workers send heartbeats, and a job whose worker has died is replaced by a new, numbered attempt. After repeated crashes the document is marked as failed instead of trying forever. A broker would add a program to install and to back up, for a load that one table carries easily: 60 uploads from 8 clients at once were accepted in at most 55 ms each.

**A separate worker process.** OCR can take seconds and use a whole core. Keeping it out of the API keeps the interface responsive, and a file that crashes the reader cannot take the interface down. One limit remains: uploads are checked, and page pictures drawn, inside the API.

**Rules before models.** For labelled business documents, rules are fast, repeatable and explainable, and they run on any laptop. On an M2 laptop a digital invoice takes about 0.03 seconds, a contract of 106 pages 1.6 seconds and a scan 1 to 3 seconds. The cost is coverage: unusual layouts leave gaps, which the review step exists to catch. For the type of a document this was [measured against a trained model](BENCHMARK_REPORT.md#why-rules-and-not-a-model): the model files more receipts correctly, but never says that it does not know.

**Evidence is part of the value.** Every field stores the words it came from and their boxes, as fractions of the page. That is what allows the viewer to highlight them at any zoom, and it is also a discipline: a value that cannot be pointed to is not stored.

**A score is a sum of reasons.** `services/extraction/confidence.py` holds the whole scoring model in one file. The reasons are stored with the field and always add up to the number shown.

**A model may suggest, never decide.** Answers must match a schema. For each value the model must quote words that are in the document and contain the value, or the value is dropped. What remains is capped at 65%, named as a model suggestion, and shown with the document's own words. Only addresses on the same computer are accepted, and Ollama's cloud models are hidden.

**An assistant reads, and only what was approved.** `mcp_server/` offers four questions over the Model Context Protocol. It uses the same queries as the API (`repositories/documents.py`, `build_workspace`), so a value and its evidence cannot differ between the two. It runs over standard input and output, because a network port would need accounts first. Its database connection is read-only, so a mistake in a tool cannot change anything. Answers keep text from documents under one key, `document_content`, apart from what DocuLens says itself.

**Deleted means deleted.** SQLite keeps old text in its journal and in free pages. DocuLens empties the first after each deletion and has the second overwritten.

**Measured, not assumed.** `evaluation/` runs the real pipeline on labelled public documents. Rules are changed only because of development documents. Results carry a fingerprint of the code that produced them.

**Types flow in one direction.** The interface's types are generated from the API schema, so a change in the API that the interface does not follow is a compile error. Validation and business rules exist only in the API.

**SQLite first.** It needs no installation. The same migrations and the same tests also run on PostgreSQL.

## The interface

The visual idea is a reading desk. Sans-serif type is DocuLens speaking. A serif is the document speaking, used only for quoted text. A highlighter mark ties the two together, in the field list and on the page. Terracotta marks what needs a person, and green marks what is settled. Rules and alignment organise the pages, not boxes.

Colours, type and spacing are tokens in `frontend/src/styles/index.css`. Shared parts are in `components/ui`. Filters live in the address, so a filtered list can be bookmarked. Pages poll only while a document is being read.

## Backup

Stop DocuLens and copy the data folder (`data/` by default). It holds the database and the original files, and nothing else is needed. To restore, put the folder back and start DocuLens. A copy made while it is running can be incomplete. With PostgreSQL, use `pg_dump` for the database and copy `data/files` as well.

## Adding a document type

1. Add the type to `models/enums.py` with a migration for the check constraint.
2. Describe its fields in `services/extraction/schema.py`. The review form, validation and exports follow from this.
3. Add cues to `services/classification/rules.py`.
4. Write an extractor next to the others, using the shared finders.
5. Add a sample to `samples/generate.py` and a test.
6. If a labelled public set exists, add it to `evaluation/sources` and split it before writing any rule.
