# Benchmark

Measures DocuLens on labelled documents it was not built with. The results are in [docs/BENCHMARK_REPORT.md](../docs/BENCHMARK_REPORT.md).

```bash
./doculens benchmark fetch                      # download the documents and check them (about 320 MB)
./doculens benchmark run --split test --name mine
./doculens benchmark run --split test --ocr photos --name mine-photos   # with the optional photo reader
./doculens benchmark run fatura --split dev --errors
```

It runs the same `Pipeline` class as the application. Only the steps that write to the database are replaced.

## Documents

| Name | What it is | Development / test | Labels | Licence |
|---|---|---:|---|---|
| `cuad` | US contracts filed with the SEC, digital PDF | 40 / 80 | Title, parties, dates, renewal, marked by lawyers and students | CC BY 4.0 |
| `cord` | Photos of Indonesian receipts, shop names blanked by the publisher | 40 / 100 | Amounts, items, every line of text with its place | CC BY 4.0 |
| `coru` | Photos and screenshots of Egyptian receipts, Arabic and English | 40 / 100 | Shop, date, amounts, payment | CC BY 4.0 |
| `coru-lines` | Single lines cut out of the same kind of receipt | 150 / 400 | Text of the line | CC BY 4.0 |
| `fatura` | Generated invoices in 50 layouts, about 72 dpi | 40 / 80 | Names, dates, amounts, places | CC BY 4.0 |
| `digital` | Real invoices from the tests of invoice2data, and Factur-X examples | 7 / 4 | From test expectations and embedded XML | MIT, Apache-2.0 (repositories) |
| `northwind` | Generated purchase orders, one layout | 10 / 0 | Number, date, customer, total | Apache-2.0 |
| `xfund-fr` | Scanned French forms | 15 / 35 | Every line of text with its place | CC BY-NC-SA 4.0 |
| `samples` | DocuLens's own eight fictional documents | 8 / 0 | Written by hand, see [examples](examples) | This repository |

Five kinds are kept apart everywhere and never averaged: real photos, real scans, real digital files, published generated documents, and DocuLens's own generated documents.

`xfund-fr` may not be used commercially. Leave it out with `--skip xfund-fr` if that applies to you.

### What is in the repository, and what is not

The documents themselves are not in the repository. [manifests](manifests) list every file with its original address, SHA-256 checksum, size and split. `fetch` takes them straight from the publishers (Zenodo, Hugging Face, GitHub) and reports any file whose checksum has changed. Out of large archives it reads only the parts it needs.

[results](results) holds the figures and one line for each compared field. Values printed on the invoices in `digital` are withheld there, because those invoices belong to real companies.

### Datasets that were looked at and not used

| Dataset | Why not |
|---|---|
| SROIE (receipts) | The official download needs an account. Copies elsewhere do not state permission. |
| FUNSD (forms) | Requires accepting terms for non-commercial research in person. |
| DocILE (invoices) | Needs a personal access token. |
| Insurance claim forms found on the web | No licence, and possibly personal data. |

So insurance claims and real purchase orders are not measured, and real invoices hardly.

## Development and test

`dev` documents may be opened, and rules may be changed because of them. `test` documents are only scored: `--errors` is refused for them. The split was fixed in the manifests before any rule was changed, by a hash of the file name. FATURA is divided by layout, because two invoices in one layout are nearly the same document.

What was known about test documents while rules were being improved: nothing but their number, with one exception. The first figures of the photo reader on FATURA were so low that they led to the search for a [fault in the label rules](../docs/BENCHMARK_REPORT.md#a-fault-this-benchmark-found). The fault was found and corrected with development documents and invented PDFs.

**The test half is used up for further improvements.** Its figures and examples of its mistakes are published now. Whoever changes a rule because of them needs new test documents to show that it helped.

**One set changed sides.** The ten Northwind purchase orders were test documents. In the first sealed run, kept in [results/test-tesseract-first.json](results/test-tesseract-first.json), none was recognised, because the heading is in the plural. That was fixed after looking at them, so they are development documents now. The run was then repeated with the corrected code: all 799 other documents and lines gave exactly the same values as before.

## Label format

[truth.schema.json](truth.schema.json) describes it and [examples](examples) shows eight filled in by hand. For each field: the normalised value, the text as printed, equally right alternatives, page, passage and boxes. `null` says that the document does not have the field, which is how invented values are caught. A field that is not listed is not scored.

Labels were not corrected, even where they are clearly wrong. Where a publisher's format needed interpretation, the code in [sources](sources) says so. Examples: Egyptian dates are read day first, and the credit note among the Factur-X files prints negative amounts while its XML holds positive ones, so both are accepted.

## Comparing with a local model

```bash
./doculens benchmark model gemma3:1b --skip 10 --per-source 20 --sources cuad cord coru fatura
```

Ollama must be running and must already have the model. `--split dev` shows how a model behaves without touching the test documents, and does not replace the published figures.

`code` in the result files is a fingerprint of the code that reads documents. The published figures of both readers and the robustness figures were measured with `cc1b9195bab1`. That version corrects a fault in the label rules, described in the [report](../docs/BENCHMARK_REPORT.md#a-fault-this-benchmark-found). It changed 2 of 2,323 compared values with Tesseract and 72 of 2,346 with the photo reader. Figures from earlier versions are kept for comparison: `test-before`, `test-tesseract-first` and `test-photos-old-labels`. The comparison with a local model and the time and memory figures were not repeated. They come from `3b168130c966` and `3ce948f25eee`.

## Comparing ways to choose the type

```bash
backend/.venv/bin/pip install -r evaluation/requirements-classify.txt
./doculens benchmark classify                # development documents, in five parts
./doculens benchmark classify --split test   # trained on development documents
```

[classify.py](classify.py) compares the rules with a trained model and with both together. DocuLens itself does not use scikit-learn. The [report](../docs/BENCHMARK_REPORT.md#why-rules-and-not-a-model) has the figures and the decision. The test documents were scored for it once, on 1 January 2027, and had been seen before.

## Finding where documents begin in one file

```bash
./doculens benchmark split
```

[split.py](split.py) joins development documents into composed files and counts how many of their beginnings are found. Composed files are easier than real scans. The [report](../docs/BENCHMARK_REPORT.md#where-a-file-could-be-divided) compares this with never splitting and with splitting at every page.

## Scoring

[normalise.py](normalise.py) decides when two values are the same and [score.py](score.py) counts. Neither uses DocuLens's own parsers. A parser that misreads a number would otherwise misread the label in the same way and call it right. [tests](tests) check both.

## Your own documents

This is the only way to learn how DocuLens does on *your* documents.

1. Make a folder `evaluation/data/mine` and put the files in it. Everything under `evaluation/data` is ignored by Git.
2. Write `evaluation/data/mine/truth.jsonl` with one JSON object per line in the format above. Use `"source": "mine"` and `"file": "mine/scan-01.pdf"`.
3. Run `./doculens benchmark run mine --split all --name mine`.

Label at least 50 documents of a type before trusting a percentage. With 20, a measured 90% can be anything from 70% to 97%.

## Limits

They are listed at the end of the [report](../docs/BENCHMARK_REPORT.md#what-these-figures-do-not-show).
