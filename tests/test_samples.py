import hashlib
import json
from pathlib import Path


def test_pack():
    for name, digest in json.loads(Path("samples/manifest.json").read_text()).items():
        assert (
            hashlib.sha256((Path("samples") / name).read_bytes()).hexdigest() == digest
        )
    assert json.loads(Path("samples/expected.json").read_text())["B"]["qty"] == "6"
