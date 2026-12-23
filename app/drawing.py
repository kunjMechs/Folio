import io
from pathlib import Path

import pymupdf as fitz
from PIL import Image

Image.MAX_IMAGE_PIXELS = 100000000


from functools import wraps
from threading import RLock

# PyMuPDF must not be called concurrently from request threads.
_lock = RLock()


def serialized(fn):
    @wraps(fn)
    def safe(*a, **kwargs):
        with _lock:
            return fn(*a, **kwargs)

    return safe


@serialized
def inspect(path):
    if path.suffix == ".pdf":
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Invalid PDF")
        with fitz.open(path) as d:
            if d.needs_pass or not 1 <= len(d) <= 50:
                raise ValueError("Expected 1–50 unencrypted sheets")
            return [(p.rect.width, p.rect.height) for p in d]
    with Image.open(path) as im:
        if im.format not in ("PNG", "JPEG") or im.width * im.height > 100000000:
            raise ValueError("Use a PNG or JPEG up to 100 megapixels")
        im.verify()
        return [im.size]


@serialized
def render(path, page, width=1500, box=(0, 0, 1, 1)):
    path = Path(path)
    if path.suffix == ".pdf":
        with fitz.open(path) as d:
            p = d[page]
            w, h = p.rect.width, p.rect.height
            clip = fitz.Rect(*(v * s for v, s in zip(box, (w, h, w, h))))
            scale = (
                min(width / w, 6000 / h)
                if box == (0, 0, 1, 1)
                else min(width / w, 6000 / max(0.001, clip.height))
            )
            pix = p.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    with Image.open(path) as im:
        w, h = im.size
        a = im.crop(tuple(round(v * s) for v, s in zip(box, (w, h, w, h))))
        if "A" in a.getbands():
            bg = Image.new("RGB", a.size, "white")
            bg.paste(a, mask=a.getchannel("A"))
            a = bg
        a.thumbnail((max(1, round(width * (box[2] - box[0]))), 6000))
        return a.convert("RGB")


def png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()
