"""Release explicit paths only. Never walk the user data directory."""

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

fixed = {
    ".gitignore",
    "ARCHITECTURE.md",
    "README.md",
    "TEST_RESULTS.md",
    "app/__init__.py",
    "app/api.py",
    "app/cad.py",
    "app/compare.py",
    "app/drawing.py",
    "app/extract.py",
    "app/gdt.py",
    "app/ocr.py",
    "app/parser.py",
    "app/raster.py",
    "app/report.py",
    "app/schema.sql",
    "app/store.py",
    "app/vision.py",
    "app/worker.py",
    "docs/comparison.png",
    "docs/example.html",
    "docs/mobile.png",
    "docs/model.png",
    "docs/review.png",
    "docs/vision.png",
    "folio.py",
    "pyproject.toml",
    "samples/Fixture-A.pdf",
    "samples/Fixture-B.pdf",
    "samples/Heldout.pdf",
    "samples/Mixed.pdf",
    "samples/Plate-A.step",
    "samples/Plate-B.step",
    "samples/Scan-A.jpg",
    "samples/Scan-A.png",
    "samples/Scan-B.png",
    "samples/Shifted.png",
    "samples/expected.json",
    "samples/gdt.json",
    "samples/industrial.json",
    "samples/labels.json",
    "samples/manifest.json",
    "samples/public/FloorPlanCAD-0000-0009-A.png",
    "samples/public/FloorPlanCAD-0000-0009-B.png",
    "samples/public/NOTICE.md",
    "samples/public/expected.json",
    "scripts/doctor",
    "scripts/setup",
    "scripts/start",
    "tests/conftest.py",
    "tests/test_alignment.py",
    "tests/test_assist.py",
    "tests/test_cad.py",
    "tests/test_checkpoint.py",
    "tests/test_formats.py",
    "tests/test_gdt.py",
    "tests/test_parser_callouts.py",
    "tests/test_parser_classify.py",
    "tests/test_parser_resolution.py",
    "tests/test_parser_tables.py",
    "tests/test_parser_titles.py",
    "tests/test_revision.py",
    "tests/test_compare.py",
    "tests/test_confirm.py",
    "tests/test_extract.py",
    "tests/test_import.py",
    "tests/test_login.py",
    "tests/test_package.py",
    "tests/test_parser_adversarial.py",
    "tests/test_parser_round3.py",
    "tests/test_postgres.py",
    "tests/test_preflight.py",
    "tests/test_public.py",
    "tests/test_query.py",
    "tests/test_release.py",
    "tests/test_review.py",
    "tests/test_samples.py",
    "tests/test_scan_doubt.py",
    "tests/test_small_changes.py",
    "tests/test_symbols.py",
    "tests/test_vision.py",
    "tools/cad.py",
    "tools/abc_model.py",
    "tools/example.py",
    "tools/gdt.py",
    "tools/heldout.py",
    "tools/industrial.py",
    "tools/live_vision.py",
    "tools/make_samples.py",
    "tools/package.py",
    "tools/public_sample.py",
    "tools/score.py",
    "tools/valve.py",
    "uv.lock",
    "web/dist/index.html",
    "web/index.html",
    "web/package-lock.json",
    "web/package.json",
    "web/playwright.config.ts",
    "web/src/App.tsx",
    "web/src/Dialog.tsx",
    "web/src/Grids.tsx",
    "web/src/Properties.tsx",
    "web/src/lib.tsx",
    "web/src/Login.tsx",
    "web/src/Menu.tsx",
    "web/src/Model.tsx",
    "web/src/Viewer.tsx",
    "web/src/style.css",
    "web/tests/live.spec.ts",
    "web/tests/login.spec.ts",
    "web/tests/review.spec.ts",
    "web/tests/touch.spec.ts",
    "web/tsconfig.json",
}


def allowed(name):
    return name in fixed or bool(
        re.fullmatch(
            r"web/dist/assets/(?:(?:index|Model)-[a-zA-Z0-9_-]{8}\.(?:js|css)|ibm-plex-(?:mono|sans-condensed)-latin-[456]00-normal-[a-zA-Z0-9_-]{8}\.woff2?)",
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
            "three",
            "@fontsource/ibm-plex-sans-condensed",
            "@fontsource/ibm-plex-mono",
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
