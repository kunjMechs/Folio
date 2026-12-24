import pymupdf as fitz

from app.extract import extract


def table(tmp_path, xs, rows, page=0):
    target = tmp_path / "table.pdf"
    with fitz.open() as d:
        for _ in range(page + 1):
            p = d.new_page(width=900, height=500)
        for i, row in enumerate(rows):
            for x, value in zip(xs, row, strict=True):
                p.insert_text((x, 200 + 24 * i), value)
        d.save(target)
    return [r for r in extract(target, page) if r["kind"] == "bom"]


def test_continuation_sheet_without_a_header(tmp_path):
    found = table(
        tmp_path,
        (40, 120, 420, 520),
        [
            ("5", "Gasket", "2", "NBR"),
            ("6", "Hex bolt M8", "8", "A2-70"),
            ("7", "Washer", "8", "A2"),
        ],
        page=1,
    )
    assert [r["fields"] for r in found] == [
        {"item": "5", "name": "Gasket", "qty": "2", "material": "NBR"},
        {"item": "6", "name": "Hex bolt M8", "qty": "8", "material": "A2-70"},
        {"item": "7", "name": "Washer", "qty": "8", "material": "A2"},
    ]


def test_numbered_lines_that_are_not_parts_stay_out_of_the_table(tmp_path):
    holes = [("1", "10", "20", "5"), ("2", "30", "20", "5")]
    assert table(tmp_path, (40, 120, 420, 520), holes) == []
    history = [("1", "Initial release", "KM", "2026"), ("2", "Hole moved", "KM", "x")]
    assert table(tmp_path, (40, 120, 420, 520), history) == []


def test_part_number_column_goes_to_extra(tmp_path):
    found = table(
        tmp_path,
        (40, 110, 220, 470, 560),
        [
            ("ITEM", "PART NO", "DESCRIPTION", "QTY", "MATERIAL"),
            ("1", "P-100", "BASE PLATE", "1", "S235"),
            ("2", "P-101", "COVER", "2", "AlMg3"),
        ],
    )
    assert [(r["fields"], r["extra"]) for r in found] == [
        (
            {"item": "1", "name": "BASE PLATE", "qty": "1", "material": "S235"},
            {"part_number": "P-100"},
        ),
        (
            {"item": "2", "name": "COVER", "qty": "2", "material": "AlMg3"},
            {"part_number": "P-101"},
        ),
    ]


def test_part_number_fills_material_when_no_material_column(tmp_path):
    found = table(
        tmp_path,
        (40, 110, 220, 470),
        [
            ("ITEM", "P/N", "DESCRIPTION", "QTY"),
            ("1", "P-100", "BASE PLATE", "1"),
            ("2", "P-101", "COVER", "2"),
        ],
    )
    assert [r["fields"] for r in found] == [
        {"item": "1", "name": "BASE PLATE", "qty": "1", "material": "P-100"},
        {"item": "2", "name": "COVER", "qty": "2", "material": "P-101"},
    ]
    assert all("extra" not in r for r in found)
