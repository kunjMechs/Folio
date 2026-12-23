# Engineering drawing research

## Tool choices and checks

| Purpose | Tool | Verification |
| --- | --- | --- |
| Local processing | Python 3.12 via [uv](https://docs.astral.sh/uv/getting-started/installation/), PostgreSQL and [Tesseract](https://formulae.brew.sh/formula/tesseract) | Query a local PostgreSQL database and read a known English crop in the project environment. |
| Browser interface | [Node.js and npm](https://nodejs.org/en/download), browser | Install the locked dependencies, build and reopen the local viewer with external traffic disabled. |
| Mechanical reference | [FreeCAD official download](https://www.freecad.org/download/) | Optional for authors. Choose macOS Apple Silicon on an ARM Mac. Inspect a model and compare the exported drawing in an independent viewer. |
| Difficult regions | Local OCR with optional cloud vision | Compare identical labeled crops, record requests, latency and field errors. Never send private drawings as test data. |

The local application requires a running PostgreSQL server. Docker, Redis and paid CAD software are optional. A local executable check alone cannot establish that the full project installs or runs.

## Mechanical reference experiment

Design a two-sheet bracket assembly. In A, show four fasteners, an aluminum bracket, and a 12 mm bore with a ±0.10 mm tolerance. In B, show six fasteners, steel, and the same nominal bore with ±0.05 mm tolerance. Move an existing locator by 8 mm relative to a fixed datum. Specify the changed axis on the sheet. Keep a separate control with only a scan offset. These are proposed test values.

1. Verify dimensions in the source geometry or CAD model. Check the exported pages in a separate viewer at high zoom. Record printed units and tolerances exactly. A nominal solid alone cannot establish a printed tolerance.
2. Record each expected field, bounding region and edit independently of the extraction code. Mark any manually added label as synthetic. Freeze the manifest before tuning. Keep known answers outside the application data path.
3. Include an untouched public sample, its edited derivative and a separate unseen mechanical layout. Record the source URL, sample identifier, author, license, attribution, edit description and hash for each file. Confirm individual redistribution terms before packaging. Keep third-party notices with the files.
4. Run the same reference pair as vector, raster and mixed inputs. Compare detected changes before manual review. A global shift should leave the geometry unchanged. Report any unresolved or missed changes explicitly.

## What the sample data can establish

[FloorPlanCAD](https://huggingface.co/datasets/Voxel51/FloorPlanCAD) provides annotated architectural symbols. The linked test split lists 5,308 samples. The card describes symbol classes and does not document ground truth for manufacturing BOMs or tolerances. Use a small attributed subset for spatial review. Record source identifiers, license, and edits for each derived revision.

For field accuracy, use separate mechanical drawings with a manually checked answer key. Include a native PDF and a raster copy of the same sheet. Report their results separately. A successful read of selectable text says little about OCR.

## What could go wrong

[PyMuPDF's OCR guide](https://pymupdf.readthedocs.io/en/latest/ocr/index.html) describes selective OCR and caching. A page may have searchable labels and a scanned table. A page-level test for any text will miss that table. Check individual regions and retain their crop offsets and rotation when mapping recognized words back to the sheet.

[OpenCV phase correlation](https://docs.opencv.org/4.1.2/d7/df3/group__imgproc__motion.html) estimates translation between images. A shift of the whole scan can look like hundreds of local changes. Test a shifted but otherwise identical sheet alongside a revision with a single moved feature. Translation alone cannot correct rotation or scale differences.

## Proposed verification cases

| Input or action | Observable result |
| --- | --- |
| Change quantity from 4 to 6 and replace a material | Both old and new values appear against the correct item. |
| Repeat item 1 in two subassemblies | Editing one occurrence leaves the other unchanged. |
| Put a rotated tolerance on sheet 2 | Selecting the note opens sheet 2 with the correct region highlighted. |
| Add, remove and move separate features | Each change points to the affected area. Uncertain matches are marked for review. |
| Interrupt a multi-sheet run and simulate HTTP 429 | Completed sheets survive restart. Retries respect the provider delay and create no duplicate rows. |
| Correct a value, reload and rerun comparison | The correction persists. The audit history preserves the original, new value, editor and time. |

These cases describe intended checks. No measured accuracy or runtime results are available yet.
