import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import cv2 as cv
import numpy as np
import pymupdf as fitz
from PIL import Image

from . import drawing, gdt, store


def read_signs(gray, x, y, right, bottom, guess):
    """Require evidence in the glyph before resolving ambiguous OCR punctuation."""
    if not re.search(r"\d", guess) or bottom - y < 10:
        return guess
    crop = gray[y:bottom, x:right]
    ink = (crop < 155).astype("uint8")
    labels = cv.connectedComponentsWithStats(ink)[2][1:]
    height, width = ink.shape
    if re.fullmatch(r"[@QOD029Øø]\d+(?:\.\d+)?", guess):
        expanded = (
            gray[y:bottom, max(0, int(x) - int(height * 0.18)) : right] < 155
        ).astype("uint8")
        for l, t, w, h, n in cv.connectedComponentsWithStats(expanded)[2][1:]:
            if l > height * 0.25 or h < height * 0.52 or w < h * 0.68:
                continue
            glyph = expanded[t : t + h, l : l + w]
            holes = cv.connectedComponentsWithStats(
                1 - np.pad(glyph, 1), connectivity=4
            )[2][2:]
            big = [(i, j) for i, j, u, v, s in holes if s > w * h * 0.045]
            if len(big) == 2 and (big[0][0] - big[1][0]) * (big[0][1] - big[1][1]) > 0:
                guess = "Ø" + guess[1:]
    sizes = [
        h for l, t, w, h, n in labels if h >= height * 0.25 and 0.17 < w / h < 1.25
    ]
    if guess.count(".") == 2 and sizes:
        unit = float(np.median(sizes))
        for l, t, w, h, n in labels:
            if not (0.6 * unit < w < 1.18 * unit and 0.8 * unit < h < 1.15 * unit):
                continue
            glyph = ink[t : t + h, l : l + w]
            bars = np.where(glyph.mean(axis=1) > 0.78)[0]
            if len(bars) < 2:
                continue
            bands = np.split(bars, np.where(np.diff(bars) > 1)[0] + 1)
            if (
                len(bands) != 2
                or bands[1][-1] < h * 0.88
                or not 0.18 * h < bands[0][0] < 0.64 * h
            ):
                continue
            if glyph[:, int(0.35 * w) : int(0.65 * w)].mean(0).max() < 0.73:
                continue
            left_count = sum(
                1
                for a, b, c, d, e in labels
                if a < l and 0.65 * unit < d < 1.28 * unit and c < unit * 1.25
            )
            right_count = sum(
                1
                for a, b, c, d, e in labels
                if a > l and 0.65 * unit < d < 1.28 * unit and c < unit * 1.25
            )
            cleaned = re.sub(r"[^0-9.]", "", guess)
            first, middle, last = cleaned.split(".")
            split = left_count - len(first)
            if not first or split < 1 or len(middle) <= split or right_count < 2:
                continue
            if right_count != len(last) + 1:
                if right_count + 1 == len(last) + 1 and any(
                    d > 1.3 * unit and a > l for a, b, c, d, e in labels
                ):
                    last = last[:-1]
                else:
                    continue
            return first + "." + middle[:split] + "±" + middle[-1] + "." + last
    match = re.fullmatch(r"(\d+(?:\.\d+)?)?([+£±4])([0-9]\.\d+)", guess)
    if match:
        before, mark, after = match.groups()
        before = before or ""
        if mark == "4" and "." not in before:
            return guess
        if len(sizes) >= 3:
            height = float(np.median(sizes))
        anchor = len(before) / len(guess) * width
        for l, t, w, h, n in labels:
            if abs(l - anchor) > height * 0.58 or w < height * 0.4 or w > height * 1.35:
                continue
            g = ink[:, l : l + w]
            bars = np.where(g.mean(axis=1) > 0.77)[0]
            if len(bars) < 2:
                continue
            groups = np.split(bars, np.where(np.diff(bars) > 1)[0] + 1)
            if (
                len(groups) != 2
                or groups[-1][-1] < height * 0.78
                or groups[0][0] < height * 0.12
            ):
                continue
            if g[:, int(w * 0.38) : int(w * 0.62)].sum(axis=0).max() < height * 0.53:
                continue
            return before + "±" + after
    return guess


class Doubt(str):
    """A word Tesseract scored low. Survives JSON only as a plain string."""


class Faint(str):
    """A number Tesseract scored under NUMERIC_CONFIDENCE: one wrong digit is a wrong dimension."""


NUMERIC_CONFIDENCE = 85
SKEW = 1.1


def ocr(a, psm=6):
    gray = cv.cvtColor(a, cv.COLOR_RGB2GRAY)
    mask = 255 - gray
    for size in [(70, 1), (1, 70)]:
        lines = cv.morphologyEx(
            mask, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, size)
        )
        gray[cv.dilate(lines, np.ones((3, 3), np.uint8)) > 85] = 255
    r = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", str(psm), "tsv"],
        input=cv.imencode(".png", gray)[1].tobytes(),
        capture_output=True,
        timeout=60,
        check=True,
    )
    out = []
    for line in r.stdout.decode().splitlines()[1:]:
        cols = line.split("\t", 11)
        if len(cols) != 12 or not cols[11].strip() or cols[11] in ("|", ";"):
            continue
        x, y, w, h = map(int, cols[6:10])
        word = read_signs(gray, x, y, x + w, y + h, cols[11])
        sure = float(cols[10])
        if sure < 60:
            word = Doubt(word)
        elif sure < NUMERIC_CONFIDENCE and re.search(r"\d", word):
            word = Faint(word)
        out.append((x, y, x + w, y + h, word))
    return out


def kept(key, a, run):
    """run() for this image, from the checkpoint cache when a worker keeps one."""
    if os.getenv("FOLIO_OCR_CACHE") != "1":
        return run()
    digest = hashlib.sha256(a.tobytes() + str(a.shape).encode()).hexdigest()
    return store.cached(key + digest, run)


