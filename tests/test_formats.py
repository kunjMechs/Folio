"""Every accepted format goes through the same upload, queue and extraction path."""

import io

import pymupdf as fitz
import pytest
from PIL import Image

from app import drawing, worker


def page(text=("Part number: 00417-A", "Rev: C", "Ø12 ±0.10")):
    doc = fitz.open()
    p = doc.new_page(width=842, height=595)
    for n, line in enumerate(text):
        p.insert_text((60, 80 + 30 * n), line, fontsize=14)
    p.draw_rect(fitz.Rect(300, 200, 500, 320))
    return doc, p


def raster(fmt):
    _doc, p = page()
    pix = p.get_pixmap(dpi=200)
    out = io.BytesIO()
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(out, fmt)
    return out.getvalue()


def values(client, name, data):
    reply = client.post(
        "/api/projects/formats/revisions", files={"files": (name, data)}
    )
    assert reply.status_code == 202, reply.text
    while worker.step():
        pass
    sheets = client.get("/api/projects/formats").json()["sheets"]
    assert all(s["state"] == "done" and s["source_name"] == name for s in sheets)
    return {
        k: (v, r["method"])
        for s in sheets
        for r in s["records"]
        for k, v in r["fields"].items()
    }


def test_svg_keeps_vector_text(client):
    _doc, p = page()
    found = values(client, "plan.svg", p.get_svg_image(text_as_path=False).encode())
    assert found["part"] == ("00417-A", "Vector")
    assert found["revision"][0] == "C"


@pytest.mark.parametrize(
    "name,fmt", [("scan.tif", "TIFF"), ("scan.png", "PNG"), ("scan.jpg", "JPEG")]
)
def test_raster_formats_are_read_locally(client, name, fmt):
    found = values(client, name, raster(fmt))
    assert found["part"][0] == "00417-A" and "OCR" in found["part"][1]


@pytest.mark.parametrize(
    "name,data",
    [
        ("model.dxf", b"0\nSECTION\n"),
        ("part.step", b"ISO-10303-21;"),
        ("fake.png", b"%PDF-1.4 not an image"),
        ("empty.pdf", b""),
    ],
)
def test_unsupported_or_damaged_files_are_refused_with_guidance(client, name, data):
    reply = client.post(
        "/api/projects/formats/revisions", files={"files": (name, data)}
    )
    assert reply.status_code == 422 and len(reply.json()["detail"]) > 15
    assert client.get("/api/projects/formats").status_code == 404


def test_multi_page_tiff_becomes_one_sheet_per_frame(client, tmp_path):
    scan = Image.open("samples/Scan-A.png").convert("RGB")
    path = tmp_path / "package.tif"
    scan.save(
        path, save_all=True, append_images=[scan.rotate(180)], compression="tiff_lzw"
    )
    r = client.post(
        "/api/projects/tiff/revisions",
        files=[("files", ("package.tif", path.read_bytes()))],
    )
    assert r.status_code == 202
    while worker.step():
        pass
    sheets = client.get("/api/projects/tiff").json()["sheets"]
    assert [s["source_name"] for s in sheets] == [
        "package.tif · frame 1",
        "package.tif · frame 2",
    ]
    assert all(s["state"] == "done" for s in sheets)
    assert any(r["kind"] == "bom" for r in sheets[0]["records"])


def test_a0_scan_at_300_dpi_fits_and_larger_is_refused(tmp_path):
    a0, big = tmp_path / "a0.png", tmp_path / "big.png"
    Image.new("1", (14043, 9933), 1).save(a0)
    Image.new("1", (15100, 10000), 1).save(big)
    assert drawing.inspect(a0) == [(14043, 9933)]
    with pytest.raises(ValueError, match="150 megapixels"):
        drawing.inspect(big)
