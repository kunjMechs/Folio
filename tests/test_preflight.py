import subprocess


def test_setup():
    assert subprocess.run(["scripts/doctor"], check=True).returncode == 0
