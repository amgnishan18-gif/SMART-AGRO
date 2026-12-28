"""Google Gemini + Google Search grounded crop guidance fallback.

This module proposes candidate crop names only. The application's local,
transparent agronomic screening engine re-scores every candidate against the
farmer's measured/entered conditions. Search-grounded text is never labelled
as an official university recommendation.
"""
from __future__ import annotations
import json, os, re, time
from urllib.parse import urlparse
import requests

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"


def _is_official_host(host):
    host = (host or "").lower().split(":", 1)[0]
    return (host.endswith(".gov.in") or host.endswith(".ac.in") or
            host.endswith(".edu.in") or host in {"icar.gov.in", "www.icar.gov.in", "uasd.edu"})


def _safe_sources(metadata):
    found = []
    for chunk in (metadata or {}).get("groundingChunks", []) or []:
        web = chunk.get("web") or {}
        uri = str(web.get("uri") or "").strip()
        title = str(web.get("title") or "Agriculture source").strip()[:180]
        parsed = urlparse(uri)
        if parsed.scheme == "https" and parsed.netloc and uri not in {x["url"] for x in found}:
            found.append({"title": title, "url": uri, "official_domain": _is_official_host(parsed.hostname)})
    return found[:8]


def _extract_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Gemini did not return the expected JSON object")
    return json.loads(text[start:end + 1])



def official_institutions_for_state(state: str) -> list[str]:
    """Return ICAR-listed agricultural institutions for a state (directory only)."""
    from pathlib import Path
    path = Path(__file__).resolve().parent / "data_templates" / "india_agricultural_university_directory.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    norm = lambda value: " ".join(str(value or "").casefold().replace("&", "and").split())
    target = norm(state)
    for name, institutions in (data.get("states") or {}).items():
        if norm(name) == target:
            return [str(x) for x in institutions if str(x).strip()]
    return []