def crosses(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def scan(im, region, psm=6, fine=None):
    """fine=(W, H, crop) reads a W by H image that is rendered one tile at a time."""
    a = None if fine else np.array(im)
    W, H = fine[:2] if fine else a.shape[1::-1]
    left, top, right, bottom = region
    words = []
    for y in range(0, max(1, H - 250), 2600):
        for x in range(0, max(1, W - 300), 3500):
            tile = (
                fine[2](x, y, min(W, x + 3800), min(H, y + 2850))
                if fine
                else a[y : y + 2850, x : x + 3800]
            )
            if tile.size == 0:
                continue

            def run(tile=tile, mode=psm):
                return [
                    (*w, (Doubt, Faint, str).index(type(w[4]))) for w in ocr(tile, mode)
                ]

            found = kept(f"ocr8-{psm}-", tile, run)
            if psm == 6:
                sparse = kept("ocr8-11-", tile, lambda run=run: run(mode=11))
                found = found + [
                    w
                    for w in sparse
                    if re.search(r"\d", w[4]) and not any(crosses(w, v) for v in found)
                ]
            for u, v, m, n, t, low in found:
                hx, hy = (u + m) / 2, (v + n) / 2
                if (
                    (x and (hx < 150 or u < 2))
                    or (y and (hy < 125 or v < 2))
                    or (x + 3800 < W and (hx >= 3650 or m > 3798))
                    or (y + 2850 < H and (hy >= 2725 or n > 2848))
                ):
                    continue
                words.append(
                    (
                        left + (x + u) / W * (right - left),
                        top + (y + v) / H * (bottom - top),
                        left + (x + m) / W * (right - left),
                        top + (y + n) / H * (bottom - top),
                        (Doubt, Faint, str)[low](t),
                    )
                )
    return words


def bounds(ws):
    return [
        min(v[0] for v in ws),
        min(v[1] for v in ws),
        max(v[2] for v in ws),
        max(v[3] for v in ws),
    ]


def text(ws):
    s = " ".join(w[4] for w in ws)
    kinds = {type(w[4]) for w in ws}
    return Doubt(s) if Doubt in kinds else Faint(s) if Faint in kinds else s


def lines(ws):
    groups = []
    for word in sorted(ws, key=lambda w: w[1] + w[3]):
        if not groups or abs(sum(word[1:4:2]) - sum(groups[-1][0][1:4:2])) > max(
            0.003, (word[3] - word[1]) * 0.88
        ):
            groups.append([])
        groups[-1].append(word)
    return [sorted(g) for g in groups]


LABEL = r"part\s*(?:number|no\.?|#)|p/n|(?:drawing|dwg\.?)\s*(?:number|no\.?)|revision|rev\.?|issue|material|mat'?l\.?|scale|units?|author|drawn(?:\s+by)?|drn|date|sheet"
OTHER = (
    r"checked|chk'?d|approved|appr?'?d|(?:checked|approved|designed|issued|released) by"
    r"|designed|finish|surface finish|treatment|heat treatment|title|size|weight|mass"
    r"|name|by|description|project|customer|client|tolerances?|projection|cage code"
    r"|signature|zone|ecn|eco|change|next assy|used on|format|dwg|drawing|eng(?:ineer)?"
    r"|mfg|q\.?a\.?|item no\.?"
)
title = re.compile(rf"^({LABEL})(\s*[:=]\s*|\s+)(.+)$", re.IGNORECASE)
label = re.compile(rf"^({LABEL})\s*[:=]?$", re.IGNORECASE)
word = re.compile(rf"^(?:{LABEL}|{OTHER})\s*[:=]?$", re.IGNORECASE)
boxed = re.compile(
    rf"^(?:{LABEL}|{OTHER})(?:\s*[:=]|(?:\s+\S+){{1,3}}$)", re.IGNORECASE
)
VIEW = re.compile(
    r"^(?:(?:general )?notes?:?|(?:section|detail|view)\b.{0,24}|.{0,16}\bview"
    r"|\[[^\]]*\])$",
    re.IGNORECASE,
)
prose = re.compile(
    r"\b(?:shall|must|should|be|is|are|was|were|see|to|the|all|and|not)\b",
    re.IGNORECASE,
)
plain = {
    "part": r"(?=\S*\d)\S+(?: \S+)?",
    "drawing": r"(?=\S*\d)\S+(?: \S+)?",
    "revision": r"(?-i:[A-Z0-9][A-Z0-9.-]{0,3})",
    "sheet": r"[A-Z]?\d+(?:\s*(?:/|of)\s*\d+)?",
    "scale": r"NTS|none|full|\d+(?:\.\d+)?\s*[:/]\s*\d+(?:\.\d+)?",
    "units": r"mm|cm|m|in|inch(?:es)?|metric|imperial",
    "date": r"(?=.*\d)(?:\d|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[\w./, -]{3,18}",
    "author": r"[A-Za-z][A-Za-z.' -]{0,30}",
    "material": r"(?!(?:list|table|spec\w*|notes?|schedule)\b)\S+(?: \S+){0,3}",
}


def field(name, value, strict):
    """Title key for a label and its value, or None when the value reads as prose."""
    k = name.lower()
    key = next(
        (
            v
            for prefix, v in [
                ("part", "part"),
                ("p/n", "part"),
                ("drawn", "author"),
                ("drawing", "drawing"),
                ("dwg", "drawing"),
                ("rev", "revision"),
                ("mat", "material"),
                ("unit", "units"),
                ("drn", "author"),
                ("issue", "revision"),
            ]
            if k.startswith(prefix)
        ),
        k,
    )
    if (
        prose.search(value)
        or word.match(value)
        or re.fullmatch(r"unknown|n/?a|tbd|-+", value, re.IGNORECASE)
        or (strict and not re.fullmatch(plain[key], value, re.IGNORECASE))
    ):
        return None
    return key


BOM = ("item", "name", "qty", "material")
GDT = "⏤⏥○⌭⌒⌓⊥∠∥⌖◎⌯↗⌰"
KNOWN = GDT + "±°Øø⌀×−–—·’‘“”≤≥⌴⌵↧□ⓂⓁⓅⒻⓈⓉⓊ½¼¾²³"
NUM = r"(?:\d+(?:[.,]\d+)?|[.,]\d+)"
SIGN = r"(?<![A-Za-z])(SR|S?[Ø⌀]|R)"
THREAD = (
    r"(?<![A-Za-z0-9])M\d+(?:[.,]\d+)?(?:\s*[xX×]\s*\d+(?:[.,]\d+)?)?(?![A-Za-z0-9])"
    r"|\bUN(?:[CFS]|EF)\b|\bNPTF?\b|(?<![A-Za-z0-9])G\s?\d+/\d+(?![A-Za-z0-9/])"
)
CALLOUT = re.compile(
    r"±|[Ø⌀°" + GDT + r"]|\+\s*[/−-]"
    r"|\b(?:note|deburr|surface finish|tolerance|weld|remove burrs|chamfer)\b"
    r"|\d\s*(?:mm|in)\b|^R?(?:\d{2,}|\d*[.,]\d+)$|\d+\s*[+]\d+\.\d+"
    r"|^\(\s*[RØ⌀]?\d+(?:[.,]\d+)?\s*\)$|^\d+\s*[x×]\s*(?:S?R)?\s*\d|^S?R\d*[.,]?\d+$"
    r"|\d\s*(?:max|min)\.?$|^\S*\d\s+[-−]\d*[.,]\d+$|^[RØ⌀]?\d*[.,]\d+\s*/\s*\d*[.,]\d+$"
    r"|^R?\d*[.,]?\d+\s*\[\s*\d*[.,]?\d+\s*\]$|\d\s*\"$|^\d{1,2}[.)]\s+[A-Za-z]"
    r"|\bR[az]\s*\d|^\+\d*[.,]?\d+\s+[-−]\d"
    r"|(?:\+|(?<!\S)[-−])\s*\d*[.,]?\d+\s*/\s*[+−-]?\s*\d*[.,]?\d"
    r"|^(?:break|remove|deburr|chamfer|drill|tap|ream|grind|polish|paint|anodi[sz]e"
    r"|harden|heat treat|machine|mark|engrave|apply|coat|mask|do not|inspect|bend"
    r"|countersink|counterbore|blend|finish|torque|clean)\b(?:\s+\S+){2,}",
    re.IGNORECASE,
)


LOST = r"^(?:\?|[^\x00-\x7f])\s*[Ø⌀]?\d*[.,]?\d+(?:\s+[A-Z])*$"


def uncertain(t):
    return any(
        c == "?"
        or (ord(c) > 126 and not c.isalnum() and not c.isspace() and c not in KNOWN)
        for c in t
    )


def classify(text):
    """Type a callout from its text alone. A balloon needs its circle, so it is never returned here."""
    t = text.strip()

    def val(s):
        return float(s.replace(",", ".")) if s else None

    def done(kind, nominal=None, upper=None, lower=None, unit=None, symbol=None):
        return {
            "type": kind,
            "nominal": nominal,
            "upper": upper,
            "lower": lower,
            "unit": {'"': "in", "°": "deg"}.get(unit, unit and unit.lower()),
            "symbol": symbol,
        }

    frame = next((c for c in t if c in GDT), None)
    if frame:
        m = re.search(NUM, t)
        return done("gdt", val(m and m[0]), symbol=frame)
    if re.match(r"\d{1,2}[.)]\s+[A-Za-z]", t):
        return done("note")
    if re.search(THREAD, t):
        m = re.search(rf"(?<![A-Za-z0-9])M({NUM})", t)
        return (
            done("thread", val(m[1]), None, None, "mm", "M")
            if m
            else done("thread", unit="in")
        )
    m = re.search(rf"\bR([az])\s*({NUM})", t)
    if m:
        return done("finish", val(m[2]), symbol="R" + m[1])
    size = rf"{SIGN}?\s*(?:({NUM})\s*(°|(?i:mm|in)\b|\")?\s*)"
    m = re.search(
        rf"{size}?±\s*({NUM})(?:\s*°\s*(\d+)\s*['′](?:\s*(\d+)\s*[\"″])?)?", t
    )
    if m:
        v = val(m[4]) + int(m[5] or 0) / 60 + int(m[6] or 0) / 3600
        return done("tolerance", val(m[2]), v, -v, m[3], m[1])
    m = re.search(
        rf"{size}?(\+|(?<!\S)[-−])\s*({NUM})\s*°?\s*(?:/\s*([+−-]?)|([+−-]))\s*({NUM})",
        t,
    )
    if m:
        a, b = (
            val(n) * (1 if s in ("+", "") else -1)
            for s, n in ((m[4], m[5]), (m[6] or m[7] or "", m[8]))
        )
        return done(
            "tolerance", val(m[2]), max(a, b) + 0.0, min(a, b) + 0.0, m[3], m[1]
        )
    m = re.fullmatch(rf"{size}(?:\+\s*({NUM})|(?<=\s)[-−]\s*(\d*[.,]\d+))", t)
    if m:
        return done(
            "tolerance", val(m[2]), val(m[4]) or 0.0, 0.0 - (val(m[5]) or 0), m[3], m[1]
        )
    m = re.fullmatch(rf"{SIGN}?\s*(\d*[.,]\d+)\s*/\s*(\d*[.,]\d+)", t)
    if m:
        low, high = sorted((val(m[2]), val(m[3])))
        return done("tolerance", low, round(high - low, 6), 0.0, symbol=m[1])
    m = re.fullmatch(rf"{size}(?i:(MAX)|MIN)\.?", t)
    if m and m[2]:
        v = val(m[2])
        return done(
            "dimension", v, v if m[4] else None, None if m[4] else v, m[3], m[1]
        )
    m = re.fullmatch(rf"({NUM})\s*°\s*(\d+)\s*['′](?:\s*(\d+)\s*[\"″])?", t)
    if m:
        v = val(m[1]) + int(m[2]) / 60 + int(m[3] or 0) / 3600
        return done("dimension", round(v, 6), unit="°")
    hole = r"(?:[A-HJKMNPR-Z]{1,2}|[a-hjkmnpr-z]{1,2})(?:1[0-8]|[1-9])"
    m = re.fullmatch(rf"(?:\d+\s*[xX×]\s*)?{size}({hole}(?:\s*/\s*{hole})?)", t)
    if m:
        return done("tolerance", val(m[2]), unit=m[3], symbol=m[1]) | {"fit": m[4]}
    m = re.match(rf"\(?\s*(?:\d+\s*[xX×]\s*)?{size}\)?(?:\s*\[\s*({NUM})?.*\])?", t)
    if m and (m.end() == len(t) or m[1]):
        return done("dimension", val(m[2]), unit=m[3], symbol=m[1]) | (
            {"alternate": val(m[4])} if m[4] else {}
        )
    return done("note")


def stack(ws):
    """Join a nominal to the upper and lower limit printed one above the other beside it."""
    ws = list(ws)
    for up in [w for w in ws if re.fullmatch(r"\+\s*" + NUM, w[4])]:
        low = next(
            (
                w
                for w in ws
                if re.fullmatch(r"[-−]\s*" + NUM, w[4])
                and abs(w[0] - up[0]) < 0.01
                and 0 < w[1] - up[1] < 2.2 * (up[3] - up[1])
            ),
            None,
        )
        if not low:
            continue
        l, t, _, b = bounds([up, low])
        nominal = next(
            (
                w
                for w in ws
                if re.fullmatch(rf"(?:S?[Ø⌀R])?\s*{NUM}°?", w[4])
                and 0 <= l - w[2] < 0.02
                and w[1] < b
                and w[3] > t
            ),
            None,
        )
        parts = [w for w in (nominal, up, low) if w]
        for w in parts:
            ws.remove(w)
        ws.append((*bounds(parts), text(parts)))
    return ws


HEAD = [
    ("qty", r"qty|qnty|quantity|req'?d|no\.? ?(?:req'?d|off)"),
    ("part_number", r"p/n|(?:part|dwg|drawing) ?(?:no|number)"),
    ("item", r"item|pos|find|no|#"),
    ("name", r"part|description|name|title|component"),
    ("material", r"material|mat'?l|spec|specification"),
    ("level", r"level|lvl"),
    ("remarks", r"remarks?|comments?"),
    ("unit", r"units?|uom"),
]


def header(g):
    """Columns of a parts-list header by name, the x where the table stops, and the cells it spans."""
    names = [w[4].lower().strip(" .:") for w in g]
    at = {}
    for whole in (True, False):
        for i, n in enumerate(names):
            n = n if whole else (n.split() or [""])[0].strip(".:#")
            k = next((k for k, v in HEAD if re.fullmatch(v, n)), None)
            if k and k not in at and i not in at.values():
                at[k] = i
    if "name" not in at and "part_number" in at:
        at["name"] = at.pop("part_number")
    ii, nn, mm, pp = (at.get(k) for k in ("item", "name", "material", "part_number"))
    swap = mm is None and pp is not None and "qty" in at
    if swap:
        mm = at["material"] = at.pop("part_number")
        pp = None
    if None in (ii, nn, mm):
        return None
    if "qty" not in at:
        if ii or mm - nn < 3 or mm - 1 in at.values():
            return None
        at["qty"] = mm - 1
    ids = sorted((i, k) for k, i in at.items())
    end = ids[-1][0] + 1
    return (
        [(g[i][0], k) for i, k in ids],
        g[end][0] - 0.005 if end < len(g) else 1,
        end,
        ids[0][0],
    )


def headless(ls):
    """Columns of a parts list continued from another sheet, which repeats no header."""
    rows = [g for g in ls if len(g) == 4 and re.fullmatch(r"\d{1,3}", g[0][4])]
    starts = Counter(tuple(round(w[0], 2) for w in g) for g in rows).most_common(1)
    rows = [g for g in rows if tuple(round(w[0], 2) for w in g) == starts[0][0]]
    qty = [i for i in (1, 2, 3) if all(g[i][4].isdigit() for g in rows)]
    if len(rows) < 2 or len(qty) != 1:
        return None
    name, material = (i for i in (1, 2, 3) if i != qty[0])
    if not all(re.search("[A-Za-z]", g[i][4]) for g in rows for i in (name, material)):
        return None
    kinds = {0: "item", qty[0]: "qty", name: "name", material: "material"}
    return [(rows[0][i][0], kinds[i]) for i in range(4)]


def covered(row, rows):
    x, y = (row["box"][0] + row["box"][2]) / 2, (row["box"][1] + row["box"][3]) / 2
    return any(
        v is not row
        and v["box"][0] <= x <= v["box"][2]
        and v["box"][1] <= y <= v["box"][3]
        for v in rows
    )


def parse(ws, method, rings=(), dims=(), inherit=None, rules=None):
    """dims are lone digits on a dimension line; inherit() finds an earlier sheet's header;
    rules() lists the vertical ruled lines as (x, top, bottom)."""
    rows, said, loose = [], [], []

    def emit(k, g, f, flag=False):
        seen = text(g)
        rows.append(
            {
                "kind": k,
                "box": [min(1, max(0, x)) for x in bounds(g)],
                "fields": f,
                "method": method,
                "flag": bool(
                    flag
                    or method == "OCR"
                    and (isinstance(seen, Doubt) or re.search(r"[^\x00-\x7f]", seen))
                ),
            }
        )
        if k == "callout":
            rows[-1]["detail"] = classify(f["text"])

    def circled(w):
        x, y = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        return re.fullmatch(r"\d{1,3}[A-Z]?", w[4]) and any(
            l <= x <= r and t <= y <= b and b - t < 4 * (w[3] - w[1])
            for l, t, r, b in rings
        )

    def kind(cols, w):
        return next((k for x, k in reversed(cols) if w[0] >= x - 0.018), cols[0][1])

    def item(g, cols):
        first = next((w for w in g if kind(cols, w) == "item"), None)
        return (
            first
            and re.fullmatch(r"\d+(?:\.\d+)*", first[4])
            and abs(first[0] - next(x for x, k in cols if k == "item")) < 0.04
        )

    ls = lines(stack(ws))
    for i, g in enumerate(ls):
        head = header(g)
        if head and not (i + 1 < len(ls) and item(ls[i + 1], head[0])):
            j = i
            while j and item(ls[j - 1], head[0]):
                j -= 1
            ls.insert(j, ls.pop(i))
    tabs, count = [], 0
    if not any(header(g) for g in ls):
        held = inherit and inherit()
        if held and 2 <= sum(
            bool(item(g, held[0])) and any(abs(w[0] - held[0][1][0]) < 0.02 for w in g)
            for g in ls
        ):
            cols, colmax = held
        else:
            cols, colmax = headless(ls), 1
        if cols:
            tabs = [{"cols": cols, "lo": -1, "hi": colmax, "n": 1, "wrapped": None}]
    pending = []
    for g in ls:
        found, rest = [], g
        while head := header(rest):
            cols, colmax, end, start = head
            last = rest[end - 1]
            fence = min(
                (
                    x
                    for x, t, b in (rules() if rules else ())
                    if x > last[0] and t <= (last[1] + last[3]) / 2 <= b
                ),
                default=1,
            )
            count += 1
            found.append(
                {
                    "cols": cols,
                    "lo": cols[0][0] - 0.04,
                    "hi": min(colmax, fence),
                    "n": count,
                    "wrapped": None,
                    "last": last[2] if min(colmax, fence) == 1 else None,
                }
            )
            g = [w for w in g if w not in rest[start:end]]
            rest = rest[end:]
        tabs = [
            t
            for t in tabs
            if not any(t["lo"] < v["hi"] and v["lo"] < t["hi"] for v in found)
        ]
        for tab in tabs:
            cols, edge = tab["cols"], tab.get("last")
            part = []
            for w in g:
                if not tab["lo"] <= w[0] < tab["hi"]:
                    continue
                if edge is not None and w[0] >= cols[-1][0] - 0.018:
                    if w[0] - edge > 0.027:
                        break
                    edge = max(edge, w[2])
                part.append(w)
            if item(part, cols):
                cells = {k: [] for _, k in cols}
                for w in part:
                    cells[kind(cols, w)].append(w)
                fields = {k: text(v) for k, v in cells.items() if k in BOM}
                extra = {k: text(v) for k, v in cells.items() if k not in BOM}
                unit = re.fullmatch(
                    r"(\d+(?:\.\d+)?)\s*([A-Za-z]{1,5}\.?)", fields["qty"]
                )
                if unit:
                    fields["qty"], extra["qty_unit"] = unit.groups()
                if tab["n"] > 1:
                    extra["table"] = tab["n"]
                if fields["name"]:
                    emit("bom", part, fields, unit or not fields["qty"].isdigit())
                    tab["wrapped"], tab["held"] = part, rows[-1]
                    if extra:
                        rows[-1]["extra"] = extra
                    g = [w for w in g if w not in part]
            elif (
                tab["wrapped"]
                and part
                and not any(kind(cols, w) == "item" for w in part)
                and min(w[1] for w in part) - max(w[3] for w in tab["wrapped"])
                < 0.7 * max(w[3] - w[1] for w in part)
                and not title.match(text(part))
            ):
                held = tab["held"]
                for w in part:
                    k = kind(cols, w)
                    cell = held["fields"] if k in BOM else held.setdefault("extra", {})
                    cell[k] = (cell.get(k, "") + " " + w[4]).strip()
                tab["wrapped"] = tab["wrapped"] + part
                held["box"] = [min(1, max(0, x)) for x in bounds(tab["wrapped"])]
                g = [w for w in g if w not in part]
            else:
                tab["wrapped"] = None
        tabs += found
        blocks = []
        for w in g:
            secondary = r"\[\s*\d*\.?\d+\s*\]"
            adjacent_units = (
                method == "Vector"
                and blocks
                and (
                    re.fullmatch(secondary, w[4])
                    or re.fullmatch(secondary, blocks[-1][-1][4])
                )
            )
            if (
                not blocks
                or adjacent_units
                or circled(w)
                or circled(blocks[-1][-1])
                or w[0] - blocks[-1][-1][2] > 0.027
            ):
                blocks.append([])
            blocks[-1].append(w)
        used = set()
        lead = None
        for i, block in enumerate(blocks):
            if i in used:
                continue
            t = text(block).strip(" |,")
            named = label.match(t)
            other = not named and word.match(t)
            m = None if named or other else title.match(t)
            key = m and field(m[1], m[3], not m[2].strip())
            l, top, _, bottom = bounds(block)

            def over(p, l=l, top=top, bottom=bottom):
                return (
                    abs(l - p[1]) < 0.03
                    and 0.5 * (p[3] - p[2]) < top - p[2]
                    and top - p[3] < 2.5 * max(p[3] - p[2], bottom - top)
                )

            above = next(
                (p for p in pending if p[0] and over(p) and field(p[0], t, True)), None
            )
            beside = (
                text(blocks[i + 1]).strip(" |,")
                if (named or other)
                and i + 1 < len(blocks)
                and not circled(blocks[i + 1][0])
                else ""
            )
            beside = "" if word.match(beside) or boxed.match(beside) else beside
            near = lead is not None and l - lead < 0.3
            if named or other or m or boxed.match(t):
                lead = l
            if len(block) == 1 and circled(block[0]):
                emit("callout", block, {"text": t})
                rows[-1]["detail"]["type"] = "balloon"
            elif key:
                emit("title", block, {key: m[3]})
                said.append((rows[-1], t))
            elif named and field(named[1], beside, True):
                used.add(i + 1)
                emit("title", blocks[i + 1], {field(named[1], beside, True): beside})
                said.append((rows[-1], t + " " + beside))
            elif named or other:
                pending = [p for p in pending if abs(l - p[1]) >= 0.03]
                if other and beside:
                    used.add(i + 1)
                else:
                    pending.append((named[1] if named else "", l, top, bottom))
            elif above:
                pending.remove(above)
                emit("title", block, {field(above[0], t, True): t})
                said.append((rows[-1], above[0] + " " + t))
            elif (
                CALLOUT.search(t)
                or re.search(THREAD, t)
                or (method == "Vector" and re.search(LOST, t))
                or (m and len(t.split()) >= 3)
                or (len(block) == 1 and block[0] in dims)
            ):
                emit(
                    "callout",
                    block,
                    {"text": t},
                    (method == "Vector" and uncertain(t))
                    or isinstance(text(block), Faint),
                )
            elif method == "OCR" and (
                re.fullmatch(r"[Ø⌀]?\d*[.,]\d+(?:\s+[A-Z]){1,3}", t)
                or (uncertain(t) and re.search(r"\d[.,]\d+\s*[A-Z]{1,3}$", t))
            ):
                emit("callout", block, {"text": t}, True)
                rows[-1]["detail"] = classify("") | {
                    "type": "gdt",
                    "nominal": float(re.search(r"\d*[.,]\d+", t)[0].replace(",", ".")),
                }
            elif method == "Vector":
                hidden = next((p for p in pending if not p[0] and over(p)), None)
                if hidden:
                    pending.remove(hidden)
                elif (
                    len(t) >= 3
                    and re.search(r"[A-Za-z0-9]{2}", t)
                    and not (near or m or VIEW.match(t) or boxed.match(t))
                ):
                    loose.append(block)
    keys = Counter(k for r, _ in said for k in r["fields"])
    alone = [r["box"] for r, _ in said if keys[next(iter(r["fields"]))] == 1]
    x, y = (
        (sum(b[0] for b in alone) / len(alone), sum(b[1] for b in alone) / len(alone))
        if alone
        else (1, 1)
    )
    for k in [k for k, n in keys.items() if n > 1]:
        same = sorted(
            (v for v in said if k in v[0]["fields"]),
            key=lambda v: abs(v[0]["box"][0] - x) + abs(v[0]["box"][1] - y),
        )
        for r, t in same[1:]:
            r.update(kind="callout", fields={"text": t}, detail=classify(t))
    bare = [
        r
        for r in rows
        if r["kind"] == "callout" and re.fullmatch(r"\d*\.\d+", r["fields"]["text"])
    ]
    for up, low in itertools.permutations(bare, 2):
        if any(r not in rows or "/" in r["fields"]["text"] for r in (up, low)):
            continue
        a, b = (float(r["fields"]["text"]) for r in (up, low))
        if (
            abs(up["box"][0] - low["box"][0]) < 0.01
            and 0 < low["box"][1] - up["box"][1] < 2.2 * (up["box"][3] - up["box"][1])
            and 0 < a - b < 0.05 * a
        ):
            t = up["fields"]["text"] + "/" + low["fields"]["text"]
            up.update(
                box=bounds([up["box"], low["box"]]),
                fields={"text": t},
                flag=up["flag"] or low["flag"],
                detail=classify(t),
            )
            rows.remove(low)
    for block in loose:
        emit("callout", block, {"text": text(block).strip(" |,")}, True)
        if covered(rows[-1], rows):
            rows.pop()
    return rows


def outline_records(image, native, render_again):
    """Recover CAD outlines when a file has almost no selectable text."""
    a = np.array(image)
    h, w = a.shape[:2]
    rows = []

    def add(box, key, value, method="OCR"):
        rows.append(
            {
                "kind": "callout" if key == "text" else "title",
                "fields": {key: value},
                "box": list(box),
                "method": method,
                "flag": True,
            }
        )

    def read(angle):
        key = (
            "outline-v5:"
            + str(angle)
            + ":"
            + hashlib.sha256(a.tobytes() + str(a.shape).encode()).hexdigest()
        )
        run = lambda: ocr(np.rot90(a, angle), 11)
        return store.cached(key, run) if os.getenv("FOLIO_OCR_CACHE") == "1" else run()

    horizontal = []
    for angle in [0, 3]:
        for x, y, r, b, t in read(angle):
            box = (
                (x / w, y / h, r / w, b / h)
                if not angle
                else (y / w, 1 - r / h, b / w, 1 - x / h)
            )
            t = t.strip(" |()")
            if not angle:
                horizontal.append((*box, t))
            if re.fullmatch(r"(?:[ØøR]?[0-9]{1,4}\.\d{1,4})(?:±\d+\.\d+)?", t):
                add(box, "text", t)
    if (
        not any(r["kind"] == "callout" for r in rows)
        or len(horizontal) > 0
        and any(w[4].upper() == "TITLE" for w in horizontal)
    ):
        scaled = np.array(render_again())
        scaled[scaled > 100] = 255
        sh, sw = scaled.shape[:2]
        additional = []
        for x, y, r, b, t in ocr(scaled, 11):
            if re.fullmatch(r"\d{1,3}\.\d+|\d{2,3}", t) and 0.06 < y / sh < 0.94:
                additional.append(
                    {
                        "box": [x / sw, y / sh, r / sw, b / sh],
                        "fields": {"text": t},
                        "method": "OCR",
                        "kind": "callout",
                        "flag": True,
                    }
                )
        if len(additional) > len(rows):
            rows = additional
    for l, t, r, b, label in horizontal:
        label = label.upper().strip(".: ")
        candidates = sorted(
            (x, y, u, v, s)
            for x, y, u, v, s in horizontal
            if 0 <= x - r < 0.145 and abs(y + v - t - b) < 0.016
        )
        if (
            label.endswith("SHEET")
            and candidates
            and re.fullmatch(r"\d+/\d+", candidates[0][4])
        ):
            add(candidates[0][:4], "sheet", candidates[0][4])
        if (
            t > 0.5
            and label == "DATE"
            and candidates
            and re.fullmatch(r"\d{2}/\d{2}/\d{4}", candidates[0][4])
        ):
            add(candidates[0][:4], "date", candidates[0][4])
        if (
            t > 0.5
            and label == "DRAWN"
            and len(candidates) >= 2
            and all(re.fullmatch("[A-Za-z]+", c[4]) for c in candidates[:2])
        ):
            add(bounds(candidates[:2]), "author", text(candidates[:2]))
        if label.endswith("SHEET") and not any(
            "sheet" in row["fields"] for row in rows
        ):
            strip = a[
                max(0, int(t * h) - 12) : min(h, int(b * h) + 12),
                int(r * w) : min(w, int((r + 0.13) * w)),
            ]
            if strip.size:
                for x, y, u, v, s in ocr(strip, 7):
                    if re.fullmatch(r"\d+/\d+", s):
                        add((r, t, min(1, r + 0.13), b), "sheet", s)
                        break
        if t < 0.78:
            continue
        if label in ("REV", "REVISION", "SCALE") and candidates:
            val = candidates[0][4]
            if label == "SCALE" and re.fullmatch(r"(?i)none|NTS|\d+:\d+", val):
                add(candidates[0][:4], "scale", val)
            elif label.startswith("REV") and re.fullmatch(r"[A-Z0-9]{1,4}", val):
                add(candidates[0][:4], "revision", val)
            elif (
                label.startswith("REV")
                and re.fullmatch(r"[A-Z]l", val)
                and any(
                    s in (val[0] + "1", val[0] + "0", "A0", "AO")
                    for *_, s in horizontal
                )
            ):
                add(candidates[0][:4], "revision", val[0] + "1")
        if label in ("UNIT", "UNITS"):
            for x, y, u, v, s in horizontal:
                if (
                    abs(x - l) < 0.04
                    and abs(t - y) < 0.05
                    and s.lower() in ("mm", "in", "cm")
                ):
                    add((x, y, u, v), "units", s.lower())
                    break
        if label == "DRAWING":
            for x, y, u, v, s in native:
                if (
                    l - 0.02 < x < r + 0.03
                    and b < y < b + 0.1
                    and re.fullmatch("[A-Za-z0-9_-]+", s)
                ) and not any("drawing" in rec["fields"] for rec in rows):
                    add((x, y, u, v), "drawing", s, "Vector")
    return rows


def title_hints(ws, out):
    present = {k for rec in out for k in rec["fields"]}
    for l, t, r, b, word in ws:
        field = None
        units = re.search(
            r"(?i)dimensions\s+(?:are\s+)?in\s+(mm|cm|inch(?:es)?|millimet(?:er|re)s)\b",
            word,
        )
        if units:
            field = ("units", units[1].lower())
        elif word in ("mm", "cm", "inches") and any(
            abs(x - l) < 0.04
            and 0 < t - y < 0.04
            and s.lower() in ("dimensions:", "units:")
            for x, y, _, _, s in ws
        ):
            field = ("units", word)
        elif (
            l > 0.55
            and t > 0.78
            and re.fullmatch(r"(?=.*[0-9])(?=.*[A-Z])[0-9A-Z-]{4,}", word)
            and b - t > 0.025
            and sum(word in w[4].split() for w in ws) > 1
        ):
            field = ("part", word)
        if field and field[0] not in present:
            out.append(
                {
                    "kind": "title",
                    "fields": {field[0]: field[1]},
                    "box": [l, t, r, b],
                    "method": "Vector",
                    "flag": True,
                }
            )
            present.add(field[0])


def resolve_digits(items, observations, confirmed=None):
    """Only correct a suspect item when its ink and two independent neighbours agree."""
    result = list(items)
    confirmed = confirmed or {}
    for i, (raw, seen) in enumerate(zip(items, observations, strict=True)):
        if (
            "." in raw
            or raw.startswith("0")
            or (raw.isdigit() and items.count(raw) == 1 and i not in confirmed)
            or (re.search(r"\d[A-Z]", raw) and i not in confirmed)
        ):
            continue
        neighbours = [
            int(items[j]) + i - j
            for j in range(max(0, i - 3), min(len(items), i + 4))
            if i != j and re.fullmatch("[1-9][0-9]{0,6}", items[j])
        ]
        choices = [
            str(v) for v, n in Counter(neighbours).items() if n >= 2 and str(v) in seen
        ]
        if (
            len(choices) == 1
            and raw not in seen
            and confirmed.get(i, choices[0]) == choices[0]
        ):
            result[i] = choices[0]
    return result


def numeric_cells(im, xs, ys, qty, rows):
    """Re-read small numeric cells without adjacent names and ruling lines."""
    if (
        len(rows) < 3
        or min(np.diff(ys)) < 12
        or min(np.diff(xs)) <= 10
        or not 22 <= np.median(np.diff(ys)) <= 75
    ):
        return
    if not any(not r[0].isdigit() or not r[qty].isdigit() for r in rows):
        return
    gray = np.asarray(im.convert("L"))
    stride = int(np.median(np.diff(ys))) + 20
    if max(np.diff(ys)) > stride or max(xs[j + 1] - xs[j] for j in (0, qty)) > 220:
        return
    split = max(120, xs[1] - xs[0] + 30)
    strip = np.full((len(rows) * stride, split + 280), 255, dtype=np.uint8)
    for i, (top, bottom) in enumerate(itertools.pairwise(ys)):
        for col, x in [(0, 30), (qty, 30 + split)]:
            cell = gray[top + 4 : bottom - 4, xs[col] + 5 : xs[col + 1] - 5]
            start = i * stride + min(14, stride - len(cell))
            strip[start : start + len(cell), x : x + cell.shape[1]] = cell
    seen = [set() for _ in rows]
    votes = [Counter() for _ in rows]
    for scale, binary in [(1, False), (1.6, False), (2, False), (1.6, True)]:
        source = cv.threshold(strip, 140, 255, cv.THRESH_BINARY)[1] if binary else strip
        enlarged = cv.resize(
            source, None, fx=scale, fy=scale, interpolation=cv.INTER_CUBIC
        )
        result = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "--psm",
                "6",
                "-c",
                "tessedit_char_whitelist=0123456789. ",
                "tsv",
            ],
            input=cv.imencode(".png", enlarged)[1].tobytes(),
            capture_output=True,
            timeout=15,
            check=True,
        )
        for line in result.stdout.decode().splitlines()[1:]:
            parts = line.split("\t", 11)
            if len(parts) != 12 or not parts[11].isdigit():
                continue
            x, y, w, h = map(int, parts[6:10])
            i = int((y + h / 2) / scale / stride)
            if i >= len(rows):
                continue
            if (x + w / 2) / scale < split + 10:
                seen[i].add(parts[11])
            else:
                votes[i][parts[11]] += 1
    items = [r[0] for r in rows]
    probes = 0
    confirmed = {}
    for i, token in enumerate(items):
        ambiguous = items.count(token) > 1 and token in seen[i] and len(seen[i]) > 1
        valid = token.isdigit() or re.search(r"\d[A-Z]", token)
        suspect = valid and seen[i] and token not in seen[i]
        if probes >= 8 or not (ambiguous or suspect):
            continue
        cell = gray[ys[i] + 4 : ys[i + 1] - 4, xs[0] + 5 : xs[1] - 5]
        x, y, w, h = cv.boundingRect((cell < 120).astype("uint8"))
        if not w or not h:
            continue
        probes += 1
        patch = np.pad(cell[y : y + h, x : x + w], 5, constant_values=255)
        if suspect:
            patch = cv.resize(patch, None, fx=2, fy=2, interpolation=cv.INTER_CUBIC)
        single = (
            subprocess.run(
                [
                    "tesseract",
                    "stdin",
                    "stdout",
                    "--psm",
                    "7",
                    "-c",
                    "tessedit_char_whitelist=0123456789",
                ],
                input=cv.imencode(".png", patch)[1].tobytes(),
                capture_output=True,
                timeout=8,
                check=True,
            )
            .stdout.decode()
            .strip()
        )
        if single in seen[i]:
            seen[i] = {single}
            confirmed[i] = single
    resolved = resolve_digits(items, seen, confirmed)
    for i, row in enumerate(rows):
        row[0] = resolved[i]
        if re.fullmatch(r"[^0-9.]*", row[qty]) and len(votes[i]) == 1:
            digit, n = votes[i].most_common(1)[0]
            if n >= 2:
                row[qty] = digit


