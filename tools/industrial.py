"""Reproduce published drawing field checks without redistributing source PDFs."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.extract import extract


def run():
    hits = total = 0
    for item in json.loads(Path("samples/industrial.json").read_text()):
        url = item["url"]
        p = Path(".work/industry") / url.split("/")[-1]
        p.parent.mkdir(exist_ok=True, parents=True)
        if not p.exists():
            subprocess.run(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "--max-time",
                    "60",
                    "-fsSL",
                    url,
                    "-o",
                    str(p),
                ],
                check=True,
            )
        if hashlib.sha256(p.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Source changed. Recheck labels for " + p.name)
        for page, labels in enumerate(item["pages"]):
            rows = extract(p, page)
            Path(".work/industry", f"{p.name}-{page}.json").write_text(
                json.dumps(rows, ensure_ascii=False)
            )
            unused = list(rows)
            failures = []
            count = 0
            for key, values in labels.items():
                for val in values if isinstance(values, list) else [values]:
                    count += 1
                    found = next(
                        (
                            r
                            for r in unused
                            if r["fields"].get(key, "").replace(" ", "")
                            == val.replace(" ", "")
                            and 0 <= r["box"][0] < r["box"][2] <= 1
                            and 0 <= r["box"][1] < r["box"][3] <= 1
                        ),
                        None,
                    )
                    if not found:
                        failures.append((key, val))
                    else:
                        unused.remove(found)
            hits += count - len(failures)
            total += count
            print(
                p.name,
                page + 1,
                count - len(failures),
                "/",
                count,
                "missed",
                failures,
                flush=True,
            )
    print("Selected field recall", hits, total)
    return hits, total


if __name__ == "__main__":
    run()
