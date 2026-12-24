import pymupdf as fitz
import pytest
from PIL import Image

from app import drawing, extract


def test_large_scanned_sheet_is_read_at_300_dpi_in_bounded_tiles(tmp_path, monkeypatch):
    target = tmp_path / "large.pdf"
    with fitz.open() as source, fitz.open() as d:
        p = source.new_page(width=2700, height=1000)
        p.insert_text((300, 300), "Ø12 ±0.10", fontsize=4)
        p.insert_text((2300, 800), "Part no: LG-7", fontsize=4)
        p.insert_text((1500, 500), "Ø8 ±0.05", fontsize=4)
        pix = p.get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), colorspace="gray")
        d.new_page(width=2700, height=1000).insert_image(
            fitz.Rect(0, 0, 2700, 1000), pixmap=pix
        )
        d.save(target)
    sizes = []
    render = drawing.render

    def spy(*a, **k):
        im = render(*a, **k)
        sizes.append(im.width * im.height)
        return im

    monkeypatch.setattr(drawing, "render", spy)
    rows = extract.extract(target, 0)
    assert any(r["fields"].get("text") == "Ø12 ±0.10" for r in rows)
    assert any(r["fields"].get("part") == "LG-7" for r in rows)
    assert max(sizes) <= 5500 * 6000


def test_rotated_tolerance_across_a_tile_seam_is_read_whole_and_once(tmp_path):
    import pymupdf as fitz
    from PIL import Image

    from app.extract import extract

    def stamp(text, size=30, w=520, h=70):
        with fitz.open() as d:
            p = d.new_page(width=w, height=h)
            p.insert_text((8, 46), text, fontsize=size)
            pix = p.get_pixmap(dpi=144)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    sheet = Image.new("RGB", (4200, 5600), "white")
    sheet.paste(stamp("Part number: AB-12"), (300, 300))
    sheet.paste(stamp("Material: Steel"), (300, 500))
    note = stamp("Ø12 ±0.10", 34, 300, 70).rotate(90, expand=True)
    sheet.paste(note, (2000, 2725 - note.height // 2))
    target = tmp_path / "seam.png"
    sheet.save(target)
    callouts = [r for r in extract(target, 0) if r["kind"] == "callout"]
    assert [r["fields"]["text"] for r in callouts] == ["Ø12 ±0.10"]
    l, t, r, b = callouts[0]["box"]
    assert l < 2070 / 4200 < r and t < 2725 / 5600 < b
    assert callouts[0]["detail"]["upper"] == 0.1 and callouts[0]["flag"]


def test_large_image_file_keeps_its_small_text(tmp_path):
    with fitz.open() as source:
        p = source.new_page(width=1900, height=2384)
        p.insert_text((300, 300), "Ø12 ±0.10", fontsize=5)
        p.insert_text((1500, 2100), "Part no: LG-7", fontsize=5)
        pix = p.get_pixmap(dpi=300, colorspace="gray")
    target = tmp_path / "large.jpg"
    pix.save(target, jpg_quality=85)
    rows = extract.extract(target, 0)
    (note,) = [r for r in rows if r["fields"].get("text") == "Ø12 ±0.10"]
    assert abs(note["box"][0] - 300 / 1900) < 0.003
    assert abs(note["box"][3] - 300 / 2384) < 0.003
    assert any(r["fields"].get("part") == "LG-7" for r in rows)


@pytest.fixture(scope="module")
def small_print(tmp_path_factory):
    with fitz.open() as source:
        p = source.new_page(width=1900, height=2384)
        for n, line in enumerate(
            ["Part no: LG-7", "Revision: B", "Material: Steel", "Ø12 ±0.10", "Ø8 ±0.05"]
        ):
            p.insert_text((300, 300 + 40 * n), line, fontsize=14 if n < 3 else 5)
        p.insert_text((900, 1200), "125.50", fontsize=5, rotate=90)
        pix = p.get_pixmap(dpi=300, colorspace="gray")
    target = tmp_path_factory.mktemp("small") / "up.png"
    pix.save(target)
    return target


def test_small_vertical_dimension_on_a_large_scan_is_read(small_print):
    texts = [r["fields"].get("text") for r in extract.extract(small_print, 0)]
    assert "125.50" in texts


def test_large_scan_turned_on_its_side_keeps_its_small_text(small_print, tmp_path):
    target = tmp_path / "turned.png"
    with Image.open(small_print) as im:
        im.transpose(Image.Transpose.ROTATE_90).save(target)
    rows = extract.extract(target, 0)
    texts = [r["fields"].get("text") for r in rows]
    assert {"Ø12 ±0.10", "Ø8 ±0.05"} <= set(texts)
    (note,) = [r for r in rows if r["fields"].get("text") == "Ø12 ±0.10"]
    assert abs(note["box"][0] - 420 / 2384) < 0.01
    assert abs(note["box"][3] - (1 - 300 / 1900)) < 0.01


def test_small_tolerance_under_large_text_is_read_at_any_sheet_size(
    small_print, tmp_path
):
    target = tmp_path / "part.png"
    with Image.open(small_print) as im:
        im.crop((0, 0, 3800, 2850)).save(target)
    texts = [r["fields"].get("text") for r in extract.extract(target, 0)]
    assert {"Ø12 ±0.10", "Ø8 ±0.05"} <= set(texts)


def test_turned_sheet_with_only_small_text_is_set_upright(tmp_path):
    with fitz.open() as source:
        p = source.new_page(width=2384, height=1900)
        for n in range(24):
            p.insert_text(
                (300, 300 + 14 * n), f"{n + 1}. Remove burrs from edges", fontsize=5
            )
            p.insert_text((1500, 1200 + 14 * n), f"Ø{n + 11} ±0.10", fontsize=5)
        pix = p.get_pixmap(dpi=300, colorspace="gray")
    pix.save(tmp_path / "up.png")
    with Image.open(tmp_path / "up.png") as im:
        im.transpose(Image.Transpose.ROTATE_270).save(tmp_path / "down.png")
    texts = [
        r["fields"].get("text", "") for r in extract.extract(tmp_path / "down.png", 0)
    ]
    assert sum(t.endswith("±0.10") for t in texts) >= 22
    assert sum("Remove burrs" in t for t in texts) >= 22
