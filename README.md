# Folio · Engineering drawing review

Review two drawing revisions in a browser, trace a changed value back to its source and save corrections locally.

![Example showing moved, added and removed features and changes to the parts list](docs/review.png)

## Start on macOS

Use a trusted workstation with [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js with npm](https://nodejs.org/en/download) and [Tesseract with English data](https://formulae.brew.sh/formula/tesseract). Tested with Python 3.12 managed by uv, Node 26, npm 11 and Tesseract 5.5.2. Installation downloads locked packages. From this directory run

```sh
./scripts/setup
./scripts/start
```

Open [Folio](http://127.0.0.1:8042). Set PORT to change the loopback port. After installation the core review runs locally without internet, Docker, credentials or a CAD program. Press Ctrl+C to stop. The [REST API](http://127.0.0.1:8042/docs) is available while running.

## Two-minute walkthrough

1. On first launch the two fixture PDFs load automatically. Check the sheet selectors. Sheet 01 appears on page 1 of A and page 2 of B.
2. Select **Moved feature**, then **Split** to inspect the locator. **Overlay** shows A as a faint layer. Drag to pan, scroll to zoom and use the fit button to reset. Use the eye to hide highlights.
3. Find the screw count in **Changes**. Open **BOM** and select the socket cap screw. Compare the source crop with the quantity. Record a correction with a name and reason. Refresh, then inspect **History**. To start again use **Import → Load fresh example**.
4. Use **Fields** for title data and callouts. Select A or B before editing. In split and overlay modes the records panel edits B. Choose **Export** to download the project JSON, all BOM occurrences in CSV, or an HTML report of the current pair with a project record appendix.
5. Import Scan-A.png and Scan-B.png as two revisions. Verify OCR symbols manually. Test Shifted.png against Scan-A.png for a translation control. Import a single PDF for standalone extraction. Reuse a project name to append another revision. Verify manual sheet choices before relying on differences.

Optional **STEP** opens a separate 25 MB preview with orbit, zoom, bounds and solid count. Tested with [FreeCAD](https://www.freecad.org/download/) 26.3 on Apple Silicon. The bridge uses the bundled Python under /Applications/FreeCAD.app/Contents/Resources. Set FREECAD_RESOURCES for a different bundle location. Try samples/Plate-B.step.

Optional vision requires GEMINI_API_KEY and GEMINI_MODEL in the server environment. Selecting **Suggest from crop** and confirming transfers that region to Gemini. Never enable it for confidential drawings without authorization. Suggestions require human review.

## Verification

```sh
uv run pytest -q
uv run python tools/score.py
npm --prefix web test
```

The browser tests require Google Chrome and port 8049. They use temporary storage. See [test results](TEST_RESULTS.md) and [architecture](ARCHITECTURE.md) for real limitations. Sample inputs are synthetic. No manufacturing approvals are implied.

Uploads, OCR caches and history remain in .data. Set REVIEW_HOME to a new empty directory before launch for a separate workspace. To reset, stop both processes and move the old directory to private backup storage. Never publish it. This single-user local prototype has no authentication. Use trusted files only.
