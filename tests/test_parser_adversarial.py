import pymupdf as fitz
import pytest

from app import extract as module
from app.extract import classify, extract


def ruled(p, x0, y0, widths, rows, h=18):
    for r, row in enumerate(rows):
        x = x0
        for width, cell in zip(widths, row, strict=True):
            p.draw_rect(
                fitz.Rect(x, y0 + r * h, x + width, y0 + (r + 1) * h), width=0.5
            )
            parts = cell.split("\n")
            for k, part in enumerate(parts):
                p.insert_text(
                    (x + 3, y0 + r * h + 11 + k * 9),
                    part,
                    fontsize=9 if len(parts) == 1 else 7,
                )
            x += width


def sheet(tmp_path, draw, scan=False, pages=1):
    target = tmp_path / "sheet.pdf"
    with fitz.open() as d:
        for i in range(pages):
            draw(d.new_page(width=842, height=595), *([i] if pages > 1 else []))
        d.save(target)
        if scan:
            target = tmp_path / "sheet.png"
            d[0].get_pixmap(dpi=300, alpha=False).save(target)
    return target


def titles(rows):
    return {k: v for r in rows if r["kind"] == "title" for k, v in r["fields"].items()}


def texts(rows):
    return [r["fields"]["text"] for r in rows if r["kind"] == "callout"]


def title_block(p):
    x, y = 480, 440
    top = [("PART NO", "007-4410-A"), ("REV", "C"), ("MATERIAL", "AL 6061-T6")]
    low = [
        ("SCALE", "1:2"),
        ("UNITS", "mm"),
        ("DRAWN BY", "J. Smith"),
        ("DATE", "05-MAR-2024"),
    ]
    for cells, width in [(top, 110), (low, 82.5)]:
        for i, (name, value) in enumerate(cells):
            p.draw_rect(
                fitz.Rect(x + i * width, y, x + (i + 1) * width, y + 34), width=0.5
            )
            p.insert_text((x + i * width + 3, y + 9), name, fontsize=6)
            p.insert_text((x + i * width + 3, y + 26), value, fontsize=10)
        y += 34
    p.insert_text((40, 60), "MATERIAL SHALL BE FREE OF BURRS", fontsize=9)
    p.insert_text((40, 120), "SCALE 2:1", fontsize=9)
    p.insert_text((40, 160), "AUTHOR UNKNOWN", fontsize=9)


BLOCK = {
    "part": "007-4410-A",
    "revision": "C",
    "material": "AL 6061-T6",
    "scale": "1:2",
    "units": "mm",
    "author": "J. Smith",
    "date": "05-MAR-2024",
}


def test_label_cell_names_the_value_in_the_cell_to_its_right(tmp_path):
    cells = [
        ["DWG NO", "A-00123"],
        ["REVISION", "02"],
        ["MATL", "STEEL S355"],
        ["SCALE", "NTS"],
        ["UNIT", "inch"],
        ["DRAWN", "M. O'Neil"],
        ["DATE", "2024/03/05"],
        ["TITLE", "BRACKET, MOUNTING"],
    ]
    rows = extract(sheet(tmp_path, lambda p: ruled(p, 520, 380, [90, 200], cells)), 0)
    assert titles(rows) == {
        "drawing": "A-00123",
        "revision": "02",
        "material": "STEEL S355",
        "scale": "NTS",
        "units": "inch",
        "author": "M. O'Neil",
        "date": "2024/03/05",
    }
    assert texts(rows) == []


def test_label_above_value_keeps_a_two_word_label_whole(tmp_path):
    rows = extract(sheet(tmp_path, title_block), 0)
    assert titles(rows) == BLOCK
    assert sum(r["kind"] == "title" for r in rows) == len(BLOCK)


def test_detail_scale_outside_the_title_block_is_a_note(tmp_path):
    rows = extract(sheet(tmp_path, title_block), 0)
    (note,) = [r for r in rows if r["fields"].get("text") == "SCALE 2:1"]
    assert note["kind"] == "callout" and note["detail"]["type"] == "note"
    assert "UNKNOWN" not in str([r["fields"] for r in rows])


def test_scanned_title_block_pairs_labels_like_the_vector_path(tmp_path):
    rows = extract(sheet(tmp_path, title_block, scan=True), 0)
    assert titles(rows) == BLOCK
    assert "SCALE 2:1" in texts(rows)


def boms(rows):
    return [r["fields"] for r in rows if r["kind"] == "bom"]


