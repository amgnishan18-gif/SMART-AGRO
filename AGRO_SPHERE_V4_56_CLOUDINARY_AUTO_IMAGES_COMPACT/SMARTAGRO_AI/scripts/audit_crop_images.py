#!/usr/bin/env python3
"""Audit exact-slug local crop image assets; does not download or guess images."""
import csv
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from crop_catalog import CROP_CATALOG

IMAGE_DIR = ROOT / "static" / "crop-images"
EXTS = (".webp", ".jpg", ".jpeg", ".png")
rows = []
for crop in CROP_CATALOG:
    slug = crop["slug"]
    candidates = [IMAGE_DIR / (slug + ext) for ext in EXTS]
    existing = [p for p in candidates if p.is_file() and p.stat().st_size]
    status = "missing"
    filename = ""
    sha = ""
    if len(existing) == 1:
        status = "asset_present_needs_visual_and_license_review"
        filename = existing[0].name
        sha = hashlib.sha256(existing[0].read_bytes()).hexdigest()
    elif len(existing) > 1:
        status = "duplicate_extensions_review_required"
        filename = ";".join(p.name for p in existing)
    rows.append({"crop": crop["name"], "slug": slug, "status": status,
                 "filename": filename, "sha256": sha,
                 "source_url": "", "license_or_attribution": ""})

out = ROOT / "CROP_IMAGE_AUDIT.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

ready = sum(r["status"] == "asset_present_needs_visual_and_license_review" for r in rows)
missing = sum(r["status"] == "missing" for r in rows)
duplicates = sum(r["status"] == "duplicate_extensions_review_required" for r in rows)
print(f"Crop entries: {len(rows)} | assets present: {ready} | missing: {missing} | duplicates: {duplicates}")
print(f"Audit: {out}")
if duplicates:
    raise SystemExit(2)
