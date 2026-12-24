import pymupdf as fitz
import pytest

from app.extract import extract, parse

GDT = "⏤⏥○⌭⌒⌓⊥∠∥⌖◎⌯↗⌰"


def callouts(rows):
    return [r for r in rows if r["kind"] == "callout"]


def sheet(tmp_path, texts, draw=lambda p: None):
    target = tmp_path / "callouts.pdf"
    with fitz.open() as d:
        p = d.new_page(width=900, height=500)
        for x, y, s, *size in texts:
            p.insert_text((x, y), s, fontsize=size[0] if size else 11)
        draw(p)
        d.save(target)
    return extract(target, 0)


def test_previously_dropped_callouts_are_emitted(tmp_path):
    wanted = {
        "M8x1.25 - 6H": "thread",
        "Ra 3.2": "finish",
        "2X R3": "dimension",
        "(25)": "dimension",
        "1/4-20 UNC": "thread",
        "2X M6": "thread",
        "BREAK ALL SHARP EDGES": "note",
    }
    rows = sheet(tmp_path, [(80, 60 + 40 * i, s) for i, s in enumerate(wanted)])
    assert {r["fields"]["text"]: r["detail"]["type"] for r in callouts(rows)} == wanted
    assert all(set(r["fields"]) == {"text"} for r in callouts(rows))


@pytest.mark.parametrize("symbol", GDT)
def test_feature_control_frame_is_a_gdt_callout(symbol):
    (row,) = parse([(0.3, 0.3, 0.38, 0.32, symbol + " 0.05 A")], "Vector")
    assert row["kind"] == "callout" and not row["flag"]
    assert row["detail"] == {
        "type": "gdt",
        "nominal": 0.05,
        "upper": None,
        "lower": None,
        "unit": None,
        "symbol": symbol,
    }


def test_stacked_limits_join_their_nominal(tmp_path):
    rows = sheet(
        tmp_path,
        [(300, 300, "12"), (316, 295, "+0.05", 6), (316, 302, "-0.02", 6)],
    )
    (row,) = callouts(rows)
    assert row["fields"] == {"text": "12 +0.05 -0.02"}
    assert (row["detail"]["upper"], row["detail"]["lower"]) == (0.05, -0.02)
    l, t, r, b = row["box"]
    assert l < 301 / 900 and r > 328 / 900 and t < 292 / 500 and b > 301 / 500


@pytest.mark.parametrize("rotation", [0, 90])
def test_circled_item_number_is_a_balloon(tmp_path, rotation):
    def draw(p):
        p.draw_circle((200, 200), 9)
        p.draw_circle((262, 200), 9)
        p.set_rotation(rotation)

    rows = sheet(
        tmp_path,
        [(197, 204, "7"), (256, 204, "12"), (400, 204, "12"), (500, 204, "7")],
        draw,
    )
    assert sorted(
        (r["fields"]["text"], r["detail"]["type"]) for r in callouts(rows)
    ) == [("12", "balloon"), ("12", "dimension"), ("7", "balloon")]


@pytest.mark.parametrize(
    ("text", "flag"),
    [
        ("\ufffd 0.05 A", True),
        ("\ue000 0.05 A", True),
        ("? 0.05 A", True),
        ("⏥ 0.05 A", False),
        ("Ø12 ±0.10", False),
        ("SURFACE FINISH Ra 3,2 µm", False),
    ],
)
def test_unknown_symbol_flags_a_vector_callout(text, flag):
    (row,) = parse([(0.3, 0.3, 0.38, 0.32, text)], "Vector")
    assert row["kind"] == "callout" and row["flag"] is flag
