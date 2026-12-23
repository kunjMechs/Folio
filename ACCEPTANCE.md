# Drawing review acceptance checks

This plan lists the original checks and additional engineering targets. See [the verification record](TEST_RESULTS.md) for measured results and remaining gaps. The requirements describe capabilities. The examples, numerical thresholds and build order below are engineering choices.

## Build order

1. **Prepare the evidence.** Include at least one attributed FloorPlanCAD sample and a modified B version with an edit log. Prepare a separate mechanical A/B pair with known title fields, a nested parts list and dimension callouts. Include native, scanned and mixed-content versions. Record hashes, source links, licensing, sheet IDs, expected values, regions and changes before tuning. Hold back a different layout for a separate evaluation.
2. **Prove one complete comparison.** Import both mechanical PDFs asynchronously. Store source-linked results in PostgreSQL. Show a quantity change from 4 to 6 and a moved feature. Open both source regions, correct a misread value, reload and verify the revised comparison and audit history.
3. **Handle difficult drawings.** Test dense tables, rotated text, tiny notes, vector blocks, bubble labels, noisy scans, repeated items and reordered sheets. Run the public sample comparison. Measure false changes on unchanged sheets.
4. **Exercise failure paths.** Interrupt processing, simulate provider throttling and verify recovery. Run the opt-in vision path on a public crop when credentials are available. Record mock and live results separately.
5. **Package and reproduce.** Start from an empty data directory, follow the README, run the known-field tests and reproduce the comparison. Include ARCHITECTURE.md, the actual A/B inputs, answer keys and test results. Keep STEP inspection, hosted deployment and extended report formats outside the required release checks.

## Evidence for each requirement

| ID | Capability | Observable pass condition |
| --- | --- | --- |
| R01 | Multiple formats and fine detail | Open a vector PDF, multi-sheet PDF, PNG and JPEG. Read a tiny revision note and tolerance at high zoom. Extract a rotated note spanning a crop boundary exactly once. |
| R02 | Title block | Verify part number, revision, material, scale, units, author and date individually. A missing field stays unknown. Preserve leading zeros and original date text. |
| R03 | Queryable BOM | Query item number, name, quantity and material or specification by assembly. Traverse parent-child records. Keep identical item numbers under different parents distinct. Preserve a wrapped row across cells and a table continued on another sheet. |
| R04 | Dimensions and notes | Locate a dimension, a geometric tolerance and a manufacturing note. Preserve diameter and tolerance signs, asymmetric limits and units. Distinguish a numbered balloon from a dimension. Flag uncertain symbols. |
| R05 | Structured comparison | Report old and new values for quantity, material and revision. Detect an added and a removed row. A reordered row is unchanged. A blank OCR result on a damaged region remains unresolved. |
| R06 | Visual comparison | Find added, removed and moved features in a controlled pair. A move links both locations and counts once. Global scan shift and page reordering produce no local changes. Reject an unreliable alignment. |
| R07 | Interactive review | Pan and zoom. Select a BOM row, callout and changed region from either list or overlay. Open the right revision, sheet and region. Verify the overlay remains aligned at multiple zoom levels. |
| R08 | Corrections | Edit a field, reload and restart the app. Check old and new values, editor, time, reason and evidence. Recompute the change summary. Changing A must leave B intact even for identical source bytes. |
| R09 | Hybrid processing | Parse readable vector text directly. OCR a scanned table on the same page. For an ambiguous crop, inspect the outbound request with a test provider. Verify only the intended region leaves the machine with opt-in. No key must still permit local review. |
| R10 | Resilience | Simulate HTTP 429 with Retry-After, a timeout, an invalid response and a worker crash. Resume unfinished work without duplicate records. Show successful sheets and failed regions separately. |
| R11 | Traceability | Every stored BOM occurrence and tolerance has a valid file, revision, sheet and region. A region from another revision or outside the sheet fails validation. Retain multiple anchors for split evidence. |
| R12 | Reproducibility | A fresh local start serves the frontend, API, database and worker. Automated checks use the real pipeline on included files and fail on a deliberately incorrect expected value. Document resolution, cropping, vector parsing, coordinate transforms, comparison, dense-sheet limits and scaling. |

## Additional release checks

These checks apply to the chosen design. Keep the source requirements R01–R12 separate from enhancements.

| Check | Required evidence |
| --- | --- |
| Clean launch | Unpack the actual distribution into a fresh path with spaces. Follow the README using locked dependencies. Create an empty PostgreSQL database and verify automatic schema initialization without FreeCAD, Docker or a cloud key. After setup disable external access, load both samples and restart. |
| Single input | Upload only A. Inspect its title and BOM, correct a value and reload. Adding B later preserves the correction and raw evidence. |
| Independent labels | Record manual inspection of exported pages and the source geometry check. Name the tool used. Mark optional FreeCAD and live AI tests as skipped if unused. A skipped test never counts as a pass. |
| Negative controls | Reject malformed, oversized and unsupported files with clear recovery steps. A mismatched part requires explicit confirmation. Stale edits must preserve the newer correction. |
| Resource use | Record file sizes, page count, image dimensions, machine, elapsed time, peak memory, retries and provider calls. Test at the configured limit and just above it. State observed failure limits. |
| Delivery hygiene | Check archive contents and extracted metadata. Exclude credentials, private documents, logs, local databases, cached uploads and build environments. Verify source permissions, third-party notices and sample hashes. |
| Optional features | Open exported files and verify corrected values, missing data warnings and safe spreadsheet text. Test STEP separately with known geometry. Do not advertise unsupported features. |

## Demonstration and results

1. Start with a fresh project. Import the packaged mechanical A/B pair and open a completed sheet while another processes.
2. Inspect the fastener quantity change from 4 to 6, the material change and the tighter bore tolerance with the nominal diameter unchanged. Select each source region in A and B.
3. Locate the moved feature. Compare the shifted control and show the absence of false local moves. Use the public floor plan to demonstrate a different drawing style.
4. Correct a value, reload, open its audit entry and demonstrate that raw results remain available. Show a controlled retry and the incomplete state of an unreadable region.

Record each check in TEST_RESULTS.md with ID, input hash, command or manual steps, expected and observed behavior, evidence path and status (pass, fail, blocked or skipped). Include failed cases in the summary. Do not mark the core ready with unresolved R01–R12 failures or missing evidence. Distinguish simulated provider tests from live tests.

## Proof rules

**Coordinates.** Define the canonical sheet as the visible page after crop and rotation, with origin at top left. Store original dimensions and the transform from source space. Map tile pixels back through their crop, render scale and OCR rotation into canonical space. Normalize by canonical width and height. Keep A-to-B alignment separate. Test all four right-angle rotations and a nonzero PDF crop origin. Require a round trip within one source pixel at test resolution. Separately check the actual detected box against the labeled region so a reversible but incorrect mapping cannot pass.

**Recovery.** Checkpoint each region independently. Commit its evidence and completion state together. Kill the worker after one region commits and before the next finishes. On restart, verify completed regions are reused, expired leases are reclaimed and a stale worker cannot overwrite newer work. Count external attempts separately from committed results. A network timeout may cause a repeat request.

**Accuracy.** Match predictions to labels one-to-one within the same revision, sheet and record type. For labeled regions require intersection over union of at least 0.5. Count a wrong value or missing prediction as a miss and report extra predictions separately. Report exact field matches divided by expected fields, plus precision and recall by change type. Score before human corrections. Require every labeled key field and seeded change on the clean reference pair, zero false changes on the unchanged control and complete source references for every stored row and tolerance. Publish scanned and held-out results separately with counts and failure examples. These are proposed checks, not measured performance.
