# Verification record

Tests ran locally on Apple Silicon. The release was installed from the ZIP into a fresh directory with a space in its path. Run the three verification commands in [README.md](README.md) from the project root. The default suite covers 67 Python tests and ten Chrome workflows. Two additional live tests require explicit opt-in.

Database tests ran on PostgreSQL 17.10. Four concurrent workers claimed two sheets exactly once each. A locked first job allowed a worker to claim the second sheet. A nonnumeric corrected quantity retained its text and set the numeric parts column to null. Browser and API tests use isolated schemas.

The bundled viewer also launched with `uv run --frozen python folio.py` in a separate clean directory without Node modules or a key. Chrome loaded the default comparison and the region selection control. The standalone report rendered all 17 embedded source crops.

## Interface checks

Four additional Chrome workflows cover stable numbering and keyboard navigation, small screens and dialogs, source comparison through to the correction form, and overlay opacity, zoom reset and focus restoration. The automated suite skips provider calls unless explicitly enabled.

During the interface review, a Chrome layout check covered 14 viewport sizes from 320 to 1920 pixels wide. The sample at fit zoom had no measured horizontal overflow in its main controls and no overlap between the drawing and its floating controls. An axe-core 4.14.1 scan reported zero violations in 11 tested states including the initial comparison, import, export, STEP, the four inspector tabs, split view, paper view and a compact viewport. These checks do not establish full accessibility or physical device compatibility.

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
| Final drawings held back from tuning | 2 | 2 | 34 / 38 (89.5%) |
| Combined | 11 | 12 | 155 / 159 (97.5%) |

The [Hammond enclosure](https://www.hammfg.com/files/parts/pdf/1551GFLBK.pdf) returned 22 of 25 selected values. It missed `1551GFL`, `57.80` and `31.00`. The [P1543 drawing](https://cdn-shop.adafruit.com/datasheets/P1543.pdf) returned 12 of 13 and missed `5.00±0.15`. Verify critical dimensions directly against the drawing even when nearby values look correct.

### Scanned valve parts list

Run `uv run python tools/valve.py` to fetch a separate [Dia-Flo catalogue](https://www.craneengineering.net/hubfs/Dia-Flo_2022.pdf#page=106), verify its hash and isolate page 106 as `.work/industry/Valve-p106.pdf`. The source exceeds the 50-sheet import limit. These checks cover the isolated page. The sources and extracted pages stay out of the ZIP.

| Measurement | Local OCR | Gemini suggestions in one live run |
| --- | ---: | ---: |
| Located rows | 20 / 20 | Used the same 20 local row boxes |
| Correct item numbers | 16 / 20 | 20 / 20 |
| Correct quantities | 18 / 20 | 20 / 20 |

Local OCR garbled some names. Names and materials were unscored in both paths. The table test prints match counts and verifies that copying to a draft and closing it leaves the history untouched.

### Repeating the live checks

With the optional key and model configured, the following commands send a synthetic tolerance crop and a public table crop to Google respectively. Run the valve script first. These requests may incur charges.

```sh
FOLIO_LIVE=1 npm --prefix web test -- live.spec.ts
FOLIO_TABLE_LIVE=1 npm --prefix web test -- live.spec.ts
```

Both Chrome tests passed in the earlier live verification with `gemini-4-hydrogen` using generateContent. The synthetic scan crop returned Ø12 ±0.05. A separate text probe to the Interactions endpoint returned HTTP 503 during high demand. The application uses generateContent for both image workflows. Results and availability can vary.

## Additional regression checks

- Cropped vector PDFs at 0°, 90°, 180° and 270° preserved all four parts rows and the tolerance. A separate test covers pre-rotated CAD text.
- A generated 7200 × 3100 raster previously produced a duplicate partial word at a tile boundary. The test now requires exactly one intact revision label and its value.
- On both the native and scanned pairs, every seeded geometry change matched its expected type and region with intersection over union of at least 0.5. The moved feature must match both locations. Each pair has exactly four events and no extras. The same threshold applies to the screw row and tolerance boxes on both revisions. This small controlled test cannot establish localization quality on industrial drawings.
- Integration tests reject partial pairs, invalid evidence coordinates, duplicate annotations, blank reviewers and unchanged edits. They check out-of-order and ambiguous BOM parents. The browser suite covers manually adding a missed field, refreshing, and reopening the original crop. It also tests missing OCR setup guidance with a simulated service response.

## Evidence by requirement

- R01–R04. Native, JPEG, PNG and mixed samples passed the selected checks. Tests rotate the PNG by 90°, 180° and 270° and verify the tolerance position and four rows. Dense symbols, split rows and performance at the maximum package size remain open checks.
- R05–R06. The clean pair reports one move, one removal and two additions. The translated control has zero visual and structured changes. Tests exercise mismatched sheet confirmation, nested item edits and assembly-scoped matching. The plan sheet shows six field differences. Large rotation and changes of scale require manual review.
- R07–R08. Chrome exercises tiles, corrections, history after reload, a single-file import and model preview. API tests reject stale edits, isolate identical revisions and return a source PNG. General box overlap across arbitrary layouts remains unmeasured.
- R09–R10. Mock tests cover provider throttling, retry limits and malformed results. A separate process exits after claiming work. A second sheet completes, the test forces lease expiry and the first sheet recovers without duplicate parts. Stale completion is rejected. Prolonged outages and power loss during a database write remain untested.
- R11–R12. Tests check normalized boxes, per-file source names in multi-file exports, incomplete reports, a 51-page rejection and private-file exclusions. The local server requires a trusted workstation.

## Provenance

The mechanical data was created specifically for Folio. The 120 × 60 × 10 mm plate solids were generated with FreeCAD 26.3 using tools/cad.py. Their bores were inspected in the source geometry and STEP bounds checked on import. The locator center shifts from x = 80 to 88 mm. The drawings were authored separately with tools/make_samples.py. Tolerances, names and BOM entries are illustrative. tools/heldout.py generates the portrait layout. The model alone cannot validate a printed tolerance.

Public experiment: [FloorPlanCAD, Voxel51 distribution](https://huggingface.co/datasets/Voxel51/FloorPlanCAD), data/0000-0009.png, Fan et al. The card and metadata differ on licensing. Source and derivative are excluded from the archive. After confirming permission for your use, run `uv run python tools/public_sample.py` to fetch a hash-checked local copy and add a rectangle at (480, 480)–(540, 525). The script imports the two PNGs into a temporary PostgreSQL schema, runs both extraction jobs and checks the JSON export. The local run found the added region at [0.474, 0.474, 0.547, 0.532] and zero record changes. Two one-sided OCR detections appeared on identical pixels and remain separately reviewable. This controlled edit tests a specific region, without establishing accuracy on other floor plans.
