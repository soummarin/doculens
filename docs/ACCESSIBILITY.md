# Accessibility report

Checked on 31 December 2026 in Chromium and Firefox, on macOS 14. The goal is WCAG 2.1, levels A and AA.

This is a check by the developer. It is not a certificate of conformity.

## Result

| Area | Status | How it was checked |
| --- | --- | --- |
| Automated WCAG A and AA rules | PASS | axe-core finds no problems on eleven pages filled with documents |
| Keyboard use | PASS | The review can be reached and used without a mouse. Dialogs keep the focus inside, close with Escape and give the focus back |
| Names and descriptions | PASS | Every control has a name. A field is announced with its label, its problem, its confidence and its page |
| Tables | PASS | Header cells for columns, and a name for every table |
| Messages | PASS | Errors use `alert`, progress and saved changes use `status` |
| Colour | PASS | Status and confidence also have words, icons or steps. Contrast is part of the axe check |
| Enlarged to 400% | PASS | At 320 pixels nothing needs sideways scrolling, except the line-item table inside its own frame |
| Reduced motion | PASS | Animations stop when the system asks for it |
| Arabic text | PASS | Arabic values are shown right to left. The interface itself is in English only |
| Screen readers | PARTIAL | See below |

Run the checks with `./doculens e2e`. They are in `frontend/e2e/04-accessibility.spec.ts`.

## Screen readers

**What was checked.** The browser's accessibility tree was read for the overview of documents, the review workspace, analytics and upload. This is the information a screen reader receives: roles, names, values, states and descriptions.

**What was not checked.** Nobody has listened to DocuLens with VoiceOver, NVDA or JAWS. Each of them announces the same information in its own way, and only a person can judge whether the order and the amount of speech are comfortable.

**Next step.** Turn on VoiceOver with Command-F5 in Safari and complete one review: open a document, move through the fields, correct one, and approve.

## Problems found and fixed

| Problem | Effect | Fix |
| --- | --- | --- |
| Focus was lost when a dialog closed | Keyboard users were sent back to the top of the page | Focus returns to the button that opened the dialog |
| Warnings and confidence were not connected to their field | A screen reader user could miss that a total does not add up | They are part of the field's description |
| Counts and shares ran together | "4" and "50%" were read as "450%" | They are separated |
| Five tables had no name | Hard to tell apart in a list of tables | Named |
| The button that shows all evidence changed its name and its state together | "Hide, pressed" is contradictory | The name stays, the state changes |
| Description fields of line items shrank to 14 pixels on narrow screens | Not usable | The table scrolls sideways inside its frame |
| Document names were cut off on phones | Hard to tell documents apart | The small preview is hidden there. It is still in the menu of the row |

## Known limits

- The original document is shown as a picture. Its text is in the "Text" tab.
- Evidence is marked by position on the picture. The words and the page number are repeated beside the field.
- The document viewer scrolls in two directions when enlarged, as maps and pictures may.
