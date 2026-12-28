"""Bundle the Python backend for the in-browser (Pyodide) live demo.

Writes into frontend/public/py/ (gitignored):
  backend.zip    the backend `app` package (no tests, no data, no caches)
  wheels/*.whl   pure-Python dependencies that Pyodide doesn't ship
  manifest.json  the wheel file names, read by src/api/pyodide.worker.ts

Run from anywhere: python frontend/scripts/bundle_python.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP_DIR = ROOT / "backend" / "app"
OUT = ROOT / "frontend" / "public" / "py"

# Pure-Python packages the backend needs that are not in the Pyodide
# distribution (numpy, Pillow, pydantic, SQLAlchemy, FastAPI and friends are).
# Versions match backend/requirements.txt where pinned.
PURE_WHEELS = ["python-multipart==0.0.19", "pydantic-settings==2.7.0", "python-dotenv==1.0.1"]


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "wheels").mkdir(parents=True)

    with zipfile.ZipFile(OUT / "backend.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(APP_DIR.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            zf.write(path, path.relative_to(APP_DIR.parent).as_posix())

    subprocess.run(
        [sys.executable, "-m", "pip", "download", "--quiet", "--no-deps", "--only-binary=:all:",
         "--dest", str(OUT / "wheels"), *PURE_WHEELS],
        check=True,
    )
    wheels = sorted(p.name for p in (OUT / "wheels").glob("*.whl"))
    if len(wheels) != len(PURE_WHEELS):
        raise SystemExit(f"expected {len(PURE_WHEELS)} wheels, got {wheels}")
    (OUT / "manifest.json").write_text(json.dumps({"wheels": wheels}, indent=2) + "\n")
    print(f"bundled {APP_DIR} -> {OUT / 'backend.zip'}; wheels: {', '.join(wheels)}")


if __name__ == "__main__":
    main()
