"""A turned, resized or shifted scan of the same sheet is not a revision."""

import cv2 as cv
import numpy as np
import pytest
from PIL import Image

from app.compare import visual

A = {"path": "samples/Scan-A.png", "page": 0}


def scanned(tmp_path, source, angle, scale):
    im = np.array(Image.open("samples/" + source).convert("RGB"))
    h, w = im.shape[:2]
    m = cv.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    out = cv.warpAffine(im, m, (w, h), borderValue=(255, 255, 255))
    path = tmp_path / f"{source}-{angle}-{scale}.png"
    Image.fromarray(out).save(path)
    return {"path": str(path), "page": 0}


@pytest.mark.parametrize("angle,scale", [(1.5, 1.0), (0, 1.04), (5, 1.0), (-3, 0.95)])
def test_turned_or_resized_copy_has_no_changes(tmp_path, angle, scale):
    result = visual(A, scanned(tmp_path, "Scan-A.png", angle, scale), [])
    assert result["aligned"] and result["regions"] == []
    assert result["turned"] == pytest.approx(angle, abs=0.1)
    assert result["scale"] == pytest.approx(1 / scale, abs=0.005)


def test_revision_scanned_at_an_angle_reports_the_same_changes(tmp_path):
    def kinds(result):
        return sorted(r["type"] for r in result["regions"])

    straight = visual(A, {"path": "samples/Scan-B.png", "page": 0}, [])
    turned = visual(A, scanned(tmp_path, "Scan-B.png", 2.0, 0.97), [])
    assert turned["aligned"] and kinds(turned) == kinds(straight)
    assert kinds(straight).count("Moved") == 1
    # Each box of the turned scan lands on that scan's own pixels, inside the sheet.
    for r in turned["regions"]:
        for box in (r["a"], r["b"]):
            assert box is None or (
                0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1
            )


@pytest.mark.parametrize(
    "other",
    [
        {"path": "samples/Heldout.pdf", "page": 0},
        {"path": "samples/public/FloorPlanCAD-0000-0009-A.png", "page": 0},
    ],
)
def test_unrelated_sheets_are_rejected_not_compared(other):
    assert visual(A, other, []) == {"regions": [], "aligned": False}


def test_quarter_turn_is_a_layout_change_and_is_rejected(tmp_path):
    assert not visual(A, scanned(tmp_path, "Scan-A.png", 25, 1.0), [])["aligned"]


def test_skewed_rescan_on_a_larger_canvas_still_aligns(tmp_path):
    im = np.array(Image.open("samples/Scan-A.png").convert("RGB"))
    h, w = im.shape[:2]
    big = np.full((h + 500, w + 300, 3), 255, np.uint8)
    big[200 : 200 + h, 120 : 120 + w] = im
    m = cv.getRotationMatrix2D((big.shape[1] / 2, big.shape[0] / 2), 3, 1)
    turned = cv.warpAffine(big, m, big.shape[1::-1], borderValue=(255, 255, 255))
    path = tmp_path / "larger.png"
    Image.fromarray(turned).save(path)
    result = visual(A, {"path": str(path), "page": 0}, [])
    assert result["aligned"] and result["regions"] == []
    assert result["turned"] == pytest.approx(3, abs=0.1)


def test_vector_sheet_against_its_scan_ignores_lettering():
    vector = {"path": "samples/Fixture-A.pdf", "page": 0}
    same = visual(vector, {"path": "samples/Scan-A.png", "page": 0}, [])
    assert same["aligned"] and same["regions"] == []
    revised = visual(vector, {"path": "samples/Scan-B.png", "page": 0}, [])
    assert sorted(r["type"] for r in revised["regions"]) == [
        "Added",
        "Added",
        "Moved",
        "Removed",
    ]
