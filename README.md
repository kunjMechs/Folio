# Folio · Engineering drawing review

Review two drawing revisions in a browser, trace a changed value back to its source and save corrections locally.

![Example showing moved, added and removed features and changes to the parts list](docs/review.png)

**Preview without installing anything.** Open [the sample report](docs/example.html) in a browser. It contains both sides of the bore tolerance change, the screw quantity change from 4 to 6, and the source regions for each visual change.

## Start from the ZIP

Unzip the folder. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and start a local PostgreSQL server. The tested database version is PostgreSQL 17.10. On a new Homebrew installation, use `brew install postgresql@17` and `brew services start postgresql@17`. Use the PostgreSQL command line tools on your PATH.

On the first run, create an empty database owned by your local PostgreSQL login. Skip this step if your Folio database already exists.

```sh
createdb folio
```

By default, Folio connects to `dbname=folio` using your normal PostgreSQL connection settings. To select a dedicated login or a different database, set `FOLIO_DATABASE_URL` in the server environment or a private `.env` in the project root. For example, with an existing local login named `folio_app`, use `FOLIO_DATABASE_URL=postgresql://folio_app@127.0.0.1:5432/folio`. Supply authentication through the local PostgreSQL configuration or a private password file. The login needs permission to create tables in the database. Tests and packaging also create temporary schemas.

From inside `Folio`, start the viewer, API and worker. The launcher initializes the schema automatically.

```sh
uv run --frozen python folio.py
```

Open [Folio](http://127.0.0.1:8042). The example loads automatically. Give the four sheets a few seconds to finish. The plan should show **4 visual changes and 6 record changes**. Press Ctrl+C to stop.

- The first run downloads Python 3.12 and locked dependencies if needed. The ZIP includes the built web application and dependency notices. The vector demo works without Node, a CAD program or a Gemini account.
- Scans, mixed PDFs and outlined text require [Tesseract](https://formulae.brew.sh/formula/tesseract) with English data on PATH. On macOS run `brew install tesseract`. Run `tesseract --list-langs` and check for `eng`. Restart Folio after installation and retry failed sheets.
- Check [service availability](http://127.0.0.1:8042/api/health) and [REST API documentation](http://127.0.0.1:8042/docs) while running. If the port is occupied, set the `PORT` environment variable before starting.
- Tested on Apple Silicon macOS. The Python launcher is designed to run without a shell script. Other operating systems have not been verified.

## Two-minute walkthrough

1. On first launch the two fixture PDFs load automatically. Check the sheet selectors. Sheet 01 appears on page 1 of A and page 2 of B.
2. Select **Moved feature** and compare the two source crops. Switch to **Split** to inspect the move in context. Use **Geometry** or **Records** to narrow the list. The up and down arrows step through results. Numbered pins match the HTML report even after filtering.
3. Select **Socket cap screw** in **Changes** and choose **Review source**. You can also reach the row from **BOM**. Compare the source crop with the quantity. Record a correction with a name and reason. Refresh, then inspect **History**. To start again use **Import → Load fresh example**.
4. Use **Fields** for title data and callouts. Select A or B before editing. In split and overlay modes the records panel edits B. Choose **Export** to download the project JSON, all BOM occurrences in CSV, or an HTML report of the current pair with a project record appendix.
5. Import Scan-A.png and Scan-B.png as two revisions. Verify OCR symbols manually. Test Shifted.png against Scan-A.png for a translation control. Import a single PDF for standalone extraction. Reuse a project name to append another revision. Verify manual sheet choices before relying on differences.

![The selected feature in both revisions and its two original source regions](docs/comparison.png)

**Inspect the drawing.** The example opens in blueprint view. Use **Paper** to restore the original colors. Select **A** or **B** and hide the pins with the eye icon to inspect a single unaltered revision. In **Overlay**, adjust A opacity to control the earlier layer. Drag to pan, scroll over a detail to zoom, and use **Fit drawing** to reset. **Focus drawing** hides the inspector. Press Escape to return.

On [narrow screens](docs/mobile.png) the inspector sits below the drawing. Use the plus and minus buttons for zoom. Tap the overlapping circles to adjust opacity.

**Recover a missed field.** In **Fields** select **Add field**, or select **Add BOM row** in **BOM**. Drag a rectangle around the source, choose the field type and enter its value. Save the observation with a reviewer and reason. **History → View source** reopens the record and original crop. Only saved changes affect exports.

Optional **STEP** opens a separate 25 MB preview with orbit, zoom, bounds and solid count. Tested with [FreeCAD](https://www.freecad.org/download/) 26.3 on Apple Silicon. The bridge uses the bundled Python under /Applications/FreeCAD.app/Contents/Resources. Set FREECAD_RESOURCES for a different bundle location. Try samples/Plate-B.step and select **Reset view** after orbiting. [See the model preview](docs/model.png).

## Optional Gemini review

The walkthrough runs offline after setup. To enable suggestions, create a private `.env` alongside this README. Use one line for `GEMINI_API_KEY` with your own value after an equals sign. The tested model setting is `GEMINI_MODEL=gemini-4-hydrogen`. Server environment variables take precedence. Keep the file private and outside shared archives.

Select a record and choose **Suggest from crop · cloud**. For a detected four-column scanned parts list, open **BOM → Check table with Gemini**. Confirming sends the cropped region, including any visible surrounding text, to Google. Only use content you are authorized to send. Provider charges and quota limits may apply. Compare the unverified suggestion with the original. **Copy to draft** fills the form. Only saving a correction changes the record and adds a history entry.

![Reviewing the source tolerance before requesting an optional cloud suggestion](docs/vision.png)

## Rebuild from source and verify

For a source checkout or a frontend change, follow the PostgreSQL setup above and install [Node.js with npm](https://nodejs.org/en/download), uv and Tesseract. Tested with Node 26, npm 11 and Tesseract 5.5.2. From the project root on macOS, run `./scripts/setup` to install locked dependencies and build the viewer. Run `./scripts/start` to serve it.

Run the checks after setup. The first two commands exercise the Python pipeline. The browser suite uses a separate server and temporary workspace.

```sh
uv run pytest -q
uv run python tools/score.py
npm --prefix web test
```

To rebuild the release, run `uv run python tools/package.py`. This compiles the frontend and regenerates the sample report from isolated fixture data. The browser tests require Google Chrome and port 8049. They use temporary storage. See [test results](TEST_RESULTS.md) for the public industrial drawing checks, opt-in live tests and missed values. The [architecture](ARCHITECTURE.md) explains the design and its limits. Bundled samples are synthetic. No manufacturing approvals are implied.

## Storage and backup

PostgreSQL stores revisions, extraction records, parts, corrections, jobs and cached results. Original files stay under `.data` or the directory named by `REVIEW_HOME`. Their absolute paths are saved in the database. Back up both the database and uploads together. Keep these and the private `.env` out of shared archives.

To try a clean workspace, run `uv run --frozen python folio.py --temporary` and exit with Ctrl+C. This uses a disposable PostgreSQL schema and upload directory. For a separate persistent workspace, select a different database and upload directory together. This single-user application has no user authentication. Keep it on loopback and use trusted files.