def grid(im, area, words):
    """Read a cropped table from its ruling, independent of text alignment."""
    left, top, right, bottom = area
    width, height = im.size
    if min(width, height) < 80:
        return []
    ink = np.asarray(im.convert("L")) < 145

    def guides(axis):
        indices = np.where(ink.mean(axis) > 0.65)[0]
        return [
            int(np.mean(g))
            for g in np.split(indices, np.where(np.diff(indices) > 2)[0] + 1)
            if len(g)
        ]

    xs, ys = guides(0), guides(1)
    if not 5 <= len(xs) <= 9 or not 4 <= len(ys) <= 150 or min(np.diff(ys)) < 9:
        return []
    table = [[[] for _ in xs[1:]] for _ in ys[1:]]
    for token in words:
        x, t, u, v, _s = token
        ix = int(np.searchsorted(xs, ((x + u) / 2 - left) * width / (right - left))) - 1
        iy = int(np.searchsorted(ys, ((t + v) / 2 - top) * height / (bottom - top))) - 1
        if 0 <= ix < len(xs) - 1 and 0 <= iy < len(table):
            table[iy][ix].append(token)
    matrix = [
        [str(text([w for line in lines(cell) for w in line])).strip() for cell in row]
        for row in table
    ]
    first = next(
        (
            i
            for i, line in enumerate(matrix[:4])
            if re.search(r"ITEM|POS", line[0], re.IGNORECASE)
            and any("MAT" in s.upper() for s in line)
        ),
        None,
    )
    if first is None:
        return []
    material = next(i for i, s in enumerate(matrix[first]) if "MAT" in s.upper())
    name, number = 1, None
    if len(xs) == 5:
        if material not in (2, 3):
            return []
        quantity = 5 - material
    else:
        head = header(
            [(x, 0, x, 0, s) for x, s in zip(xs, matrix[first], strict=False)]
        )
        if not head:
            return []
        at = {k: xs.index(x) for x, k in head[0]}
        name, quantity, material, number = (
            at["name"],
            at["qty"],
            at["material"],
            at.get("part_number"),
        )
    read = [list(row) for row in matrix]
    try:
        numeric_cells(im, xs, ys[first + 1 :], quantity, matrix[first + 1 :])
    except (subprocess.SubprocessError, OSError):
        pass
    out = []
    for i in range(first + 1, len(matrix)):
        row = matrix[i]
        if not row[name]:
            continue
        fields = {
            "item": row[0],
            "name": row[name],
            "material": re.sub(r"^\$(?=\d{3}\b)", "S", row[material]),
            "qty": row[quantity],
        }
        for k in ["item", "qty"]:
            token = fields[k]
            if re.fullmatch(r"[lI1L]+", token):
                fields[k] = "1" * len(token)
        repaired = [fields[k] for k in ("item", "name", "material", "qty")] != [
            read[i][j] for j in (0, name, material, quantity)
        ]
        box = [
            left + xs[0] / width * (right - left),
            top + ys[i] / height * (bottom - top),
            left + xs[-1] / width * (right - left),
            top + ys[i + 1] / height * (bottom - top),
        ]
        out.append(
            {
                "kind": "bom",
                "fields": fields,
                "method": "Table OCR" if quantity == 3 else "OCR",
                "flag": repaired
                or not fields["qty"].isdigit()
                or any(isinstance(w[4], Doubt) for cell in table[i] for w in cell),
                "box": box,
            }
        )
        if number is not None:
            out[-1]["extra"] = {"part_number": row[number]}
    return out


