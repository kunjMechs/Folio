# Engineering drawing review

This is the original plan. STEP and DXF import were added later and are described in [ARCHITECTURE.md](ARCHITECTURE.md).

## Decision and scope

A manufacturing engineer receives a revised drawing package. Before updating a purchase order, they need to establish which quantities or specifications changed, where geometry moved, and which details still need confirmation. The output is a reviewable change report. The system never authorizes fabrication or writes to procurement systems.

The required release covers 2D vector PDF exports, multi-page technical PDFs and high-resolution PNG/JPEG scans. STEP inspection is a separate extension after the 2D checks pass. See [Acceptance checks](ACCEPTANCE.md) for the build sequence and evidence required at each step. A drawing-only system would have the smallest install but would leave engineers opening another tool to inspect supplied models. A 3D-first system would expose solid geometry while leaving manufacturing notes and BOMs on separate sheets. The combined approach keeps the complete drawing workflow independently runnable and confines the CAD dependency to an optional service.

## Delivery priorities

The core release is a local 2D application. A vector CAD export here means PDF. Native DWG, DXF, SVG and editable CAD models are outside the initial import contract. Use PNG for the public floor plan. State the supported inputs in the upload control and return format-specific guidance on rejection. Never imply that a PDF export exposes the original CAD feature tree.

| Priority | Deliverable | Completion evidence |
| --- | --- | --- |
| Core | Upload, extract, compare, inspect, correct and recover across multiple sheets | [R01–R12](ACCEPTANCE.md) with matched source regions, actual test inputs and repeatable checks |
| Review aids | CSV, JSON, printable report and short recorded or illustrated walkthrough | Reopen exports, verify corrections and display partial status |
| Extension | STEP inspection or hosted deployment | Separate smoke test, documented operating limits and no dependency from the core workflow |

The implementation team owns setup, obtaining samples, checking rights, preparing expected results, running tests, documenting failures and validating a clean delivery. Do not require the operator to author drawings or supply API credentials.

## Tooling and independent validation

Run the source build with Python 3.12 managed by uv, Node.js and npm, PostgreSQL with Psycopg 3, Tesseract with English data and a current browser. Pin project dependencies in uv.lock and package-lock.json. Record tested versions. First installation may use the network. After setup, local processing, sample loading and the core demo must work offline. Bundle viewer assets locally. Check OCR language availability separately from executable presence.