def grounded_crop_candidates(context: dict, allowed_crops: list[str], timeout=45) -> dict:
    """Search official Indian agriculture sources first, then credible sources.

    Search-grounded candidate crops are accepted only when actual Google
    grounding source URLs are returned. The app later re-scores candidates.
    """
    state_name = str(context.get("state") or "").strip()
    institutions = official_institutions_for_state(state_name)
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        return {"status": "not_configured", "message": "Google Gemini Search fallback is not configured. Add GEMINI_API_KEY in Render environment variables.", "candidates": [], "sources": [], "search_queries": [], "official_institutions_searched": institutions, "official_directory_url": "https://www.icar.org.in/en/list-agricultural-universities"}
    allowed = list(dict.fromkeys(str(x) for x in allowed_crops if str(x).strip()))
    if not allowed:
        return {"status": "no_candidates", "message": "No crops are available in the selected category.", "candidates": [], "sources": [], "search_queries": []}
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    url = f"{API_ROOT}/{model}:generateContent"
    institution_text = json.dumps(institutions, ensure_ascii=False)
    base = f"""You are an agricultural research assistant for Indian farmers. Use Google Search grounding.
STATE AGRICULTURAL UNIVERSITIES LISTED BY ICAR FOR THIS STATE (search these first; directory is not itself a crop recommendation):
{institution_text}
ICAR UNIVERSITY DIRECTORY: https://www.icar.org.in/en/list-agricultural-universities
FARM CONTEXT (do not assume missing values):
{json.dumps(context, ensure_ascii=False)}
ALLOWED CROP NAMES (choose only exact names from this list):
{json.dumps(allowed, ensure_ascii=False)}
Return a JSON object in your text with keys candidate_crops (array of objects with name, reason, evidence_level), summary, limitations. Candidate names must match the allowed list exactly. Do not invent a university recommendation, soil measurement, rainfall normal, yield, variety, or source. Do not give pesticide/fertilizer doses. If local evidence is weak, return an empty candidate_crops array. Prefer 3-8 candidates only when supported."""

    def run_search(prompt):
        request_body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "tools": [{"googleSearch": {}}],
            "generationConfig": {"temperature": 0.15},
        }
        response = None
        # Retry only transient transport/server/quota errors. Invalid keys,
        # unsupported models and malformed requests should fail immediately.
        for attempt in range(3):
            try:
                response = requests.post(url, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"}, json=request_body, timeout=timeout)
                if response.status_code not in {429, 500, 502, 503, 504}:
                    break
                if attempt < 2:
                    time.sleep(1.25 * (attempt + 1))
            except (requests.Timeout, requests.ConnectionError):
                if attempt >= 2:
                    raise
                time.sleep(1.25 * (attempt + 1))
        response.raise_for_status()
        payload = response.json()
        candidate = (payload.get("candidates") or [{}])[0]
        parts = ((candidate.get("content") or {}).get("parts") or [])
        text = "\n".join(p.get("text", "") for p in parts if p.get("text"))
        parsed = _extract_json(text)
        metadata = candidate.get("groundingMetadata") or {}
        sources = _safe_sources(metadata)
        allowed_lookup = {x.casefold(): x for x in allowed}
        accepted = []
        for item in parsed.get("candidate_crops", []) if isinstance(parsed.get("candidate_crops"), list) else []:
            if not isinstance(item, dict):
                continue
            name = allowed_lookup.get(str(item.get("name", "")).strip().casefold())
            if name and name not in {x["name"] for x in accepted}:
                accepted.append({"name": name, "reason": str(item.get("reason", ""))[:500], "evidence_level": str(item.get("evidence_level", "uncertain"))[:40]})
        queries = [str(x)[:300] for x in (metadata.get("webSearchQueries") or [])[:6]]
        return parsed, accepted, sources, queries

    try:
        official_prompt = base + "\nFIRST-PASS REQUIREMENT: Search ONLY direct, relevant official Indian sources: the state universities listed above, ICAR, the relevant KVK network, or a state agriculture department on official .gov.in/.ac.in/.edu.in domains. Include the institution names and the district/taluk/season in Google Search queries. Search official university domains and official package-of-practice, crop production guide, district contingency plan or seasonal advisory PDFs. Look for an actual crop recommendation/package of practices matching the district/taluk, season and farm conditions, not just a variety release, seed list or research trial. If no direct matching official recommendation is found, return an empty candidate_crops array and state that clearly. Do not use commercial blogs or general news in this first pass."
        parsed, accepted, sources, queries = run_search(official_prompt)
        official_sources = [x for x in sources if x.get("official_domain")]
        if accepted and official_sources:
            return {"status": "official_source_found", "message": str(parsed.get("summary", "Google Search found relevant official agricultural source material."))[:1200],
                    "limitations": [str(x)[:300] for x in (parsed.get("limitations") or [])[:6]], "candidates": accepted[:8],
                    "sources": sources, "search_queries": queries,
                    "source_type": "Gemini summary grounded in official-domain search results; not manually verified",
                    "official_institutions_searched": institutions,
                    "official_directory_url": "https://www.icar.org.in/en/list-agricultural-universities"}

        # No matching official recommendation was found. Only now broaden to
        # credible Indian agricultural research and extension sources.
        fallback_prompt = base + "\nSECOND-PASS REQUIREMENT: The official-source search did not return a usable matching recommendation. Search credible Indian agricultural research and extension material (ICAR publications, agricultural universities, KVK extension material, government research publications and peer-reviewed Indian agronomy sources). Clearly distinguish published research from field-tested local recommendations. Do not cite commercial product pages, generic blogs or social posts as agronomic authority. If evidence still does not support a crop for this context, return an empty candidate_crops array."
        parsed, accepted, sources, queries = run_search(fallback_prompt)
        if not sources:
            accepted = []
        return {"status": "secondary_source_found" if accepted else ("no_grounded_sources" if not sources else "no_supported_candidates"),
                "message": str(parsed.get("summary", "Google Search research completed."))[:1200],
                "limitations": [str(x)[:300] for x in (parsed.get("limitations") or [])[:6]],
                "candidates": accepted[:8], "sources": sources, "search_queries": queries,
                "source_type": "Gemini with Google Search grounding; secondary research, not official endorsement",
                "official_institutions_searched": institutions,
                "official_directory_url": "https://www.icar.org.in/en/list-agricultural-universities"}
    except requests.HTTPError as exc:
        response = getattr(exc, "response", None)
        code = getattr(response, "status_code", None)
        # Google returns a structured error object. Show a short actionable
        # diagnostic, never the request headers or API key.
        try:
            err = (response.json() or {}).get("error", {}) if response is not None else {}
            detail = str(err.get("message") or "").strip()
            api_status = str(err.get("status") or "").strip()
        except (ValueError, AttributeError):
            detail, api_status = "", ""
        detail = re.sub(r"[\r\n\t]+", " ", detail)[:260]
        if code == 400:
            hint = "Check the selected Gemini model, request format and Google Search grounding support."
        elif code in (401, 403):
            hint = "Check that GEMINI_API_KEY is valid and the Generative Language API is enabled for its Google Cloud project."
        elif code == 404:
            hint = "The configured Gemini model or API endpoint was not found; check GEMINI_MODEL."
        elif code == 429:
            hint = "Gemini quota or rate limit was reached; check project billing, quota and rate limits."
        elif code and code >= 500:
            hint = "Google's service returned a server error; retry later. Local farm-fit screening remains available."
        else:
            hint = "Check the Gemini API configuration and server logs."
        message = f"Gemini Search request failed (HTTP {code or 'unknown'}{', ' + api_status if api_status else ''}). {hint}"
        if detail:
            message += f" Google detail: {detail}"
        return {"status": "http_error", "http_status": code, "message": message, "candidates": [], "sources": [], "search_queries": [], "official_institutions_searched": institutions}
    except requests.RequestException as exc:
        return {"status": "unavailable", "message": f"Gemini Search could not connect after automatic retries ({type(exc).__name__}). Check Render outbound network access and retry; local crop screening remains available.", "candidates": [], "sources": [], "search_queries": [], "official_institutions_searched": institutions}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return {"status": "invalid_response", "message": f"Google Gemini response could not be safely validated ({type(exc).__name__}). Existing local crop screening was retained.", "candidates": [], "sources": [], "search_queries": []}


def find_official_crop_recommendations(context: dict, allowed_crops: list[str]) -> dict:
    """Return a manually verified exact-location university/ICAR recommendation, if present.

    Entries are curated only after checking the original publication. An empty
    registry deliberately returns no match and allows the Gemini Search fallback.
    """
    from pathlib import Path
    data_path = Path(__file__).resolve().parent / "data_templates" / "india_official_crop_recommendations.json"
    try:
        data = json.loads(data_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "not_found", "candidates": [], "sources": [], "official_institutions_searched": official_institutions_for_state(context.get("state")), "official_directory_url": "https://www.icar.org.in/en/list-agricultural-universities"}
    norm = lambda value: " ".join(str(value or "").casefold().replace("-", " ").split())
    state, district = norm(context.get("state")), norm(context.get("district"))
    taluk, season = norm(context.get("taluk")), norm(context.get("season"))
    soil, category = norm(context.get("soil_type")), norm(context.get("crop_category"))
    allowed_map = {x.casefold(): x for x in allowed_crops}
    for record in data.get("recommendations", []) if isinstance(data.get("recommendations"), list) else []:
        if not isinstance(record, dict) or record.get("verified") is not True:
            continue
        if norm(record.get("state")) != state or norm(record.get("district")) != district:
            continue
        if norm(record.get("season")) not in (season, "all", "any"):
            continue
        if record.get("taluk") and norm(record.get("taluk")) != taluk:
            continue
        record_soils = [norm(x) for x in record.get("soil_types", [])]
        if record_soils and soil not in record_soils:
            continue
        if record.get("crop_category") and norm(record.get("crop_category")) != category:
            continue
        source_url = str(record.get("source_url") or "").strip()
        parsed = urlparse(source_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not (host.endswith(".gov.in") or host.endswith(".ac.in") or host.endswith(".edu.in") or host in {"icar.gov.in", "www.icar.gov.in", "uasd.edu"}):
            continue
        crops = []
        for crop in record.get("crops", []):
            name = allowed_map.get(str(crop).strip().casefold())
            if name and name not in crops:
                crops.append(name)
        if not crops:
            continue
        return {
            "status": "official_verified",
            "message": str(record.get("notes") or "Matching verified official crop recommendation found for this location and season.")[:1200],
            "candidates": [{"name": name, "reason": "Included in the verified official local recommendation record.", "evidence_level": "official"} for name in crops],
            "sources": [{"title": str(record.get("source_title") or "Official agricultural recommendation"), "url": source_url}],
            "search_queries": [],
            "source_type": "Manually verified official ICAR / State Agricultural University recommendation",
        }
    return {"status": "not_found", "candidates": [], "sources": [], "official_institutions_searched": official_institutions_for_state(context.get("state")), "official_directory_url": "https://www.icar.org.in/en/list-agricultural-universities"}
