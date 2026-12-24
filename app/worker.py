import json
import logging
import os
import subprocess
import sys
import time
import traceback

from . import drawing, store, vision


def assist(transport=None):
    """Send one queued crop of an opted-in project. A throttled call is rescheduled, not lost."""
    key, model = vision.configuration()
    job = key and store.claim_suggestion()
    if not job:
        return False
    try:
        text = vision.suggest(
            drawing.evidence(job, job["box"]),
            key,
            model,
            transport,
            tries=1,
            sent=lambda: store.count_call(job["record"]),
        )
        store.suggestion(job["record"], model, text=text)
    except vision.Busy as busy:
        if job["calls"] + 1 >= 6:
            store.suggestion(job["record"], model, error="Provider stayed busy")
        else:
            store.suggestion(job["record"], model, wait=busy.retry_after)
    except Exception as e:  # noqa: BLE001 - one bad reply must not stop the queue
        store.suggestion(job["record"], model, error=type(e).__name__)
    return True


def step():
    job = store.claim()
    if not job:
        return assist()
    started = time.monotonic()
    log = logging.getLogger("uvicorn.error")
    try:
        p = subprocess.run(
            [sys.executable, "-m", "app.extract", job["path"], str(job["page"])],
            env=dict(os.environ, FOLIO_OCR_CACHE="1"),
            capture_output=True,
            timeout=270,
            check=False,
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
    except Exception as e:  # noqa: BLE001 - isolate each job and persist its failure before claiming another
        traceback.print_exc()
        store.finish(job, [], str(e)[:200])
    return True


if __name__ == "__main__":
    store.init()
    while True:
        if not step():
            time.sleep(0.6)
