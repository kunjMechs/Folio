"""One live, synthetic-only Gemini integration check. No customer data."""

from pathlib import Path
import sys, tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app import store, worker, vision, api
import httpx


def main():
    key, model = vision.configuration()
    if not key:
        # Verify connectivity without submitting a drawing.
        try:
            r = httpx.get(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite",
                timeout=10,
            )
            print("Public API reachability probe returned HTTP", r.status_code)
        except httpx.HTTPError:
            print("Connection unavailable")
        print("BLOCKED: GEMINI_API_KEY required. No image sent.")
        return 2
    with tempfile.TemporaryDirectory() as folder:
        store.ROOT = Path(folder)
        store.init()
        c = TestClient(api.app)
        data = Path("samples/Scan-B.png").read_bytes()
        c.post(
            "/api/projects/Probe/revisions", files={"files": ("Scan-B.png", data)}
        ).raise_for_status()
        worker.step()
        rows = c.get("/api/projects/Probe").json()["sheets"][0]["records"]
        row = next(
            r
            for r in rows
            if r["kind"] == "callout"
            and r["box"][0] < 0.38 < r["box"][2]
            and r["box"][1] < 0.284 < r["box"][3]
        )
        result = c.post("/api/vision/" + str(row["id"]))
        if result.status_code != 200:
            print("FAILED", result.status_code, result.json()["detail"])
            return 1
        match = result.json()["text"].replace(" ", "").replace("⌀", "Ø") == "Ø12±0.05"
        print(model, "response received. Exact normalized tolerance:", match)
        return 0 if match else 1


if __name__ == "__main__":
    sys.exit(main())
