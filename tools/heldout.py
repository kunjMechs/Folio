"""A separate portrait, unruled layout with specification and quantity swapped."""

import hashlib
import json
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

p = Path("samples/Heldout.pdf")
c = Canvas(str(p), pagesize=(595, 842), invariant=True)
c.setTitle("Spacer • SP-07")
c.setAuthor("Folio")
c.rect(22, 22, 551, 798)
c.drawString(40, 790, "Part No: SP-07")
c.drawString(220, 790, "Rev: C")
c.drawString(410, 790, "Units: mm")
c.circle(296, 534, 147)
c.circle(296, 534, 68)
c.line(110, 534, 480, 534)
c.line(296, 354, 296, 703)
c.drawString(350, 600, "Ø24 ±0.2")
for y, row in [
    (195, ["Pos", "Description", "Spec", "Quantity"]),
    (170, ["1", "Spacer", "POM", "12"]),
]:
    for x, v in zip([42, 127, 335, 443], row):
        c.drawString(x, y, v)
c.save()
m = p.parent / "manifest.json"
m.write_text(
    json.dumps(
        json.loads(m.read_text())
        | {p.name: hashlib.sha256(p.read_bytes()).hexdigest()},
        indent=2,
    )
)
