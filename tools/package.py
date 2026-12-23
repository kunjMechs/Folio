"""Release explicit paths only. Never walk the user data directory."""

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

fixed = set(
    """folio.py tests/test_postgres.py web/dist/index.html tests/test_review.py README.md ARCHITECTURE.md TEST_RESULTS.md pyproject.toml uv.lock .gitignore
scripts/doctor scripts/setup scripts/start web/package-lock.json web/package.json web/index.html web/tsconfig.json web/playwright.config.ts
app/report.py app/schema.sql app/__init__.py app/api.py app/store.py app/worker.py app/compare.py app/extract.py app/vision.py app/drawing.py
samples/expected.json samples/manifest.json samples/Fixture-A.pdf samples/Fixture-B.pdf samples/Scan-A.png samples/Scan-B.png samples/Scan-A.jpg samples/Plate-A.step samples/Plate-B.step samples/Heldout.pdf samples/Mixed.pdf samples/Shifted.png
tools/package.py tools/heldout.py tools/cad.py tools/make_samples.py tools/public_sample.py tools/score.py tools/industrial.py tools/valve.py tools/live_vision.py samples/industrial.json tests/test_symbols.py web/tests/live.spec.ts docs/vision.png
web/src/Viewer.tsx web/src/App.tsx web/src/Model.tsx web/src/style.css web/tests/review.spec.ts
docs/comparison.png docs/mobile.png docs/model.png docs/example.html tools/example.py docs/review.png tests/test_import.py tests/test_package.py tests/test_preflight.py tests/test_extract.py tests/test_samples.py tests/test_compare.py tests/test_release.py tests/test_vision.py""".split()
)


def allowed(name):
    return name in fixed or bool(
        re.fullmatch(
            r"web/dist/assets/(?:(?:index|Model)-[a-zA-Z0-9_-]{8}\.(?:js|css)|inter-[a-z-]+-wght-normal-[a-zA-Z0-9_-]{8}\.woff2)",
            name,
        )
    )


if __name__ == "__main__":
    subprocess.run(
        [shutil.which("npm") or "npm", "--prefix", "web", "run", "build"], check=True
    )
    subprocess.run([sys.executable, "tools/example.py"], check=True)
    assets = {f.as_posix() for f in Path("web/dist/assets").iterdir()}
    if not assets or not all(allowed(f) for f in assets):
        raise ValueError("Unexpected web build output. Review asset names.")
    path = Path("dist/Folio.zip")
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        for lib in (
            "react",
            "react-dom",
            "scheduler",
            "lucide-react",
            "three",
            "@fontsource-variable/inter",
        ):
            license_file = Path("web/node_modules") / lib / "LICENSE"
            z.write(license_file, "Folio/notices/" + lib.replace("/", "-") + ".txt")
        for name in sorted(fixed | assets):
            if (
                not Path(name).resolve().is_relative_to(Path.cwd())
                or Path(name).is_symlink()
            ):
                raise ValueError(name)
            z.write(name, "Folio/" + name)
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path)
