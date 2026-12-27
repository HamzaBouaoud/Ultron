"""Packs the project for the teacher as Ultron_submission.zip, without keys or downloads.

The brief allows a README of one or two pages, so SUBMISSION.md becomes README.md in the
package. The long README.md is only for GitHub.

Run: .venv\\Scripts\\python.exe make_submission.py
It stops if a key from .env is found in any file.
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "Ultron_submission.zip"
FOLDERS = {"docs", ".venv", ".git", "tools", "models", "storage", "handoff_notes", "node_modules", "target", "gen", "__pycache__"}
NEEDED = ["SUBMISSION.md", "requirements.txt", ".env.example", "03_n8n_workflow/workflow.json", "07_rust_app/package.json"]
KEY_SHAPES = re.compile(rb"gsk_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{30,}|sk-[A-Za-z0-9_-]{30,}")


def secrets():
    """The values in .env that look like keys, so that none of them can slip into the package."""
    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    pairs = [line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#")]
    return [value.strip().strip("\"'").encode() for name, value in pairs
            if re.search("KEY|TOKEN|SID|SECRET|PHONE|NUMBER|CONTACT", name) and len(value.strip()) >= 6]


def wanted(path):
    parts = path.relative_to(ROOT).parts
    return not FOLDERS.intersection(parts[:-1]) and path not in (OUT, ROOT / "README.md") and (path.name == ".env.example" or not path.name.startswith(".env"))


def main():
    files = []
    for folder, names, found in ROOT.walk():
        names[:] = [name for name in names if name not in FOLDERS]
        files += [folder / name for name in found if wanted(folder / name)]
    missing = [name for name in NEEDED if ROOT / name not in files]
    keys = secrets()
    leaks = []
    for path in files:
        data = path.read_bytes()
        if KEY_SHAPES.search(data) or any(key in data for key in keys):
            leaks.append(str(path.relative_to(ROOT)))
    if missing or leaks:
        sys.exit(f"Nothing was packed. Missing: {missing or 'nothing'}. Contains a key: {leaks or 'nothing'}.")
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as package:
        for path in sorted(files):
            name = "README.md" if path == ROOT / "SUBMISSION.md" else path.relative_to(ROOT)
            package.write(path, Path("Ultron") / name)
    print(f"{OUT.name}: {len(files)} files, {OUT.stat().st_size / 1e6:.1f} MB. No keys found.")


if __name__ == "__main__":
    main()
