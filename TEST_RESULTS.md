# Verification record

Tested locally on Apple Silicon. Inputs are identified by samples/manifest.json. Run the commands in README.md. Results below are fixture measurements before human corrections. The scorer checks selected fields, not the accuracy of the entire document.

| Input | Exact fields | Observation |
| --- | --- | --- |
| Fixture-A.pdf and Fixture-B.pdf | 18 / 18 | Nine per plan sheet, including revision, quantity and tolerance |
| Scan-A.png and Scan-B.png | 16 / 18 | OCR substituted @ for diameter and + for plus-minus. Check each tolerance against its crop. |
| Scan-A.jpg | 2 / 3 | Same symbol failure |
| Mixed.pdf | 2 / 2 | Native part number and scanned screw quantity |
| Heldout.pdf | 4 / 5 first run, 5 / 5 after fix | The final quantity column was lost. This is now a regression case, no longer unseen. |

## Evidence by requirement

- R01–R04. Native, JPEG, PNG and mixed samples exercised. The rotated native tolerance passes. General rotated scans, dense symbols, split rows and maximum-size packages remain unverified.
- R05–R06. In the clean pair the visual engine reports one move, one removal and two additions. The translated scan produces zero visual and zero structured changes. Tests exercise mismatched sheet confirmation, nested item edits and assembly-scoped matching. Chrome displays six field differences on the plan sheet. Other shapes and scans can produce false matches.
- R07–R08. Chrome tests load image tiles, save an edit, reload history, import a single file and request an optional model preview. API tests reject stale edits and return a source PNG. Manual overlay inspection supplements these tests. No general box-overlap score is claimed.
- R09–R10. A simulated 429 waits for the indicated delay before a successful reply. Lease expiry is simulated in SQLite and stale completion is rejected. Live Gemini, a physical crash during OCR, and prolonged outage tests remain unverified.
- R11–R12. Normalized coordinates are checked on clean plan records. Export and packaging tests cover partial labels and private-file exclusions. Repeat the clean installation after dependency changes.

## Provenance

The mechanical data was created specifically for Folio. The 120 × 60 × 10 mm plate solids were generated with FreeCAD 26.3 using tools/cad.py. Their bores were inspected in the source geometry and STEP bounds checked on import. The locator center shifts from x = 80 to 88 mm. The drawings were authored separately with tools/make_samples.py. Tolerances, names and BOM entries are illustrative. tools/heldout.py generates the portrait layout. The model alone cannot validate a printed tolerance.

Public experiment: [FloorPlanCAD, Voxel51 distribution](https://huggingface.co/datasets/Voxel51/FloorPlanCAD), data/0000-0009.png, Fan et al. The card and metadata differ on licensing. Source and derivative are excluded from the archive. After confirming permission for your use, run `uv run python tools/public_sample.py` to fetch a hash-checked local copy and add a rectangle at (480, 480)–(540, 525). The local run identified one added region and no other changes. This tests geometry only.
