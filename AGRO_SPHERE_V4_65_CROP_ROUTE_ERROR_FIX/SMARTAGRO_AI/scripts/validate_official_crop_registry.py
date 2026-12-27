#!/usr/bin/env python3
"""Validate the manually curated official crop recommendation registry.

This validator never promotes Gemini output or a university directory entry to
an official recommendation. Each record must cite an allowed official domain,
identify exact location/season, contain a human reviewer and publication
evidence, and use crop names in the application's catalogue.
"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data_templates" / "india_official_crop_recommendations.json"
try:
    from crop_catalog import CROP_NAMES
except Exception:
    CROP_NAMES = []

ALLOWED_TLDS = (".gov.in", ".ac.in", ".edu.in")
ALLOWED_HOSTS = {"icar.gov.in", "www.icar.gov.in", "uasd.edu"}

def official_url(value: str) -> bool:
    try:
        p = urlparse(str(value or "").strip())
        host = (p.hostname or "").lower()
        return p.scheme == "https" and bool(host) and (host.endswith(ALLOWED_TLDS) or host in ALLOWED_HOSTS)
    except Exception:
        return False

def validate(data: dict) -> list[str]:
    errors=[]
    if not isinstance(data, dict) or not isinstance(data.get("recommendations"), list):
        return ["Registry must contain a recommendations array."]
    seen=set()
    required=("state","district","season","crops","source_title","source_url",
              "publication_date","verified_date","verified_by","evidence_excerpt","pages","verified")
    crop_lookup={x.casefold():x for x in CROP_NAMES}
    for i, rec in enumerate(data["recommendations"]):
        prefix=f"recommendations[{i}]"
        if not isinstance(rec,dict):
            errors.append(f"{prefix}: record must be an object."); continue
        for key in required:
            if key not in rec or rec[key] in (None,"",[]):
                errors.append(f"{prefix}: missing required field '{key}'.")
        if rec.get("verified") is not True:
            errors.append(f"{prefix}: verified must be true; unverified records cannot be published.")
        if not official_url(rec.get("source_url","")):
            errors.append(f"{prefix}: source_url must be HTTPS on an official .gov.in, .ac.in, .edu.in or allow-listed ICAR/UAS domain.")
        if not isinstance(rec.get("pages"),list) or not rec.get("pages") or any(not isinstance(x,int) or x<1 for x in rec.get("pages",[])):
            errors.append(f"{prefix}: pages must be a non-empty list of positive page numbers.")
        if not isinstance(rec.get("crops"),list) or not rec.get("crops"):
            errors.append(f"{prefix}: crops must be a non-empty list.")
        else:
            for crop in rec["crops"]:
                if str(crop).casefold() not in crop_lookup:
                    errors.append(f"{prefix}: crop '{crop}' is not in the application's crop catalogue.")
        if len(str(rec.get("evidence_excerpt","")).strip()) < 25:
            errors.append(f"{prefix}: evidence_excerpt must include a meaningful supporting excerpt (at least 25 characters).")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$",str(rec.get("publication_date",""))):
            errors.append(f"{prefix}: publication_date must use YYYY-MM-DD.")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$",str(rec.get("verified_date",""))):
            errors.append(f"{prefix}: verified_date must use YYYY-MM-DD.")
        if len(str(rec.get("verified_by","")).strip())<3:
            errors.append(f"{prefix}: verified_by must identify a human reviewer.")
        key=tuple(str(rec.get(k,"")).strip().casefold() for k in ("state","district","taluk","season","crop_category"))
        if key in seen: errors.append(f"{prefix}: duplicate location/season/category record.")
        seen.add(key)
    return errors

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--registry",default=str(REGISTRY))
    args=parser.parse_args()
    try: data=json.loads(Path(args.registry).read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Cannot read registry: {exc}",file=sys.stderr); return 2
    errors=validate(data)
    if errors:
        print("\n".join("ERROR: "+x for x in errors)); return 1
    print(f"OK: {len(data['recommendations'])} official recommendation record(s) passed validation.")
    return 0
if __name__=="__main__": raise SystemExit(main())
