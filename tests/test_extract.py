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