def ruling(gray, length):
    """Masks of the horizontal and the vertical ruled lines at least this long."""
    ink = (gray < 145).astype("uint8")
    return [
        cv.morphologyEx(ink, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, s))
        for s in [(length, 1), (1, length)]
    ]


def spot(area, size, box):
    left, top, right, bottom = area
    return [
        float(edge + v / n * span)
        for edge, v, n, span in zip(
            (left, top, left, top),
            box,
            size * 2,
            (right - left, bottom - top) * 2,
            strict=True,
        )
    ]


def within(words, box):
    return [
        w
        for w in words
        if box[0] < (w[0] + w[2]) / 2 < box[2] and box[1] < (w[1] + w[3]) / 2 < box[3]
    ]


def tables(im, area, words):
    """Ruled parts lists inside a larger scan, each read from its own ruling, and the words left."""
    out = []
    for x, y, w, h, _ in cv.connectedComponentsWithStats(
        np.bitwise_or(*ruling(np.asarray(im.convert("L")), 70))
    )[2][1:]:
        if w < 200 or h < 80:
            continue
        box = spot(area, im.size, (x, y, x + w, y + h))
        inside = within(words, box)
        found = grid(im.crop((x, y, x + w, y + h)), box, inside)
        if found:
            out += found
            words = [v for v in words if v not in inside]
    return out, words


