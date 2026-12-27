"""Export this project’s architecture, file inventory, and text-based source files."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path


SKIPPED_DIRECTORIES = {
    ".git",
    ".next",
    ".pytest_cache",
    ".mypy_cache",
    ".cache",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "venv",
    ".venv",
}

BINARY_EXTENSIONS = {
    ".7z",
    ".avi",
    ".bmp",
    ".dll",
    ".exe",
    ".gif",
    ".ico",
    ".jpeg",
    ".jpg",
    ".mov",
    ".mp3",
    ".mp4",
    ".otf",
    ".pdf",
    ".png",
    ".pyd",
    ".pyc",
    ".p12",
    ".pfx",
    ".so",
    ".svgz",
    ".ttf",
    ".wasm",
    ".webm",
    ".webp",
    ".woff",
    ".woff2",
    ".zip",
}


def is_sensitive_path(path: Path) -> bool:
    name = path.name.lower()
    return (
        name.startswith(".env")
        or name == ".npmrc"
        or any(term in name for term in ("secret", "credential", "id_rsa", "id_ed25519"))
        or path.suffix.lower() in {".key", ".pem", ".p12", ".pfx", ".keystore"}
    )


def read_text_file(path: Path) -> str | None:
    if path.suffix.lower() in BINARY_EXTENSIONS or is_sensitive_path(path):
        return None

    try:
        with path.open("rb") as source:
            sample = source.read(8192)
        if b"\0" in sample:
            return None
        sample.decode("utf-8")
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def collect_files(root: Path, output_path: Path) -> list[tuple[Path, str | None]]:
    records: list[tuple[Path, str | None]] = []
    output_resolved = output_path.resolve()

    for current, directory_names, file_names in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_directories = []

        for name in sorted(directory_names):
            directory = current_path / name
            if directory.is_symlink():
                records.append((directory, None))
            elif name not in SKIPPED_DIRECTORIES:
                kept_directories.append(name)
        directory_names[:] = kept_directories

        for name in sorted(file_names):
            path = current_path / name
            if path.resolve() == output_resolved:
                continue
            text = None if path.is_symlink() else read_text_file(path)
            records.append((path, text))

    return sorted(records, key=lambda record: record[0].relative_to(root).as_posix().lower())


def package_summary(root: Path) -> list[str]:
    manifest = root / "package.json"
    if not manifest.is_file():
        return ["No package.json found."]

    package = json.loads(manifest.read_text(encoding="utf-8"))
    lines = [
        f"Name: {package.get('name', '(not specified)')}",
        f"Version: {package.get('version', '(not specified)')}",
        f"Description: {package.get('description', '(not specified)')}",
        f"Module type: {package.get('type', '(not specified)')}",
    ]

    for section in ("dependencies", "devDependencies"):
        dependencies = package.get(section, {})
        lines.append(f"{section}:")
        if dependencies:
            lines.extend(f"  - {name}: {version}" for name, version in sorted(dependencies.items()))
        else:
            lines.append("  (none)")

    scripts = package.get("scripts", {})
    lines.append("Scripts:")
    if scripts:
        lines.extend(f"  - {name}: {command}" for name, command in sorted(scripts.items()))
    else:
        lines.append("  (none)")
    return lines


def architecture_summary(root: Path) -> list[str]:
    lines = []
    if (root / "index.html").is_file() and (root / "src" / "main.jsx").is_file():
        lines.append("index.html loads src/main.jsx, which mounts the React application into #root.")
    if (root / "src" / "App.jsx").is_file():
        lines.append("src/App.jsx composes the portfolio sections and shared navigation components.")
    if (root / "src" / "index.css").is_file():
        lines.append("src/index.css contains the global application styles.")
    if (root / "vite.config.js").is_file():
        lines.append("vite.config.js configures the Vite build and development server.")
    if (root / "PROJECT_OVERVIEW.md").is_file():
        lines.append("PROJECT_OVERVIEW.md is included below with the detailed architecture documentation.")
    return lines or ["No common application entry-point files were detected."]


def build_report(root: Path, output_path: Path) -> str:
    records = collect_files(root, output_path)
    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    text_file_count = sum(text is not None for _, text in records)
    binary_or_skipped_count = len(records) - text_file_count
    lines = [
        "PROJECT SYSTEM EXPORT",
        f"Project root: {root}",
        f"Generated: {generated_at}",
        "",
        "PROJECT / FRAMEWORK SUMMARY",
        *package_summary(root),
        "",
        "APPLICATION ARCHITECTURE",
        *architecture_summary(root),
        "",
        "EXPORT SCOPE",
        f"Files inventoried: {len(records)}",
        f"Readable UTF-8 files included below: {text_file_count}",
        f"Binary, sensitive, symlink, or non-UTF-8 file contents omitted: {binary_or_skipped_count}",
        "Excluded directories: " + ", ".join(sorted(SKIPPED_DIRECTORIES)),
        "Binary files are still listed in the inventory with size and modification time.",
        "Environment/credential-like files are listed but their contents are not included.",
        "Review the export before sharing; secrets embedded in ordinary source files may still appear.",
        "",
        "FILE INVENTORY",
    ]

    for path, _ in records:
        relative = path.relative_to(root).as_posix()
        try:
            stat = path.lstat()
            kind = "symlink" if path.is_symlink() else "file"
            modified = datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds")
            lines.append(f"{kind}\t{stat.st_size} bytes\t{modified}\t{relative}")
        except OSError as error:
            lines.append(f"unavailable\t-\t-\t{relative} ({error})")

    lines.extend(["", "TEXT FILE CONTENTS"])
    for path, text in records:
        if text is None:
            continue
        relative = path.relative_to(root).as_posix()
        lines.extend(
            [
                "",
                f"===== BEGIN FILE: {relative} =====",
                text.rstrip("\n"),
                f"===== END FILE: {relative} =====",
            ]
        )

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export project architecture details, file metadata, and readable source files."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="project directory to export (defaults to the directory containing export.py)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="destination text file (defaults to <project root>/system_export.txt)",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f"project root is not a directory: {root}")

    output_path = args.output if args.output is not None else root / "system_export.txt"
    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report = build_report(root, output_path)
    output_path.write_text(report, encoding="utf-8")
    print(f"Exported project report to: {output_path}")


if __name__ == "__main__":
    main()
