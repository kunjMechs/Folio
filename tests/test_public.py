"""The bundled FloorPlanCAD pair runs through the real pipeline without network access."""

import json
import runpy
from pathlib import Path

import pytest


def test_public_floor_plan_added_removed_moved():
    tool = runpy.run_path("tools/public_sample.py")
    expected = json.loads(Path("samples/public/expected.json").read_text())
    result = tool["compare"]()
    assert all(score >= 0.5 for score in tool["check"](result, expected).values())
    # No text changed, so no record change may be reported.
    assert result["changes"] == []
    wrong = json.loads(json.dumps(expected))
    wrong["edits"][0]["from"] = [10, 10, 60, 60]
    with pytest.raises(AssertionError):
        tool["check"](result, wrong)
