# Verification record

Tests ran locally on Apple Silicon. A clean test copied the source files to a fresh folder with spaces in its path, installed locked dependencies and built the viewer against a separate PostgreSQL database. The test folder started without a key, compiled assets or installed modules. Run the three verification commands in [README.md](README.md) from the project root. The default suite covers 297 Python tests, 25 offline Chrome workflows and one touch workflow that runs on WebKit with iPhone 14, iPad and iPad Pro landscape profiles. Two additional live tests require explicit opt-in. Both passed on 2026-12-24 through the in-app **Send to Gemini** dialog: the synthetic tolerance crop returned Ø12 ±0.05, and the public valve table matched 20 of 20 item numbers and 20 of 20 quantities.

Database tests ran on PostgreSQL 17.10. Four concurrent workers claimed two sheets exactly once each. A locked first job allowed a worker to claim the second sheet. A nonnumeric corrected quantity retained its text and set the numeric parts column to null. Browser and API tests use isolated schemas.

During an earlier check, the bundled viewer launched with `uv run --frozen python folio.py` in a separate clean directory without Node modules or a key. Chrome loaded the default comparison and the region selection control. The standalone report rendered all 17 embedded source crops.

## Interface checks

Ten workflows were added with the mouse controls, the dark theme and the final read of the code. They cover selected buttons under the pointer, the consent dialog before any cloud request, a review done with the mouse only, a dialog opened before the projects load, the right-click menus and the Actions column, motion with and without reduced motion, a second change of the same record corrected while its form is open, the wording of limits, retries and unread sheets, sheet pairing while the server answer is delayed, and switching the theme and keeping it after a reload.

Four additional Chrome workflows cover keyboard navigation with sheet switching and the grid splitter, small screens and dialogs, source comparison through to the in-panel correction form, and wheel zoom toward the cursor, drag pan and focus restoration. A further workflow imports the two multi-page PDFs, verifies the parent of item 3.1, folds the tree, edits its quantity and reloads. It downloads JSON, CSV and HTML, then verifies the changed quantity, history, parent link and source coordinates across the outputs. The automated suite skips provider calls unless explicitly enabled. A pinch with two touch points must triple the zoom about its midpoint. The touch workflow taps through a change, drags the sheet, requires every toolbar and grid control to be at least 24 pixels and form text at least 16 pixels, and checks for horizontal overflow and script errors. These are browser device profiles, not physical phones or tablets. Two more workflows confirm an uncertain reading without changing it, refuse the confirmation without a reviewer and reason, and attach a second source region to a record and remove it again.

For the current screen, a Chrome layout check covered 12 viewport widths from 320 to 1920 pixels and measured no horizontal page overflow. An axe-core scan reported zero violations in 28 tested states, in the light theme and again in the dark theme. The changed import and 3D dialogs, including a stored model, were scanned again in Chrome in both themes with zero violations. In Chrome: the split comparison, a selected change, the row, drawing and history menus, overlay, revision A only, the correction form, the two cloud dialogs, BOM, import, export, STEP, a flagged field, the confirmation form, marking a source, both source region forms, a record with two sources, history and a pair awaiting confirmation. On WebKit with the iPhone 14 and iPad profiles: the split comparison, the correction form and the row menu. The same run used **Copy value**, **Mark confirmed**, **Add source region**, **Remove source** and **Show source** from the menus, and confirmed that cancelling a cloud dialog sends nothing. These checks do not establish full accessibility or physical device compatibility.

## Bundled samples

All 46 selected fields matched before human correction. These are regression examples. The checks cover selected values and leave extra predictions unscored. See [input hashes](samples/manifest.json), [expected values](samples/expected.json) and [the scorer](tools/score.py). A mismatch in any of the seven files makes the scorer exit with an error.

| Input | Exact fields | Observation |
| --- | ---: | --- |
| Fixture-A.pdf and Fixture-B.pdf | 18 / 18 | Nine per plan sheet including revision, quantity and tolerance |
| Scan-A.png and Scan-B.png | 18 / 18 | Previously 16 / 18. Both bore tolerances now preserve Ø and ±. |
| Scan-A.jpg | 3 / 3 | Previously 2 / 3. The tolerance now reads Ø12 ±0.10. |
| Mixed.pdf | 2 / 2 | Native part number and scanned screw quantity |
| Heldout.pdf | 5 / 5 | Originally 4 / 5. The portrait quantity column is now a regression case. |

## Public industrial drawings

Run `uv run python tools/industrial.py` to fetch 11 public PDFs into `.work/industry`. The [manifest](samples/industrial.json) lists URLs, SHA-256 hashes and manually selected labels. The script checks each page separately and uses each prediction at most once. A match requires the same field value after removing spaces and a valid normalized box. This does not measure overlap with the true box, false positives, or completeness of the drawing.