def tess(a, psm, letters=None):
    """One short reading of a small prepared image."""

    def run():
        limit = ["-c", "tessedit_char_whitelist=" + letters] if letters else []
        return (
            subprocess.run(
                ["tesseract", "stdin", "stdout", "--psm", str(psm), *limit],
                input=cv.imencode(".png", a)[1].tobytes(),
                capture_output=True,
                timeout=8,
                check=True,
            )
            .stdout.decode()
            .strip()
        )

    return kept(f"tess1-{psm}-{letters}-", a, run)


def inked(mask, boxes, height=48):
    """The strokes in these boxes on clean white paper, scaled to one text height."""
    x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
    r, d = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    paper = np.full((d - y, r - x), 255, "uint8")
    for u, v, w, h in boxes:
        part = mask[v : v + h, u : u + w]
        paper[v - y : v - y + h, u - x : u - x + w][part] = 0
    size = (max(1, round((r - x) * height / (d - y))), height)
    paper = cv.resize(paper, size, interpolation=cv.INTER_CUBIC)
    return cv.copyMakeBorder(paper, 24, 24, 24, 24, cv.BORDER_CONSTANT, value=255)


def spelled(mask, boxes, letters):
    """One character for each stroke group, retried with bolder and smaller strokes."""
    for height, bold in ((48, 0), (48, 5), (32, 3), (40, 0)):
        paper = inked(mask, boxes, height)
        if bold:
            paper = cv.erode(
                paper, cv.getStructuringElement(cv.MORPH_ELLIPSE, (bold, bold))
            )
        for psm in (7, 8) if len(boxes) > 1 else (10, 8):
            t = tess(paper, psm, letters)
            if len(t) == len(boxes):
                return t
    if len(boxes) == 1:
        return None
    each = ""
    for b in boxes:
        t = spelled(mask, [b], letters)
        if not t:
            return None
        each += t
    return each


