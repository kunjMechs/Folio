import numpy as np
import pymupdf as fitz
import pytest
from PIL import Image

from app.extract import classify, extract


def ruled(p, x0, y0, widths, rows, h=18):
    for r, row in enumerate(rows):
        x = x0
        for width, cell in zip(widths, row, strict=True):
            p.draw_rect(
                fitz.Rect(x, y0 + r * h, x + width, y0 + (r + 1) * h), width=0.5
            )
            p.insert_text((x + 3, y0 + r * h + 11), cell, fontsize=9)
            x += width


def sheet(tmp_path, draw):
    target = tmp_path / "sheet.pdf"
    with fitz.open() as d:
        draw(d.new_page(width=842, height=595))
        d.save(target)
    return target


def read(tmp_path, draw):
    return extract(sheet(tmp_path, draw), 0)


def titles(rows):
    return {k: v for r in rows if r["kind"] == "title" for k, v in r["fields"].items()}


def texts(rows):
    return [r["fields"]["text"] for r in rows if r["kind"] == "callout"]


def boms(rows):
    return [r["fields"] for r in rows if r["kind"] == "bom"]


def lone(tmp_path, *lines):
    return read(
        tmp_path,
        lambda p: [
            p.insert_text((60, 60 + 30 * i), t, fontsize=11)
            for i, t in enumerate(lines)
        ],
    )


BOM = [
    ["1", "GEARBOX ASSY", "1", "STEEL"],
    ["1.1", "HOUSING", "2", "C45E"],
    ["2", "SEAL", "4", "NBR"],
    ["10", "WASHER", "12", "A2"],
]
WANT = [dict(zip(("item", "name", "qty", "material"), r, strict=True)) for r in BOM]


# 1. Sign-off grid


def test_a_label_word_is_never_a_title_value(tmp_path):
    def draw(p):
        ruled(
            p,
            470,
            440,
            [70, 110, 80],
            [
                ["DRAWN", "R. Okafor", "2024-02-12"],
                ["CHECKED", "L. Brandt", "2024-02-15"],
                ["APPROVED", "S. Ito", "2024-02-19"],
            ],
        )
        ruled(p, 470, 500, [70, 190], [["MATERIAL", ""], ["FINISH", "ANODIZE"]])

    rows = read(tmp_path, draw)
    assert titles(rows) == {"author": "R. Okafor"}
    assert texts(rows) == []


def test_label_stacked_over_another_label_takes_nothing(tmp_path):
    def draw(p):
        for i, t in enumerate(["DRAWN", "CHECKED", "J. Doe"]):
            p.insert_text((600, 500 + 14 * i), t, fontsize=9)

    assert titles(read(tmp_path, draw)) == {}


# 2, 3. Parts lists by header name


@pytest.mark.parametrize(
    "head,order",
    [
        (["QTY", "ITEM", "DESCRIPTION", "MATERIAL"], [2, 0, 1, 3]),
        (["ITEM", "MATERIAL", "NAME", "QTY"], [0, 3, 1, 2]),
        (["POS", "DESCRIPTION", "REQD", "MAT'L / SPEC"], [0, 1, 2, 3]),
        (["FIND NO", "PART NAME", "REQ'D", "SPEC"], [0, 1, 2, 3]),
        (["NO.", "TITLE", "NO. REQD", "MATL"], [0, 1, 2, 3]),
        (["#", "DESCRIPTION", "NO OFF", "MATERIAL"], [0, 1, 2, 3]),
        (["ITEM", "DESCRIPTION", "QUANTITY", "MATERIAL"], [0, 1, 2, 3]),
    ],
)
def test_parts_list_columns_follow_the_header_names(tmp_path, head, order):
    table = [head] + [[r[i] for i in order] for r in BOM]
    widths = [170 if h in ("DESCRIPTION", "NAME", "PART NAME") else 80 for h in head]
    rows = read(tmp_path, lambda p: ruled(p, 60, 60, widths, table))
    assert boms(rows) == WANT
    assert len(rows) == len(BOM) and not any(r["flag"] for r in rows)


