# Architecture and trade-offs

1. [Overview](#1-overview)
2. [What is read by code and what by AI](#2-what-is-read-by-code-and-what-by-ai)
3. [Resolution, cropping and vector parsing](#3-resolution-cropping-and-vector-parsing)
4. [Spatial coordinate mapping](#4-spatial-coordinate-mapping)
5. [Revision comparison](#5-revision-comparison)
6. [Database and traceability](#6-database-and-traceability)
7. [Jobs, failures and rate limits](#7-jobs-failures-and-rate-limits)
8. [Trade-offs](#8-trade-offs)
9. [Limits on dense industrial blueprints and how to scale](#9-limits-on-dense-industrial-blueprints-and-how-to-scale)
10. [Hosted demo](#10-hosted-demo)
11. [Security](#11-security)

## 1. Overview

```
Browser (React, TypeScript)
   |  upload, view, correct
FastAPI server ---------- PostgreSQL (records, history, jobs)
   |                          |
   |  original files          |  next sheet
   v                          v
Upload folder <--------- Worker: one child process per sheet
                              |-- PyMuPDF: vector text and lines
                              |-- Tesseract and OpenCV: scans
                              |-- Open Cascade and ezdxf: STEP and DXF
                              |-- Gemini: optional, one crop at a time
```

What happens to an upload:

1. The server checks the file type, size and page count, then saves the original.
2. Each sheet becomes one job in the database.
3. The worker reads the title block, parts list, dimensions, tolerances and notes. Each value is stored with its place on the sheet.
4. When both revisions are read, the server pairs the sheets and compares them.
5. The engineer checks each change against its source and corrects it if needed. Every correction is kept in the history.

| Code | Job |
| --- | --- |
| `app/api.py` | REST API and login |
| `app/drawing.py` | File checks and page rendering |
| `app/extract.py` | Reads one sheet and flags doubtful rows |
| `app/parser.py` | Title block, parts list and callouts from words |
| `app/ocr.py`, `app/raster.py` | Tesseract readings, and tables, frames and balloons on scans |
| `app/gdt.py` | Tolerance symbols on scans |
| `app/cad.py` | STEP and DXF |
| `app/compare.py` | Sheet alignment and changes |
| `app/worker.py`, `app/vision.py` | Job queue and Gemini requests |
| `web/src` | Viewer |

## 2. What is read by code and what by AI

| Source | Method | Why |
| --- | --- | --- |
| Text in a vector PDF, SVG or DXF | Read directly | Exact, fast and free |
| Scans and images | Tesseract OCR on this computer | No drawing leaves the computer |
| Tolerance symbols on scans | Matched by shape | English OCR has no such symbols |
| STEP models | Geometry kernel | Exact sizes, holes and volume |
| Regions that stay unclear | Gemini, only if the user opts in | Sends one small crop, never the whole sheet |

A Gemini reading is only a suggestion. A record changes only when a person saves a correction.

## 3. Resolution, cropping and vector parsing

**Vector files.** PyMuPDF returns each word with its position and angle. The parser groups words into lines and table columns along the direction of the text, so rotated sheets work. Images placed inside a vector PDF are read separately with OCR.

**Scans.**

- Sheets up to about A3 are rendered whole. Larger sheets are read as 300 dpi tiles, so small print stays readable and memory stays limited.
- OCR runs on overlapping crops of up to 3800 × 2850 pixels. Each crop keeps only the words centered in its own area, so a word in the overlap is counted once.
- Each tile is read twice: as a block of text and as scattered text. The second pass finds small numbers that the first one drops under large print.
- Sideways scans and vertical dimensions are read in turned passes and mapped back.

**Parts lists.** Columns come from the header on vector sheets and from the ruled lines on scans. Unclear item numbers and quantities are read again cell by cell. Dotted numbers such as 3.1 are linked to their parent, item 3. Wrapped rows are joined, and a list may continue on the next sheet.

**Callouts.** Text is sorted into dimension, tolerance, geometric tolerance, thread, finish, note or balloon. Tolerances also store their upper and lower limits as numbers.

**STEP and DXF.** Both are turned into vector PDF sheets, and then follow the same path as any drawing. A STEP model gets three views, overall size, hole diameters, volume and a parts list. Its 3D shape is stored for the 3D view.

Unclear readings are flagged **Needs review**. On scans this includes an item number that breaks the order of the list and a material made only of punctuation. A title cell with a label but no reading is read once more on its own. Title fields that are still missing are listed under **Fields**.

## 4. Spatial coordinate mapping

Every box is stored as left, top, right and bottom, each from 0 to 1. The origin is the top left corner of the sheet as a person sees it, after page crop and rotation.

For a word at pixel `x` in a tile of an image:

```
position = regionLeft + (tileLeft + x) / imageWidth * regionWidth
```

The vertical position works the same way. Because boxes are fractions of the sheet, they fit at every zoom level. The viewer loads only the tiles on screen, places the boxes with the same fractions, and cuts the evidence crop from the original page.

## 5. Revision comparison

**Pair the sheets.** Sheets pair by a choice the reviewer confirmed, then by printed sheet number, then by order. If part or sheet numbers differ or are missing, the reviewer must confirm the pair first.

**Align them.** A simple shift is tried first. If too much still differs, matching points in both images give the rotation, scale and shift. Vector sheets are also tried at their true scale, because repeated holes on a sparse sheet can mislead both methods. A poor match is rejected instead of reporting false changes.

**Find visual changes.** Both sheets are rendered up to 1800 pixels wide. Text is masked, and the remaining ink is compared and grouped into regions. A region is added, removed or moved. A moved feature counts once and shows both places. Two vector sheets at the same scale are compared again at 5400 pixels, which finds a hole that grew by about 0.7 mm on paper.

**Find data changes.** These are compared as values, not as pixels:

| Data | Matched by |
| --- | --- |
| Title fields | Field name |
| Parts | Name and item number |
| Dimensions, tolerances and notes | Position on the aligned sheet |

A callout read on only one scan is set aside when the print at that place is the same on both sheets. It stays listed under **Read differences**. A reordered parts row is not a change. A tolerance change also says whether the limits became tighter. The summary stays marked as incomplete until every sheet is read and paired, so an unread area is never reported as removed.

## 6. Database and traceability

[schema.sql](app/schema.sql) is the full definition.

| Tables | Hold |
| --- | --- |
| `projects`, `revisions`, `files`, `sheets` | Which file and page a value came from |
| `records` | Every value with its box, the machine reading and the reviewed value |
| `parts` | Item, name, quantity, material and part number. The parent link is in `records` |
| `callouts` | Type, nominal value, limits and unit |
| `anchors` | Extra source regions of a record |
| `history` | Old value, new value, typed reviewer name, signed-in login, reason and time |
| `jobs`, `attempts`, `suggestions` | Work queue, each try and cloud readings |
| `pairings`, `cache` | Confirmed sheet pairs and stored results |

Every part and tolerance leads back to its file, revision, sheet and box. The database refuses a box outside the sheet, a source from another revision and a parts loop. The correction and its history entry are saved together. If two people edit the same record, the later save is refused instead of overwriting the first.

## 7. Jobs, failures and rate limits

- **Asynchronous.** Uploads return at once. The browser shows the progress of each sheet.
- **Isolated.** Each sheet runs in its own process with a 270 second limit. One bad sheet does not stop the others.
- **Checkpointed.** Finished sheets stay finished. OCR text is saved per crop, so an interrupted sheet continues where it stopped.
- **No duplicates.** The records and the done state of a sheet are saved together.
- **Retries.** A sheet gets three tries with growing waits. After that it is marked failed and can be retried by hand.
- **Restart.** Unfinished sheets go back to the queue when the server starts.
- **AI limits.** On HTTP 429, server errors and timeouts the request waits as long as the provider asks. After six unanswered requests it is marked failed. The drawing stays usable without it.

## 8. Trade-offs

| Decision | Gain | Cost |
| --- | --- | --- |
| Rules and local OCR first, AI only on request | Private, free and repeatable | Unusual layouts need manual correction |
| PostgreSQL as database and job queue | One service to run, and safe updates | Must be installed for local use |
| STEP and DXF converted to PDF sheets | One path for reading, comparing and correcting | Angled holes and tolerances stored inside the STEP model are not read |
| Visual changes found from pixels | Works for scans and vector files alike | Very small edits can be missed |
| Poor alignment is rejected | Few false changes | Some difficult pairs give no visual result |
| Uncertain values are flagged, not hidden | The engineer knows what to check | More manual checks on poor scans |
| One process per sheet | A crash or slow sheet stays contained | Some extra start time per sheet |

## 9. Limits on dense industrial blueprints and how to scale

| Limit today | Effect on a dense sheet | Next step |
| --- | --- | --- |
| One process reads a sheet tile by tile | A dense A0 scan took 72 seconds and 0.9 GB on an Apple M5. A slower computer may reach the 270 second limit | Make each tile its own job and use several workers |
| English OCR reads small or crossed text | Text on hatching, under lines or in other languages can be missed or misread | Train a detector on labeled industrial sheets and send only its crops to OCR or a vision model |
| Tables are found by rules | Merged cells, unusual headers and nesting without dotted numbers need manual work | Add a table model and keep the rules as a check |
| Scans are compared at 1800 pixels width | Tiny edits can disappear and close edits can merge | Compare tile by tile at full resolution, and compare lines directly in vector files |
| One alignment for the whole sheet | Warped scans or separately moved views give false changes or are rejected | Align each view on its own |

On 12 public industrial sheets, all 159 selected values were found, but only after four fixes made on those same sheets. This does not predict accuracy on new blueprints.

For many users: run workers on separate machines, move files to object storage, put a connection pool in front of PostgreSQL, and add user accounts and quotas.

## 10. Hosted demo

The [live demo](https://folio.137-23-38-12.sslip.io:6060) runs on one Oracle Cloud virtual machine with 2 cores and 1 GB of memory. Caddy provides HTTPS and passes requests to Folio. Folio has its own database and a memory limit. Gemini is off.
### Credentials are
Email: admin@gmail.com
Password: Admin@1234
Vercel, Netlify and Cloudflare functions were not used. A sheet can take minutes, Tesseract and Open Cascade are native programs, and the worker must keep running between requests.

The cost is one small machine that does not grow with load. Run large scans locally.

## 11. Security

- Logins come from `FOLIO_USERS`. Without it, each start prints a random one. There are no roles.
- Five wrong tries block an address for five minutes. A session lasts seven days and ends when the server restarts.
- Uploads are limited to 100 MB and 50 sheets per revision, 150 megapixels per image and 25 MB per STEP model.
- Files are read in separate processes, but not in a sandbox. Use trusted files.
- Check the licenses of PyMuPDF (AGPL) and Open Cascade (LGPL) before commercial use.
