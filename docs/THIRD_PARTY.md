# Third-party software and data

DocuLens is built from the packages below. They are installed by `./doculens setup` and `./doculens ocr-setup` and are not copied into this repository, with one exception: [Swagger UI](https://github.com/swagger-api/swagger-ui) (Apache-2.0) is included in `backend/app/static/api-docs`, with its licence, so that the API reference opens without contacting another server.

## The licence of DocuLens is not decided yet

This repository has **no licence file**. Until its owner adds one, the code may be read, but nobody else has permission to copy, change or distribute it. On GitHub, other users can view and fork a public repository under GitHub's own terms, and nothing more.

This page is a summary by a developer, not legal advice.

### Why PyMuPDF matters

[PyMuPDF](https://github.com/pymupdf/PyMuPDF) is offered under the **GNU AGPL 3.0 or a commercial licence from Artifex**. The installed version, 2.3, states both and brings the AGPL text with it. DocuLens cannot work without it:

| Where | What PyMuPDF does there |
| --- | --- |
| `backend/app/services/pdf_extraction/reader.py` | Opens every PDF, takes words with their positions, draws page pictures |
| `backend/app/services/ingestion/validation.py` | Opens an uploaded PDF to check it: damage, password, pages, scripts |
| `samples/generate.py`, `backend/tests`, `evaluation` | Makes sample and test documents, reads benchmark files |

PyMuPDF is imported as a library, unchanged. It is not copied into this repository: `./doculens setup` installs it from PyPI.

### What the AGPL asks

| Situation | Obligation |
| --- | --- |
| Using DocuLens yourself, changed or not | None |
| Giving someone a copy that contains PyMuPDF, such as an installer or a container image | The whole program must be under the AGPL, with its complete source code |
| Letting others use a **changed** version over a network | These users must be offered the complete source of that version (section 13) |
| Publishing only this source code, without PyMuPDF inside | Less clear. The cautious reading, and that of the Free Software Foundation, is that a program built on a library forms one work with it, so its licence must at least be compatible with the AGPL |

DocuLens listens only on the user's own computer, so the third case does not arise in normal use. It would as soon as somebody hosts a changed version.

### The options

| Option | Possible? | What it means |
| --- | --- | --- |
| **AGPL 3.0** | Yes. **Recommended** if the project should be open source | One clear licence for the code and for the running program. Anyone may use, change and even sell it, but must pass on the source under the same licence, also when offering a changed version over a network. Some companies avoid AGPL code |
| MIT or Apache 2.0 for DocuLens's own code | Yes, with a clear notice | These licences are compatible with the AGPL. But whoever distributes the working application must still follow the AGPL because of PyMuPDF, which a visitor who only sees “MIT” will not expect |
| Closed or proprietary | Only with a commercial licence from Artifex | Costs money. The terms come from Artifex |
| Another PDF library first, then any licence | Yes, but it is real work | The two modules above would be rewritten for a permissively licensed library such as pypdfium2, and every accuracy figure would have to be measured again. Nothing of this has been tried |
| No licence | Yes, the present state | Visitors can read the code. Nobody can reuse it |

The other packages below do not stand in the way of the AGPL: their licences are permissive, or (MPL 2.0, LGPL) compatible with it.

### What only the owner can decide

1. **Do you hold all rights?** If the project was made for a school, an employer or with others, they may have a say. A licence is only valid from the holder of the rights.
2. **Which option?** A licence cannot be taken back for copies that people already have. The owner can still offer their own code under other terms as well, but not PyMuPDF.
3. **With the AGPL: “version 3 only” or “version 3 or later”?**
4. **Which name and year** belong in the copyright notice?

To carry it out for the AGPL: save the [official text](https://www.gnu.org/licenses/agpl-3.0.txt) unchanged as `LICENSE`, add the copyright notice to the README, and replace this section.

## Installed by `setup`

| Package | Licence |
| --- | --- |
| PyMuPDF | AGPL-3.0 or commercial |
| FastAPI, SQLAlchemy, Alembic, Pydantic, Pydantic Settings, openpyxl | MIT |
| Uvicorn, HTTPX, ReportLab | BSD |
| NumPy | BSD-3-Clause, with parts under 0BSD, MIT, Zlib and CC0 |
| Pillow | MIT-CMU |
| pytesseract, python-multipart | Apache-2.0 |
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
