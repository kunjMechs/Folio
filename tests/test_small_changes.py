import pymupdf as fitz
import pytest

from app.compare import visual


def plate(path, hole=4.0, move=0.0, shift=0.0, width=1191, extra=False):
    with fitz.open() as d:
        p = d.new_page(width=width, height=842)
        p.draw_rect((120 + shift, 120, 620 + shift, 420), width=1.5)
        for x, y, r in (
            (180, 180, 18),
            (560 - move, 180, 18),
            (370, 270, 60),
            (270, 360, hole),
        ):
            p.draw_circle((x + shift, y), r, width=1)
        if extra:
            p.draw_circle((370 + shift, 160), 15, width=1)
        p.insert_text((700 + shift, 500), "PART NO: P-1", fontsize=12)
        d.save(path)
    return {"path": str(path), "page": 0}


@pytest.mark.parametrize("hole", [5.0, 5.5, 6.0, 7.0])
def test_a_slightly_larger_hole_is_reported_in_place(tmp_path, hole):
    result = visual(plate(tmp_path / "a.pdf"), plate(tmp_path / "b.pdf", hole), [])
    assert result["aligned"] and result["regions"]
    for r in result["regions"]:
        l, t, right, b = r["a"] or r["b"]
        assert l < 270 / 1191 < right and t < 360 / 842 < b


@pytest.mark.parametrize("shift", [0.0, 0.3, 1.7, 7.3])
def test_a_shifted_export_has_no_changes(tmp_path, shift):
    result = visual(
        plate(tmp_path / "a.pdf"), plate(tmp_path / "b.pdf", shift=shift), []
    )
    assert result["aligned"] and result["regions"] == []


def test_a_sparse_pair_on_a_slightly_different_page_is_compared(tmp_path):
    a = plate(tmp_path / "a.pdf")
    b = plate(tmp_path / "b.pdf", move=45, width=1197, extra=True)
    result = visual(a, b, [])
    assert result["aligned"]
    assert sorted(r["type"] for r in result["regions"]) == ["Added", "Moved"]
