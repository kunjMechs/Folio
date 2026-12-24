import pymupdf as fitz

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
    # OCR tiles meet at y = 2725. The sideways note straddles that line.
    sheet.paste(note, (2000, 2725 - note.height // 2))
    target = tmp_path / "seam.png"
    sheet.save(target)
    callouts = [r for r in extract(target, 0) if r["kind"] == "callout"]
    assert [r["fields"]["text"] for r in callouts] == ["Ø12 ±0.10"]
    l, t, r, b = callouts[0]["box"]
    assert l < 2070 / 4200 < r and t < 2725 / 5600 < b
    assert callouts[0]["detail"]["upper"] == 0.1 and callouts[0]["flag"]