def test_level_part_number_and_remarks_columns_go_to_extra(tmp_path):
    table = [
        ["LEVEL", "ITEM", "PART NO", "DESCRIPTION", "QTY", "MATERIAL", "REMARKS"],
        ["1", "1", "A-100", "GEARBOX ASSY", "1", "STEEL", ""],
        ["2", "1.1", "A-110", "HOUSING", "2 EA", "C45E", "SEE NOTE 3"],
        ["2", "1.2", "A-120", "HOSE", "0.5 m", "PVC", ""],
        ["1", "2", "A-200", "SEAL", "AR", "NBR", ""],
    ]
    rows = read(
        tmp_path, lambda p: ruled(p, 60, 60, [40, 40, 70, 150, 45, 90, 90], table)
    )
    assert len(rows) == 4
    assert [r["fields"]["qty"] for r in rows] == ["1", "2", "0.5", "AR"]
    assert rows[0]["fields"] == {
        "item": "1",
        "name": "GEARBOX ASSY",
        "qty": "1",
        "material": "STEEL",
    }
    assert rows[0]["extra"] == {"level": "1", "part_number": "A-100", "remarks": ""}
    assert rows[1]["extra"] == {
        "level": "2",
        "part_number": "A-110",
        "remarks": "SEE NOTE 3",
        "qty_unit": "EA",
    }
    assert rows[2]["extra"]["qty_unit"] == "m"
    assert [r["flag"] for r in rows] == [False, True, True, True]


# 4, 7. Every table on the sheet


@pytest.mark.parametrize("second", [(460, 60), (60, 300)])
def test_second_parts_list_is_read_and_numbered(tmp_path, second):
    head = ["ITEM", "NAME", "QTY", "MATERIAL"]
    a = [head, ["1", "PUMP BODY", "1", "CF8M"], ["1.1", "IMPELLER", "1", "CF8M"]]
    b = [head, ["1", "STATOR", "1", "CU/FE"], ["1.1", "ROTOR", "1", "FE"]]

    def draw(p):
        ruled(p, 60, 60, [40, 150, 40, 90], a)
        ruled(p, *second, [40, 150, 40, 90], b)

    rows = read(tmp_path, draw)
    assert len(rows) == 4 and all(r["kind"] == "bom" for r in rows)
    got = {(r.get("extra", {}).get("table"), r["fields"]["name"]) for r in rows}
    assert got == {
        (None, "PUMP BODY"),
        (None, "IMPELLER"),
        (2, "STATOR"),
        (2, "ROTOR"),
    }
    assert {r["fields"]["material"] for r in rows} == {"CF8M", "CU/FE", "FE"}


# 5. Text beyond the frame is not a cell


@pytest.mark.parametrize("frame", [True, False])
def test_callout_on_a_row_baseline_right_of_the_table_stays_out(tmp_path, frame):
    table = [["ITEM", "NAME", "QTY", "MATERIAL"]] + BOM

    def draw(p):
        if frame:
            ruled(p, 60, 60, [40, 170, 40, 100], table)
        else:
            for r, row in enumerate(table):
                for x, cell in zip((63, 103, 273, 313), row, strict=True):
                    p.insert_text((x, 71 + r * 18), cell, fontsize=9)
        p.insert_text((450, 71 + 36), "Ø12.00 +0.05/-0.02", fontsize=11)

    rows = read(tmp_path, draw)
    assert boms(rows) == WANT
    assert texts(rows) == ["Ø12.00 +0.05/-0.02"]


# 6. Callouts


@pytest.mark.parametrize(
    "text,want",
    [
        ("50 MAX", ("dimension", 50.0, 50.0, None, None)),
        ("5 MIN", ("dimension", 5.0, None, 5.0, None)),
        ("R0.5 MAX", ("dimension", 0.5, 0.5, None, None)),
        ("25 -0.1", ("tolerance", 25.0, 0.0, -0.1, None)),
        ("25 +0.1", ("tolerance", 25.0, 0.1, 0.0, None)),
        ("12.05/12.00", ("tolerance", 12.0, 0.05, 0.0, None)),
        (".250", ("dimension", 0.25, None, None, None)),
        ("R.25", ("dimension", 0.25, None, None, None)),
        ("25.4 [1.000]", ("dimension", 25.4, None, None, None)),
        ("G1/4", ("thread", None, None, None, "in")),
        ("1/4-20 UNC", ("thread", None, None, None, "in")),
        ("M8x1.25-6H", ("thread", 8.0, None, None, "mm")),
        ("45° 30'", ("dimension", 45.5, None, None, "deg")),
        ("Ø25 H7/g6", ("tolerance", 25.0, None, None, None)),
        ("1.250 IN", ("dimension", 1.25, None, None, "in")),
        ("25 mm", ("dimension", 25.0, None, None, "mm")),
        ('3.5"', ("dimension", 3.5, None, None, "in")),
        ("3. PASSIVATE PER ASTM A967", ("note", None, None, None, None)),
    ],
)
def test_callout_forms(tmp_path, text, want):
    d = classify(text)
    assert (d["type"], d["nominal"], d["upper"], d["lower"], d["unit"]) == want
    (row,) = lone(tmp_path, text)
    assert row["kind"] == "callout" and row["fields"] == {"text": text}
    assert row["detail"] == d and not row["flag"]


