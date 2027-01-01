# Case study: DocuLens

*Reading business documents on an ordinary laptop, and showing where every value came from.*

![A scanned claim form next to the fields read from it](screenshots/review-claim.jpg)

## The problem

Small companies retype invoices, receipts, orders, contracts and claims by hand. Tools that automate this usually send every document to a paid service and return values without saying where they came from. For an accountant or an insurer both are hard to accept. The documents are confidential, and a number without a source has to be checked against the page anyway.

## The idea

Do not replace the reviewer. Make checking fast.

- Read everything that can be read, on the computer it is already on.
- Leave a field empty rather than guess.
- Put each value next to the exact words it came from.
- Say how sure the software is, and why.
- Let a person decide, and record the decision.

## Why local

- **Privacy.** DocuLens sends no document to any outside service. Browser tests fail if the interface contacts another address, and one test reads a document while the system blocks the network. One optional command, off until you start it, [lets an AI assistant read approved documents](../README.md#connect-an-ai-assistant), and that assistant may pass on what it reads.
- **Cost.** There is no price per page, no key and no account.
- **Repeatability.** The same document gives the same answer tomorrow. That made it possible to measure each change.

The price is quality on hard pictures. Large cloud models read crumpled receipts better than anything here. That limit is measured and stated below, not hidden.

## Architecture in short

An API, a supervised reading process, a web interface and one database. Uploads return at once. Jobs wait in a database table, and the reading process takes them one by one. Digital PDFs and scans both become the same thing: words with coordinates. Classification, extraction and highlighting are written once and work for both. See [ARCHITECTURE.md](ARCHITECTURE.md).

| Decision | Alternative | Reason |
| --- | --- | --- |
| Rules for extraction | A language model | Fast, repeatable and explainable. A model can be added to fill gaps |
| A queue in the database | A message broker | Nothing else to install or back up |
| SQLite first | PostgreSQL only | No installation. The same tests run on both |
| Tesseract by default | A neural reader | Small and dependable on clean scans. The neural reader is optional |

## Evidence

A value that cannot be pointed to is not stored. This sounds like a detail of the interface, but it shaped everything underneath: text order, tilted scans, right-to-left lines and tables that cross pages all have to end as the right box on the right page.

It is also testable. On the test documents, a separate program checked whether the quoted words really contain the value. They did for 99 to 100% of values in every set. That does not mean the value is right. It means the reviewer can see at a glance whether it is.

## Confidence

A score is a sum of named reasons: the label was specific, the amounts add up, several values compete, the scan was hard to read. The reasons are stored with the value and shown. The benchmark added up the reasons of 4,862 scores again, and every sum matched.

Higher scores mostly went with fewer mistakes. On photographed receipts with Tesseract, 97% of the values with a high score were right, and 44% of those with a low score. The scores are heuristics and are called estimates. Turning them into probabilities would need hundreds of labelled documents of the kind each user has.

## Arabic

- Words are put in reading order by position, because lines mix Arabic words with Latin codes and numbers.
- Arabic and Latin recognition models make each other worse when both are active. The script on the page decides which are used.
- Digits, dates and the decimal sign have Arabic forms. They are converted, while the evidence keeps what was printed.
- Smoothing a grainy scan can rub out the thin dots that tell letters apart. In one sample a whole line vanished. The fix looks for ink that no word covers and reads it again.

Clean printed Arabic works. Real Arabic receipt lines still have a character error rate of 35% with the better reader. No public set of labelled Arabic invoices or contracts was found, so **accuracy for Arabic is not established**.

## Reliability

The first version had one reading process. It survived a restart, but a file that crashed or froze it stopped all reading. Now a supervisor watches it and replaces it. A document that keeps causing crashes is set aside. This was tried on the running application: with 60 documents in the queue the process was killed, and all 60 were read, each exactly once.

## Measuring it

The first version was tested only on documents made for it. Everything passed, and nobody knew how it would do on others.

For the benchmark, about 590 public documents and 550 single receipt lines were split into development and test before any rule was changed. Mistakes were studied on the development half only.

| Test documents | F1 at the start | F1 now, Tesseract | F1 now, optional photo reader |
| --- | ---: | ---: | ---: |
| 80 real contracts (CUAD) | 0.617 | 0.772 | 0.772 |
| 80 generated invoices in 10 unseen layouts (FATURA) | 0.742 | 0.875 | 0.903 |
| 100 photos of Egyptian receipts (CORU) | 0.377 | 0.553 | 0.781 |
| 100 photos of Indonesian receipts (CORD) | 0.000 | 0.245 | 0.703 |

F1 combines precision and recall over all labelled fields, on a scale from 0 to 1. It is not the percentage of fields read correctly. Precision, recall, ranges and mistakes are in the [benchmark report](BENCHMARK_REPORT.md).

Four results taught more than the improvements:

- **Development figures were too kind.** For totals on Indonesian receipts with the photo reader, F1 was 0.96 on the development half and 0.72 on the test half. Without a sealed half, the wrong number would be in this document.
- **One letter hid a whole type.** Ten public purchase orders were all filed as “other”, because their heading says “Purchase Orders” and the rule only knew the singular. The fix was one letter. Those ten documents have been seen now, so they no longer count as a test.
- **An assumption stood in a results table.** The photo reader had only been measured on receipts and forms. For generated invoices the table said “same”, as if they were digital PDFs. They are pictures. When this was finally measured, only 22% of the totals were right, against 93% with Tesseract. The better reader had uncovered an old fault: it saw the colon in “SUB_TOTAL:”, which Tesseract had dropped, and one rule for labels ignored capital letters. The same rule could take a “DUE DATE:” for the invoice date, even in a digital PDF. Corrected with development documents, F1 went from 0.815 to 0.903. The correction also left 8 invoice dates of one layout empty that used to be right. And because a figure of the test half led to the search, this gain is less independent than the others.
- **A small language model made things slightly worse.** On 80 test documents `gemma3:1b` added five values to labelled fields, one right and four wrong. The comparison also exposed a weak check: a value counted as proven when it occurred anywhere on the page. Now the model must quote the words that contain it, and most of its suggestions are dropped.

## Testing

Tests run on the real thing where possible: a real database with real migrations, a real Tesseract, a real worker, and browsers against the built application. Exported workbooks are opened again and read. One browser test follows the [demonstration script](DEMO_SCRIPT.md) step by step.

What it caught in this phase, among others:

- The text of deleted documents stayed in the database's journal.
- The keyboard focus was lost when a dialog closed.
- The same file sent twice in the same moment was stored twice.
- 16-bit scans came out as white pages.

## Honest limits

- Photos of receipts need the optional reader, and even then about one value in three is missed or wrong.
- Real supplier invoices are hardly covered. Public sets of them need registration or have no clear licence.
- Labels are matched against known wordings. A value under another wording is left empty or can be mistaken.
- Insurance claims, real purchase orders and handwriting have not been measured.
- Nobody has used DocuLens with a screen reader yet, and no export was opened in Microsoft Excel.
- It was used by hand on Apple silicon Macs only. On Linux (Ubuntu) the automatic tests pass on GitHub, last for version 1.0.0, but nobody has used it there by hand. It was never run on an Intel Mac.
- The security review was made by the developer. There was no independent audit.
- One person, one computer. There are no accounts.

## Lessons

1. **Build the measurement first.** Several rules that looked clever changed nothing, and one careless regular expression cost a whole document type.
2. **Seal the test documents.** The temptation to look is strongest when a number disappoints.
3. **An explanation is a feature.** The list of reasons was made for reviewers. It also became the best tool for finding faults.
4. **Say “not established”.** It is shorter than a caveat, and it can be checked.

## What comes next

1. A labelled set of real supplier invoices, with permission.
2. Checking uploads in a separate, restricted process.
3. Learning a supplier's layout from corrections, on the computer.
4. Dividing a file that holds several documents. Version 1.1 only suggests the places.
5. Accounts and roles, only together with a security design for them.
6. A model for the type of a document that can answer “I do not know”, measured on new documents.
