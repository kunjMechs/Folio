"""Serve the release UI and supervise a local sheet worker."""

import argparse
import logging
import os
import threading
from pathlib import Path

import psycopg
import uvicorn

from app import store, worker

log = logging.getLogger("uvicorn.error")


def process_queue(stop):
    while not stop.is_set():
        try:
            if not worker.step():
                stop.wait(0.5)
        except Exception:
            log.exception("Worker unavailable. Retrying in five seconds.")
            stop.wait(5)


def main():
    if not Path("web/dist/index.html").is_file():
        raise SystemExit(
            "Missing web build. Run npm --prefix web ci and npm --prefix web run build."
        )
    from app.api import ADMIN, GENERATED, app, health

    store.init()
    resumed = store.recover()
    if resumed:
        print(f"Resuming {resumed} interrupted sheet(s).", flush=True)
    if not health()["ocr"]:
        print(
            "Tesseract English data unavailable. Vector examples work. Install Tesseract for scans.",
            flush=True,
        )
    if GENERATED:
        print(
            f"No FOLIO_USERS set. Login for this run: {ADMIN['email']} / {ADMIN['password']}",
            flush=True,
        )
    stop = threading.Event()
    runner = threading.Thread(target=process_queue, args=(stop,), daemon=True)
    runner.start()
    try:
        uvicorn.run(
            app, host="127.0.0.1", port=int(os.getenv("PORT", "8042")), access_log=False
        )
    finally:
        stop.set()
        runner.join(timeout=3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--temporary",
        action="store_true",
        help="Use a disposable PostgreSQL schema and upload directory.",
    )
    args = parser.parse_args()
    try:
        if args.temporary:
            with store.temporary_workspace():
                main()
        else:
            main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    except psycopg.OperationalError as exc:
        raise SystemExit(
            "Cannot connect to PostgreSQL. Start the server and check FOLIO_DATABASE_URL."
        ) from exc
