#!/usr/bin/env python3
"""Refresh official Karnataka agriculture source snapshots safely.

There is no unified public KVK/UAS API. This job downloads only allow-listed
official publications, hashes them, extracts text, and queues changed documents
for review. It deliberately does NOT turn arbitrary new text into seed advice.
"""
from __future__ import annotations
import hashlib, json, os, re, sys
from html.parser import HTMLParser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data_templates" / "karnataka_official_agri_data.json"
SNAPSHOTS = ROOT / "data_templates" / "official_source_snapshots"
MANIFEST = ROOT / "data_templates" / "official_source_sync.json"
SOURCES = {
    "icar_kvk_directory_2026": "https://www.icar.gov.in/sites/default/files/Circulars/ICAR-Telephone-Directory-2026-1.pdf",
    "uas_bengaluru_released_varieties": "https://www.uasbangalore.edu.in/wp-content/uploads/2026/08/List-of-Crop-Varieties-10-years-E.pdf",
}
HTML_SOURCES = {
    "uas_dharwad_seed_farms": "https://uasd.edu/en/seed-farms/",
    "uas_raichur_registered_varieties": "https://uasraichur.karnataka.gov.in/365/ipr-cell-and-abi-unit/kn",
}
ALLOWED = {"www.icar.gov.in", "icar.gov.in", "www.uasbangalore.edu.in", "uasbangalore.edu.in"}
MAX_BYTES = 30 * 1024 * 1024


def fetch_pdf(url: str) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED:
        raise ValueError(f"Blocked non-official source: {url}")
    response = requests.get(url, timeout=(10, 45), headers={"User-Agent": "SmartAgroOfficialSourceRefresh/1.0"}, stream=True)
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "").lower()
    if "pdf" not in content_type and not url.lower().endswith(".pdf"):
        raise ValueError(f"Expected PDF from official source, got {content_type}")
    chunks, total = [], 0
    for chunk in response.iter_content(64 * 1024):
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_BYTES:
            raise ValueError("Official PDF exceeds safety size limit")
        chunks.append(chunk)
    body = b"".join(chunks)
    if not body.startswith(b"%PDF"):
        raise ValueError("Downloaded file is not a valid PDF")
    return body


def pdf_text(body: bytes) -> str:
    try:
        from pypdf import PdfReader
        import io
        reader = PdfReader(io.BytesIO(body), strict=False)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        raise RuntimeError(f"Could not extract PDF text: {exc}") from exc


class _VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"): self.skip += 1
    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip: self.skip -= 1
        if tag in ("p", "li", "tr", "h1", "h2", "h3", "h4", "br"): self.parts.append("\n")
    def handle_data(self, data):
        if not self.skip and data.strip(): self.parts.append(data.strip())


def fetch_official_html(url: str) -> tuple[bytes, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED:
        raise ValueError(f"Blocked non-official source: {url}")
    response = requests.get(url, timeout=(10, 35), headers={"User-Agent": "SmartAgroOfficialSourceRefresh/1.0"})
    response.raise_for_status()
    body = response.content
    if len(body) > MAX_BYTES or b"<html" not in body[:2000].lower():
        raise ValueError("Official page response failed HTML/size validation")
    parser = _VisibleText(); parser.feed(body.decode(response.encoding or "utf-8", errors="replace"))
    text = "\n".join(parser.parts)
    if len(text) < 300: raise ValueError("Official page text is unexpectedly short")
    return body, text


def main() -> int:
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"sources": {}}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    pending = []
    for key, url in SOURCES.items():
        try:
            body = fetch_pdf(url)
            digest = hashlib.sha256(body).hexdigest()
            old = manifest.get("sources", {}).get(key, {}).get("sha256")
            snapshot = SNAPSHOTS / f"{key}.pdf"
            snapshot.write_bytes(body)
            text = pdf_text(body)
            if len(text.strip()) < 500:
                raise ValueError("Extracted official PDF text is unexpectedly short")
            entry = {"url": url, "sha256": digest, "checked_at": now, "bytes": len(body), "extracted_characters": len(text)}
            manifest.setdefault("sources", {})[key] = entry
            manifest["sources"][key].pop("last_error", None)
            if old and old != digest:
                review_path = SNAPSHOTS / f"{key}_changed_{now[:10]}.txt"
                review_path.write_text(text, encoding="utf-8")
                pending.append({"source": key, "url": url, "changed_at": now, "sha256": digest, "review_text": str(review_path.relative_to(ROOT)), "note": "Source changed. Human/agronomist validation required before changing seed or crop recommendations."})
            elif not old:
                # Initial baseline: archive checksum; no noisy review ticket.
                pass
        except Exception as exc:
            print(f"WARN {key}: {exc}", file=sys.stderr)
            manifest.setdefault("sources", {}).setdefault(key, {})["last_error"] = str(exc)
    for key, url in HTML_SOURCES.items():
        try:
            body, text = fetch_official_html(url)
            digest = hashlib.sha256(body).hexdigest()
            old = manifest.get("sources", {}).get(key, {}).get("sha256")
            snapshot = SNAPSHOTS / f"{key}.html"
            snapshot.write_bytes(body)
            entry = {"url": url, "sha256": digest, "checked_at": now, "bytes": len(body), "extracted_characters": len(text)}
            manifest.setdefault("sources", {})[key] = entry
            manifest["sources"][key].pop("last_error", None)
            if old and old != digest:
                review_path = SNAPSHOTS / f"{key}_changed_{now[:10]}.txt"
                review_path.write_text(text, encoding="utf-8")
                pending.append({"source": key, "url": url, "changed_at": now, "sha256": digest, "review_text": str(review_path.relative_to(ROOT)), "note": "Official page changed. Validate entries and context before updating agronomic recommendations."})
        except Exception as exc:
            print(f"WARN {key}: {exc}", file=sys.stderr)
            manifest.setdefault("sources", {}).setdefault(key, {})["last_error"] = str(exc)
    manifest["last_run_at"] = now
    previous_pending = manifest.get("pending_review", [])
    seen_reviews = {(x.get("source"), x.get("sha256")) for x in previous_pending}
    manifest["pending_review"] = previous_pending + [x for x in pending if (x.get("source"), x.get("sha256")) not in seen_reviews]
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # The bundled directory data has a known provenance; refresh its timestamp
    # only if every configured official source was successfully fetched and text-extracted.
    if all(k in manifest.get("sources", {}) and "last_error" not in manifest["sources"][k] for k in list(SOURCES) + list(HTML_SOURCES)):

        data["last_checked"] = now[:10]
        data["source_sync_status"] = "official publications fetched successfully; changes are queued for validation before altering recommendations"
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"last_run_at": now, "sources": manifest.get("sources", {}), "pending_review": pending}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
