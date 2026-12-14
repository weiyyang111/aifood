"""Build and audit a clean, strict-allowlist ZIP package for WeChat CloudRun deployment."""

from __future__ import annotations

from pathlib import Path
import sys
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ZIP = REPO_ROOT / "dist" / "aifood-cloudrun-deploy.zip"

SKIP_PARTS = {"__pycache__", ".pytest_cache", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".pyo"}

REQUIRED_ENTRIES = (
    "Dockerfile",
    "Dockerfile.cloudrun",
    "backend/pyproject.toml",
    "backend/README.md",
    "backend/app/main.py",
    "seed_data/ingredients_seed.json",
    "seed_data/recipes_seed.json",
    "seed_data/pairings_seed.json",
    "seed_data/science_articles_seed.json",
    "seed_data/seasoning_formulas_seed.json",
    "seed_data/substitutions_seed.json",
    "knowledge-base/04_structured/cn_supplement_28_ingredients.jsonl",
)

FORBIDDEN_SUBSTRINGS = (
    ".env",
    ".db",
    ".sqlite",
    "secret",
    "营业执照",
    ".pdf",
    "__pycache__",
    ".pyc",
    ".git",
    ".key",
    ".pem",
    "miniprogram/",
)


def _should_skip(path: Path) -> bool:
    if any(part in SKIP_PARTS for part in path.parts):
        return True
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    return False


def build_cloudrun_zip(repo_root: Path = REPO_ROOT, output_zip: Path = OUTPUT_ZIP) -> tuple[int, int, int]:
    """Package allowlisted CloudRun build inputs into output_zip and return stats."""
    dockerfile_src = repo_root / "Dockerfile.cloudrun"
    pyproject_src = repo_root / "backend" / "pyproject.toml"
    readme_src = repo_root / "backend" / "README.md"
    backend_app_dir = repo_root / "backend" / "app"
    seed_dir = repo_root / "seed_data"
    cn_jsonl_src = repo_root / "knowledge-base" / "04_structured" / "cn_supplement_28_ingredients.jsonl"

    for required_src in (dockerfile_src, pyproject_src, readme_src, backend_app_dir, seed_dir, cn_jsonl_src):
        if not required_src.exists():
            raise FileNotFoundError(f"Missing required build input: {required_src}")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    dockerfile_lf = dockerfile_src.read_bytes().replace(b"\r\n", b"\n")

    entries: list[tuple[str, bytes | Path]] = [
        ("Dockerfile", dockerfile_lf),
        ("Dockerfile.cloudrun", dockerfile_lf),
        ("backend/pyproject.toml", pyproject_src),
        ("backend/README.md", readme_src),
        (
            "knowledge-base/04_structured/cn_supplement_28_ingredients.jsonl",
            cn_jsonl_src,
        ),
    ]

    for file_path in sorted(backend_app_dir.rglob("*")):
        if not file_path.is_file() or _should_skip(file_path):
            continue
        arcname = file_path.relative_to(repo_root).as_posix()
        entries.append((arcname, file_path))

    for json_path in sorted(seed_dir.glob("*.json")):
        if not json_path.is_file() or _should_skip(json_path):
            continue
        arcname = json_path.relative_to(repo_root).as_posix()
        entries.append((arcname, json_path))

    total_uncompressed = 0
    with zipfile.ZipFile(output_zip, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arcname, source in entries:
            if isinstance(source, bytes):
                zf.writestr(arcname, source)
                total_uncompressed += len(source)
            else:
                zf.write(source, arcname=arcname)
                total_uncompressed += source.stat().st_size

    return len(entries), total_uncompressed, output_zip.stat().st_size


def audit_zip(zip_path: Path) -> None:
    """Audit generated CloudRun ZIP for required build inputs and zero forbidden files."""
    if not zip_path.exists():
        raise AssertionError(f"ZIP file not created: {zip_path}")

    with zipfile.ZipFile(zip_path, mode="r") as zf:
        names = zf.namelist()
        name_set = set(names)

        missing = [req for req in REQUIRED_ENTRIES if req not in name_set]
        if missing:
            raise AssertionError(f"Missing required ZIP entries: {missing}")

        for name in names:
            lowered = name.lower()
            for bad in FORBIDDEN_SUBSTRINGS:
                if bad.lower() in lowered:
                    raise AssertionError(f"Forbidden entry detected ({bad}): {name}")

        dockerfile_bytes = zf.read("Dockerfile")
        if b"\r\n" in dockerfile_bytes:
            raise AssertionError("Dockerfile inside ZIP contains CRLF line endings")
        if b"COPY backend/README.md ./README.md" not in dockerfile_bytes:
            raise AssertionError("Dockerfile inside ZIP is missing COPY backend/README.md ./README.md")


def main() -> int:
    count, raw_bytes, zip_bytes = build_cloudrun_zip()
    audit_zip(OUTPUT_ZIP)
    print(f"Output: {OUTPUT_ZIP}")
    print(f"Files: {count}")
    print(f"Uncompressed: {raw_bytes / 1024:.2f} KB")
    print(f"Compressed ZIP: {zip_bytes / 1024:.2f} KB")
    print("[AUDIT PASS] Allowlist verified; zero secrets/DBs/PDFs included.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
