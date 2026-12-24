import pymupdf as fitz

from app.extract import extract


def titles(tmp_path, texts):
    target = tmp_path / "titles.pdf"
    with fitz.open() as d:
        p = d.new_page(width=900, height=500)
        for x, y, s in texts:
            p.insert_text((x, y), s)
        d.save(target)
    return sorted(
        (k, v)
        for r in extract(target, 0)
        if r["kind"] == "title"
        for k, v in r["fields"].items()
    )


def test_prose_is_not_a_title_field(tmp_path):
    assert (
        titles(
            tmp_path,
            [
                (60, 80, "MATERIAL SHALL BE FREE OF BURRS"),
                (60, 120, "REV B: HOLE MOVED"),
                (60, 160, "DATE OF ISSUE 2026-05-02"),
                (60, 200, "Sheet metal 2 mm thick"),
                (60, 240, "DRAWN TO SCALE"),
            ],
        )
        == []
    )


def test_unpunctuated_label_keeps_a_plain_value(tmp_path):
    assert titles(
        tmp_path,
        [
            (60, 80, "REV B"),
            (60, 120, "MATERIAL STEEL S235"),
            (60, 160, "SHEET 1 OF 2"),
            (60, 200, "SCALE 1:2"),
        ],
    ) == [
        ("material", "STEEL S235"),
        ("revision", "B"),
        ("scale", "1:2"),
        ("sheet", "1 OF 2"),
    ]


def test_label_directly_above_its_value(tmp_path):
    assert titles(
        tmp_path,
        [
            (500, 400, "PART NUMBER"),
            (500, 414, "AB-0042"),
            (640, 400, "DATE"),
            (640, 414, "02/05/2026"),
            (760, 400, "SHEET:"),
            (760, 414, "1 OF 2"),
            # A label over prose, or over a distant value, yields nothing.
            (60, 100, "MATERIAL"),
            (60, 114, "SHALL BE FREE OF BURRS"),
            (300, 100, "SCALE"),
            (300, 180, "1:5"),
        ],
    ) == [("date", "02/05/2026"), ("part", "AB-0042"), ("sheet", "1 OF 2")]


def test_title_label_aliases_keep_the_value_text(tmp_path):
    # One sheet per alias of a key: a key repeated on a sheet keeps one title row.
    assert titles(
        tmp_path,
        [
            (60, 80, "DRAWN: KM"),
            (60, 110, "MATL: 6061-T6"),
            (60, 140, "DWG NO: 000123"),
            (60, 170, "P/N 0042-A"),
        ],
    ) == [
        ("author", "KM"),
        ("drawing", "000123"),
        ("material", "6061-T6"),
        ("part", "0042-A"),
    ]
    assert titles(
        tmp_path,
        [
            (400, 80, "DWG. NO. D-7781"),
            (400, 110, "DRAWN BY J. Smith"),
            (400, 140, "DATE: 02 May 2026"),
        ],
    ) == [
        ("author", "J. Smith"),
        ("date", "02 May 2026"),
        ("drawing", "D-7781"),
    ]


def test_sentence_starting_with_a_title_word_is_kept_as_a_note(tmp_path):
    import pymupdf as fitz

    from app.extract import extract

    target = tmp_path / "notes.pdf"
    with fitz.open() as d:
        p = d.new_page(width=900, height=500)
        for y, line in enumerate(
            [
                "MATERIAL SHALL BE FREE OF BURRS",
                "REV B: HOLE MOVED 8 MM",
                "Material: 6061-T6",
            ]
        ):
            p.insert_text((60, 100 + 40 * y), line)
        d.save(target)
    rows = extract(target, 0)
    assert [r["fields"] for r in rows if r["kind"] == "title"] == [
        {"material": "6061-T6"}
    ]
    notes = {
        r["fields"]["text"]: r["detail"]["type"] for r in rows if r["kind"] == "callout"
    }
    assert notes["MATERIAL SHALL BE FREE OF BURRS"] == "note"
    assert "REV B: HOLE MOVED 8 MM" in notes
