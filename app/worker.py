import json
import logging
import os
import subprocess
import sys
import time
import traceback

from . import store


def step():
    job = store.claim()
    if not job:
        return False
    started = time.monotonic()
    log = logging.getLogger("uvicorn.error")
    try:
        p = subprocess.run(
            [sys.executable, "-m", "app.extract", job["path"], str(job["page"])],
            env=dict(os.environ, FOLIO_OCR_CACHE="1"),
            capture_output=True,
            timeout=270,
        )
        if p.returncode:
            raise ValueError("Extraction failed. Check file and OCR installation.")
        rows = json.loads(p.stdout)
        if store.finish(job, rows):
            log.info(
                "Sheet %s completed in %.2fs (%s records, attempt %s)",
                job["sheet"],
                time.monotonic() - started,
                len(rows),
                job["attempt"],
            )
    except Exception as e:
        traceback.print_exc()
        store.finish(job, [], str(e)[:200])
    return True


if __name__ == "__main__":
    store.init()
    while True:
        if not step():
            time.sleep(0.6)
