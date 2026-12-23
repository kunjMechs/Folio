import json
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.extract import extract


def evaluate(path, page, want):
    start = time.monotonic()
    rows = extract(Path("samples") / path, page)
    values = {}
    for r in rows:
        fields = r["fields"]
        if r["kind"] == "bom":
            values["qty" + fields["item"]] = fields["qty"]
        if r["kind"] == "title":
            values.update(fields)
        if r["kind"] == "callout" and any(c in fields["text"] for c in "Ø±+"):
            values["tolerance"] = fields["text"]
    errors = {k: (v, values.get(k)) for k, v in want.items() if values.get(k) != v}
    print(
        path,
        len(want) - len(errors),
        "/",
        len(want),
        round(time.monotonic() - start, 2),
        "s",
        errors,
    )
    return errors


if __name__ == "__main__":
    truth = json.loads(Path("samples/expected.json").read_text())
    failures = []
    for rev, exp in truth.items():
        want = {k: v for k, v in exp.items() if k not in ["qty", "sheet"]} | dict(
            qty2=exp["qty"], revision=rev, scale="NTS", units="mm"
        )
        failures.append(evaluate("Fixture-" + rev + ".pdf", exp["sheet"] - 1, want))
        failures.append(evaluate("Scan-" + rev + ".png", 0, want))
    failures.append(
        evaluate("Scan-A.jpg", 0, dict(qty2="4", part="FP-120", tolerance="Ø12 ±0.10"))
    )
    failures.append(evaluate("Mixed.pdf", 0, dict(part="M-4", qty2="4")))
    failures.append(
        evaluate(
            "Heldout.pdf",
            0,
            dict(
                part="SP-07", revision="C", units="mm", tolerance="Ø24 ±0.2", qty1="12"
            ),
        )
    )
    print(
        "Peak RSS in platform units", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    )
    if any(failures):
        sys.exit(1)
