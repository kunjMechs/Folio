import subprocess


def test_setup():
    assert subprocess.run(["scripts/doctor"]).returncode == 0