def slashed(part):
    """A circle cut by a slash has two openings that differ in height and in side."""
    holes = cv.connectedComponentsWithStats(
        np.pad(~part, 1, constant_values=True).astype("uint8"), connectivity=4
    )
    large = [
        c
        for s, c in zip(holes[2][2:], holes[3][2:], strict=True)
        if s[4] > 0.04 * part.size
    ]
    return len(large) == 2 and abs(large[0][0] - large[1][0]) > 0.12 * part.shape[1]


CIRCLED = dict(zip("MLPFSTU", "ⓂⓁⓅⒻⓈⓉⓊ", strict=True))


def framed(gray, cell, datum=False):
    """Text of one cell of a tolerance frame, or None when a stroke stays unread."""
    mask, boxes = gdt.marks(gray, cell)
    out, plain = [], []
    rings = [
        a
        for a in boxes
        if a[3] > 0.35 * cell[3]
        and any(
            a[0] < b[0]
            and a[1] < b[1]
            and a[0] + a[2] > b[0] + b[2]
            and a[1] + a[3] > b[1] + b[3]
            and b[3] > 0.3 * a[3]
            for b in boxes
        )
    ]
    for ring in rings:
        inside = [
            b
            for b in boxes
            if b != ring
            and ring[0] < b[0] + b[2] / 2 < ring[0] + ring[2]
            and ring[1] < b[1] + b[3] / 2 < ring[1] + ring[3]
        ]
        letter = len(inside) == 1 and spelled(mask, inside, "MLPFSTU")
        if not letter:
            return None
        out.append((ring[0], CIRCLED[letter]))
        boxes = [b for b in boxes if b != ring and b not in inside]
    tall = max((b[3] for b in boxes), default=0)
    if not tall:
        return None
    for b in boxes:
        x, y, w, h = b
        if max(w, h) < 0.4 * tall:
            out.append((x, "." if y + h / 2 > 0.5 * cell[3] else "'"))
        elif not datum and slashed(mask[y : y + h, x : x + w]):
            out.append((x, "Ø"))
        else:
            plain.append(b)
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ-" if datum else "0123456789"
    if plain:
        whole = spelled(mask, plain, letters)
        if not whole:
            return None
        out += [(b[0], c) for b, c in zip(plain, whole, strict=True)]
    return "".join(c for _, c in sorted(out))


def frames(im, area, words, fine=None):
    """Feature control frames on a scan, and the words left.

    The symbol is named by shape, because English OCR data has none of them. Every
    frame is flagged, and a symbol that fits no shape clearly is left as a question mark.
    """
    out = []
    if fine:
        W, H, crop = fine
        for y in range(0, max(1, H - 250), 2200):
            for x in range(0, max(1, W - 300), 3000):
                r, b = min(W, x + 3800), min(H, y + 2850)
                tile = Image.fromarray(np.asarray(crop(x, y, r, b)))
                for row in frames(tile, spot(area, (W, H), (x, y, r, b)), [])[0]:
                    same = [v for v in out if within([row["box"]], v["box"])]
                    same += [v for v in out if within([v["box"]], row["box"])]
                    if any(
                        v["box"][2] - v["box"][0] >= row["box"][2] - row["box"][0]
                        for v in same
                    ):
                        continue
                    out = [v for v in out if v not in same] + [row]
    else:
        gray = np.asarray(im.convert("L"))
        for cells in gdt.runs(gray):
            name = gdt.symbol(gdt.marks(gray, cells[0])[0])
            strokes = gdt.marks(gray, cells[1])[1]
            tall = max((b[3] for b in strokes), default=0)
            point = any(max(b[2:]) < 0.4 * tall for b in strokes)
            if len(strokes) > 14 or not (point or name and name != "○"):
                continue
            try:
                value = framed(gray, cells[1])
                sized = value and re.fullmatch(
                    r"S?Ø?(\d*\.\d+|\d+)[ⓂⓁⓅⒻⓈⓉⓊ]?(?:\d*\.\d+)?[ⓂⓁⓅⒻⓈⓉⓊ]?", value
                )
                if name:
                    if not sized and name not in "⌖⌓⌭⌰◎⏥":
                        continue
                    if name == "○" and "." not in value:
                        continue
                else:
                    mask, boxes = gdt.marks(gray, cells[0])
                    if not (sized and "." in value and boxes):
                        continue
                    if len(boxes) == 1 and boxes[0][3] > 3 * boxes[0][2]:
                        continue
                    if re.search(r"[A-Za-z0-9]", tess(inked(mask, boxes), 7)):
                        continue
                datums = [framed(gray, c, True) or "?" for c in cells[2:]]
            except (subprocess.SubprocessError, OSError):
                continue
            x, y = cells[0][:2]
            box = spot(
                area,
                im.size,
                (x, y, sum(cells[-1][::2]), max(c[1] + c[3] for c in cells)),
            )
            out.append(
                {
                    "kind": "callout",
                    "box": box,
                    "fields": {
                        "text": " ".join(
                            [name or "?", value if sized else "?", *datums]
                        )
                    },
                    "method": "OCR",
                    "flag": True,
                    "detail": classify("")
                    | {
                        "type": "gdt",
                        "symbol": name,
                        "nominal": float(sized[1]) if sized else None,
                    },
                }
            )
    for row in out:
        inside = within(words, row["box"])
        words = [v for v in words if v not in inside]
    return out, words


RASTER_BALLOONS = True


