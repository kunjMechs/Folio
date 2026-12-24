# Folio viewer: shared brief for the five visual directions

One static mockup per direction, at `design/variants/<n>-<slug>/index.html`. One HTML file with inline CSS and JS. No frameworks, no CDN, no network: it must open from `file://` offline. The owner compares the five side by side and picks one, which then becomes the real React viewer. Each direction must look like a different product made by a person with a point of view, not a reskin of the same layout.

## Product

Folio is a local tool for manufacturing engineers. They receive revision B of a drawing package and must find what changed against revision A before touching a purchase order: quantities, materials, tolerances, moved or added geometry. They look at both source regions, correct misread values and export evidence. It is a working tool used for long sessions at a desk, on a large monitor, beside a PDF viewer and an ERP window. Mode: **Operate**. The tool should disappear into the task. Density, scanability and trust outrank expression. Brand lives in precise details.

## Real content (use it, do not invent other data)

`../assets/data.js` defines `window.FOLIO`:

- `project` "Fixture plate", `revisions` (A: Fixture-A.pdf, B: Fixture-B.pdf), `sheets` (two per revision: 01 plan, 02 assembly), `pair`, `summary`.
- `changes`: ten entries. 1–4 are geometry (`type` Removed, Moved, Added, Added). 5–10 are records (`kind` callout/title/bom, `field`, `old`, `new`). Each has `a` and `b` boxes as `[left, top, right, bottom]` fractions of the sheet (either may be null).
- `bomA`, `bomB` (item, name, qty, material, `parent` id for item 3.1 under 3), `titleA`, `titleB`, `calloutsB` (each with `detail.type`: dimension, tolerance, note, balloon), `history` (one correction).

Images in `../assets/` (sheet aspect ratio 2400 × 1632):

- `a.png`, `b.png`: the two plan sheets, black ink on white.
- `a-ink.png`, `b-ink.png`: the same ink as an alpha channel. Use as a CSS `mask-image` over a colored box to draw each revision in any color, which is how the overlay view is built (A in one color, B in another, where they coincide the mix reads as unchanged).
- `c<n>-a.png`, `c<n>-b.png`: evidence crop of change n on each revision.

Fonts in `../fonts/` (all OFL, load with `@font-face`): Barlow 400/500/600, Barlow Condensed 500/600, Archivo (variable), Newsreader (variable, plus italic), Public Sans (variable), IBM Plex Sans Condensed 400/500/600, IBM Plex Mono 400/500, Instrument Sans (variable), Hanken Grotesk (variable), JetBrains Mono (variable), Spline Sans Mono 400/500. Use only what your direction names.

## What the mockup must contain and do

1. Project name, the pair "A → B", sheet readiness ("4 of 4 sheets read"), Import and Export actions.
2. Sheet navigation: 01 Plan (10 changes) and 02 Assembly (5 changes). Show one sheet in a non-ready state somewhere as an example ("Sheet 02 · retrying in 8 s, attempt 2 of 3") without breaking the main scene.
3. The drawing: view switch Overlay / Split / A / B. Overlay and Split must really work. Wheel zoom toward the cursor and drag to pan (one CSS transform), plus fit and zoom buttons. Numbered pins or boxes for all ten changes, placed from the data boxes, staying attached at every zoom.
4. Inspector with Changes (geometry group, records group, old → new values), BOM (tree, item 3.1 nested under 3, changed cells marked, revision B values), Fields (title block values and callouts with their type), History (the correction with reviewer, time, reason).
5. Selecting a change in the list or on the drawing selects it in both places, brings its region into view and shows the two evidence crops side by side with the file, page and box.
6. A correction form opened in place (not a modal): value, reviewer, reason, Save and Cancel. Saving appends to History in the page state.
7. One uncertain record shown as needing review (flag state), visibly different from a confirmed one, without relying on color alone.
8. Keyboard: Up/Down moves through changes, Enter opens the evidence, Escape closes the form. Visible focus rings.
9. At 820 px wide and below, the inspector sits under the drawing and everything stays usable. No horizontal page scroll at 1440, 1024, 820 or 390 wide.

## Craft floor (all directions)

- Body text contrast at least 4.5:1. Secondary text tinted from the surface hue, never plain gray on color.
- No same-size icon cards as page structure. No hero metric tiles. No eyebrow label above a heading. No gradient text. No glass or blur as decoration. No colored left border stripes on list items. No emoji or Unicode glyphs as icons: draw icons as inline SVG in one stroke weight (1.5 px, round joins), or use words.
- Monospace only for data and measurements (quantities, tolerances, boxes, hashes), never as a costume.
- Theme the parts browsers draw: text selection, caret, focus ring, scrollbars inside panels, `font-variant-numeric: tabular-nums` for numbers.
- Motion 150–200 ms, only for state changes. Respect `prefers-reduced-motion`.
- Fixed rem type scale with a tight ratio (about 1.15). No fluid clamp headings.
- Copy in the product's language. Buttons name their action ("Save correction", "Export report"). No marketing words.
- Every interactive element has hover, focus, active and selected states.
- Light or dark is chosen from the use scene your direction describes, not from habit.
- Nothing that reads as generated: no purple-to-blue gradients, no pill badges everywhere, no 16 px radius on everything, no drop-shadowed floating cards on a gray page, no centered empty hero.

