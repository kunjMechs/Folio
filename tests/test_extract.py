from pathlib import Path

from app.extract import extract


def test_fields():
    for b, rev in enumerate("AB"):
        rows = extract(Path("samples/Fixture-" + rev + ".pdf"), b)
        assert len([r for r in rows if r["kind"] == "bom"]) == 4
        assert any(r["fields"].get("qty") == str(4 + b * 2) for r in rows)
        assert all(0 <= min(r["box"]) <= max(r["box"]) <= 1 for r in rows)
        assert any("Ø12" in str(r) for r in rows)


def test_rotated():
    assert any(
        r["fields"].get("text") == "10 ±0.1"
        for r in extract("samples/Fixture-A.pdf", 1)
    )


def test_alternate_columns():
    assert any(
        r["fields"].get("qty") == "12" for r in extract("samples/Heldout.pdf", 0)
    )


def test_mixed():
    rows = extract("samples/Mixed.pdf", 0)
    assert {r["method"] for r in rows} == {"Vector", "OCR"}
    assert any(r["fields"].get("qty") == "4" for r in rows)


def test_wrapped_cell_joins_its_row_once(tmp_path):
    import pymupdf as fitz

    target = tmp_path / "wrapped.pdf"
    with fitz.open() as d:
        p = d.new_page(width=900, height=500)
        table = [
            (300, ("ITEM", "DESCRIPTION", "QTY", "MATERIAL")),
            (324, ("1", "Bearing housing with", "2", "EN-GJL-250")),
            (337, ("", "integral mounting foot", "", "cast iron")),
            (361, ("2", "Seal", "4", "EPDM")),
        ]
        for y, row in table:
            for x, value in zip((40, 120, 420, 520), row):
                p.insert_text((x, y), value)
        p.insert_text((120, 420), "NOTE: deburr all edges")
        d.save(target)
    rows = extract(target, 0)
    parts = [r for r in rows if r["kind"] == "bom"]
    assert [r["fields"] for r in parts] == [
        {
            "item": "1",
            "name": "Bearing housing with integral mounting foot",
            "qty": "2",
            "material": "EN-GJL-250 cast iron",
        },
        {"item": "2", "name": "Seal", "qty": "4", "material": "EPDM"},
    ]
    # The row box grows to cover both lines of evidence.
    assert parts[0]["box"][3] > 337 / 500 - 0.02 > parts[0]["box"][1]
    assert sum("deburr" in r["fields"].get("text", "") for r in rows) == 1