def balloons(im, area):
    """Item balloons on a scan: a small clean circle around one to three digits."""
    gray = np.asarray(im.convert("L"))
    width = gray.shape[1]
    labels, stats = cv.connectedComponentsWithStats(
        (gray >= 145).astype("uint8"), connectivity=4
    )[1:3]

    out = []
    for i, (x, y, w, h, n) in enumerate(stats):
        if not (i and 0.012 * width < w < 0.06 * width and abs(w - h) < 0.12 * w):
            continue
        disc = (labels[y : y + h, x : x + w] == i).astype("uint8")
        edge = max(
            cv.findContours(disc, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0],
            key=cv.contourArea,
        )
        full = cv.contourArea(edge)
        if (
            4 * np.pi * full < 0.85 * cv.arcLength(edge, True) ** 2
            or not 0.004 < 1 - n / full < 0.45
        ):
            continue
        glyph = gray[y : y + h, x : x + w].copy()
        inner = cv.drawContours(np.zeros_like(disc), [edge], -1, 1, -1)
        trim = max(3, h // 10)
        inner = cv.erode(
            cv.copyMakeBorder(inner, 1, 1, 1, 1, cv.BORDER_CONSTANT),
            cv.getStructuringElement(cv.MORPH_ELLIPSE, (trim, trim)),
        )[1:-1, 1:-1]
        glyph[inner == 0] = 255
        glyph = cv.resize(
            glyph, None, fx=120 / h, fy=120 / h, interpolation=cv.INTER_CUBIC
        )
        glyph = cv.copyMakeBorder(glyph, 30, 30, 30, 30, cv.BORDER_CONSTANT, value=255)
        try:
            digits, plain = tess(glyph, 10, "0123456789"), tess(glyph, 10)
        except (subprocess.SubprocessError, OSError):
            continue
        if re.fullmatch(r"\d{1,3}", digits) and not re.search(
            r"[A-HJ-NP-RT-Za-km-z]", plain
        ):
            out.append(
                {
                    "kind": "callout",
                    "box": spot(area, im.size, (x, y, x + w, y + h)),
                    "fields": {"text": digits},
                    "method": "OCR",
                    "flag": plain != digits,
                    "detail": classify(digits) | {"type": "balloon"},
                }
            )
    return out


def reread(im, area, words):
    """Tesseract squeezes two short lines beside a taller one into a single tall word.

    Such a word is read again on its own: stacked limits, or a cell that wraps.
    """
    if len(words) < 4:
        return words
    tall = 1.4 * float(np.median([w[3] - w[1] for w in words]))
    a = np.array(im)
    sx, sy = (area[2] - area[0]) / a.shape[1], (area[3] - area[1]) / a.shape[0]
    out, tries = [], 0
    for w in words:
        x, y, r, b = (
            int((w[0] - area[0]) / sx),
            int((w[1] - area[1]) / sy),
            int((w[2] - area[0]) / sx),
            int((w[3] - area[1]) / sy),
        )
        pad = (b - y) // 2
        x, y = max(0, x - pad), max(0, y - 3)
        found = []
        if w[3] - w[1] > tall and tries < 8 and b - y < 200:
            tries += 1
            crop = cv.resize(
                a[y : b + 3, x : r + pad],
                None,
                fx=2,
                fy=2,
                interpolation=cv.INTER_CUBIC,
            )
            try:
                found = kept("reread1-", crop, lambda crop=crop: ocr(crop, 6))
            except (subprocess.SubprocessError, OSError):
                pass
        if len(lines(found)) < 2:
            out.append(w)
            continue
        out += [
            (
                *spot(
                    area, a.shape[1::-1], (x + u / 2, y + v / 2, x + m / 2, y + n / 2)
                ),
                Doubt(t),
            )
            for u, v, m, n, t in found
            if x + (u + m) / 4 > (w[0] - area[0]) / sx
        ]
    return out


def skew(im):
    """Degrees to turn a scan counter-clockwise so its text and ruled lines run level; 0 when level or unclear."""
    gray = np.asarray(im.convert("L"))
    k = min(1, 1000 / max(gray.shape))
    ink = (cv.resize(gray, None, fx=k, fy=k, interpolation=cv.INTER_AREA) < 200) * 1.0
    h, w = ink.shape

    def sharp(angle):
        turned = cv.warpAffine(
            ink, cv.getRotationMatrix2D((w / 2, h / 2), angle, 1), (w, h)
        )
        return float((turned.sum(0) ** 2).sum() + (turned.sum(1) ** 2).sum())

    best = max(np.arange(-10, 10.5, 0.5), key=sharp)
    best = max(np.arange(best - 0.4, best + 0.5, 0.1), key=sharp)
    return float(best) if abs(best) >= 0.3 and sharp(best) > SKEW * sharp(0) else 0


def original(box, turns):
    l, t, r, b = box
    for _ in range(turns):
        l, t, r, b = 1 - b, l, 1 - t, r
    return [l, t, r, b]


def spun(fine, turns):
    """The full-size tile reader for the sheet after quarter turns."""
    if not fine or not turns:
        return fine
    W, H, crop = fine
    w, h = (H, W) if turns % 2 else (W, H)

    def turned(x0, y0, x1, y1):
        l, t, r, b = original((x0 / w, y0 / h, x1 / w, y1 / h), turns)
        tile = crop(*(round(v) for v in (l * W, t * H, r * W, b * H)))
        return np.ascontiguousarray(np.rot90(tile, turns))

    return w, h, turned


def facing(im, fine):
    """Quarter turns that set a large sheet upright: confident words on its busiest tiles."""
    W, H, crop = fine
    side = min(2000, W, H)
    across, down = max(1, round(W / side)), max(1, round(H / side))
    ink = (np.asarray(im.convert("L")) < 128).astype(np.float32)
    busy = cv.resize(ink, (across, down), interpolation=cv.INTER_AREA).ravel()
    counts = [0] * 4
    for n in busy.argsort()[::-1][:3]:
        x = int((W - side) * (n % across) / max(1, across - 1))
        y = int((H - side) * (n // across) / max(1, down - 1))
        tile = crop(x, y, x + side, y + side)
        for turns in range(4):
            words = ocr(np.ascontiguousarray(np.rot90(tile, turns)), 6)
            counts[turns] += sum(
                type(w[4]) is str and bool(re.fullmatch(r"[A-Za-z]{4,}", w[4]))
                for w in words
            )
    best = counts.index(max(counts))
    return best if counts[best] > 1 + 2 * counts[0] else 0


def read_raster(im, area, fine=None, level=False):
    turns = facing(im, fine) if fine and not level and area == (0, 0, 1, 1) else 0
    if turns:
        rows = read_raster(
            im.rotate(turns * 90, expand=True), area, spun(fine, turns), level=True
        )
        for row in rows:
            row["box"] = original(row["box"], turns)
        return rows
    angle = (
        0 if level or fine or area != (0, 0, 1, 1) or min(im.size) < 250 else skew(im)
    )
    if angle:
        flat = im.rotate(angle, expand=True, fillcolor="white", resample=0)
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        rows = read_raster(flat, area, level=True)
        for row in rows:
            l, t, r, b = row["box"]
            xs, ys = zip(
                *(
                    (
                        (dx * c - dy * s) / im.width + 0.5,
                        (dx * s + dy * c) / im.height + 0.5,
                    )
                    for dx, dy in (
                        ((x - 0.5) * flat.width, (y - 0.5) * flat.height)
                        for x in (l, r)
                        for y in (t, b)
                    )
                ),
                strict=True,
            )
            row["box"] = [
                float(min(1, max(0, v))) for v in (min(xs), min(ys), max(xs), max(ys))
            ]
        return rows
    words = scan(im, area, fine=fine)
    ruled = grid(im, area, words)
    if ruled:
        return ruled
    if not fine:
        words = reread(im, area, words)
    best, words = tables(im, area, words)
    found, words = frames(im, area, words, fine)
    best += found + (balloons(im, area) if RASTER_BALLOONS else [])
    best += parse(words, "OCR")

    def quality(rows):
        return sum(
            3
            if row["kind"] == "bom"
            else 2
            if row["kind"] == "title"
            else 1
            if "±" in row["fields"]["text"]
            else 0
            for row in rows
        )

    if min(im.size) < 250 or area != (0, 0, 1, 1) or level == "turned":
        return best

    angle = 0
    if quality(best) < 4:
        for turns in (1, 3, 2):
            rotated = im.rotate(turns * 90, expand=True)
            candidates, words = tables(rotated, area, scan(rotated, area))
            candidates += parse(words, "OCR")
            if quality(candidates) > quality(best):
                angle = turns
                best = candidates
                for row in best:
                    row["box"] = original(row["box"], angle)
            if quality(best) >= 6:
                break
        if angle:
            rotated = im.rotate(angle * 90, expand=True)
            found = frames(rotated, area, [], spun(fine, angle))[0]
            for row in found + balloons(rotated, area):
                row["box"] = original(row["box"], angle)
                best = [
                    v
                    for v in best
                    if v["kind"] != "callout" or not within([v["box"]], row["box"])
                ] + [row]
    if quality(best) >= 4:
        turns = (angle - 1) % 4
        sideways = im.rotate(turns * 90, expand=True)
        for row in parse(scan(sideways, area, psm=11, fine=spun(fine, turns)), "OCR"):
            l, t, r, b = row["box"]
            word = row["fields"].get("text", "")
            if row["kind"] != "callout" or not re.fullmatch(
                r"[Ø⌀R]?(?:\d{2,4}|\d{1,4}\.\d+)(?:\s?±\s?\d+\.\d+)?", word
            ):
                continue
            if (r - l) * sideways.width <= (b - t) * sideways.height:
                continue
            box = original((l, t, r, b), turns)
            x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if any(
                v[0] <= x <= v[2] and v[1] <= y <= v[3]
                for v in (row["box"] for row in best)
            ):
                continue
            best[:] = [
                v
                for v in best
                if not (
                    v["kind"] == "callout"
                    and v["fields"]["text"] in word
                    and box[0] <= (v["box"][0] + v["box"][2]) / 2 <= box[2]
                    and box[1] <= (v["box"][1] + v["box"][3]) / 2 <= box[3]
                )
            ]
            best.append(
                {
                    "kind": "callout",
                    "box": box,
                    "fields": {"text": word},
                    "method": "OCR",
                    "flag": True,
                }
            )
    return best


def rings(p):
    """Small, roughly circular drawn paths: the outlines of item balloons."""
    out = []
    for d in p.get_drawings():
        box = d["rect"]
        centre, radius = (box.tl + box.br) / 2, (box.width + box.height) / 4
        ends = [
            q for item in d["items"] if item[0] in "cl" for q in (item[1], item[-1])
        ]
        if (
            len(ends) == 2 * len(d["items"]) >= 8
            and 2 < radius < 0.04 * p.cropbox.width
            and all(abs(abs(q - centre) - radius) < 0.15 * radius for q in ends)
        ):
            out.append(box)
    return out


def extract(path, page):
    rows = read(path, page)
    for row in rows:
        if row["kind"] == "callout":
            row.setdefault("detail", classify(row["fields"]["text"]))
    return rows


def turn(box, count):
    l, t, r, b = box
    for _ in range(count % 4):
        l, t, r, b = 1 - b, l, 1 - t, r
    return [l, t, r, b]


def joined(ws, left):
    """Whether a modifier starting at left follows the last tolerance value directly."""
    return bool(ws) and ws[-1][4][-1:].isdigit() and abs(ws[-1][2] - left) < 0.003


def native(p):
    """Selectable words in the original table axes, the turn that rights them, and the righted words."""
    uw, uh = p.cropbox.width, p.cropbox.height
    ws = []
    directions = Counter()
    for block in p.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["text"].strip():
                    dx, dy = line["dir"]
                    directions[
                        {(1, 0): 0, (0, -1): 1, (-1, 0): 2, (0, 1): 3}.get(
                            (round(dx), round(dy)), 0
                        )
                    ] += len(span["text"])
                    x, y, r, b = span["bbox"]
                    if span["text"].strip() in CIRCLED.values() and joined(ws, x / uw):
                        l, t, _, d, said = ws.pop()
                        ws.append((l, t, r / uw, d, said + span["text"].strip()))
                        continue
                    ws.append((x / uw, y / uh, r / uw, b / uh, span["text"].strip()))
    orientation = directions.most_common(1)[0][0] if directions else 0
    return ws, orientation, [(*turn(w[:4], orientation), w[4]) for w in ws]


def measured(p, ws):
    """Indexes of lone digits on a dimension line: one that ends in an arrowhead, or runs
    between two extension lines with nothing ruled on the far side of the digit."""
    digits = [i for i, w in enumerate(ws) if re.fullmatch(r"\d", w[4])]
    if not digits:
        return set()
    uw, uh = p.cropbox.width, p.cropbox.height
    heads, flat = [], []
    for d in p.get_drawings():
        box = d["rect"]
        if d.get("fill") is not None and max(box.width, box.height) < 0.02 * uw:
            heads.append(box + (-1, -1, 1, 1))
        for item in d["items"]:
            r = item[1]
            for a, b in (
                [item[1:3]]
                if item[0] == "l"
                else [(r.tl, r.tr), (r.bl, r.br), (r.tl, r.bl), (r.tr, r.br)]
                if item[0] == "re"
                else []
            ):
                if abs(a.y - b.y) < 0.5:
                    flat.append((0, a.y, *sorted((a.x, b.x))))
                elif abs(a.x - b.x) < 0.5:
                    flat.append((1, a.x, *sorted((a.y, b.y))))
    out = set()
    for i in digits:
        x0, y0, x1, y1 = ws[i][0] * uw, ws[i][1] * uh, ws[i][2] * uw, ws[i][3] * uh
        size = max(x1 - x0, y1 - y0)
        for axis, at, lo, hi in flat:
            along = (x0 + x1) / 2 if axis == 0 else (y0 + y1) / 2
            near, far = (y0, y1) if axis == 0 else (x0, x1)
            if hi - lo < 2 * size or not lo < along < hi:
                continue
            if not -0.3 * size < max(near - at, at - far) < size:
                continue
            ends = [(e, at) if axis == 0 else (at, e) for e in (lo, hi)]
            arrow = any(h.contains(e) for h in heads for e in ends)
            extended = all(
                any(
                    k != axis
                    and abs(c - e) < 1
                    and u - 1 <= at <= v + 1
                    and v - u > size
                    for k, c, u, v in flat
                )
                for e in (lo, hi)
            )
            celled = any(
                k == axis
                and u < along < v
                and abs(c - at) < 3.5 * size
                and (c - (near + far) / 2) * (at - (near + far) / 2) < 0
                for k, c, u, v in flat
            )
            if arrow or (extended and not celled):
                out.add(i)
    return out


def read(path, page):
    path = Path(path)
    if path.suffix != ".pdf":
        with Image.open(path) as im:
            W, H = im.size
        if W <= 5500 and H <= 6000:
            return read_raster(drawing.render(path, 0, 100000), (0, 0, 1, 1))
        whole = drawing.flat(path)

        def part(x0, y0, x1, y1):
            box = tuple(round(v) for v in (x0, y0, x1, y1))
            return np.array(whole.crop(box).convert("RGB"))

        return read_raster(drawing.render(path, 0, 5500), (0, 0, 1, 1), (W, H, part))
    with fitz.open(path) as doc:
        p = doc[page]
        w, h = p.rect.width, p.rect.height

        def norm(r):
            b = fitz.Rect(r) * p.rotation_matrix
            return (b.x0 / w, b.y0 / h, b.x1 / w, b.y1 / h)

        uw, uh = p.cropbox.width, p.cropbox.height
        ws, orientation, upright = native(p)

        def earlier():
            for q in range(page - 1, -1, -1):
                for g in lines(native(doc[q])[2]):
                    if header(g):
                        return header(g)[:2]

        circles = rings(p) if any(v[4][:1].isdigit() for v in ws) else []

        def rules():
            out = []
            for d in p.get_drawings():
                for item in d["items"]:
                    r = item[1]
                    for a, b in (
                        [item[1:3]]
                        if item[0] == "l"
                        else [(r.tl, r.tr), (r.bl, r.br), (r.tl, r.bl), (r.tr, r.br)]
                        if item[0] == "re"
                        else []
                    ):
                        l, t, r_, b_ = turn(
                            sorted((a.x / uw, b.x / uw))[:1]
                            + sorted((a.y / uh, b.y / uh))[:1]
                            + sorted((a.x / uw, b.x / uw))[1:]
                            + sorted((a.y / uh, b.y / uh))[1:],
                            orientation,
                        )
                        if r_ - l < 0.001:
                            out.append((l, t, b_))
            return out

        out = parse(
            upright,
            "Vector",
            [
                turn((c.x0 / uw, c.y0 / uh, c.x1 / uw, c.y1 / uh), orientation)
                for c in circles
            ],
            {upright[i] for i in measured(p, ws)},
            earlier,
            rules,
        )
        title_hints(upright, out)
        out = [
            r
            for r in out
            if not (
                r["kind"] == "callout"
                and r["flag"]
                and covered(r, [v for v in out if v["kind"] == "title"])
            )
        ]
        for row in out:
            row["box"] = [
                min(1, max(0, v))
                for v in turn(row["box"], p.rotation // 90 - orientation)
            ]
        if len(ws) < 15 and len(p.get_drawings()) > 150:
            extra = outline_records(
                drawing.render(path, page, 4420),
                [(*norm((x * uw, y * uh, r * uw, b * uh)), v) for x, y, r, b, v in ws],
                lambda: drawing.render(path, page, 3000),
            )
            px = int(max(4420, min(5500, w * 4.17)))
            found = frames(drawing.render(path, page, px), (0, 0, 1, 1), [])[0]
            extra = found + [
                row
                for row in extra
                if row["kind"] == "title"
                or not any(within([row["box"]], v["box"]) for v in found)
            ]
            for row in extra:
                if not any(
                    row["fields"] == prev["fields"]
                    and abs(row["box"][0] - prev["box"][0]) < 0.03
                    and abs(row["box"][1] - prev["box"][1]) < 0.03
                    for prev in out
                ):
                    out.append(row)
            if not ws or not p.get_image_info():
                return out
        areas = [norm(a["bbox"]) for a in p.get_image_info()] if ws else [(0, 0, 1, 1)]
        px = int(w * 4.17)
        for area in set(areas):
            l, t, r, b = area
            area = (max(0, l), max(0, t), min(1, r), min(1, b))
            l, t, r, b = area
            if r <= l or b <= t or (r - l) * (b - t) < 0.002:
                continue
            im = drawing.render(path, page, min(5500, max(3100, px)), area)
            fine = None
            if px > 5500:
                W, H = round((r - l) * px), round((b - t) * px * h / w)

                def crop(x0, y0, x1, y1, l=l, t=t, sx=(r - l) / W, sy=(b - t) / H):
                    box = (l + x0 * sx, t + y0 * sy, l + x1 * sx, t + y1 * sy)
                    return np.array(drawing.render(path, page, px, box))

                fine = (W, H, crop)
            out += read_raster(im, area, fine)
        return out


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1]), int(sys.argv[2]))))