| Group | PDFs | Sheets | Selected values recovered |
| --- | ---: | ---: | ---: |
| Development drawings used while tuning | 9 | 10 | 121 / 121 |
| Former holdout drawings, now regression cases | 2 | 2 | 38 / 38 |
| Combined | 11 | 12 | 159 / 159 |

The first run recovered 155 of 159 labels. The [Hammond enclosure](https://www.hammfg.com/files/parts/pdf/1551GFLBK.pdf) initially missed `1551GFL`, `57.80` and `31.00`. The [P1543 drawing](https://cdn-shop.adafruit.com/datasheets/P1543.pdf) missed `5.00±0.15`. Changes to title token matching, bracketed measurements and sign detection recovered those four values. The labels and original hashes were unchanged. All 11 drawings have now informed development. These figures measure regression coverage only. No independent estimate of general accuracy is available.

### Scanned valve parts list

Run `uv run python tools/valve.py` to fetch a separate [Dia-Flo catalogue](https://www.craneengineering.net/hubfs/Dia-Flo_2022.pdf#page=106), verify its hash and isolate page 106 as `.work/industry/Valve-p106.pdf`. The source exceeds the 50-sheet import limit. These checks cover the isolated page. The sources and extracted pages stay out of the ZIP.

| Measurement | Local OCR | Gemini suggestions in one live run |
| --- | ---: | ---: |
| Located rows | 20 / 20 | Used the same 20 local row boxes |
| Correct item numbers | 20 / 20 | 20 / 20 |
| Correct quantities | 20 / 20 | 20 / 20 |

The original local pass recovered 16 item numbers and 18 quantities. Rechecking narrow numeric columns improved both counts. Local OCR still garbled some names. Names and materials were unscored in both paths. The table test prints match counts and verifies that copying to a draft and closing it leaves the history untouched.

### Repeating the live checks

With the optional key and model configured, the following commands send a synthetic tolerance crop and a public table crop to Google respectively. Run the valve script first. These requests may incur charges.

```sh
FOLIO_LIVE=1 npm --prefix web test -- live.spec.ts
FOLIO_TABLE_LIVE=1 npm --prefix web test -- live.spec.ts
```

The first combined run returned HTTP 503 for the crop and the table test assumed a particular project was open. The tests now select the example explicitly. Both Chrome tests passed on the combined rerun with `gemini-4-hydrogen` using generateContent. The synthetic scan crop returned Ø12 ±0.05. The table test checked the database-backed history after closing an unsaved draft. A separate text probe to the Interactions endpoint returned HTTP 503 during high demand. The application uses generateContent for both image workflows. Results and availability can vary.

## Tolerance frames on scans

`uv run python tools/gdt.py` renders public [NIST D2MI](https://www.nist.gov/document/nist-d2mi-modelszip) drawings at 300 dpi as JPEG quality 80 and reads the frames. Labels in [gdt.json](samples/gdt.json) were read by eye. Two sheets were used while writing the reader. The others were scored without tuning on them.

| Set | Before | Symbols | Whole frames | Extra |
| --- | ---: | ---: | ---: | ---: |
| Development, 2 sheets | 0 / 10 | 10 / 10 | 10 / 10 | 0 |
| Held out | 0 / 44 | 43 / 44 | 43 / 44 | 0 |

The one miss has other text printed over the frame. These are clean renders of related drawings, not photographs or worn paper.

## Large scans

A dense A0 sheet of 16 NIST drawings at 300 dpi (14042 × 9934 pixels, 140 megapixels) was timed on an Apple M5.

| Input | Records | Time | Peak memory |
| --- | ---: | ---: | ---: |
| JPEG, alone | 138 | 72 s | 0.9 GB |
| JPEG, with three other jobs running | 138 | 102 s | 0.8 GB |
| JPEG turned a quarter, with three other jobs | 123 | 103 s | 1.0 GB |
| PDF of the same scan, with three other jobs | 136 | 107 s | 1.3 GB |

The records are counts, not an accuracy score. The check exposed three faults, now fixed with tests: a large image file was shrunk before reading, a turned sheet lost its small print, and small tolerances under large print were dropped at any size.

## Public 3D model

`uv run python tools/abc_model.py` takes one STEP model from the [ABC dataset](https://deep-geometry.github.io/abc-dataset/), cuts a Ø4 hole through its handle as revision B and runs both through import and comparison. It found exactly one added region, one added Ø4 callout and a volume drop equal to the hole. The model is downloaded, not bundled, because its copyright stays with its author. One model does not establish accuracy on others.

## Additional regression checks

- A 50-sheet import exercised a forced timeout on sheet 1, successful processing of sheet 2, a partial export, a targeted retry and a complete export. Every sheet finished once with two correctly located fields. The original IDs from sheet 2 survived recovery. A separate test rejects page 51.
- Both PNG revisions and the JPEG now have tests for the sideways 60 dimension, all four callouts by count and all four fields of all four parts rows. These assertions extend the seven-file score above.
- A paired import with different OCR masks now recalculates its visual comparison even when source bytes are identical. Repeated requests with unchanged masks reuse the result.

- Cropped vector PDFs at 0°, 90°, 180° and 270° preserved all four parts rows and the tolerance. A separate test covers pre-rotated CAD text.
- A generated 7200 × 3100 raster previously produced a duplicate partial word at a tile boundary. The test now requires exactly one intact revision label and its value.
- On both the native and scanned pairs, every seeded geometry change matched its expected type and region with intersection over union of at least 0.5. The moved feature must match both locations. Each pair has exactly four events and no extras. The same threshold applies to the screw row and tolerance boxes on both revisions. This small controlled test cannot establish localization quality on industrial drawings.
- Integration tests reject partial pairs, invalid evidence coordinates, duplicate annotations, blank reviewers and unchanged edits. They check out-of-order and ambiguous BOM parents. The browser suite covers manually adding a missed field, refreshing, and reopening the original crop. It also tests missing OCR setup guidance with a simulated service response.

## Requirement checks

Run on 2026-12-24, Apple M5, 24 GB, macOS, PostgreSQL 17.10, Tesseract 5.5.2, Python 3.12. Command for every row unless stated: `uv run pytest -q`. Inputs are named by the first eight characters of their SHA-256 in [the manifest](samples/manifest.json). Status is pass, partial, skipped or pending. A skipped check is not a pass.

| ID | Check | Input | Evidence | Status |
| --- | --- | --- | --- | --- |
| R01 | Vector PDF, multi-sheet PDF, SVG, PNG, JPEG and TIFF import, including a multi-page TIFF. Fine print on a large sheet. A sideways tolerance across an OCR tile seam read whole and once. | 2867cd12, generated sheets | test_formats.py, test_parser_resolution.py, test_realistic_large_seam | pass |
| R01+ | STEP import with views, hole sizes, volume and nested parts list. DXF import with native text, dimensions, tolerance frames and paper layouts. Local files named inside a DXF are never opened. DWG refused with the way out. | 3c63d2c7, bc70613c, generated files | test_cad.py, STEP browser workflow | pass |
| R02 | Part, revision, material, scale, units, author and date. Missing stays unknown. Leading zeros and date text kept. Prose is not a title. Ruled blocks with the label beside or above the value, on vector and 300 dpi scan. A repeated key outside the block becomes a note. | 2867cd12, 3084cb8c, b321a95f | tools/score.py 46 of 46, test_parser_titles.py, test_parser_adversarial.py | pass |
| R03 | Parts by assembly with parent paths. Same item under different parents stays distinct. Wrapped row. Header at the bottom. Header-less continuation sheet using the earlier sheet's columns, dotted items and non-numeric quantities kept and flagged. Six-column ruled table on a scan with part numbers. | 2867cd12, generated tables | test_query.py, test_parser_tables.py, test_wrapped_cell_joins_its_row_once, test_parser_adversarial.py | pass |
| R04 | Dimension, feature control frame and note located. Diameter and ± kept. Asymmetric limits parsed. Balloon told from dimension. Unknown symbol flagged. Inch, one-sided, both-negative and degree-minute limits. Fit class kept. Balloons, stacked limits and control frames on scans. | 2867cd12, generated sheets | test_parser_callouts.py, test_parser_classify.py, test_tolerances_are_queryable_with_limits_and_source, test_gdt.py, test_symbols.py | pass: symbols on scans are read by shape and stay flagged; balloons are read at JPEG quality 50 to 94 |
| R05 | Old and new quantity, material and revision. Added and removed rows. Reordered row unchanged. Unread region stays unresolved. A value repeated on several sheets counts once. A tolerance change states whether limits tightened. | 2867cd12 → 1b8821e8 | tools/score.py records 6 of 6 with 0 extra, test_bom_actual_diff_and_control, test_unfinished_and_extra_sheets_keep_the_summary_incomplete | pass |
| R06 | Added, removed and moved features. A move counts once with both places. Shift, turn and resize of the same sheet give no changes, including a skewed rescan on a larger canvas. Unrelated sheets rejected. | 3084cb8c → 3a1e6d1d, 4d3085b2, 32003a1b | tools/score.py visual 4 of 4 with 0 extra, test_alignment.py, test_public.py | pass |
| R07 | Pan, zoom, select from list or overlay, open the right revision, sheet and region, overlay aligned across zoom. | fixture pair | `npm --prefix web test`, 25 Chrome workflows and the touch workflow on three WebKit profiles | pass |
| R08 | Edit, reload, restart. Old and new value, editor, time, reason, source box. Summary recomputed. A and B independent for identical bytes. | fixture pair | test_compare.py, test_review.py, test_query.py | pass |
| R09 | Vector text parsed directly, scanned table by OCR on the same page. Only the chosen crop leaves, only after opt-in. No key still allows local review. | 566a304f, fixture | test_mixed, test_assist.py | pass with a test provider, and with the live provider in two opt-in tests |
| R10 | HTTP 429 with Retry-After, timeout, invalid reply, worker crash. Resume without duplicate rows. Finished sheets and failed regions shown apart. | fixture, 50-sheet package | test_import.py, test_assist.py, test_checkpoint.py, test_vision.py | pass |
| R11 | Every parts row and tolerance has file, revision, sheet and box. Outside-sheet and other-revision regions refused by the database. Several anchors per record. | fixture pair | tools/score.py 34 of 34 and 18 of 18 traced, test_database_rejects_bad_evidence_and_assembly_loops | pass |
| R12 | Fresh start serves viewer, API, database and worker. Checks use the real pipeline and fail on a wrong expected value. Architecture documented. | all samples | test_score_fails_on_jpeg_regression, test_change_score_fails_on_a_wrong_label, ARCHITECTURE.md | pass: the archive was unpacked into a new folder with spaces in its path, installed with `./scripts/setup` against a separate database, and passed the Python, browser and scorer checks there |

### Scorer output

`uv run python tools/score.py`, raw results before any correction:

```
vector pair: visual 4/4 found, 0 extra · records 6/6 found, 0 extra · region overlap 0.79 · 34/34 rows and callouts traced · 1.4 s
scan pair: visual 4/4 found, 0 extra · records 6/6 found, 0 extra · region overlap 0.63 · 18/18 rows and callouts traced · 6.5 s
shifted control: 0 false changes
peak extraction memory 292 MB
```

A change counts only with the right type and, for regions, an overlap of at least 0.5 with its label in [labels.json](samples/labels.json). Extra predictions fail the run. Precision and recall are both 1.0 on these two pairs. Two pairs cannot establish accuracy on other drawings.

### Not run or limited

- The two live Gemini tests ran once with the consent dialog, before the last fix to sheet pairing. Queued cloud readings for a whole project were checked with a test provider only.
- Offline restart: with outside network access blocked and no key, the server was killed while four imports were unread. Every sheet finished after the restart and an earlier correction kept its old and new value. Stopping the server with Ctrl+C during a read uses up one of that sheet's three tries.
- Tolerance frames set vertically in a vector drawing are read as separate cells, not one frame. A bare single-digit dimension is kept only on a straight dimension line with filled arrowheads or extension lines.
- `tools/industrial.py` measures recall on selected labels only, not precision.
- The A0 timing is one dense sheet on one fast computer. A slower computer may come close to the 270 second limit.
- No live deployment was made. The brief lists it as optional.
- STEP angled holes and embedded PMI are not listed. DWG is not read.
- Perspective distortion and turns beyond 15 degrees are rejected, not corrected.
- A browser workflow that failed now and then exposed a viewer fault. Until the server had paired the sheets, the viewer paired them by position and could briefly show the wrong sheet of revision B. A row selected in that moment was lost. The viewer now waits for the pairing, and a workflow with a delayed answer covers it. The full Chrome suite then passed twice in a row.

## Provenance

The mechanical data was created specifically for Folio. The 120 × 60 × 10 mm plate solids were generated with FreeCAD 26.3 using tools/cad.py. Their bores were inspected in the source geometry and STEP bounds checked on import. The locator center shifts from x = 80 to 88 mm. The drawings were authored separately with tools/make_samples.py. Tolerances, names and BOM entries are illustrative. tools/heldout.py generates the portrait layout. The model alone cannot validate a printed tolerance.

Public sample: [FloorPlanCAD, Voxel51 distribution](https://huggingface.co/datasets/Voxel51/FloorPlanCAD), data/0000-0009.png, Fan et al. The unmodified file and an edited revision are in [samples/public](samples/public/NOTICE.md) with attribution and both licence labels the dataset card carries. Revision B erases one stair tread, relocates one round symbol and adds one rectangle. `uv run python tools/public_sample.py` rebuilds B from the edit log and runs both files through upload, OCR and comparison offline. The run found exactly one removed, one moved and one added region with overlaps of 0.84, 0.69 and 0.64 against the labeled boxes, and zero record changes. Two one-sided OCR detections on identical pixels stay separately reviewable. The sample has no title block or parts list, so it tests visual comparison only. Three controlled edits on one floor plan do not establish accuracy on other floor plans.
