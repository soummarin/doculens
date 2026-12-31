# Five-minute demonstration

Everything here runs on one laptop, without an account or an internet connection. All documents are invented.

## Before you start

Do this once, some time before the demonstration:

```bash
./doculens setup
```

```bash
./doculens ocr-setup
```

Then use a separate data folder, so that the demonstration always begins the same way and your own documents stay out of it. Run each command in the same terminal:

```bash
export DOCULENS_DATA_DIR="$PWD/data-demo"
```

```bash
./doculens demo
```

```bash
./doculens start
```

`demo` creates the database if needed, adds the eight samples and reads them, in about ten seconds. Running it again adds nothing twice. `start` prints the address: <http://127.0.0.1:8000>.

**To begin again**, stop DocuLens with Ctrl+C, delete the folder `data-demo`, and repeat the last two commands.

## Minute 1: what is waiting

Open the **Overview**.

- It shows 8 documents, all of them waiting for review. Every number is counted from the database.
- Open **Documents**. Search for `$1,571.36`. One invoice is found, because amounts can be typed as people write them.

*Say:* “Small companies retype documents by hand. DocuLens reads them on this laptop, and a person only checks.”

## Minute 2: a new document

Delete the invoice you just found, from the menu at the end of its row, so that it can be uploaded as if it were new. Then choose **Upload documents** and pick `samples/documents/invoice-halden-pryce.pdf`.

- Within a second the row says **Read as invoice**.
- Choose **Review document**. The number is `HP-20418`, the total is `1,571.36` in US dollars, and four lines are in the table.

*Say:* “The upload returned at once. A separate process did the reading, so the interface never waits for it.”

## Minute 3: where it came from

- Choose the field **Total**. The words “1,571.36” light up on the page, and the quote appears below the field.
- Open **How this score was reached**. Each reason has its own number, and they add up to the score.
- Change **Payment terms** from `Net 30` to `Net 30 days` and choose **Save**. Open the **History** tab: both values are there, with the time.

*Say:* “The score is a sum of stated reasons. It tells you what to check first. It is not a probability, and the interface does not call it one.”

## Minute 4: Arabic, and a mistake on the paper

- Open `invoice-al-waha.tiff` from **Documents**. This is a picture, so it went through text recognition. Choose **Vendor**: the Arabic name is marked at the right-hand side of the page.
- Open `invoice-tessellate-7731.pdf`. At the top it says that 2,125.00 plus 425.00 is 2,550.00, but the total is 2,505.00. Two digits were swapped on the invoice itself.

*Say:* “This page is clean, printed Arabic. On real photographed receipts the results are much lower, and the benchmark report says so.”

## Minute 5: decide and export

- Go back to `invoice-halden-pryce.pdf` and choose **Approve**.
- Open **Exports**. The approved invoice is listed. Tick it, keep **Excel workbook** and choose **Export 1 record**.
- Open the file. It has three sheets: documents, line items, and where each value was found. The correction from minute 3 is in it, and the total is a number.

*Say:* “Only approved records leave. And if you turn off the Wi-Fi now, everything still works.”

## If there is time

- Turn off the Wi-Fi and upload `samples/documents/receipt-cafe-marlowe.png`, after deleting the first copy.
- Reject `claim-form-scan.pdf` with a reason, then reopen it.
- Show the [benchmark report](BENCHMARK_REPORT.md), starting with the table where DocuLens does badly.

## Questions to expect

**How accurate is it?** It depends on the document, so there is no single figure. The [benchmark report](BENCHMARK_REPORT.md) lists each kind.

**Why no large language model?** Privacy, cost and repeatability. A local model can be switched on to fill gaps. The report shows what it added and what it got wrong.

**What would change for a team?** Accounts and roles, PostgreSQL, encryption and a separate security review. See [SECURITY_REVIEW.md](SECURITY_REVIEW.md).

**What was the hardest part?** Evidence. Text order, tilted scans, right-to-left lines and tables that cross pages all have to end as the right box on the right page.
