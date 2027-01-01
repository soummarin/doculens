# Third-party software and data

DocuLens is built from the packages below. They are installed by `./doculens setup` and `./doculens ocr-setup` and are not copied into this repository, with one exception: [Swagger UI](https://github.com/swagger-api/swagger-ui) (Apache-2.0) is included in `backend/app/static/api-docs`, with its licence, so that the API reference opens without contacting another server.

## The licence of DocuLens

Copyright (C) 2026 Inas Soummar

DocuLens is free software under the **GNU Affero General Public License v3.0** (`AGPL-3.0-only`). The full text is in [LICENSE](../LICENSE). It comes without any warranty.

This page is a summary by a developer, not legal advice.

### What it means for you

| Situation | Obligation |
| --- | --- |
| Using DocuLens yourself, changed or not | None |
| Giving someone a copy, changed or not, also as an installer or a container image | Pass it on under the same licence, with its complete source code |
| Letting others use a **changed** version over a network | Offer these users the complete source of that version (section 13) |

Selling it is allowed under the same conditions. DocuLens listens only on the user's own computer, so the third case arises only when somebody hosts a changed version.

### What it does not cover

- The packages below, and Swagger UI in `backend/app/static/api-docs`. They keep their own licences.
- The labelled values from public datasets in `evaluation/results`. See [Benchmark documents](#benchmark-documents).

### Why this licence

[PyMuPDF](https://github.com/pymupdf/PyMuPDF) is offered under the **GNU AGPL 3.0 or a commercial licence from Artifex**, and DocuLens cannot work without it:

| Where | What PyMuPDF does there |
| --- | --- |
| `backend/app/services/pdf_extraction/reader.py` | Opens every PDF, takes words with their positions, draws page pictures |
| `backend/app/services/ingestion/validation.py` | Opens an uploaded PDF to check it: damage, password, pages, scripts |
| `samples/generate.py`, `backend/tests`, `evaluation` | Makes sample and test documents, reads benchmark files |

It is imported as a library, unchanged, and is not copied into this repository: `./doculens setup` installs it from PyPI. With the same licence for DocuLens, one set of terms holds for the code and for the running program. A permissive licence such as MIT would have been possible for DocuLens's own code, but whoever passes on the working application would still have to follow the AGPL, which a visitor who only sees “MIT” would not expect.

The other packages below do not stand in the way: their licences are permissive, or (MPL 2.0, LGPL) compatible with the AGPL.

## Installed by `setup`

| Package | Licence |
| --- | --- |
| PyMuPDF | AGPL-3.0 or commercial |
| FastAPI, SQLAlchemy, Alembic, Pydantic, Pydantic Settings, openpyxl | MIT |
| Uvicorn, HTTPX, ReportLab | BSD |
| NumPy | BSD-3-Clause, with parts under 0BSD, MIT, Zlib and CC0 |
| Pillow | MIT-CMU |
| pytesseract, python-multipart | Apache-2.0 |
| MCP Python SDK, for `./doculens mcp` | MIT |
| Packages required by the MCP SDK: HTTPX2, jsonschema, PyJWT, cryptography, OpenTelemetry API, sse-starlette and others | MIT, MIT-0, BSD-3-Clause or Apache-2.0 |
| ONNX Runtime, NetworkX, psutil, PyYAML, tabulate, protobuf, FlatBuffers. All required by PyMuPDF. DocuLens itself uses only ONNX Runtime, for the photo reader | MIT, BSD or Apache-2.0 |
| Other packages required by the ones above | MIT, BSD, Apache-2.0 or PSF-2.0. One, certifi, is under MPL-2.0 |
| React, React Router, TanStack Query, Recharts, clsx, Tailwind CSS | MIT |
| Lucide icons, D3 modules | ISC, one BSD-3-Clause |
| Instrument Sans, Newsreader, IBM Plex Sans Arabic | SIL Open Font License 1.1 |
| Tools for building and testing only, such as Vite, Playwright, axe-core, pytest and Ruff | Mostly MIT, Apache-2.0 or BSD. axe-core and Lightning CSS are under MPL-2.0 |

The Python side was read from the metadata of the installed packages, the interface from `package-lock.json`.

## Installed by `ocr-setup`

| Package | Licence |
| --- | --- |
| Tesseract and its language data | Apache-2.0 |
| RapidOCR and PaddleOCR models (only with `--photos`) | Apache-2.0 |
| OpenCV (only with `--photos`) | Apache-2.0 |
| python-bidi (only with `--photos`) | LGPL |
| Other packages required by RapidOCR (only with `--photos`) | MIT, BSD, Apache-2.0. One, tqdm, is under MPL-2.0 and MIT |

## Used only when you ask for it

[Ollama](https://ollama.com) (MIT) and its models are installed by you. Every model has its own terms. Gemma, used in one comparison, is under the Gemma Terms of Use.

[scikit-learn](https://scikit-learn.org) (BSD-3-Clause) is needed only for `./doculens benchmark classify`. You install it from `evaluation/requirements-classify.txt`. It brings SciPy, joblib and threadpoolctl (BSD-3-Clause) and narwhals (MIT). The SciPy package for macOS also contains runtime libraries of GCC, under the GPL with its runtime exception and the LGPL. All of these are compatible with the AGPL.

## Benchmark documents

None of these are in the repository. `./doculens benchmark fetch` downloads them from their publishers.

| Dataset | Licence | Credit |
| --- | --- | --- |
| [CUAD v1](https://zenodo.org/records/4595826) | CC BY 4.0 | Hendrycks, Burns, Chen, Ball. *CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review.* 2021 |
| [CORD v2](https://github.com/clovaai/cord) | CC BY 4.0 | Park et al. *CORD: A Consolidated Receipt Dataset for Post-OCR Parsing.* 2019 |
| [CORU / ReceiptSense](https://huggingface.co/datasets/abdoelsayed/CORU) | CC BY 4.0 | Abdallah et al. *CORU: Comprehensive Post-OCR Parsing and Receipt Understanding Dataset.* 2024 |
| [FATURA](https://zenodo.org/records/10371464) | CC BY 4.0 | Limam, Dhiaf, Kessentini. *FATURA: A Multi-Layout Invoice Image Dataset.* 2023 |
| [XFUND](https://github.com/doc-analysis/XFUND), French part | CC BY-NC-SA 4.0, not for commercial use | Xu et al. *XFUND: A Benchmark Dataset for Multilingual Visually Rich Form Understanding.* 2022 |
| [Northwind purchase orders](https://huggingface.co/datasets/AyoubChLin/northwind_PurchaseOrders) | Apache-2.0 | AyoubChLin |
| [invoice2data](https://github.com/invoice-x/invoice2data) test files | MIT for the repository. The invoices belong to their issuers | The invoice2data project |
| [Factur-X / ZUGFeRD corpus](https://github.com/ZUGFeRD/corpus) | Apache-2.0 | The ZUGFeRD project |

The CSV files in `evaluation/results` contain single labelled values from CUAD, CORD, CORU, FATURA and the Northwind orders, next to what DocuLens read. They stay under the licences and credits above. Values from the invoice2data and Factur-X files are withheld there, and nothing from XFUND is included.