## Verify before you finish

Render and look. Screenshot with headless Chrome and read the PNG yourself:

```sh
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars \
  --window-size=1440,900 --screenshot=<dir>/shot-1440.png "file://<absolute path>/index.html"
```

Repeat at `--window-size=820,1100` and `--window-size=390,844`. Fix what you see (overlap, clipped text, pins off their features, weak hierarchy, anything that looks templated) and look again. Use `--virtual-time-budget=2000` if images load late. To check a selected state, let the page accept `#select=5` in the URL to preselect a change, and `#view=split` to choose the view, then screenshot those too. Leave the final screenshots in your direction's folder as `shot-1440.png`, `shot-1440-selected.png`, `shot-820.png`, `shot-390.png`.

Only write inside your own direction folder. Do not touch any other file in the repository. No git commands.

---

# Round 2: what changed (this section overrides anything above that conflicts)

The owner rejected all five round-1 directions (archived in `_round1/`, look at their `shot-1440-selected.png` to see what NOT to repeat). Their words: taste is the priority; it must not look AI-made; "using the product should not feel like investigating"; simpler to use; use a good and suitable typeface instead of the fonts AI tools reach for by default.

## Simplicity rules (hard)

- The first screen answers "what changed?" in plain sentences. Use exactly these ten sentences, in this order, for changes 1–10:
  1. A hole left of the bore was removed.
  2. The locating hole right of the bore moved to the right.
  3. A hole was added above the bore.
  4. A hole was added below the bore.
  5. Bore tolerance tightened from ±0.10 to ±0.05.
  6. Revision letter changed from A to B.
  7. Fixture plate material changed from Aluminum to Steel.
  8. Title block material changed from Aluminum to Steel.
  9. Socket cap screw quantity changed from 4 to 6.
  10. Drawing date changed from 2026-05-02 to 2026-05-12.
- No coordinates, box numbers, record kinds, method names or field keys in the first view. They live behind one quiet "Source" disclosure per change (file, page, box).
- No tabs row of four data views fighting for attention. Parts list, title block values and history are reachable, but secondary (a quiet link, a drawer, a second page section).
- One obvious next action at any moment. A person who has never seen the tool must know what to do within three seconds.
- Fewer things on screen than round 1: no legend strips, no status bars full of hints, no cursor readouts, no shortcut cheat sheets. Keyboard still works (Up/Down or Left/Right, Enter, Escape), just not advertised loudly.
- Reviewing a change is two buttons in plain words: "Looks right" and "Fix value". Change 5 starts as "Please check" (the uncertain one); change 9 is already fixed by R. Mehta.
- The correction form is in place: value, your name, why. "Save" and "Cancel".
- Still required: Overlay or a before/after comparison that really works, wheel zoom and drag pan, markers on all ten changes, selecting a change shows it on the drawing and its two crops, 820 px and 390 px layouts, sheet 02 retry state shown small ("Sheet 02 is being read again").

## Typeface rule (hard)

Do not use Inter, Geist, Space Grotesk, DM Sans, Manrope, Plus Jakarta, Poppins, Instrument Sans, Barlow, Archivo, Newsreader, Fraunces, Public Sans or IBM Plex. Use only the family your direction names, from `../fonts/`:

- Atkinson Hyperlegible 400/700 (`atkinson-hyperlegible-latin-{400,700}-normal.woff2`)
- Libre Franklin variable (`libre-franklin-latin-wght-normal.woff2`)
- Fira Sans 400/500/600, Fira Mono 400/500
- B612 400/700, B612 Mono 400 (the Airbus cockpit display face)
- Overpass variable, Overpass Mono variable (highway signage lineage)
- Schibsted Grotesk variable
- STIX Two Text 400/600 and 400 italic (scientific publishing serif)
- Commissioner variable
- Courier Prime 400

Set type with care: real size steps, considered line height, tabular numerals for values, no all-caps tracked micro labels everywhere, no monospace for labels.

## Anti-AI checklist (hard)

No cream or beige page. No dark navy with cyan or amber. No serif-headline-plus-sans "editorial" pairing. No pill badges, no rounded cards with soft shadows, no icon in a tinted circle, no gradient, no glass, no uppercase tracked eyebrow labels, no emoji, no three equal columns, no centered hero. Color: one neutral family plus at most two meaningful colors (one for revision A or removed, one for revision B or added). Sharp or near-sharp corners (0–3 px).

## Technical notes learned in round 1

- CSS `mask-image` with the ink PNGs does not render from `file://` in Chrome. Build the overlay from `a.png`/`b.png` with `mix-blend-mode` (multiply over white, tinted via a colored layer and `screen`/`multiply`), or tint on a `<canvas>`.
- Headless Chrome will not go narrower than 500 px. For the 390 px shot, write a tiny wrapper HTML with a 390 px wide iframe of your page and screenshot that.
- Actually exercise wheel zoom, drag, keyboard and Save in a scripted run (for example `--dump-dom` after a script dispatches events driven by a `#test` hash), not only static screenshots. Say what you exercised.

Deliver in `design/variants/<letter>-<slug>/index.html` with the same four screenshots.
