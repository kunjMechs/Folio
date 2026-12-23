import hashlib
import json
from pathlib import Path


def test_pack():
    for name, digest in json.loads(Path("samples/manifest.json").read_text()).items():
        assert (
            hashlib.sha256((Path("samples") / name).read_bytes()).hexdigest() == digest
        )
    assert json.loads(Path("samples/expected.json").read_text())["B"]["qty"] == "6"


def test_score_fails_on_jpeg_regression(monkeypatch):
    import runpy
    import pytest
    from app import extract

    real = extract.extract

    def missing_jpeg(path, page):
        return [] if path.suffix == ".jpg" else real(path, page)

    monkeypatch.setattr(extract, "extract", missing_jpeg)
    with pytest.raises(SystemExit) as result:
        runpy.run_path("tools/score.py", run_name="__main__")
    assert result.value.code == 1