def test_rows_above_a_header_at_the_bottom_are_read(tmp_path):
    table = [
        ["3", "SHAFT", "1", "C45"],
        ["2", "BEARING 6204", "2", "STEEL"],
        ["1", "HOUSING", "1", "GG25"],
        ["POS", "DESCRIPTION", "QTY", "MATERIAL"],
    ]
    rows = extract(
        sheet(tmp_path, lambda p: ruled(p, 400, 300, [40, 160, 40, 90], table)), 0
    )
    assert boms(rows) == [
        {"item": "3", "name": "SHAFT", "qty": "1", "material": "C45"},
        {"item": "2", "name": "BEARING 6204", "qty": "2", "material": "STEEL"},
        {"item": "1", "name": "HOUSING", "qty": "1", "material": "GG25"},
    ]
    assert texts(rows) == []


def test_continuation_sheet_reads_columns_from_the_earlier_header(tmp_path):
    tables = [
        [
            ["ITEM", "NAME", "QTY", "MATERIAL"],
            ["1", "FRAME ASSY", "1", "STEEL"],
            ["1.1", "RAIL", "2", "S235"],
        ],
        [
            ["1.2", "CROSS MEMBER", "3", "S235"],
            ["2.1", "SCREW M4", "8", "A2"],
            ["3", "LABEL", "", "PVC"],
            ["4", "PAINT RAL7035", "AR", "EPOXY"],
        ],
    ]
    target = sheet(
        tmp_path, lambda p, i: ruled(p, 60, 60, [40, 180, 40, 100], tables[i]), pages=2
    )
    rows = extract(target, 1)
    assert boms(rows) == [
        {"item": "1.2", "name": "CROSS MEMBER", "qty": "3", "material": "S235"},
        {"item": "2.1", "name": "SCREW M4", "qty": "8", "material": "A2"},
        {"item": "3", "name": "LABEL", "qty": "", "material": "PVC"},
        {"item": "4", "name": "PAINT RAL7035", "qty": "AR", "material": "EPOXY"},
    ]
    assert [r["flag"] for r in rows] == [False, False, True, True]


def test_scanned_six_column_table_keeps_each_row_in_its_own_cells(tmp_path):
    table = [
        ["ITEM", "PART NO", "DESCRIPTION", "QTY", "MATERIAL", "REMARKS"],
        ["1", "100-001", "BASE PLATE ASSY", "1", "STEEL", "WELDED"],
        ["1.1", "100-002", "PLATE, BASE\nMACHINED", "1", "S355", ""],
        ["1.2", "100-003", "GUSSET", "4", "S355", "SEE NOTE 3"],
        ["2", "200-010", "HEX BOLT M8x25", "6", "A2-70", "ISO 4017"],
        ["3", "", "WASHER", "", "A2", "AS REQD"],
        ["4", "200-012", "NUT M8", "6", "", ""],
    ]
    widths = [40, 80, 160, 40, 80, 90]
    rows = extract(
        sheet(tmp_path, lambda p: ruled(p, 60, 60, widths, table, 24), scan=True),
        0,
    )
    found = [r for r in rows if r["kind"] == "bom"]
    assert [(r["fields"], r["extra"]["part_number"]) for r in found] == [
        ({"item": i, "name": n.replace("\n", " "), "qty": q, "material": m}, pn)
        for i, pn, n, q, m, _ in table[1:]
    ]
    # A clean read carries no flag: only the missing quantity and the two repaired
    # "$355" material cells are uncertain.
    assert [r["flag"] for r in found] == [False, True, True, False, True, False]
    assert len(found) == len(rows)


@pytest.mark.parametrize(
    "text,want",
    [
        ("1.250 +.005/-.000", ("tolerance", 1.25, 0.005, 0.0, None)),
        ("10 +0.2/0", ("tolerance", 10.0, 0.2, 0.0, None)),
        ("Ø8 -0.01/-0.03", ("tolerance", 8.0, -0.01, -0.03, None)),
        ("30° ±0°30'", ("tolerance", 30.0, 0.5, -0.5, "deg")),
        ("30° ±0°30'36\"", ("tolerance", 30.0, 0.51, -0.51, "deg")),
        ("Ø12.00 +0.05/-0.02", ("tolerance", 12.0, 0.05, -0.02, None)),
        ("Ø20 +0.021 -0.008", ("tolerance", 20.0, 0.021, -0.008, None)),
    ],
)
def test_limit_forms(text, want):
    d = classify(text)
    assert (d["type"], d["nominal"], d["upper"], d["lower"], d["unit"]) == want


def test_fit_class_is_kept():
    d = classify("Ø10 H7")
    assert (d["type"], d["nominal"], d["symbol"], d["fit"]) == (
        "tolerance",
        10.0,
        "Ø",
        "H7",
    )
    assert d["upper"] is None and d["lower"] is None
    assert "fit" not in classify("Ø10") and "fit" not in classify("2X Ø6.5 THRU")
    # A date or a hardness range is not a pair of limits.
    assert classify("ISSUED 2024-03-05")["type"] == "note"
    assert classify("HEAT TREAT TO 58-62 HRC")["type"] == "note"


