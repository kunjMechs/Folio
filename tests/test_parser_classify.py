import pytest

from app import extract


def kind(type_, nominal=None, upper=None, lower=None, unit=None, symbol=None):
    return {
        "type": type_,
        "nominal": nominal,
        "upper": upper,
        "lower": lower,
        "unit": unit,
        "symbol": symbol,
    }


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Ø12 ±0.10", kind("tolerance", 12, 0.10, -0.10, symbol="Ø")),
        ("12 +0.05 -0.02", kind("tolerance", 12, 0.05, -0.02)),
        ("12 +0,05/-0,02", kind("tolerance", 12, 0.05, -0.02)),
        ("10 ±0.1", kind("tolerance", 10, 0.1, -0.1)),
        ("45° ±1°", kind("tolerance", 45, 1, -1, unit="deg")),
        ("120", kind("dimension", 120)),
        ("R5", kind("dimension", 5, symbol="R")),
        ("2X R3", kind("dimension", 3, symbol="R")),
        ("60 mm", kind("dimension", 60, unit="mm")),
        ("0,05", kind("dimension", 0.05)),
        ("(25)", kind("dimension", 25)),
        ('1.5"', kind("dimension", 1.5, unit="in")),
        ("⏥ 0.05 A", kind("gdt", 0.05, symbol="⏥")),
        ("⌖ Ø0,1 A B", kind("gdt", 0.1, symbol="⌖")),
        ("M8x1.25 - 6H", kind("thread", 8, unit="mm", symbol="M")),
        ("1/4-20 UNC", kind("thread", unit="in")),
        ("2X M6", kind("thread", 6, unit="mm", symbol="M")),
        ("M10-6H", kind("thread", 10, unit="mm", symbol="M")),
        ("Ra 3.2", kind("finish", 3.2, symbol="Ra")),
        ("BREAK ALL SHARP EDGES", kind("note")),
        ("NOTE: deburr all edges", kind("note")),
        ("7", kind("dimension", 7)),
    ],
)
def test_classify(text, want):
    assert extract.classify(text) == want


def test_every_extracted_callout_carries_its_classification():
    rows = extract.extract("samples/Fixture-A.pdf", 0)
    found = [r for r in rows if r["kind"] == "callout"]
    assert found and all(
        r["detail"]
        == extract.classify(r["fields"]["text"]) | {"type": r["detail"]["type"]}
        for r in found
    )
    # Only the circled item number on the sheet is typed from its geometry.
    assert [r["fields"]["text"] for r in found if r["detail"]["type"] == "balloon"] == [
        "2"
    ]
    assert all("detail" not in r for r in rows if r["kind"] != "callout")
