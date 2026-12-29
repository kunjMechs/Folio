import numpy as np
import pymupdf as fitz
import pytest
from PIL import Image

from app import compare, extract


def rows(*items, method="Table OCR", material="Steel"):
    return [
        {
            "kind": "bom",
            "method": method,
            "flag": False,
            "box": [0.1, 0.1 * i, 0.5, 0.1 * i + 0.05],
            "fields": {"item": n, "name": "Pin", "qty": "1", "material": material},
        }
        for i, n in enumerate(items)
    ]


@pytest.mark.parametrize(
    "items,flagged",
    [
        (("1", "2", "3", "34", "3.2", "4"), ["34"]),
        (("1", "2", "3", "3.1", "3.2", "4"), []),
        (("4", "3.2", "3.1", "3", "2", "1"), []),
        (("10", "20", "30", "40"), []),
        (("1", "2", "3", "5", "6", "7"), []),
    ],
)
def test_an_item_out_of_order_is_flagged(items, flagged):
    table = rows(*items)
    extract.doubt_rows(table)
    assert [r["fields"]["item"] for r in table if r["flag"]] == flagged


def test_a_material_of_only_punctuation_is_flagged_but_a_dash_is_not():
    for material, flag in ((":", True), ("-", False), ("", False), ("PVC", False)):
        table = rows("1", "2", material=material)
        extract.doubt_rows(table)
        assert all(r["flag"] is flag for r in table)


def scan(path, text, seed, shift=0):
    with fitz.open() as d:
        p = d.new_page(width=842, height=595)
        p.draw_rect((60 + shift, 60, 500 + shift, 400))
        p.draw_circle((250 + shift, 200), 60)
        p.insert_text((560 + shift, 200), text, fontsize=11)
        pix = p.get_pixmap(dpi=200)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 3).astype(int)
    noise = np.random.default_rng(seed).normal(0, 6, a.shape)
    Image.fromarray(np.clip(a * 0.94 + noise, 0, 255).astype(np.uint8)).save(path)
    return {"path": str(path), "page": 0, "w": pix.w, "h": pix.h}


@pytest.mark.parametrize("shift", [0, 6])
@pytest.mark.parametrize(
    "other,kept",
    [("4X 18.0 THRU", 0), ("4X 16.0 THRU", 1), ("4X 18.5 THRU", 1), ("", 1)],
)
def test_only_unchanged_print_is_set_aside(tmp_path, other, kept, shift):
    x = scan(tmp_path / "a.png", "4X 18.0 THRU", 1)
    y = scan(tmp_path / "b.png", other, 2, shift)
    box = [558 / 842, 188 / 595, 640 / 842, 204 / 595]
    record = {
        "id": 1,
        "kind": "callout",
        "method": "OCR",
        "version": 0,
        "box": box,
        "fields": {"text": "4X 18.0 THRU"},
    }
    changes = compare.semantic([record], [])
    result = compare.visual(x, y, [box])
    assert result["aligned"]
    left, noise = compare.separate_ocr_noise(x, y, [record], changes, result)
    assert (len(left), len(noise)) == (kept, 1 - kept)


@pytest.mark.parametrize("value", ["A", "B", "C", "2", ""])
def test_a_lone_revision_letter_in_a_cell_is_found_or_left_empty(tmp_path, value):
    with fitz.open() as d:
        p = d.new_page(width=842, height=595)
        p.draw_rect((60, 60, 500, 400))
        cells = [
            ("PART NO.", "BRK-2041"),
            ("REV", value),
            ("UNITS", "mm"),
            ("SCALE", "1:2"),
        ]
        for i, (name, text) in enumerate(cells):
            x = 420 + 100 * i
            p.draw_rect((x, 500, x + 100, 550))
            p.insert_text((x + 4, 512), name, fontsize=8)
            p.insert_text((x + 6, 536), text, fontsize=12)
        path = tmp_path / "s.png"
        p.get_pixmap(dpi=200).save(path)
    found = {
        k: (v, r["flag"], r["box"])
        for r in extract.extract(path, 0)
        if r["kind"] == "title"
        for k, v in r["fields"].items()
    }
    assert found["part"][0] == "BRK-2041" and found["scale"][0] == "1:2"
    assert found["units"][0] == "mm"
    if not value:
        assert "revision" not in found
    else:
        assert found["revision"][0] == value
        l, t, r, b = found["revision"][2]
        assert 520 / 842 < l < r < 620 / 842 and 512 / 595 < t < b < 550 / 595


def test_a_label_with_a_colon_and_no_value_is_left_empty():
    from app import raster

    page = Image.new("RGB", (800, 600), "white")
    words = [(0.1, 0.1, 0.2, 0.12, "Sheet:"), (0.1, 0.3, 0.2, 0.32, "REV =")]
    assert raster.missed_titles(page, (0, 0, 1, 1), words, []) == []
