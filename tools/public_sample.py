"""Optional local-only FloorPlanCAD experiment, outside the release samples."""

import hashlib
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.compare import visual

a = Path(".work/floor.png")
b = Path(".work/floor-edited.png")
a.parent.mkdir(exist_ok=True)
if not a.exists():
    urllib.request.urlretrieve(
        "https://huggingface.co/datasets/Voxel51/FloorPlanCAD/resolve/main/data/0000-0009.png",
        a,
    )
assert (
    hashlib.sha256(a.read_bytes()).hexdigest()
    == "32003a1be678207239376d6b70479f2df97df67762e938641865f89dc2132545"
)
im = Image.open(a).convert("RGBA")
ImageDraw.Draw(im).rectangle((480, 480, 540, 525), outline="black", width=5)
im.save(b)
print(visual(dict(path=a, page=0), dict(path=b, page=0), []))