def test_callout_detail_keeps_what_the_numbers_do_not():
    assert classify("25.4 [1.000]")["alternate"] == 1.0
    assert classify("Ø25 H7/g6")["fit"] == "H7/g6"
    assert "alternate" not in classify("25.4")
    # A fraction, a scale and a date are not a pair of limits.
    for t in ("1/2", "1:50", "2024-03-05", "58-62 HRC"):
        assert classify(t)["upper"] is None, t


def test_stacked_limits_without_a_nominal_are_one_callout(tmp_path):
    def draw(p):
        p.insert_text((300, 500), "20.05", fontsize=9)
        p.insert_text((300, 510), "20.00", fontsize=9)
        # Two unrelated dimensions one above the other stay apart.
        p.insert_text((500, 500), "20.05", fontsize=9)
        p.insert_text((500, 510), "35.00", fontsize=9)

    rows = read(tmp_path, draw)
    assert sorted(texts(rows)) == ["20.05", "20.05/20.00", "35.00"]
    d = next(r["detail"] for r in rows if "/" in r["fields"]["text"])
    assert (d["type"], d["nominal"], d["upper"], d["lower"]) == (
        "tolerance",
        20.0,
        0.05,
        0.0,
    )


def test_balloon_with_a_letter_suffix(tmp_path):
    def draw(p):
        p.draw_circle((540, 520), 10, width=0.6)
        p.insert_text((534, 524), "3A", fontsize=9)

    (row,) = read(tmp_path, draw)
    assert row["fields"] == {"text": "3A"} and row["detail"]["type"] == "balloon"


def test_numbered_notes_are_one_callout_each(tmp_path):
    notes = [
        "NOTES:",
        "1. ALL DIMENSIONS IN MM",
        "2. BREAK SHARP EDGES",
        "3. PASSIVATE PER ASTM A967",
        "10. FILLETS R2 UNLESS NOTED",
    ]
    rows = read(
        tmp_path,
        lambda p: [
            p.insert_text((60, 50 + i * 16), t, fontsize=9) for i, t in enumerate(notes)
        ],
    )
    assert texts(rows) == notes[1:]
    assert all(
        r["detail"]["type"] == "note" and not r["flag"]
        for r in rows
        if r["kind"] == "callout"
    )
    assert titles(rows) == {"units": "mm"}


# 8. Inline title aliases


def test_inline_title_aliases(tmp_path):
    rows = lone(
        tmp_path,
        "MAT'L: 316L SS",
        "DRN: T.NGUYEN",
        "ISSUE: 03",
        "DIMENSIONS ARE IN INCHES",
    )
    assert titles(rows) == {
        "material": "316L SS",
        "author": "T.NGUYEN",
        "revision": "03",
        "units": "inches",
    }
    assert texts(rows) == []


# 9. Nothing vanishes


def test_text_that_matches_no_pattern_is_a_flagged_note(tmp_path):
    def draw(p):
        p.insert_text((60, 100), "GRAIN DIRECTION", fontsize=10)
        p.insert_text((60, 200), "SECTION A-A", fontsize=10)
        p.insert_text((60, 300), "[2.65]", fontsize=10)
        p.insert_text((300, 300), "TOP VIEW", fontsize=10)
        # Zone markers on the border and stray characters.
        for k in range(8):
            p.insert_text((50 + k * 100, 590), str(8 - k), fontsize=7)
        for k, c in enumerate("ABCDEF"):
            p.insert_text((4, 60 + k * 90), c, fontsize=7)
        ruled(
            p,
            520,
            440,
            [80, 180],
            [["TITLE", "BRACKET"], ["CHECKED", "L. Brandt"], ["REV", "B"]],
        )

    rows = read(tmp_path, draw)
    assert titles(rows) == {"revision": "B"}
    (note,) = [r for r in rows if r["kind"] == "callout"]
    assert note["fields"] == {"text": "GRAIN DIRECTION"} and note["flag"] is True
    assert note["detail"]["type"] == "note"


