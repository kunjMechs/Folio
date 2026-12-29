"""Offline, printable comparison and evidence report."""

import base64
import json
from html import escape

from . import drawing

STYLE = """
*{box-sizing:border-box}
body{max-width:1050px;padding:28px 4%;margin:auto;color:#122a40;font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
header{border-top:4px solid #2259df;padding:24px 0;border-bottom:1px solid #ccd6e5}
header .pair>div{background:#eef4ff;color:#1e4386;border-radius:6px;padding:10px 14px;font-weight:550}
header p{color:#4a617a}figure{background:#f6f8fc;padding:12px;border-radius:8px}
small{font-weight:650;letter-spacing:.03em}
h2#records{border-top:3px solid #2259df;padding-top:22px}
tbody tr:nth-child(even){background:#f7f9fd}
strong{color:#204fbc}h1{font-size:32px;letter-spacing:-.03em;margin:16px 0 0}
h2{font-size:20px;margin:28px 0 10px}h3{font-size:16px;margin:4px 0 12px}
small,figcaption{font-size:12px;color:#475e70}
section{padding:16px 0;border-bottom:1px solid #cbd9df;break-inside:avoid}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
figure{margin:0}img{display:block;max-width:100%;max-height:150px;margin:8px auto 0;border:1px solid #dae4e8}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:8px 6px;border-bottom:1px solid #dce5e9;vertical-align:top;text-align:left}th{background:#eef4ff}
tr{break-inside:avoid}h2{break-after:avoid}a{color:#204fbc}
@media screen and (max-width:600px){.pair{grid-template-columns:1fr}table{font-size:11px}th,td{padding:4px}body{padding:12px}}
@media print{body{padding:0;font-size:10pt}figure{padding:0}header a{display:none}img{max-height:24mm}table{font-size:9pt}}
"""


def esc(value):
    return escape(str(value)) if value is not None else "Unknown"


def coords(box):
    return ", ".join(f"{n:.4f}" for n in box)


def crop(src, box, side):
    l, t, u, v = box
    area = (max(0, l - 0.015), max(0, t - 0.015), min(1, u + 0.015), min(1, v + 0.015))
    pix = drawing.render(src["path"], src["page"], 2200, area)
    pix.thumbnail((680, 210))
    encoded = base64.b64encode(drawing.png(pix)).decode()
    return f'<figure><figcaption>Revision {side} · {coords(box)}</figcaption><img alt="Source region {side}" src="data:image/png;base64,{encoded}"></figure>'


def render(project, data, a, b, lookup):
    sheets = {s["id"]: s for s in data["sheets"]}
    rows = {r["id"]: r for s in sheets.values() for r in s["records"]}
    names = {"qty": "Quantity", "text": "Callout", "bom": "BOM row"}
    title = esc(project)
    out = [
        f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{title} · Folio</title><style>{STYLE}</style>
    <body><header><strong>Folio &nbsp; / &nbsp; Drawing review</strong>
    <h1>{title}</h1><p>{data["status"]} · Check the source evidence before use.</p>
    <div class="pair">"""
    ]
    sources = {}
    for side, sid in [("A", a), ("B", b)]:
        if sid:
            s = sheets[sid]
            sources[side] = lookup(sid)
            out.append(
                f"<div>Revision {side} · {esc(s['source_name'])} · page {s['page'] + 1}</div>"
            )
    out.append("</div></header>")
    if "comparison" in data:
        comp = data["comparison"]
        summary = (
            f"{len(comp['regions'])} visual changes"
            if comp["aligned"]
            else "Visual changes withheld because alignment is uncertain"
        )
        out.append(
            f'<h2>{summary} · {len(comp["changes"])} record changes</h2><a href="#records">All source records</a>'
        )
        for i, c in enumerate(comp["regions"] + comp["changes"], 1):
            field = c.get("field")
            if field:
                name = rows[c["source"]]["fields"].get("name")
                label = names.get(field, field.capitalize())
                if name:
                    label = f"{name} · {label}"
                detail = (
                    f"{esc(c['old'])} → {esc(c['new'])}"
                    if c["type"] == "Changed"
                    else f"{esc(c['type'])} · {esc(c['old'] or c['new'])}"
                )
            else:
                label = c["type"] + " feature"
                detail = "Geometry"
            out.append(
                f'<section><small>{i:02d} &nbsp; {esc(label)}</small><h3>{detail}</h3><div class="pair">'
            )
            for side in ("A", "B"):
                box = c[side.lower()]
                out.append(crop(sources[side], box, side) if box else "<div></div>")
            out.append("</div></section>")
        for c in comp["ocr_discrepancies"]:
            out.append(
                f"<p>OCR difference on unchanged pixels · record {c['source']} · {esc(c['old'] or c['new'])}</p>"
            )
    if data["history"]:
        out.append("<h2>Correction history</h2>")
        for h in data["history"]:
            out.append(
                f"<section><h3>{esc(h['source_name'])} · page {h['page'] + 1} · revision {h['revision']} · record {h['record']}</h3>"
            )
            out.append(
                f"{esc(h['reviewer'])} · signed in as {esc(h['account'])} · {esc(h['at'])} UTC · {esc(h['reason'])}"
            )
            old = json.loads(h["old"])
            if h["action"] != "edit":
                out.append(
                    "<p>"
                    + {
                        "confirm": "Confirmed as read",
                        "source_added": "Source region added",
                        "source_removed": "Source region removed",
                    }[h["action"]]
                    + " · "
                    + esc(" / ".join(old.values()))
                    + " · box "
                    + esc(" ".join(f"{v:.3f}" for v in h["box"]))
                    + "</p>"
                )
            for k, v in json.loads(h["new"]).items():
                if old.get(k) != v:
                    out.append(
                        f"<p>{esc(k)} · {esc(old.get(k, 'Added'))} → {esc(v)}</p>"
                    )
            out.append("</section>")
    out.append(
        '<h2 id="records">Source records</h2><p>Regions use fractions of the visible page in left, top, right, bottom order.</p>'
    )
    for s in sheets.values():
        out.append(
            f"<h3>{esc(s['source_name'])} · page {s['page'] + 1} · revision {s['revision']} · sheet ID {s['id']} · {esc(s['state'])}</h3>"
        )
        out.append(
            "<table><thead><tr><th>Record</th><th>Fields</th><th>Source region</th><th>Method</th></tr></thead><tbody>"
        )
        for r in s["records"]:
            fields = " · ".join(
                f"{esc(names.get(k, k.capitalize()))} {esc(v)}"
                for k, v in r["fields"].items()
            )
            method = esc(r["method"]) + (
                " · Edited" if r["version"] and r["method"] != "Manual" else ""
            )
            out.append(
                f"<tr><td>{r['id']} · {esc(r['kind'])}</td><td>{fields}</td><td>{coords(r['box'])}</td><td>{method}</td></tr>"
            )
        out.append("</tbody></table><br>")
    return "".join(out) + "</body></html>"
