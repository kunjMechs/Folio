import itertools
import re
from collections import Counter

from .ocr import Doubt, Faint, bounds, lines, text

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
