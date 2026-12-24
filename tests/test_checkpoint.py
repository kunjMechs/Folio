"""OCR is checkpointed per region, so an interrupted sheet resumes without redoing finished crops."""

from pathlib import Path

import pytest

from app import extract


def test_interrupted_scan_reuses_finished_regions(client, monkeypatch):
    monkeypatch.setenv("FOLIO_OCR_CACHE", "1")
    real = extract.subprocess.run
    calls = []

    def counted(command, *a, **k):
        calls.append(command[0])
        if len(calls) == stop_at:
            raise KeyboardInterrupt("worker killed")
        return real(command, *a, **k)

    monkeypatch.setattr(extract.subprocess, "run", counted)
    scan = Path("samples/Scan-A.png")
    stop_at = 3
    with pytest.raises(KeyboardInterrupt):
        extract.extract(scan, 0)
    stop_at, calls[:] = 0, []
    rows = extract.extract(scan, 0)
    resumed = len(calls)
    calls.clear()
    again = extract.extract(scan, 0)
    # Two regions were committed before the stop and are not sent to OCR again.
    assert resumed >= 1 and calls == []
    assert again == rows and len([r for r in rows if r["kind"] == "bom"]) == 4
    monkeypatch.delenv("FOLIO_OCR_CACHE")
    extract.extract(scan, 0)
    assert len(calls) == resumed + 2
