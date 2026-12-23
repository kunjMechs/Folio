from tools.package import allowed


def test_private_exclusions():
    assert allowed("app/api.py")
    for path in [
        ".env",
        "app/secret.env",
        "app/personal.docx",
        ".data/x.sqlite",
        "samples/unknown.pdf",
        "secret.py",
        "app/../secret.py",
    ]:
        assert not allowed(path)


def test_quick_start_files():
    assert allowed("folio.py")
    assert allowed("web/dist/index.html")
    assert not allowed("web/dist/.env")
    assert not allowed("web/dist/assets/arbitrary.js")
