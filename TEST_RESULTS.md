# Test results

Measured on 24 December 2026 on an Apple M5 with 24 GB, macOS, PostgreSQL 17.10, Tesseract 5.5.2 and Python 3.12. The automated tests and the accuracy check also ran on Windows 11, PostgreSQL 18.4 and Tesseract 5.4.0. Times, memory and the public drawing results for `valve.py` and `public_sample.py` are from the first machine.

## Summary

| Check | Result |
| --- | --- |
| Known fields on the bundled samples | 46 of 46 correct |
| Rev A to Rev B, vector pair | 4 of 4 visual and 6 of 6 data changes, 0 extra |
| Rev A to Rev B, scanned pair | 4 of 4 visual and 6 of 6 data changes, 0 extra |
| Same drawing, shifted scan | 0 false changes |
| Parts and callouts with a valid source region | 34 of 34 vector, 18 of 18 scanned |
| Automated tests | 343 Python (1 more is skipped on Windows), 27 Chrome, and 1 touch test on three phone and tablet profiles |

These samples were made for Folio and used during development. The results show that the features work. They do not predict accuracy on other drawings.

## Run the accuracy check

```sh
uv run python tools/score.py
```

It reads the sample files with the real pipeline and compares the results with [the expected fields](samples/expected.json) and [the labeled regions](samples/labels.json). A changed region counts only if its type is right and it overlaps the label by at least half. Any wrong, missing or extra change makes the check fail.

```
vector pair: visual 4/4 found, 0 extra · records 6/6 found, 0 extra · region overlap 0.79 · 34/34 rows and callouts traced · 1.4 s
scan pair: visual 4/4 found, 0 extra · records 6/6 found, 0 extra · region overlap 0.63 · 18/18 rows and callouts traced · 6.5 s
shifted control: 0 false changes
peak extraction memory 292 MB
```

| Sample | Correct fields |
| --- | ---: |
| Fixture-A.pdf and Fixture-B.pdf | 18 / 18 |
| Scan-A.png and Scan-B.png | 18 / 18 |
| Scan-A.jpg | 3 / 3 |
| Mixed.pdf, vector text with a scanned table | 2 / 2 |
| Heldout.pdf, a different layout | 5 / 5 |

## Requirements

| Requirement | Tested | Main tests |
| --- | --- | --- |
| File formats | PDF, SVG, DXF, PNG, JPEG, TIFF and STEP. Small print on large sheets. | test_formats.py, test_cad.py, test_parser_resolution.py |
| Title block | Part number, revision, material, scale, units, author and date. A missing field stays empty. | score.py, test_parser_titles.py |
| Parts list | Parent and child parts, wrapped rows, lists over several sheets, search by assembly. | test_query.py, test_parser_tables.py |
| Callouts and tolerances | Dimensions, limits, geometric tolerances, notes and balloons with their position. | test_parser_callouts.py, test_gdt.py |
| Data changes | Quantity 4 to 6, material, revision, tolerance, added and removed rows. | score.py, test_review.py |
| Visual changes | Added, removed and moved features. Shifted, turned and resized scans. | score.py, test_alignment.py, test_public.py |
| Viewer | Pan, zoom, select from the list or the drawing, boxes stay in place. | `npm --prefix web test` |
| Corrections | Old and new value, reviewer, reason and time are kept. Edits based on old data are refused. | test_compare.py, `npm --prefix web test` |
| AI only where needed | Only the chosen crop is sent, and only after consent. Works without a key. | test_assist.py, test_vision.py |
| Failures and rate limits | HTTP 429, timeouts, bad replies and crashes. Work continues without duplicates. | test_import.py, test_checkpoint.py |
| Traceability | The database refuses a value without a valid source region. | score.py, test_postgres.py |
| Login | Wrong login refused, no data without a session. Several logins, and history keeps which one made a change. | test_login.py |

## Public drawings

These checks download their files on the first run. The files are not in the ZIP.

| Command | Files | Result |
| --- | --- | --- |
| `uv run python tools/industrial.py` | 11 industrial PDFs, 12 sheets | 159 of 159 selected values. The first run found 155. Four fixes were then made on these same drawings. |
| `uv run python tools/gdt.py` | NIST drawings rendered as scans | 43 of 44 tolerance frames on sheets not used for tuning, 0 extra |
| `uv run python tools/valve.py` | One scanned valve parts list | 20 of 20 item numbers and 20 of 20 quantities. Some part names were garbled. |
| `uv run python tools/abc_model.py` | One ABC dataset STEP model with an added hole | The hole was found, with nothing extra |

The bundled [FloorPlanCAD pair](samples/public/NOTICE.md) has three edits: one line removed, one symbol moved and one rectangle added. All three were found, with no extra changes. Run `uv run python tools/public_sample.py`.

## Large scan

One dense A0 sheet at 300 dpi (14042 × 9934 pixels) took 72 seconds and 0.9 GB. The same scan as a PDF, with three other jobs running, took 107 seconds and 1.3 GB. This measures speed, not accuracy.

## Gemini

Two live tests passed. A tolerance crop was read as Ø12 ±0.05, and a scanned parts table matched 20 of 20 item numbers and quantities. All other AI tests use a simulated provider. To repeat the live tests, set up a key and run `tools/valve.py` first. Google may charge for them.

```sh
FOLIO_LIVE=1 npm --prefix web test -- live.spec.ts
FOLIO_TABLE_LIVE=1 npm --prefix web test -- live.spec.ts
```

## Accessibility

An axe scan found no violations in 28 screens and dialogs, in the light and the dark theme, nor on the login screen. No test was done with a screen reader or on a physical phone or tablet.

## Live demo

The [live demo](https://folio.137-23-38-12.sslip.io:6060) was checked in Chrome: HTTPS, wrong and right login, and the example project. The STEP and scan sample pairs were also imported and compared there, before the login screen was added. Large scans and several users at once were not tested there.

## Known gaps

- Poor scans can still be misread, for example 3.1 as 34. Such a row is flagged for review, not corrected.
- DWG files are not supported. Save them as DXF.
- Angled holes and tolerances stored inside a STEP model are not read.
- Scans turned by more than 15 degrees or photographed at an angle cannot be compared.
- Vertical tolerance frames in vector drawings are read as separate cells.
- Accuracy on new industrial drawings has not been measured independently.

## Where the samples come from

The plate drawings and models were made for Folio with `tools/make_samples.py` and `tools/cad.py`. Their values are examples, not a real product. File hashes are in [manifest.json](samples/manifest.json). The floor plan comes from [FloorPlanCAD](samples/public/NOTICE.md).
