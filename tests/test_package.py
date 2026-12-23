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