def test_cells_of_an_unreadable_table_are_notes_not_titles_or_dimensions(tmp_path):
    head = ["POS.", "BENENNUNG", "MENGE", "WERKSTOFF", "BEMERKUNG"]
    table = [head] + [[*r, "LAGER"] for r in BOM]
    rows = read(tmp_path, lambda p: ruled(p, 60, 60, [45, 170, 45, 110, 90], table))
    assert boms(rows) == [] and titles(rows) == {}
    assert {"GEARBOX ASSY", "BENENNUNG", "STEEL", "LAGER"} <= set(texts(rows))
    assert all(
        r["flag"] and r["detail"]["type"] == "note"
        for r in rows
        if not r["fields"]["text"][0].isdigit()
    )


# OCR path


def scan(tmp_path, draw, turn=0, skew=0):
    with fitz.open(sheet(tmp_path, draw)) as d:
        pix = d[0].get_pixmap(dpi=300, alpha=False)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if turn:
        im = im.rotate(turn, expand=True)
    if skew:
        im = im.rotate(skew, expand=True, fillcolor="white")
    im.save(tmp_path / "sheet.png")
    return extract(tmp_path / "sheet.png", 0), im.size


def skewed(p):
    for i, t in enumerate(["10 +0.2/0", "1.250", "100", "25 ±0.1"]):
        p.insert_text((80 + 180 * i, 120 + 60 * i), t, fontsize=11)
    p.draw_rect(fitz.Rect(30, 30, 812, 565), width=1)
    ruled(
        p,
        520,
        440,
        [80, 180],
        [["PART NO", "0042-7"], ["REV", "B"], ["SCALE", "1:2"]],
    )


def test_skewed_scan_is_straightened_before_reading(tmp_path):
    rows, (w, h) = scan(tmp_path, skewed, skew=3)
    got = {r["fields"]["text"]: r for r in rows if r["kind"] == "callout"}
    assert {"10 +0.2/0", "1.250", "100"} <= set(got)
    assert titles(rows) == {"part": "0042-7", "revision": "B", "scale": "1:2"}
    # The box is in the pixels of the skewed original.
    a = np.asarray(Image.open(tmp_path / "sheet.png").convert("L"))
    l, t, r, b = got["100"]["box"]
    crop = a[int(t * h) : int(b * h) + 1, int(l * w) : int(r * w) + 1]
    assert (crop < 128).mean() > 0.08


def test_low_confidence_number_on_a_scan_is_flagged():
    from app import extract as module

    words = [
        (0.1, 0.1, 0.15, 0.12, module.Faint("400")),
        (0.1, 0.3, 0.15, 0.32, "100"),
    ]
    rows = module.parse(words, "OCR")
    assert [(r["fields"]["text"], r["flag"]) for r in rows] == [
        ("400", True),
        ("100", False),
    ]
    assert module.NUMERIC_CONFIDENCE > 60


def test_sideways_scan_reads_the_table_cell_by_cell(tmp_path):
    table = [
        ["ITEM", "PART NO", "DESCRIPTION", "QTY", "MATERIAL", "REMARKS"],
        ["1", "100-001", "BASE PLATE ASSY", "1", "STEEL", "WELDED"],
        ["1.2", "100-003", "GUSSET", "4", "S355", "SEE NOTE 3"],
        ["2", "200-010", "HEX BOLT M8x25", "6", "A2-70", "ISO 4017"],
        ["3", "", "WASHER", "", "A2", "AS REQD"],
        ["4", "200-012", "NUT M8", "6", "", ""],
    ]
    rows, _ = scan(
        tmp_path, lambda p: ruled(p, 60, 60, [40, 80, 160, 40, 80, 90], table, 24), 90
    )
    found = [r for r in rows if r["kind"] == "bom"]
    assert [(r["fields"], r["extra"]["part_number"]) for r in found] == [
        ({"item": i, "name": n, "qty": q, "material": m}, pn)
        for i, pn, n, q, m, _ in table[1:]
    ]
    assert "SEE NOTE 3" not in texts(rows)
    # Rotated 90° counter-clockwise, the table's rows run up the left edge.
    for r in found:
        l, t, u, v = r["box"]
        assert u - l < v - t and l < 0.4