def test_inch_limits_with_leading_dot_decimals_are_emitted(tmp_path):
    rows = extract(
        sheet(tmp_path, lambda p: p.insert_text((60, 200), "1.250 +.005/-.000")), 0
    )
    assert texts(rows) == ["1.250 +.005/-.000"]


def callouts(p):
    for i, t in enumerate(["25 ±0.1", "100", "R5", "12.5 mm"]):
        p.insert_text((60, 60 + i * 40), t, fontsize=11)
    # Stacked limits beside their nominal.
    p.insert_text((60, 450), "Ø20", fontsize=11)
    p.insert_text((84, 445), "+0.021", fontsize=6)
    p.insert_text((84, 453), "-0.008", fontsize=6)
    # A feature control frame whose symbol cell is drawn, as no OCR model reads it.
    for x, width, value in [(400, 20, ""), (420, 34, "0.05"), (454, 18, "A")]:
        p.draw_rect(fitz.Rect(x, 100, x + width, 118), width=0.6)
        p.insert_text((x + 4, 113), value, fontsize=10)
    p.draw_line((405, 115), (410, 103), width=0.6)
    p.draw_line((410, 115), (415, 103), width=0.6)
    for k, x in enumerate((500, 560)):
        p.draw_circle((x, 480), 9, width=0.6)
        p.insert_text((x - 3, 484), str(k + 1), fontsize=10)
        p.draw_line((x - 9, 480), (x - 60, 440), width=0.4)
    # A hole with centre lines and a lone digit are not balloons.
    p.draw_circle((300, 300), 9, width=0.6)
    p.draw_line((285, 300), (315, 300), width=0.4)
    p.draw_line((300, 285), (300, 315), width=0.4)
    p.insert_text((640, 484), "3", fontsize=10)


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    target = sheet(tmp_path_factory.mktemp("scan"), callouts, scan=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "RASTER_BALLOONS", True)
        return extract(target, 0)


def test_scan_flag_marks_only_uncertain_rows(scanned):
    flags = {r["fields"]["text"]: r["flag"] for r in scanned}
    assert not flags["100"] and not flags["R5"] and flags["25 ±0.1"]


def test_scan_joins_stacked_limits(scanned):
    (row,) = [r for r in scanned if r["detail"]["nominal"] == 20]
    d = row["detail"]
    assert (d["type"], d["upper"], d["lower"]) == ("tolerance", 0.021, -0.008)


def test_scan_feature_control_frame_is_flagged_for_completion(scanned):
    (row,) = [r for r in scanned if r["detail"]["type"] == "gdt"]
    assert row["flag"] and row["detail"]["symbol"] is None
    assert row["detail"]["nominal"] == 0.05 and "0.05" in row["fields"]["text"]
    x, y, u, v = row["box"]
    assert x < 430 / 842 < u and y < 109 / 595 < v


def test_scan_balloons_need_a_circle_around_digits(scanned):
    found = [r for r in scanned if r["detail"]["type"] == "balloon"]
    assert sorted(r["fields"]["text"] for r in found) == ["1", "2"]
    assert all(r["method"] == "OCR" for r in found)
    assert "3" not in texts(scanned)


def dimension(p, y, ends):
    p.draw_line((100, y), (200, y), width=0.4)
    for x, tip in ((100, 6), (200, -6)):
        if ends == "arrows":
            p.draw_polyline(
                [(x, y), (x + tip, y - 2), (x + tip, y + 2), (x, y)], fill=(0, 0, 0)
            )
        elif ends == "extension":
            p.draw_line((x, y - 4), (x, y + 30), width=0.4)
    p.insert_text((147, y - 3), "7", fontsize=10)


@pytest.mark.parametrize("ends", ["arrows", "extension"])
def test_single_digit_on_a_dimension_line_is_a_dimension(tmp_path, ends):
    rows = extract(sheet(tmp_path, lambda p: dimension(p, 200, ends)), 0)
    assert texts(rows) == ["7"]
    assert (
        rows[0]["detail"]["type"] == "dimension" and rows[0]["detail"]["nominal"] == 7
    )


def test_single_digit_without_a_dimension_line_stays_out(tmp_path):
    def draw(p):
        p.insert_text((147, 100), "7", fontsize=10)
        # A plain line with no terminators, and a ruled cell around an item number.
        p.draw_line((100, 203), (200, 203), width=0.4)
        p.insert_text((147, 200), "3", fontsize=10)
        ruled(p, 400, 300, [40, 60], [["4", "B"], ["5", "C"]])
        for x in (400, 440, 500):
            p.draw_line((x, 400), (x, 436), width=0.4)
        for y in (400, 418, 436):
            p.draw_line((400, y), (500, y), width=0.4)
        p.insert_text((415, 412), "6", fontsize=9)
        p.insert_text((415, 430), "8", fontsize=9)

    assert extract(sheet(tmp_path, draw), 0) == []
