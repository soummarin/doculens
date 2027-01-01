# Feature verification

Checked on 31 December 2026, and for version 1.1.0 on 1 January 2027, on a MacBook Air M2 with 8 GB, macOS 14, Node.js 22.14 and Tesseract 5.5.6.

- **PASS**: implemented, and verified by actually running it.
- **PARTIAL**: works, but not fully verified or not complete. The last section says what is missing and what to do next.
- **NOT IMPLEMENTED**: not there.

## The runs behind this table

| | Command | Result |
| --- | --- | --- |
| **T** | `./doculens test` | Normal installation, Python 3.11: 462 API and pipeline tests passed and 7 skipped, because they need the photo reader. 57 interface tests passed. 53 benchmark tests passed, one of them only when scikit-learn is installed. Types, lint and format without findings |
| **R** | The API and pipeline tests of T, with the photo reader, Python 3.13, in a fresh clone | 469 passed, none skipped |
| **V** | The API and pipeline tests of T, Python 3.14 | 462 passed, 7 skipped for the photo reader |
| **E** | `./doculens e2e` | 46 browser tests passed in Chromium |
| **F** | `DOCULENS_E2E_DEVICE="Desktop Firefox" npx playwright test` | 46 browser tests passed in Firefox, with version 1.0.0. Not repeated since: no screen was changed |
| **P** | T against PostgreSQL 14.21, see the README | 461 passed, 8 skipped: 7 for the photo reader, 1 about the files of SQLite |
| **B** | `./doculens benchmark run --split test`, once with each reader | [Benchmark report](BENCHMARK_REPORT.md) |
| **C** | Setup in an empty copy, see [Delivery](#delivery) | All commands worked |
| **G** | The automatic checks on GitHub, for version 1.0.0 | [Passed](https://github.com/soummarin/doculens/actions/runs/53053217330) on macOS and Linux, after a first run that failed on Linux. Version 1.1.0 is checked when it is pushed. See [Compatibility](#compatibility) |

Tests named `test_…` are in `backend/tests`, those starting with a number in `frontend/e2e`, and `*.test.tsx` in `frontend/src`. Browser tests fail on any console error, any crash and any request to another host. The letter in brackets says which run contains the test.

## Product functionality

| Feature | Status | Test and result |
| --- | --- | --- |
| Upload PDF, PNG, JPG and TIFF, one or many, with progress | PASS | `test_every_supported_image_format_is_accepted` (T), `UploadPage.test.tsx` (T), four files at once in `06-full-journey` (E) |
| Refusal of wrong, damaged, protected or scripted files, with a reason | PASS | `test_bad_files_are_refused_and_leave_nothing_behind`, `test_password_protected_pdf_is_refused`, `test_pdf_with_scripts_is_refused` (T), `02-failures` (E) |
| Duplicates found, also when sent at the same moment | PASS | `test_duplicates_are_reported_and_can_be_forced`, `test_the_same_file_sent_twice_at_once_is_kept_once` (T) |
| Processing in the background | PASS | `test_upload_does_not_process_inside_the_request` (T), `06-full-journey` (E) |
| Document workspace: list, search, filters, sorting, preview, download, delete | PASS | `test_documents.py`, `DocumentsPage.test.tsx` (T), `03-workspace` (E). An amount typed as `$1,571.36` finds its invoice in `06-full-journey` (E) |
| Classification into five types or “other” | PASS | `test_classification.py` (T). Quality: see below |
| OCR for scans, in English, French and Arabic | PASS | `test_ocr.py` (T). Quality: see below |
| Extraction of fields, tables and clauses | PASS | `test_extraction.py`, `test_rules_from_benchmark.py` (T). They include labels in capitals and longer date labels, which used to be confused. Quality: see the next section |
| Evidence for every value, in both directions | PASS | `test_every_value_carries_evidence`, `test_evidence_box_covers_the_value` (T), `03-workspace`, `06-full-journey` (E) |
| Review side by side, with zoom and pages | PASS | `03-workspace`, `01-journey` (E) |
| Validation: totals, dates, required fields | PASS | `test_validation.py`, `test_a_subtotal_is_never_the_total` (T). The wrong total of a sample is explained in `01-journey` (E) |
| Corrections, kept with the original value | PASS | `test_review.py` (T), `01-journey`; still there after a restart in `06-full-journey` (E) |
| Approval, with a deliberate step when problems are open | PASS | `01-journey` (E) |
| Rejection with a reason, and reopening | PASS | `01-journey`, `06-full-journey` (E) |
| Complete history | PASS | `test_every_status_change_is_recorded` (T), `06-full-journey` (E) |
| Overview and analytics from real records, with date range | PASS | `test_figures_for_a_range`, `test_scans_are_timed_apart_from_digital_documents`, `test_empty_workspace_reports_zero_not_sample_numbers` (T) |
| Export to Excel, CSV and JSON, only selected and approved records | PASS | The files are opened and read in `test_exports.py` (T), `01-journey` and `06-full-journey` (E) |
| Exports opened in Microsoft Excel itself | PARTIAL | See [below](#partial-what-is-missing) |
| Read-only access for AI assistants (MCP): four tools, approved documents only | PASS | `test_mcp.py`: 13 tests, one of them a real exchange with the client of the official SDK (T). By hand: no network connection or open port while it ran, and it answered in a fresh clone |
| The same with a chat assistant | PARTIAL | See [below](#partial-what-is-missing) |
| Split suggestions: the reviewer is told where another document seems to start | PASS | `test_splitting.py` (T). By hand: the warning and its reasons are shown on the review page. Quality: see below |
| Dividing a file in the application | NOT IMPLEMENTED | Only suggested. The person divides the file outside DocuLens |
| Settings, retention, clearing the workspace, system status | PASS | `test_settings.py` (T), `03-workspace`, `05-clear` (E) |

## AI validation

| Feature | Status | Test and result |
| --- | --- | --- |
| Classification quality | PARTIAL | (B) Real contracts 97.5%, receipts photographed with a phone 57.0%, with the photo reader 86.5%. No unseen purchase orders or claims |
| Rules compared with a trained model | PASS | `./doculens benchmark classify`. The rules stay: [figures and reasons](BENCHMARK_REPORT.md#why-rules-and-not-a-model) |
| Split suggestions: quality | PARTIAL | `./doculens benchmark split`: F1 0.906 on 120 composed files, which are easier than real scans. For stacks of single receipts, splitting at every page is better |
| OCR quality | PARTIAL | (B) Words found: French forms 86%, English receipt lines 80%, Arabic receipt lines 50%. With the photo reader 93%, 94% and 67%. Pages scanned by an office scanner are only represented by the French forms |
| Extraction quality | PARTIAL | (B) Measured per field for contracts, generated invoices and receipts. Real supplier invoices, purchase orders and claims are not covered |
| Benchmark is repeatable | PASS | Fixed splits, checksums, 53 tests of the scoring (T). A second run of the unchanged reading code gave the same values |
| Evidence correctness | PASS | (B) The quoted words contain the value for at least 99% of values in every set, on the right page in all cases where it could be checked |
| Confidence is explained | PASS | (B) For every value checked, the stated reasons add up to the score. `test_score_is_the_sum_of_its_stated_reasons` (T) |
| Confidence as a probability | NOT IMPLEMENTED | On purpose. There are not enough labels, and the interface does not claim it |
| Local model: optional, on this computer only, checked against the document | PASS | `test_local_model.py`: 18 tests (T). A value counts only if the model quotes words of the document that contain it |
| Local model: benefit | PARTIAL | (B) `gemma3:1b` on 80 test documents: 5 values added to labelled fields, 1 right and 4 wrong, 5 types changed and none of them for the better. Not worth switching on with a model of this size. Larger models are untested |
| Languages: English | PASS | All types in samples and tests, and the benchmark |
| Languages: French | PARTIAL | Works on samples and tests. The benchmark has forms and very few invoices |
| Languages: Arabic | PARTIAL | Works on clean print: `test_every_field_of_the_arabic_sample_is_found` (T). Accuracy on real documents is not established |
| Optional photo reader (PaddleOCR models): works, checked and replaceable | PASS | `test_photo_reader.py` (R) |
| Optional photo reader: benefit | PARTIAL | (B) Much better on photographed receipts: F1 0.781 and 0.703 instead of 0.553 and 0.245. On generated invoices 0.903 instead of 0.875, but this figure is [less independent](BENCHMARK_REPORT.md#a-fault-this-benchmark-found), and no invoice date was found in one of ten layouts. No difference on digital PDFs |

## Engineering

| Feature | Status | Test and result |
| --- | --- | --- |
| Architecture as documented | PASS | [ARCHITECTURE.md](ARCHITECTURE.md) was checked against the code |
| Data kept after a restart | PASS | `test_persisted_after_restart` (T), `06-full-journey` (E) |
| Backup and restore | PASS | By hand: stopped, copied the folder, started from the copy. Eight documents with the same status, values and files |
| Queue: one job per document, retries, numbered attempts | PASS | `test_only_one_worker_gets_a_job`, `test_database_refuses_a_second_active_job`, `test_interrupted_job_restarts_as_a_new_attempt` (T) |
| Crashed or frozen worker is replaced | PASS | `test_a_file_that_kills_the_worker_does_not_hold_up_the_others`, `test_a_file_that_never_ends_is_given_up` (T). By hand: worker killed with 60 documents in the queue, all read once |
| Many uploads at the same time | PASS | By hand: 60 invoices from 8 clients, all accepted, slowest answer 55 ms |
| Errors are explained, not hidden | PASS | `test_unexpected_error_is_contained_and_not_leaked`, `test_a_full_disk_is_explained_and_leaves_nothing_behind` (T), a stopped server in `02-failures` (E) |
| SQLite and PostgreSQL | PASS | (T, R) and (P) |
| Migrations | PASS | `test_migrations_match_the_models_and_reverse` (T, P) |
| Security of a local, single-user tool | PASS | `test_security.py`, `test_ingestion.py` (T), 4,880 damaged files without a crash. [Security review](SECURITY_REVIEW.md) |
| Independent security audit | NOT IMPLEMENTED | None was done, and none is claimed |
| Accounts, roles, use over a network | NOT IMPLEMENTED | Out of scope on purpose. This needs its own security design |
| Performance | PASS | Measured with repeats: [time and memory](BENCHMARK_REPORT.md#time-and-memory) |

## User experience

| Feature | Status | Test and result |
| --- | --- | --- |
| Visual consistency | PASS | All nine main screens were looked at in real pictures. See the [README](../README.md#screenshots) |
| Desktop, tablet and phone | PASS | Looked at in 1440, 820 and 390 pixels. No sideways scrolling at 375 and 320 pixels in `04-accessibility` (E) |
| Accessibility rules | PASS | axe with WCAG 2.1 A and AA rules on eleven pages in `04-accessibility` (E, F) |
| Keyboard use | PASS | Review without a mouse, and dialogs that return the focus, in `04-accessibility` (E, F) |
| Screen reader use | PARTIAL | See [below](#partial-what-is-missing) |
| Chromium and Firefox | PASS | (E) and (F) |
| Safari | PARTIAL | See [below](#partial-what-is-missing) |

## Delivery

| Feature | Status | Test and result |
| --- | --- | --- |
| Clean setup | PASS | For version 1.1.0, in a fresh clone with Python 3.13: `setup` took 33 s, `ocr-setup --photos` 55 s and `demo` 26 s, with packages already in the download cache. Then `test` passed and `mcp` answered. For version 1.0.0 (C): The files that would be committed were copied to an empty folder. `setup` took 39 s, `ocr-setup` 65 s and `ocr-setup --photos` 17 s, with some packages already in the download cache. Then `demo`, `test` and `e2e` passed there, with Python 3.13. `setup`, `ocr-setup --photos`, `demo`, `start` and an export were repeated in a second empty copy for the review before publishing |
| Every `./doculens` command | PASS | (C) Help and correct exit status, also for wrong input |
| Demonstration | PASS | Every step of [DEMO_SCRIPT.md](DEMO_SCRIPT.md) runs in `07-demo-script` (E). `demo` was run twice and added nothing twice |
| Works without a network | PASS | `06-full-journey` reads a scan while macOS refuses all outside connections (E) |
| No API key, no paid service, no graphics card | PASS | None is read or used anywhere in the code. All runs above are without them |
| Documentation | PASS | Figures come from the runs above. The benchmark report is generated from result files |
| Repository hygiene | PASS | No documents, keys, personal paths or build results among the files that would be committed. `.gitignore` covers data, tools and downloads |
| Licence of the project | PASS | AGPL-3.0-only. [LICENSE](../LICENSE) is the unchanged official text. Reasons: [THIRD_PARTY.md](THIRD_PARTY.md) |

## Compatibility

| Environment | Status |
| --- | --- |
| macOS 14, Apple silicon, Python 3.11 | PASS: everything |
| macOS 14, Apple silicon, Python 3.13 | PASS: everything with version 1.0.0. With 1.1.0 everything but the browser tests (R) |
| macOS 14, Apple silicon, Python 3.14 | PASS: API and pipeline tests only (V) |
| macOS on GitHub, Apple silicon, Python 3.11, 3.12 and 3.13 | PASS: API and pipeline tests (G) |
| Node.js 22 | PASS |
| PostgreSQL 14 and 17 | PASS: 14.21 with version 1.1.0 (P). 17.12 with an earlier version |
| Chromium, Firefox | PASS |
| Safari | PARTIAL |
| Linux (Ubuntu 26.04 on GitHub), Python 3.11, 3.12 and 3.13 | PASS: API and pipeline tests, also on PostgreSQL. The browser tests pass except one, which needs macOS and is skipped. Nobody has used it there by hand (G) |
| Intel Mac | PARTIAL: supported by the script, never run |
| Windows | NOT IMPLEMENTED: the script needs a Unix shell. On GitHub part of the API tests fail (G). WSL may work, never tried |

(G) `.github/workflows/ci.yml` runs on every push. Its first run, on 31 December 2026, failed. It showed what one laptop could not:

| Job | Result of the first run | What was changed afterwards |
| --- | --- | --- |
| API and pipeline on macOS | Passed on all three Python versions | Nothing |
| API and pipeline on Linux, also on PostgreSQL | One test failed: the Tesseract of Ubuntu misread two of the three words of the customer name in the Arabic sample | The test asks that the line is found, not that every letter is right. The limit is in the README |
| Browser tests on Linux | 22 passed, 2 failed and 21 were not reached. Four scans were read at once on a small machine, and one took over 30 seconds | Fewer at a time and longer waiting there. The browser jobs now install Tesseract with `./doculens ocr-setup` |
| Interface | One file was not formatted | Formatted. `./doculens test` now checks the format too |
| API on Windows, an experiment | Failed, mostly because Windows has no time zone data | The data is installed there. Other failures remain, and Windows stays unsupported |

These changes were enough: the next run [passed](https://github.com/soummarin/doculens/actions/runs/53053217330) on 1 January 2027. Only the experiment on Windows still fails.

## PARTIAL: what is missing

| Feature | What works | What is missing, and why | Next step |
| --- | --- | --- | --- |
| Accuracy on real supplier invoices | Generated invoices, and eleven real or example PDFs, four of them in the test half | Public sets need registration or have no clear licence | Label 50 or more of your own: [how to](../evaluation/README.md#your-own-documents) |
| Insurance claims, purchase orders | The samples and tests | No suitable public set for claims. The only one for orders has one layout and has been used for a fix | The same |
| Arabic | Clean print. Receipt lines are measured | No public set of Arabic invoices or contracts was found | Label Arabic documents |
| French | Samples, tests, OCR of forms | Too few labelled invoices | The same |
| Pages from an office scanner | Scanned French forms, generated scans | No scanner here | Scan ten printed samples and compare |
| Larger local models | `gemma3:1b` | It is the only one on this computer. Others are large downloads | `ollama pull` a larger model, then `./doculens benchmark model NAME` |
| Screen readers | Names, roles, states and descriptions are tested | Nobody has listened to it. This needs a person | One review with VoiceOver: [steps](ACCESSIBILITY.md#screen-readers) |
| Safari | Overview, list, review, analytics and a refused upload in the Safari engine of macOS 14, before this phase | The test tool's Safari does not start on this macOS version | Run the browser tests on a newer macOS |
| Microsoft Excel | An export of eight documents was opened in LibreOffice 26.8: three sheets, numbers as numbers, and leading zeros kept. The tests read it back with a library | Excel is not installed here. Nobody has looked at an export in it | Open one export in Excel and check dates, amounts, accents and Arabic |
| Benefit of the photo reader on invoices | Better on receipts, on unseen documents | The gain on generated invoices followed a correction that a figure of the test half had prompted | Measure on new invoices, best your own |
| Linux in daily use | The automatic checks | Nobody has used it there by hand | Follow the README on a Linux computer |
| Access for a chat assistant | The client of the official SDK | No chat assistant was connected | Use the configuration in the [README](../README.md#connect-an-ai-assistant) and ask about one approved document |
| Split suggestions on real scans | Composed files, and real contracts of several pages | No real scan that holds several documents | Scan a few mixed stacks and compare |
