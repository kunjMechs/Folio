# Folio · Engineering drawing review

Upload two revisions of an engineering drawing. Folio reads the title block, parts list, dimensions and tolerances, and shows what changed. Every value links to its place on the drawing, and an engineer can correct it.

![Two revisions side by side with numbered changes and the list of changes below](docs/review.png)

## Live demo

<https://folio.137-23-38-12.sslip.io:6060>

- Email: `admin@gmail.com`
- Password: `Admin@1234`

The demo is a small shared server. Upload only public or sample drawings. A pair of sample scans takes about 100 seconds there. Run Folio locally for large scans.

No time to sign in? Open [the sample report](docs/example.html) in a browser.

## Deliverables

| Asked for | Where |
| --- | --- |
| Working application | Live demo above, or [start locally](#start-locally) |
| Architecture and trade-offs | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Sample Rev A and Rev B | [PDF A](samples/Fixture-A.pdf) and [B](samples/Fixture-B.pdf), [scan A](samples/Scan-A.png) and [B](samples/Scan-B.png), [STEP A](samples/Plate-A.step) and [B](samples/Plate-B.step), [public floor plan](samples/public/NOTICE.md) |
| Automated accuracy check | `uv run python tools/score.py`, results in [TEST_RESULTS.md](TEST_RESULTS.md) |

## Start locally

The repository is private, so your GitHub account needs access before you can clone it. The web app is built once after cloning, which needs Node.js 22.12 or newer.

### macOS

Needs [Homebrew](https://brew.sh).

```sh
brew install git node uv tesseract postgresql@17
brew services start postgresql@17
git clone https://github.com/kunjMechs/Folio.git
cd Folio
npm --prefix web ci
npm --prefix web run build
uv run --frozen python folio.py
```

### Linux (Ubuntu 24.04)

```sh
sudo apt update
sudo apt install -y git curl postgresql tesseract-ocr libgl1
sudo snap install node --classic --channel=24
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env
sudo -u postgres createuser --createdb "$USER"
git clone https://github.com/kunjMechs/Folio.git
cd Folio
npm --prefix web ci
npm --prefix web run build
uv run --frozen python folio.py
```

### Windows (PowerShell)

1. Install. Choose a PostgreSQL password when asked.

```powershell
winget install -e --id Git.Git
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id astral-sh.uv
winget install -e --id UB-Mannheim.TesseractOCR
winget install -e --id PostgreSQL.PostgreSQL.17 --interactive
```

2. Open a new PowerShell. Download and build Folio.

```powershell
git clone https://github.com/kunjMechs/Folio.git
cd Folio
npm.cmd --prefix web ci
npm.cmd --prefix web run build
```

3. Start in the same `Folio` folder. Replace `YOUR_PASSWORD`.

```powershell
$env:PYTHONUTF8 = "1"
$env:Path += ";C:\Program Files\Tesseract-OCR"
$env:FOLIO_DATABASE_URL = "postgresql://postgres:YOUR_PASSWORD@127.0.0.1:5432/kunj_folio_assigement"
uv run --frozen python folio.py
```

### Open

1. Go to <http://127.0.0.1:8042>
2. Sign in. Without `FOLIO_USERS`, the terminal prints a random login for this run
3. The example shows **4 visual changes and 6 record changes**

Press Ctrl+C to stop. Next time, open a terminal in the `Folio` folder and run only the last command. On Windows, repeat step 3. After `git pull`, run the two `npm` commands again.

The first start creates the `kunj_folio_assigement` database and all its tables.

| Problem | Fix |
| --- | --- |
| Cannot connect to PostgreSQL | Start PostgreSQL. If you set `FOLIO_DATABASE_URL`, check its user and password |
| Scans are not read | Run `tesseract --list-langs` and check for `eng` |
| Missing web build | Run the two `npm` commands above in the `Folio` folder |
| Port 8042 is in use | Set the `PORT` environment variable to another number |

Tested on Apple Silicon macOS. The app also runs on an Ubuntu 24.04 server. The accuracy check and all tests also ran on Windows 11 with PostgreSQL 18.4 and Tesseract 5.4.0.

Set your own logins in `.env` as `FOLIO_USERS=ana@example.com:password1,raj@example.com:password2`. Passwords cannot contain a comma. History records which login made each change. To use another database, set `FOLIO_DATABASE_URL`.

## Try it in two minutes

1. **See the changes.** The example opens with revision A on the left and B on the right. The numbered boxes match the rows in **Changes**.
2. **Check the source.** Select the **Moved** row. The panel on the right shows both places on the original drawings. Press Enter to zoom in.
3. **Correct a value.** Select **2 Socket cap screw**, then **Correct value**. Enter the value, your name and a reason, and save. **History** shows the old and new value.
4. **See the parts and fields.** **BOM** shows the parts list with nested parts. **Fields** shows the title block, dimensions and tolerances.
5. **Compare your own files.** Select **Import** and choose revision A and revision B. To try a scan, use `samples/Scan-A.png` and `samples/Scan-B.png`.
6. **View a 3D model.** Import `samples/Plate-A.step` and `samples/Plate-B.step`, then select **3D**.
7. **Export.** **Export report** saves the result as HTML, CSV or JSON.

To start again, use **Import → Load fresh example**.

![The moved feature in both revisions with its two source regions](docs/comparison.png)

## Good to know

| On screen | Meaning |
| --- | --- |
| **Overlay** | Both revisions on one sheet. Red is only in A, green is only in B, black is in both |
| **As read**, **Detected** | Read by the machine, not checked by a person |
| **Needs review** | Uncertain reading. Use **Mark confirmed** if it is right, or **Correct value** |
| **Confirm pair** | The sheets may not belong together. Check them before comparing |
| **Add field**, **Add BOM row** | Add something Folio missed by drawing a box around it |

- Drag to pan and scroll to zoom. On a touch screen, pinch to zoom.
- Right-click a row or a box for more actions.
- Folio also works on [small screens](docs/mobile.png) and has a dark theme.

## Supported files

| Type | Formats |
| --- | --- |
| Drawings | PDF, SVG, DXF |
| Scans and images | PNG, JPEG, TIFF |
| 3D models | STEP |

Limits are 100 MB and 50 sheets per revision, 150 megapixels per image and 25 MB per STEP model. Save DWG files as DXF first.

## Optional: Gemini

Folio works without AI. To get suggestions for unclear regions, create a file named `.env` in the `Folio` folder and restart:

```
GEMINI_API_KEY=your_key
GEMINI_MODEL=gemini-4-hydrogen
```

Select a value, then **Correct value → Suggest from crop · cloud**. Only that crop is sent to Google, after you confirm. Google may charge for it. Nothing changes until you save.

## Run the tests

The accuracy check needs only the setup above. On Windows, set the three `$env:` lines first.

```sh
uv run python tools/score.py
```

The full tests also need Google Chrome:

```sh
npm --prefix web ci
npx --prefix web playwright install webkit
uv run pytest -q
npm --prefix web test
```

After changing the viewer, run `npm --prefix web run build`.

## API

All data is also available through a REST API. Sign in first, then open <http://127.0.0.1:8042/docs>.

| Request | Returns |
| --- | --- |
| `GET /api/projects/{name}/bom?q=screw` | Parts with quantity, material, parent and source box |
| `GET /api/projects/{name}/callouts?type=tolerance` | Tolerances with limits and source box |
| `GET /api/revisions/{a}/{b}/changes` | Every change between two revisions |

## Data

Records are stored in PostgreSQL and uploaded files in the `.data` folder. Back up both together. To try Folio without keeping anything, run `uv run --frozen python folio.py --temporary`.

Give each reviewer their own login. There are no roles, so everyone who signs in can see and delete every project.
