import json
import subprocess
import sys
import time
import traceback

from . import store


def step():
    job = store.claim()
    if not job:
        return False
    try:
        p = subprocess.run(
            [sys.executable, "-m", "app.extract", job["path"], str(job["page"])],
            capture_output=True,
            timeout=270,
        )
        if p.returncode:
            raise ValueError("Extraction failed. Check file and OCR installation.")
        store.finish(job, json.loads(p.stdout))
    except Exception as e:
        traceback.print_exc()
        store.finish(job, [], str(e)[:200])
    return True


if __name__ == "__main__":
    store.init()
    while True:
        if not step():
            time.sleep(0.6)
