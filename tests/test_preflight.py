import subprocess
import sys

import pytest


@pytest.mark.skipif(sys.platform == "win32", reason="scripts/doctor is a shell script")
def test_setup():
    assert subprocess.run(["scripts/doctor"], check=True).returncode == 0