[FreeCAD](https://www.freecad.org/download/) is recommended for authoring or inspecting mechanical examples. Keep it outside the application process. A CAD author can verify an edited hole position or nominal dimension against the model, then inspect the exported sheet separately for the printed tolerance, title block and parts list. The printed drawing controls the extraction answer key. If no CAD workstation is available, use dimensioned source geometry and a second PDF viewer for manual checks. Record the actual method in the sample manifest. Never claim a CAD cross-check that was skipped.

Use an independently authored drawing layout for the held-out check. Compare raw predictions against frozen labels before showing corrected values. See [research notes](RESEARCH.md) for data choices.

## Review journey

1. Create a local project. Upload one drawing package for extraction or add two revisions for comparison. Each package accepts one multi-page PDF or an ordered set of PNG/JPEG sheets, plus an optional STEP companion. Keep immutable originals, content hashes, page order and user labels. Show detected and supplied revision codes separately. Flag mismatched part numbers or identical inputs before comparison.
2. Show progress by sheet. Allow completed results to open while other sheets process. Pair sheets by unique drawing ID and sheet number, then suggest visual matches. Require manual confirmation of ambiguous pairs and mismatched parts. Support unpaired additions and removals.
3. Start with a summary of changed records, visual regions, unresolved matches and failed sheets. Selecting a change opens both source locations. A missing value on an unreadable sheet is unknown. A completed OCR job alone cannot establish absence. Require a matched, legible region with corroborating visual evidence of removal or explicit reviewer confirmation. Check for moved or renumbered items first.

    Project / A → B                  2 of 3 sheets ready      Export review
    Sheet list     | Linked A and B views, overlay or blink | Changes / BOM / History
    01 Housing     | Highlight source row in each revision   | Fastener quantity 4 → 6
    02 Assembly    | Pan, zoom, fit, show or hide overlays   | Verify • Correct • Flag

4. Let the reviewer navigate between a BOM tree, pins, title fields, dimensions and manufacturing notes. Show original text, method and evidence alongside each value. Make every pin keyboard accessible via its list entry. Provide manual region selection for missed records and allow incorrect matches to be split or paired.
5. Keep corrections as append-only events with reviewer name, UTC time, reason, previous and new values, source anchor and record version. Reject stale writes. Undo creates a compensating event. Recompute affected comparisons and invalidate prior verification on edit. A rerun creates a new extraction version and suggests carry-forward only for unchanged evidence, subject to confirmation.
6. Export effective BOM CSV and a printable HTML change report with side-by-side evidence crops, source names, page and region references, unresolved issues and revision IDs. Include machine-readable JSON with the audit history and extraction versions. For paired comparisons, mark reports incomplete until all sheets succeed, matches are resolved and flagged items and changes are reviewed. For a single revision, enable extraction review and BOM export without requiring a second file. A reviewed report records human review only.

## Implementation choices

Use React and TypeScript with tiled images and CSS overlays, Python FastAPI and PostgreSQL with foreign keys and row locks. After creating the database, launch the bundled viewer and API with `uv run --frozen python folio.py`. A worker thread runs each sheet extraction in a child process. Bind locally and use a named reviewer for this single-user release. Names provide attribution without identity verification. Keep uploads and derived files in a private local data directory. No public deployment or external transmission by default.

- Store projects, revisions, files, sheets, runs, stage attempts, evidence, title values, BOM items, annotations, matches, changes, reviews and correction events separately. Use a stable row ID per occurrence. Treat revision, assembly path and item number as a matching hint. Keep repeated occurrences and their source links distinct. Use parent foreign keys and reject cycles. Parse hierarchy from explicit parent columns, dotted IDs or clear indentation. Keep ambiguous parents unresolved. Retain raw strings alongside parsed quantities, units and tolerances.
- Provide REST endpoints for projects, multipart imports, status, tiles, records, sheet pairing, comparisons, corrections, retries and exports. Poll project status while sheets are queued or running. Use database transactions for edits and enqueue work in the same PostgreSQL transaction using a jobs table with atomic lease acquisition. The database owns stage state. Cache reusable artifacts by file hash, sheet, region, stage, input version and settings within each project. Scope persisted findings and edits to the revision and run, even if A and B contain identical files. Recover expired worker leases, retry transient failures with bounded backoff and jitter, respect Retry-After and expose manual retry after exhaustion. Log duration, error code and request ID without drawing contents.
- Validate signatures and decoding, cap uploads initially at 100 MB per package, 50 sheets and 100 megapixels per image. Reject encrypted or malformed inputs with actionable errors. Isolate parsers with resource limits and no network. Escape report text and protect CSV cells against spreadsheet formulas. Provide project deletion covering artifacts, jobs and records.
- Preserve vector text, linework and rotated spans with PyMuPDF. Retrieve high-resolution tiles on demand. Detect table grids and aligned words, map column aliases and merge wrapped rows. Parse part number, revision, material, scale, units, author and date. Extract item, name, quantity and material/specification. Detect dimensions, tolerance signs, geometric control frames and notes. Flag unsupported symbols and low-confidence readings.
- Inspect raster areas even on searchable pages. Run local Tesseract OCR on overlapping native-resolution or 300 dpi crops with rotation retries. Reconcile overlap by text and location. Store the original sheet coordinates, orientation, crop transform and normalized top-left boxes or polygons. Invert crop, rotation and scale transforms before display. Never overwrite original coordinates with alignment transforms.
- Optional cloud vision uses explicit project opt-in, a configured Gemini key and selected ambiguous crops only. Validate structured replies against schema and crop bounds. Keep suggestions unverified. Cache successful responses, limit requests and cost per run, and fall back to local review on quota errors. A missing key never blocks local operation.
- Align corresponding sheets using stable line features and robust rotation, translation and scale estimation. Reject poor alignment and offer manual landmark alignment. Compare vector primitives where available and tiled raster masks otherwise. Suppress scan noise and group connected regions. Match similar removed and added shapes by appearance and displacement to propose moves. Keep ambiguous moves unconfirmed. Separate text changes from geometric regions without hiding the original overlay. Match BOMs by assembly path and item, cross-check part identity and flag renumbering. Compare normalized units only when explicit.
- Optional STEP service uses Open Cascade to produce a tessellated preview, model bounds and solid count. Provide orbit, zoom and fit. Display source units when known. Treat a model as a companion to a revision. Exact solid differencing, inferred manufacturing tolerances and automatic 2D-to-3D correspondence are out of scope.

## Release evidence

Freeze test inputs first. Deliver a thin end-to-end workflow from two uploads through comparison, linked evidence and persisted correction. Then test scans, geometry and fault recovery before adding exports or STEP inspection. Keep the default demo offline. Include setup, reset, test commands, fixture provenance, a short walkthrough and ARCHITECTURE.md covering trade-offs, dense sheets, OCR ambiguity, PostgreSQL storage, shared object storage and distributed workers for concurrent teams and production access controls.

Use attributed FloorPlanCAD examples with documented edits for visual changes, plus independently labeled mechanical A/B files in native and scanned forms. Include a nested assembly, repeated item numbers, changed quantity 4 to 6, material substitution, rotated tolerance, reordered sheets and unchanged shifted controls. Keep expected values separate from parser code. Include a known-dimension STEP fixture for the optional profile.

Release checks require exact expected key fields on the clean fixture, correct sheet and region for every expected row and tolerance, all seeded change types and zero changes on the unchanged control. Test overlay alignment across zoom levels, correction persistence, stale edits, restart, simulated throttling, corrupt inputs, partial exports and deletion. Report per-format field accuracy, missed and extra changes, region overlap, latency and peak memory with sample counts and hardware. Publish failures alongside successes. Fixture results cannot establish general industrial accuracy.

The builder may choose component libraries, worker concurrency, thresholds and tile sizes using measured fixture results. Keep a small held-out set for final checks.

## Matching and test ownership

Automatically compare all title fields by field name. Match dimensions, tolerances and notes by aligned position, feature or leader anchor, annotation type and surrounding text. Present paired old and new values as structured changes, including a tolerance-only change when the nominal dimension stays fixed. A visual highlight alone is insufficient for a recognized record. Show conflicting candidates for manual pairing. Test a changed date, tolerance and note as well as an unchanged callout moved by page alignment.

The implementation team owns acquiring, attributing and modifying public samples and creating mechanical fixtures. Prepare the answer key from the rendered source before parser tuning, check it against the source separately and freeze it with file hashes. Reserve a different layout for held-out evaluation. Disclose generated examples and the labeling method. No external annotator or customer files are assumed.


## Implemented comparison workspace

The local example opens in split view on a workstation layout: toolbar, drawing, properties panel and a resizable data grid. The grid groups geometry before record changes, with stable numbered boxes, paired source crops, keyboard navigation and a correction form that opens in the properties panel. The overlay prints A in red and B in green so unchanged ink reads black. The same order is used in the printable report. Field and parts filters narrow the drawing and grid together. On compact screens the grid and properties sit below the drawing. See README.md for current controls and ARCHITECTURE.md for the implemented boundaries.
