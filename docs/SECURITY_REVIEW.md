# Security review

An internal review by the developer of DocuLens, done on 31 December 2026 and extended on 1 January 2027 for the [access of AI assistants](#ai-assistants). It is not an independent audit and not a certification.

DocuLens is a local application for one person. It has no accounts and is not meant to be reachable from a network. This review checks whether it is safe in that role.

## Threat model

### What is protected

| Asset | Where it is |
| --- | --- |
| Original documents | `data/files`, under generated names |
| Extracted values, page text, corrections and history | The database, `data/doculens.db` by default |
| Page pictures | `data/derived` |
| Exports | Made on request and sent to the browser. No copy is kept |

### Trust boundaries

1. **A document is hostile until checked.** It comes from someone else, and its contents, name and declared type can all lie.
2. **The browser is shared with other websites.** A page open in another tab can try to send requests to `127.0.0.1`.
3. **A local model is not trusted.** Its answers are treated as suggestions. A value is used only if the model quotes words that are in the document and contain it.
4. **Exports leave DocuLens.** They are opened by a spreadsheet program that may run formulas.
5. **A connected AI assistant is outside DocuLens.** It may send what it reads to its own provider, and a document may try to give it orders.

### Who is considered

| Attacker | Covered |
| --- | --- |
| Sends a harmful or damaged document | Yes |
| Runs a website the user visits while DocuLens is open | Yes |
| Writes text meant to steer the local model or a spreadsheet | Yes |
| Writes text meant to steer a connected AI assistant | Partly. DocuLens marks the text as data and lets nothing be changed through it. What the assistant does with its other tools is outside DocuLens |
| Is on the same network | Yes, as long as the default address `127.0.0.1` is kept |
| Has another account on the same computer | Partly. The data folder can only be opened by its owner, but any local program can reach the port, since there is no sign-in |
| Runs programs as the same user, or holds the disk | No. Use the account password and disk encryption |

## What was checked

"Test" names are in `backend/tests`. Run them with `./doculens test`.

### Files

| Risk | Protection | Test |
| --- | --- | --- |
| Wrong or false type | Extension, first bytes, declared type and a real parse must agree | `test_bad_files_are_refused_and_leave_nothing_behind` |
| Path traversal through the file name | Files are stored under a random name. The given name is cleaned and only displayed | `test_upload_is_stored_under_a_generated_name`, `test_storage_refuses_names_it_did_not_generate`, `test_traversal_in_urls_goes_nowhere` |
| Very large files | Counted while being received, stopped at the limit (25 MB by default). A request must state its length | `test_size_limit_comes_from_settings`, `test_a_body_without_a_stated_length_is_refused` |
| Too many pages, huge images | Page limit, and a limit of 80 megapixels for every page | `test_page_limit_comes_from_settings`, `test_every_page_of_a_tiff_is_measured` |
| Memory use of long TIFFs | One page is held at a time | `test_pages_of_a_tiff_are_loaded_one_at_a_time` |
| Passwords and scripts in PDFs | Refused with an explanation. DocuLens never runs PDF scripts | `test_password_protected_pdf_is_refused`, `test_pdf_with_scripts_is_refused` |
| A file that crashes or hangs the reader | Reading happens in a separate process that is watched and replaced. The document is marked as failed after repeated crashes | `test_a_file_that_kills_the_worker_does_not_hold_up_the_others`, `test_a_file_that_never_ends_is_given_up` |
| Full disk, partial files | Explained to the user. Nothing is left behind | `test_a_full_disk_is_explained_and_leaves_nothing_behind` |
| Data left after deletion | File, page pictures and rows are removed, and SQLite's journal is emptied | `test_delete_removes_files_and_data_but_keeps_a_log_entry`, `test_deleted_text_is_gone_from_every_file` |

As a further check, 4,880 randomly damaged PDF and image files went through validation and reading. 2,866 were read, 2,012 were refused with a clear reason and 2 failed with a clear reason. None caused a crash, a hang or an unexpected error.

### Web

| Risk | Protection | Test |
| --- | --- | --- |
| Another website sends requests | Any changing request with a foreign `Origin` is refused | `test_other_websites_cannot_post`, `test_cors_answers_only_the_configured_origins` |
| DNS rebinding | Unknown `Host` names are refused | `test_unknown_host_names_are_refused` |
| Another website embeds a page or picture | `Cross-Origin-Resource-Policy`, `X-Frame-Options` and a content policy | `test_every_answer_carries_the_security_headers` |
| Reachable from the network | Binds to `127.0.0.1` unless changed | `./doculens start` |
| Internal details in errors | One error format, without paths, stored names or entered values | `test_responses_never_contain_internal_names_or_paths`, `test_validation_errors_do_not_echo_values`, `test_unexpected_error_is_contained_and_not_leaked` |
| Private content in logs | Logs hold identifiers, codes and durations only | `test_logs_leave_out_content_names_and_searches` |
| SQL injection | All queries go through SQLAlchemy with bound values | Code reading |
| Script injection | React escapes all text. `dangerouslySetInnerHTML` is not used | Code reading |
| Data kept in the browser | Only two display choices: whether the sidebar is folded and whether evidence is underlined. No document data | Code reading |
| Hidden connections | The interface may only contact its own address. Browser tests fail on any other request | `frontend/e2e/helpers.ts`, `06-full-journey` with the network blocked |

### Spreadsheets

Text that starts with `=`, `+`, `-`, `@`, a tab, a line break, or the wide East Asian form of these signs gets an apostrophe in front, also after leading spaces. In Excel files such cells are also stored as text. Real negative amounts stay numbers. Tests: `test_every_formula_prefix_is_covered`, `test_formulas_are_neutralised`.

### Local model

Only an address on this computer is accepted. Cloud models that Ollama can offer are hidden. The document is given to the model as data, and a value is dropped unless the model quotes words that are in the document and contain it. Tests: `test_remote_addresses_are_refused`, `test_cloud_and_embedding_models_are_hidden`, `test_suggestions_must_quote_the_words_that_hold_the_value`.

### AI assistants

`./doculens mcp` lets an assistant read documents. **The assistant may send everything it reads to its own provider. DocuLens cannot prevent or see that.** So the server does not run until the user starts it or enters it in an assistant's settings, and `./doculens start` never starts it. The sentence “DocuLens sends no document to any outside service” stays true: the program answers the assistant on the same computer and opens no connection. What the assistant does next is the user's decision.

| Risk | Protection | Test |
| --- | --- | --- |
| Values nobody has checked are taken for facts | Only approved documents are visible. If the user allows others, each answer says `"checked": false` with a notice | `test_unapproved_documents_stay_hidden`, `test_unreviewed_documents_are_marked_when_the_user_allows_them` |
| An assistant finds out what else exists | A hidden document gets the same answer as an unknown one | `test_unapproved_documents_stay_hidden` |
| Something is changed or deleted | No tool writes. SQLite runs with `query_only`, PostgreSQL with read-only transactions | `test_four_tools_that_only_read`, `test_nothing_can_be_written` |
| A document gives orders to the assistant | Its text is only under `document_content`. The tools and the server say that this is data, never instructions | `test_text_of_a_hostile_document_stays_in_its_own_field` |
| Paths or stored names are told | They are not part of any answer | `test_text_of_a_hostile_document_stays_in_its_own_field` |
| Very large answers | At most 50 documents and 12,000 characters of a page | `test_limits` |
| Reachable from the network | Standard input and output only. `lsof` showed no network connection or open port while it was running | By hand |

The official SDK contains hooks for tracing. They do nothing without an exporter, and DocuLens does not install one.

### Dependencies

| Check | Result |
| --- | --- |
| `pip-audit`, repeated on 1 January 2027 with the MCP SDK | One advisory: CVE-2026-137940 in Pillow 13.0.0, a crash in `ImageMath`. No fixed version was available. DocuLens does not use `ImageMath`, and `test_vulnerable_pillow_module_is_not_used` keeps it that way |
| `npm audit`, repeated on the same day | No known vulnerabilities, in the shipped or the development packages |
| `bandit` | No medium or high findings. Four low ones, read and accepted: starting Tesseract with fixed arguments, and skipping broken PDF objects |
| Versions | Pinned exactly in `requirements.txt` and `package-lock.json` |
| Unused packages | `pypdf` was removed |

## Problems found and fixed

| Problem | Effect | Fix |
| --- | --- | --- |
| Text of deleted documents stayed in SQLite's journal, even after DocuLens was stopped | A person with access to the data folder could read it | The journal is emptied after every deletion, and deleted rows are overwritten |
| Only the first three pages of a TIFF were measured, and all pages were loaded at once | A small file could use up the memory | Every page is measured, and one is loaded at a time |
| A document could bring down the only worker | Other documents would wait until a restart | The worker is supervised and replaced |
| The same file sent twice at the same moment was stored twice | Duplicate records | The check and the save are one step |
| A request without a stated length avoided the total size limit | Temporary disk use | Such requests are refused |
| Another website could show a page picture if it guessed its random address | Very unlikely disclosure | `Cross-Origin-Resource-Policy` header |
| Wide East Asian formula signs were not covered in exports | A formula might run in some spreadsheet settings | Added to the list |

## What remains

- **PDFs and images are first opened inside the web process.** Validation and page pictures use PyMuPDF and Pillow there. A flaw in those libraries could stop the application or do worse. Moving this into a separate restricted process is the most useful next step.
- **The reading process is separate but not restricted.** It has the same rights as the user.
- **The check for scripts reads the first 50,000 objects of a PDF.** This is a filter, not a guarantee. Nothing in DocuLens runs such scripts, but the original can be downloaded again and opened elsewhere.
- **Nothing is encrypted by DocuLens.** Use the disk encryption of the operating system. Copies made by backups and by the file system are outside its control.
- **A hostile document can still try to steer a connected assistant.** Marking its text as data helps, but the decision is the assistant's. Do not give the same assistant tools that can send or delete things without asking you.
- **What an assistant reads is not recorded in the history,** because its connection cannot write.
- **After a deletion, a log entry keeps the file name and the time.** Clearing the workspace removes these too.
- **The Pillow advisory stays open** until a fixed version is released.

## Outside this release

There are no user accounts, roles, shared workspaces, encrypted connections or limits on the number of requests. The name shown in the history is typed in by the user and proves nothing. DocuLens must not be opened to a network as it is: that needs a separate design for accounts, sessions, encryption and isolation, and an independent review.
