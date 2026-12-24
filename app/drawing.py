import io
import subprocess
import sys
from pathlib import Path

import pymupdf as fitz
from PIL import Image

PIXELS = 150000000
Image.MAX_IMAGE_PIXELS = PIXELS


from functools import wraps
from threading import RLock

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
        if (
            im.format not in ("PNG", "JPEG", "TIFF")
            or im.width * im.height > PIXELS
            or getattr(im, "n_frames", 1) != 1
        ):
            raise ValueError("Use a single-page PNG, JPEG or TIFF up to 150 megapixels")
        im.verify()
        return [im.size]


@serialized
def split(path):
    """One PNG per frame of a multi-page TIFF, or the file itself for anything else."""
    if path.suffix not in (".tif", ".tiff"):
        return [path]
    try:
        with Image.open(path) as im:
            n = getattr(im, "n_frames", 1)
            if not 1 < n <= 50:
                return [path]
            out = []
            for k in range(n):
                im.seek(k)
                if im.width * im.height > PIXELS:
                    return [path]
                out.append(path.with_name(f"{path.stem}-{k}.png"))
                im.convert("RGB").save(out[-1])
            return out
    except (OSError, SyntaxError):
        return [path]


@serialized
def svg_to_pdf(path):
    """Convert an SVG export once so its text and linework stay vector for parsing."""
    target = path.with_suffix(".pdf")
    with fitz.open(path) as svg:
        target.write_bytes(svg.convert_to_pdf())
    return target


MODEL_BYTES = 25000000


def cad_to_pdf(path, name):
    """Convert a DXF drawing or a STEP model in a child process, so a bad file cannot take the server down."""
    target = path.with_suffix(".pdf")
    if path.suffix != ".dxf":
        if path.stat().st_size > MODEL_BYTES:
            raise ValueError("STEP models are limited to 25 MB")
        with path.open("rb") as f:
            if not f.read(200).lstrip().startswith(b"ISO-10303-21"):
                raise ValueError("Invalid STEP file")
    try:
        subprocess.run(
            [sys.executable, "-m", "app.cad", str(path), name, str(target)],
            capture_output=True,
            timeout=120,
            check=True,
        )
    except subprocess.SubprocessError as e:
        raise ValueError("Cannot convert this CAD file") from e
    return target


def opaque(im):
    if "A" not in im.getbands():
        return im
    page = Image.new("RGB", im.size, "white")
    page.paste(im, mask=im.getchannel("A"))
    return page


def flat(path):
    """The whole image at full size in grayscale."""
    with Image.open(path) as im:
        return opaque(im).convert("L")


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
        a = opaque(im.crop(tuple(round(v * s) for v, s in zip(box, (w, h, w, h)))))
        a.thumbnail((max(1, round(width * (box[2] - box[0]))), 6000))
        return a.convert("RGB")


def png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def evidence(src, box, width=2600):
    """PNG of one record's source region with a thin margin for context."""
    l, t, u, v = box
    area = (max(0, l - 0.009), max(0, t - 0.009), min(1, u + 0.009), min(1, v + 0.009))
    return png(render(src["path"], src["page"], width, area))
