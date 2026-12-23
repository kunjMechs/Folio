# How Folio processes drawings

## Local topology

A React/TypeScript viewer calls a FastAPI server on loopback. The browser polls while work remains. The API streams multipart inputs to UUID directories, checks PDF or image decoding and package limits (100 MB, 50 sheets, 100 megapixels per raster), and commits the revision, sheets and jobs together. A Python worker claims jobs with SQLite BEGIN IMMEDIATE and runs each extraction in a separate child. SQLite WAL and foreign keys keep installation small. The API serializes PDF rendering within its process. This deployment targets one trusted user, with no parser sandbox or user authentication.

## Resolution, coordinates and provenance

PyMuPDF reads native text spans and transforms their bounds using page rotation. Embedded images on searchable sheets are processed separately. Raster processing removes long table lines and runs English Tesseract over overlapping crops of up to 3800 × 2850 pixels. Cached tile text survives restarts. PDF rasterization targets roughly 300 dpi with caps, and image imports can be reduced at 6000 pixels high. Dense hatching, rotated raster text and tiny tolerance symbols can be lost. Retain the original for inspection.

Boxes are normalized left, top, right, bottom in the visible sheet. For an OCR point at pixel x within a tile, use regionLeft + (tileLeft + x) / imageWidth × regionWidth and likewise for y. The viewer uses the same fractions for its CSS overlays on a fitted drawing. It fetches only visible tiles for the current zoom over a low-resolution base. Every record retains the sheet ID, which links to its revision, original file digest and page. Review crops come from that file.

## Records and changes

Label aliases identify title fields. Column starts from a header split BOM rows. A separate parts table supports queries by item, name, quantity and material. Dotted item numbers attach to preceding parent rows on the same sheet. Repeated sheets are separate occurrences. Wrapped cells, arbitrary nested assemblies, GD&T frames, multilingual OCR and tables continuing across pages require manual checks. Raw fields remain alongside effective values. A version check protects updates and the audit entry and updated parts row commit together.

Sheet number matches take priority over position. Manual selectors override these suggestions during review. Fields match by key, BOM rows by name and item number, and annotations by nearby position. Unmatched records require review. Pixel comparison renders both sheets to a working width up to 1800 pixels, masks vector text and recognized OCR areas, aligns translation by phase correlation and groups unmatched ink with morphology. A unique similar component can indicate a move. Each box is mapped back to the corresponding original. Translation control is tested. The overlay shifts A into B coordinates using the measured translation. Split panes retain their original coordinates. Missing, repeated or inconsistent identifiers require manual confirmation before comparison and paired export. Large rotation, repeated shapes, scale differences and small edits may cause false or missed changes. Full CAD topology matching is outside this implementation.

## Recovery and growth

An atomic lease lasts 300 seconds. A child times out at 270 seconds. A dead worker leaves a reclaimable lease. A late completion cannot replace a newer result. Three interrupted leases mark a job failed. Ordinary failures allow manual retry. Completed sheets stay available. OCR tiles and successful cloud suggestions use content keys. A cloud suggestion is a separate on-demand request with up to three attempts, bounded waits and Retry-After handling. Long delays return control for manual retry. There is no automatic cloud batch upload.

For larger installations separate uploads from parsing with sandboxed workers, add quotas and deletion policies, use object storage and a transactional shared job queue, and add per-user access control before exposing any endpoint. Benchmark the largest supported pages and real manufacturing layouts before increasing concurrency. Review dependency licensing including PyMuPDF before redistribution.
