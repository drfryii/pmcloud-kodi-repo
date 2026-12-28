#!/usr/bin/env python3
"""Package Kodi add-ons and generate zips/addons.xml + zips/addons.xml.md5.

Usage:
    python3 scripts/build_repo.py
"""

import hashlib
import os
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
ZIPS_DIR = REPO_ROOT / "zips"
ADDON_DIRS = ["plugin.video.pmcloud", "repository.pmcloud"]

EXCLUDED_NAMES = {".DS_Store", "Thumbs.db", ".git", "__pycache__"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm"}


def _should_skip(path: Path) -> bool:
    if any(part in EXCLUDED_NAMES for part in path.parts):
        return True
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


def _parse_addon_xml(addon_xml_path: Path) -> Tuple[str, str, str]:
    """Return (addon_id, version, raw_xml_without_decl)."""
    raw_text = addon_xml_path.read_text(encoding="utf-8")
    root = ET.fromstring(raw_text)
    addon_id = root.attrib.get("id", "").strip()
    version = root.attrib.get("version", "").strip()
    if not addon_id or not version:
        raise ValueError(f"Missing id or version attribute in {addon_xml_path}")

    lines = raw_text.splitlines()
    if lines and lines[0].lstrip().startswith("<?xml"):
        body = "\n".join(lines[1:]).strip()
    else:
        body = raw_text.strip()
    return addon_id, version, body


def _copy_assets(addon_dir: Path, target_dir: Path) -> None:
    """Copy addon.xml and referenced icon/fanart files into zips/<addon_id>/."""
    shutil.copy2(addon_dir / "addon.xml", target_dir / "addon.xml")
    for asset_name in ("icon.png", "fanart.jpg", "fanart.png"):
        src = addon_dir / asset_name
        if src.is_file():
            shutil.copy2(src, target_dir / asset_name)


def _zip_addon(addon_dir: Path, addon_id: str, version: str, out_zip: Path) -> None:
    """Create a clean Kodi-installable zip with <addon_id>/ at the archive root."""
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(addon_dir.rglob("*")):
            if file_path.is_dir() or _should_skip(file_path.relative_to(addon_dir)):
                continue
            arcname = Path(addon_id) / file_path.relative_to(addon_dir)
            zf.write(file_path, arcname.as_posix())


def _write_index(target_dir: Path, zip_name: str) -> None:
    """Write a listing page so Kodi's file manager can find the zip (GitHub Pages has none)."""
    (target_dir / "index.html").write_text(
        "<!DOCTYPE html>\n"
        "<html>\n"
        f"<head><title>Index of {target_dir.name}</title></head>\n"
        "<body>\n"
        f"<h1>Index of {target_dir.name}</h1>\n"
        f'<a href="{zip_name}">{zip_name}</a>\n'
        "</body>\n"
        "</html>\n",
        encoding="utf-8",
    )


def build() -> None:
    if ZIPS_DIR.exists():
        shutil.rmtree(ZIPS_DIR)
    ZIPS_DIR.mkdir(parents=True, exist_ok=True)

    addons_xml_bodies: List[str] = []

    for folder_name in ADDON_DIRS:
        addon_dir = REPO_ROOT / folder_name
        addon_xml = addon_dir / "addon.xml"
        if not addon_xml.is_file():
            raise FileNotFoundError(f"Expected addon.xml not found: {addon_xml}")

        addon_id, version, body = _parse_addon_xml(addon_xml)
        target_dir = ZIPS_DIR / addon_id
        target_dir.mkdir(parents=True, exist_ok=True)

        zip_path = target_dir / f"{addon_id}-{version}.zip"
        _zip_addon(addon_dir, addon_id, version, zip_path)
        _copy_assets(addon_dir, target_dir)
        _write_index(target_dir, zip_path.name)
        addons_xml_bodies.append(body)
        print(f"Built {zip_path.relative_to(REPO_ROOT)} ({zip_path.stat().st_size} bytes)")

    addons_xml_content = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        "<addons>\n"
        + "\n\n".join(addons_xml_bodies)
        + "\n</addons>\n"
    )
    addons_xml_path = ZIPS_DIR / "addons.xml"
    addons_xml_path.write_text(addons_xml_content, encoding="utf-8")

    md5_hex = hashlib.md5(addons_xml_content.encode("utf-8")).hexdigest()
    md5_path = ZIPS_DIR / "addons.xml.md5"
    md5_path.write_text(md5_hex, encoding="utf-8")

    # Validate generated XML is well-formed
    ET.fromstring(addons_xml_content)
    print(f"Generated {addons_xml_path.relative_to(REPO_ROOT)}")
    print(f"Generated {md5_path.relative_to(REPO_ROOT)} ({md5_hex})")


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
