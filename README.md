# Folio · Engineering drawing review

Review two drawing revisions in a browser, trace a changed value back to its source and save corrections locally.

![Example showing moved, added and removed features and changes to the parts list](docs/review.png)

**Preview without installing anything.** Open [the sample report](docs/example.html) in a browser. It contains both sides of the bore tolerance change, the screw quantity change from 4 to 6, and the source regions for each visual change.

## Start locally

Open the project folder. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and start a local PostgreSQL server. The tested database version is PostgreSQL 17.10. On a new Homebrew installation, use `brew install postgresql@17` and `brew services start postgresql@17`. Use the PostgreSQL command line tools on your PATH.

On the first run, create an empty database owned by your local PostgreSQL login. Skip this step if your Folio database already exists.

```sh
createdb folio
```

By default, Folio connects to `dbname=folio` using your normal PostgreSQL connection settings. To select a dedicated login or a different database, set `FOLIO_DATABASE_URL` in the server environment or a private `.env` in the project root. For example, with an existing local login named `folio_app`, use `FOLIO_DATABASE_URL=postgresql://folio_app@127.0.0.1:5432/folio`. Supply authentication through the local PostgreSQL configuration or a private password file. The login needs permission to create tables in the database. Tests and packaging also create temporary schemas.

From the project root, start the viewer, API and worker. If `web/dist/index.html` is missing, follow [the source setup](#rebuild-from-source-and-verify) first. The launcher initializes the schema automatically.

```sh
uv run --frozen python folio.py
```

Open [Folio](http://127.0.0.1:8042). The example loads automatically. Give the four sheets a few seconds to finish. The plan should show **4 visual changes and 6 record changes**. Press Ctrl+C to stop.

- The first run downloads Python 3.12 and locked dependencies if needed. The ZIP includes the built web application and dependency notices. The vector demo works without Node, a CAD program or a Gemini account.
- Scans, mixed PDFs and outlined text require [Tesseract](https://formulae.brew.sh/formula/tesseract) with English data on PATH. On macOS run `brew install tesseract`. Run `tesseract --list-langs` and check for `eng`. Restart Folio after installation and retry failed sheets.
- Check [service availability](http://127.0.0.1:8042/api/health) and [REST API documentation](http://127.0.0.1:8042/docs) while running. If the port is occupied, set the `PORT` environment variable before starting.
- Tested on Apple Silicon macOS. The Python launcher is designed to run without a shell script. Other operating systems have not been verified.

Sign in with the administrator email and password set as `ADMIN` in `app/api.py`. Change them there before you share a server. Restarting Folio signs everyone out.

## Two-minute walkthrough

The screen has four parts: a toolbar, the drawing, a **Properties** panel on the right and a data grid along the bottom. Drag the bar above the grid to resize it.

1. On first launch the two fixture PDFs load automatically in **Split** view. The **Sheet** list shows each sheet pair with its change count. Sheet 01 is page 1 of A and page 2 of B. The server pairs sheets by sheet number. **B page** overrules that choice and keeps yours.
2. The **Changes** tab lists geometry first, then record changes with the old and new value. Select the **Moved** row or its numbered box on the drawing. Both select the same change. **Properties** shows the two source crops with file, page and box. Press Enter to zoom to the region. Up and Down step through the rows.
3. Select **2 Socket cap screw** and choose **Correct value**. The form opens in the panel, not in a dialog. Enter the value, your name and the reason, then **Save correction**. All three are required. Refresh and open **History**. **View source** reopens the record. To start again use **Import → Load fresh example**.
4. **BOM** shows the parts list as a tree. Item 3.1 sits under item 3 and folds away with the small arrow. **Fields** lists title block values and callouts with their type. Both tabs mark changed cells and show the revision A value. They list revision B unless the view is **A**. **Export report** downloads the project JSON, all BOM occurrences in CSV, or an HTML report of the current pair with a project record appendix.
5. Import Scan-A.png and Scan-B.png as two revisions. Verify OCR symbols manually. The plan has a vertical 60 dimension, a horizontal 120 dimension and a changed bore tolerance. Test Shifted.png against Scan-A.png for a translation control. Import a single PDF for standalone extraction. Reuse a project name to append another revision. When part or sheet IDs differ, repeat or are missing, a notice asks you to **Confirm pair** before changes are listed.

![The selected feature in both revisions and its two original source regions](docs/comparison.png)

**Inspect the drawing.** **Overlay** prints revision A in red and revision B in green on one sheet. Ink present in both reads black. **A** and **B** show one unaltered revision. **Boxes** hides the numbered boxes. Drag to pan, scroll over a detail to zoom toward the cursor, and use **Fit** to reset. On a touch screen, drag with one finger and pinch with two. A row marked **Needs review** carries a flag and a dashed box with a question mark. If the reading is right, select **Mark confirmed**, enter your name and the reason, and save. The value stays, the flag clears, the row reads **Confirmed** and History records who checked it. If it is wrong, use **Correct value**. **Corrected** rows carry a pencil. **As read** and **Detected** rows are machine readings that nobody has checked.

**Add source region** attaches a further place on the sheet that shows the same value. Drag the box, then enter your name and the reason. The panel then lists each source crop and the drawing boxes it while the record is selected. **Remove source** under a crop detaches it again and asks for a name and reason too. History records both steps with the region.

Right-click a row or a box on the drawing for its actions: show evidence, correct value, mark confirmed, add or remove a source region and copy. The **Actions** column has the same menu, plus a pencil that opens the correction form. Right-click empty drawing space to zoom, fit, hide boxes or add a record.

The buttons in the status bar step through rows, open the evidence, start a correction and clear the selection. Every shortcut also has a button.

The sun or moon button at the end of the toolbar switches between the light and dark theme. The browser keeps the choice. Drawings and source crops keep their printed colors in both themes.

Keyboard: O, S, A and B switch the view. F fits, plus and minus zoom, C opens the correction form, Escape closes it. I and E open import and export.

On [narrow screens](docs/mobile.png) the grid and the properties sit below the drawing, and split view stacks the two revisions.

**Recover a missed field.** In **Fields** select **Add field**, or select **Add BOM row** in **BOM**. Drag a rectangle around the source, choose the field type and enter its value. Save the observation with a reviewer and reason. **History → View source** reopens the record and original crop. Only saved changes affect exports.

**3D models and DXF.** Import a STEP model like a drawing. Folio draws a sheet from its geometry with three views, overall size, hole diameters, volume and, for an assembly, a nested parts list. That sheet is labeled as generated, and it is read, traced and compared like any other. Import samples/Plate-A.step and samples/Plate-B.step as two revisions, then select **3D** to orbit either one. **3D** also previews a STEP file without saving it. DXF drawings keep their text, dimensions and tolerance frames, with one sheet per paper layout. [See the 3D view](docs/model.png). No CAD program is needed.

## Optional Gemini review

The walkthrough runs offline after setup. To enable suggestions, create a private `.env` alongside this README. Use one line for `GEMINI_API_KEY` with your own value after an equals sign. The tested model setting is `GEMINI_MODEL=gemini-4-hydrogen`. Server environment variables take precedence. Keep the file private and outside shared archives.

Select a record, choose **Correct value**, then **Suggest from crop · cloud**. **Cloud readings for regions that need review** in the properties panel requests readings for every flagged region of the project. For a scanned parts list with ruled item, name, material and quantity columns in that order, open **BOM → Check table with Gemini**. Confirming sends the cropped region, including any visible surrounding text, to Google. Only use content you are authorized to send. Provider charges and quota limits may apply. Compare the unverified suggestion with the original. **Copy to draft** fills the form. Only saving a correction changes the record and adds a history entry.

![The correction form with the source tolerance, before requesting an optional cloud suggestion](docs/vision.png)

## Rebuild from source and verify

For a source checkout or a frontend change, follow the PostgreSQL setup above and install [Node.js with npm](https://nodejs.org/en/download), uv and Tesseract. Tested with Node 26, npm 11 and Tesseract 5.5.2. From the project root on macOS, run `./scripts/setup` to install locked dependencies and build the viewer. Run `./scripts/start` to serve it.

Run the checks after setup. The first two commands exercise the Python pipeline. The browser suite uses a separate server and temporary workspace. It runs in Chrome and, for the phone and tablet profiles, in WebKit. Install that once with `npx --prefix web playwright install webkit`.

```sh
uv run pytest -q
uv run python tools/score.py
npm --prefix web test
```

Two more scorers download public files on the first run. `uv run python tools/gdt.py` reads tolerance frames on NIST drawings rendered as scans. `uv run python tools/abc_model.py` compares an ABC dataset model with a drilled revision B.

The suite includes the bundled [FloorPlanCAD pair](samples/public/NOTICE.md) and runs offline. `uv run python tools/public_sample.py` rebuilds its revision B from the edit log. The optional [industrial drawing and valve tests](TEST_RESULTS.md#public-industrial-drawings) download public PDFs on the first run.

To rebuild the release, run `uv run python tools/package.py`. This compiles the frontend and regenerates the sample report from isolated fixture data. The browser tests require Google Chrome and port 8049. They use temporary storage. See [test results](TEST_RESULTS.md) for the public industrial drawing checks, opt-in live tests and missed values. The [architecture](ARCHITECTURE.md) explains the design and its limits. Bundled samples are synthetic. No manufacturing approvals are implied.

## Formats and data access

Import accepts PDF (one or many pages), SVG, DXF, PNG, JPEG, TIFF (a multi-page TIFF becomes one sheet per frame) and STEP, up to 100 MB and 50 sheets per revision, 150 megapixels per image and 25 MB per STEP model. An A0 scan at 300 dpi is 140 megapixels. Save DWG drawings as DXF first.

Everything the viewer shows is available from the local REST API. The interactive reference is at `/docs` while Folio runs.

| Request | Returns |
| --- | --- |
| `GET /api/projects/{name}/bom?q=screw&under={record}` | Parts with assembly path, quantity, material, file, page and source box |
| `GET /api/projects/{name}/callouts?type=tolerance` | Dimensions and tolerances with nominal, upper and lower limits and source box |
| `GET /api/revisions/{a}/{b}/changes` | Sheet pairing and every change between two revisions, counted by type |
| `GET /api/sheets/{id}/model` | Triangles, size, solid count and volume of the STEP model behind a sheet |
| `PUT /api/pairings` | Confirms that two sheets belong together |
| `GET /api/sheets/{id}/attempts` | Each extraction try with outcome and duration |
| `PUT /api/projects/{name}/assist` | Opts a project in or out of queued cloud readings |
| `DELETE /api/projects/{name}` | Removes the project, its records and its uploaded files |

A failed sheet is tried up to three times in total before it is marked failed. After a restart Folio resumes unfinished sheets.

## Storage and backup

PostgreSQL stores revisions, extraction records, parts, corrections, jobs and cached results. Original files stay under `.data` or the directory named by `REVIEW_HOME`. The database stores their paths relative to that directory, so both can be moved together. Back up both the database and uploads together. Keep these and the private `.env` out of shared archives.

To try a clean workspace, run `uv run --frozen python folio.py --temporary` and exit with Ctrl+C. This uses a disposable PostgreSQL schema and upload directory. For a separate persistent workspace, select a different database and upload directory together. This single-user application has no user authentication. Keep it on loopback and use trusted files.
