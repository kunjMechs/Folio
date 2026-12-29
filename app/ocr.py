import hashlib
import os
import re
import subprocess

import cv2 as cv
import numpy as np

from . import store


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
