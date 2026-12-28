"""
SmartAgro AI — Intelligent Crop Recommendation & Smart Farming Platform
Single-file Flask application. Run: python app.py

Core working modules: authentication, farms, soil records, rule-based crop
recommendations (clearly labelled), crop comparison, what-if simulator,
farm tasks, irrigation estimate, fertilizer advisory, crop planning,
climate/weather intelligence, community posts, Groq assistant,
optional live weather, PDF report, bilingual UI and PWA routes.

Optional ML models/data are never represented as operational unless present.
"""
import os, re, json, sqlite3, secrets, logging, mimetypes, base64, csv, io, shutil
import requests
from pathlib import Path
from datetime import datetime, date, timedelta
from functools import wraps

from flask import (Flask, g, request, redirect, url_for, session, flash,
                   render_template_string, jsonify, abort, send_file,
                   send_from_directory)
from werkzeug.security import generate_password_hash, check_password_hash
from crop_catalog import CROP_CATALOG, CROP_CATEGORY_MAP, CROP_CATEGORIES, crop_slug
from crop_intelligence import rank as _intelligence_rank
from irrigation_engine import estimate_irrigation, CROP_WATER_MM
from farm_intelligence import build_farmer_context
from farmer_decision_engine import (village_context, soil_actions, seed_plan, rotation_plan, intercropping_plan, climate_field_actions, farmer_language_note)
from karnataka_agri_knowledge import karnataka_local_guidance
from agroclimatic_data import resolve_agroclimatic_context
from google_agri_intelligence import grounded_crop_candidates, find_official_crop_recommendations
from werkzeug.utils import secure_filename
from markupsafe import Markup, escape
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent

# Restore section photography from one compact asset bundle at application startup.
_SECTION_PHOTO_DIR = BASE / "static" / "section-photos"
_SECTION_PHOTO_BUNDLE = BASE / "static" / "section-photos.zip"
_SECTION_PHOTO_DIR.mkdir(parents=True, exist_ok=True)
if _SECTION_PHOTO_BUNDLE.is_file():
    import zipfile as _section_zipfile
    _expected_section_photos = {f"section-{i:02d}.webp" for i in range(1, 39)}
    with _section_zipfile.ZipFile(_SECTION_PHOTO_BUNDLE) as _bundle:
        _available_section_photos = set(_bundle.namelist()) & _expected_section_photos
        for _member in sorted(_available_section_photos):
            _target = _SECTION_PHOTO_DIR / _member
            if not _target.is_file() or _target.stat().st_size < 1024:
                _target.write_bytes(_bundle.read(_member))
    _missing_section_photos = [name for name in sorted(_expected_section_photos)
                               if not (_SECTION_PHOTO_DIR / name).is_file()]
    if _missing_section_photos:
        logging.warning("Missing SmartAgro section photos: %s", ", ".join(_missing_section_photos))
APP_TAGLINE = "Smart Farming. Better Decisions. Sustainable Future."
APP_VERSION = "4.61"
load_dotenv(BASE / ".env")

# Put all writable application data on a persistent volume in production.
# Example for Render: mount a persistent disk at /var/data and set DATA_DIR=/var/data.
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE / "data"))).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "smartagro.db"
UPLOADS = DATA_DIR / "uploads"
REPORTS = DATA_DIR / "reports"
MODELS = BASE / "models"
for p in (UPLOADS, REPORTS, MODELS): p.mkdir(parents=True, exist_ok=True)

# One-time migration from both historical layouts: project-root files and
# the V3.x default ./data directory. This prevents a fresh registration screen
# when an existing Render deployment is moved onto a persistent disk.
_legacy_dbs = [BASE / "smartagro.db", BASE / "data" / "smartagro.db"]
if not DB_PATH.exists():
    for _legacy_db in _legacy_dbs:
        if _legacy_db.exists() and _legacy_db.resolve() != DB_PATH:
            shutil.copy2(_legacy_db, DB_PATH)
            break
# Preserve the session-signing key when DATA_DIR is changed.
_new_key = DATA_DIR / ".secret_key"
if not _new_key.exists():
    for _old_key in (BASE / ".secret_key", BASE / "data" / ".secret_key"):
        if _old_key.exists() and _old_key.resolve() != _new_key.resolve():
            shutil.copy2(_old_key, _new_key)
            try: os.chmod(_new_key, 0o600)
            except OSError: pass
            break
for _folder in ("uploads", "reports"):
    _new = DATA_DIR / _folder
    for _old in (BASE / _folder, BASE / "data" / _folder):
        if _old.exists() and _old.resolve() != _new.resolve():
            for _item in _old.iterdir():
                _dest = _new / _item.name
                if not _dest.exists():
                    if _item.is_dir(): shutil.copytree(_item, _dest)
                    else: shutil.copy2(_item, _dest)

# Flask's default session is signed with SECRET_KEY. Never generate a new key
# on each process start: doing so logs every user out after a restart.
def load_or_create_secret_key():
    configured = os.getenv("SECRET_KEY", "").strip()
    if configured and configured != "replace-with-a-long-random-secret":
        return configured
    key_file = DATA_DIR / ".secret_key"
    try:
        key = key_file.read_text(encoding="utf-8").strip()
        if key:
            return key
    except FileNotFoundError:
        pass
    key = secrets.token_urlsafe(48)
    try:
        fd = os.open(str(key_file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(key)
        return key
    except FileExistsError:  # Another worker created it at the same time.
        return key_file.read_text(encoding="utf-8").strip()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_or_create_secret_key(),
    MAX_CONTENT_LENGTH=32 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_REFRESH_EACH_REQUEST=True,
)
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("smartagro")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_API_BASE_URL = os.getenv("GROQ_API_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "").strip()
MARKET_API_KEY = os.getenv("DATA_GOV_IN_API_KEY", os.getenv("MARKET_API_KEY", ""))
MARKET_RESOURCE_ID = os.getenv("MARKET_RESOURCE_ID", "9ef84268-d588-465a-a308-a864a43d0070").strip()
MARKET_API_BASE_URL = os.getenv("MARKET_API_BASE_URL", "https://api.data.gov.in/resource").rstrip('/')
ALLOWED_IMAGES = {"jpg", "jpeg", "png", "webp"}

# ---------- Translations ----------
T = {
"en": {
"Dashboard":"Dashboard","My Farms":"My Farms","Crop Recommendation":"Crop Recommendation",
"Crop Comparison":"Crop Comparison","What-If Simulator":"What-If Simulator",
"AI Crop Doctor":"AI Crop Doctor",
"Weather & Climate":"Weather & Climate","Smart Irrigation":"Smart Irrigation",
"Fertilizer Advisor":"Fertilizer Advisor","Seed Selection":"Seed Selection",
"Crop Rotation":"Crop Rotation","Intercropping":"Intercropping",

"Market Prices":"Market Prices",
"Government Schemes":"Government Schemes",

"Crop Insurance":"Crop Insurance",
"AI Farming Assistant":"AI Farming Assistant","Community Hub":"Community Hub",
"Reports":"Reports","Settings":"Settings","Login":"Login","Register":"Register",
"Logout":"Logout","Save":"Save","Add farm":"Add farm","Farm name":"Farm name",
"Welcome to SmartAgro AI":"Welcome to SmartAgro AI","English":"English","Kannada":"Kannada",
"Name":"Full name","Email":"Email","Password":"Password","Mobile":"Mobile number",
"State":"State","District":"District","Language":"Preferred language",
"Land area":"Land area","Soil type":"Soil type","Season":"Season","Water availability":"Water availability",
"Get recommendations":"Get recommendations","No records yet.":"No records yet."
},
"kn": {
"Dashboard":"ಡ್ಯಾಶ್‌ಬೋರ್ಡ್","My Farms":"ನನ್ನ ಹೊಲಗಳು","Crop Recommendation":"ಬೆಳೆ ಶಿಫಾರಸು",
"Crop Comparison":"ಬೆಳೆ ಹೋಲಿಕೆ","What-If Simulator":"ಪರ್ಯಾಯ ಸಿಮ್ಯುಲೇಟರ್",
"AI Crop Doctor":"AI ಬೆಳೆ ವೈದ್ಯ",
"Weather & Climate":"ಹವಾಮಾನ ಮತ್ತು ಹವಾಮಾನ ಬದಲಾವಣೆ","Smart Irrigation":"ಸ್ಮಾರ್ಟ್ ನೀರಾವರಿ",
"Fertilizer Advisor":"ಗೊಬ್ಬರ ಸಲಹೆಗಾರ","Seed Selection":"ಬೀಜ ಆಯ್ಕೆ",
"Crop Rotation":"ಬೆಳೆ ಪರಿವರ್ತನೆ","Intercropping":"ಅಂತರ ಬೆಳೆ",

"Market Prices":"ಮಾರುಕಟ್ಟೆ ಬೆಲೆ",
"Government Schemes":"ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು",

"Crop Insurance":"ಬೆಳೆ ವಿಮೆ",
"AI Farming Assistant":"AI ಕೃಷಿ ಸಹಾಯಕ","Community Hub":"ರೈತರ ಸಮುದಾಯ",
"Reports":"ವರದಿಗಳು","Settings":"ಸೆಟ್ಟಿಂಗ್‌ಗಳು","Login":"ಲಾಗಿನ್","Register":"ನೋಂದಣಿ",
"Logout":"ಲಾಗ್‌ಔಟ್","Save":"ಉಳಿಸಿ","Add farm":"ಹೊಲ ಸೇರಿಸಿ","Farm name":"ಹೊಲದ ಹೆಸರು",
"Welcome to SmartAgro AI":"ಸ್ಮಾರ್ಟ್‌ಅಗ್ರೋ AI ಗೆ ಸ್ವಾಗತ","English":"ಇಂಗ್ಲಿಷ್","Kannada":"ಕನ್ನಡ",
"Name":"ಪೂರ್ಣ ಹೆಸರು","Email":"ಇಮೇಲ್","Password":"ಪಾಸ್‌ವರ್ಡ್","Mobile":"ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
"State":"ರಾಜ್ಯ","District":"ಜಿಲ್ಲೆ","Language":"ಆದ್ಯತೆಯ ಭಾಷೆ",
"Land area":"ಭೂಮಿಯ ವಿಸ್ತೀರ್ಣ","Soil type":"ಮಣ್ಣಿನ ವಿಧ","Season":"ಋತು","Water availability":"ನೀರಿನ ಲಭ್ಯತೆ",
"Get recommendations":"ಬೆಳೆ ಶಿಫಾರಸು ಪಡೆಯಿರಿ","No records yet.":"ಇನ್ನೂ ದಾಖಲೆಗಳಿಲ್ಲ."
}}
def tr(s): return T.get(session.get("lang","en"), T["en"]).get(s,s)
@app.context_processor
def inject(): return {"tr":tr, "lang":session.get("lang","en"), "year":date.today().year}
@app.route("/language/<code>")
def language(code):
    if code not in ("en","kn"): abort(400)
    session["lang"]=code
    return redirect(request.referrer or url_for("dashboard"))

# ---------- Database ----------
def db():
    if "db" not in g:
        g.db=sqlite3.connect(DB_PATH, timeout=30)
        g.db.row_factory=sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA synchronous=NORMAL")
    return g.db
@app.teardown_appcontext
def close_db(exc):
    c=g.pop("db",None)
    if c: c.close()
def q(sql, args=()):
    cur=db().execute(sql,args); db().commit(); return cur
def one(sql,args=()): return db().execute(sql,args).fetchone()
def allrows(sql,args=()): return db().execute(sql,args).fetchall()
def stamp(): return datetime.now().isoformat(timespec="seconds")
def init_db():
    db().executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,mobile TEXT,password_hash TEXT NOT NULL,state TEXT,district TEXT,language TEXT DEFAULT 'en',role TEXT DEFAULT 'farmer',created_at TEXT);
    CREATE TABLE IF NOT EXISTS farms(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,name TEXT NOT NULL,state TEXT,district TEXT,village TEXT,area REAL DEFAULT 0,unit TEXT DEFAULT 'acre',soil TEXT,irrigation TEXT,water TEXT,previous_crops TEXT,current_crops TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS soil_records(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER REFERENCES farms(id) ON DELETE CASCADE,n REAL,p REAL,k REAL,ph REAL,temp REAL,humidity REAL,rainfall REAL,created_at TEXT);
    CREATE TABLE IF NOT EXISTS recommendations(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,input_json TEXT,result_json TEXT,method TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS saved_results(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,module TEXT NOT NULL,title TEXT NOT NULL,input_json TEXT,result_json TEXT,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS ix_saved_results_user ON saved_results(user_id,created_at);
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,title TEXT,kind TEXT,due_date TEXT,done INTEGER DEFAULT 0,notes TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,crop TEXT,kind TEXT,amount REAL,expense_date TEXT,notes TEXT);
    CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,content TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY,post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,comment TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,crop TEXT,quantity REAL,unit TEXT,location TEXT,harvest_date TEXT,notes TEXT);
    CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,role TEXT,message TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS farm_plans(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER REFERENCES farms(id) ON DELETE CASCADE,plan_type TEXT NOT NULL,title TEXT NOT NULL,details TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS farm_plots(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER REFERENCES farms(id) ON DELETE CASCADE,name TEXT NOT NULL,geojson TEXT NOT NULL,area_acres REAL,created_at TEXT);
    CREATE TABLE IF NOT EXISTS groundwater_observations(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,latitude REAL NOT NULL,longitude REAL NOT NULL,depth_m REAL NOT NULL,observation_date TEXT,well_name TEXT,source TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS uploaded_files(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,original_name TEXT NOT NULL,stored_name TEXT NOT NULL,relative_path TEXT NOT NULL,mime_type TEXT,size_bytes INTEGER NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS platform_reviews(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL, reviewer_name TEXT NOT NULL, rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), review_text TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS ix_platform_reviews_created ON platform_reviews(created_at DESC);
    CREATE TABLE IF NOT EXISTS rental_machines(
      id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      title TEXT NOT NULL, category TEXT NOT NULL, brand TEXT, model TEXT, year INTEGER,
      condition TEXT NOT NULL DEFAULT 'Good', description TEXT, rate REAL NOT NULL, rate_unit TEXT NOT NULL DEFAULT 'day',
      deposit REAL DEFAULT 0, operator_available INTEGER DEFAULT 0, delivery_available INTEGER DEFAULT 0,
      delivery_charge REAL DEFAULT 0, fuel_terms TEXT, state TEXT, district TEXT, taluk TEXT, village TEXT,
      contact_mobile TEXT, is_active INTEGER DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_rental_machines_location ON rental_machines(is_active,state,district,category);
    CREATE INDEX IF NOT EXISTS ix_rental_machines_owner ON rental_machines(owner_id,created_at);
    CREATE TABLE IF NOT EXISTS rental_machine_photos(
      id INTEGER PRIMARY KEY, machine_id INTEGER NOT NULL REFERENCES rental_machines(id) ON DELETE CASCADE,
      owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, stored_name TEXT NOT NULL,
      original_name TEXT, is_cover INTEGER DEFAULT 0, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS rental_bookings(
      id INTEGER PRIMARY KEY, machine_id INTEGER NOT NULL REFERENCES rental_machines(id) ON DELETE CASCADE,
      owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, renter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      start_date TEXT NOT NULL, end_date TEXT NOT NULL, quantity REAL DEFAULT 1, estimated_total REAL NOT NULL,
      farmer_note TEXT, status TEXT NOT NULL DEFAULT 'pending', owner_note TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_rental_bookings_owner ON rental_bookings(owner_id,status,start_date);
    CREATE INDEX IF NOT EXISTS ix_rental_bookings_renter ON rental_bookings(renter_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_uploaded_files_user ON uploaded_files(user_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_farms_user ON farms(user_id);
    CREATE INDEX IF NOT EXISTS ix_tasks_user_date ON tasks(user_id,due_date);
    CREATE TABLE IF NOT EXISTS activity_log(
        id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        event TEXT NOT NULL, path TEXT, ip_hint TEXT, created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_activity_created ON activity_log(created_at);
    CREATE INDEX IF NOT EXISTS ix_soil_user_date ON soil_records(user_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_groundwater_user_date ON groundwater_observations(user_id,observation_date);
    CREATE INDEX IF NOT EXISTS ix_chat_user_date ON chat(user_id,created_at);
    """)
    # Safe additive migration for village-to-taluk agricultural extension routing.
    _farm_columns = {row[1] for row in db().execute("PRAGMA table_info(farms)").fetchall()}
    if "taluk" not in _farm_columns:
        db().execute("ALTER TABLE farms ADD COLUMN taluk TEXT")
    # Promote only the explicitly configured administrator email; public registration
    # always creates farmer accounts and cannot self-assign admin privileges.
    admin_email = os.getenv("SMARTAGRO_ADMIN_EMAIL", "").strip().lower()
    if admin_email:
        db().execute("UPDATE users SET role='admin' WHERE lower(email)=?", (admin_email,))
    db().commit()
with app.app_context(): init_db()

@app.after_request
def record_admin_activity(response):
    # Record only authenticated page/API activity; never store query strings,
    # form values, passwords, or uploaded file contents.
    uid = session.get("uid")
    if uid and request.endpoint not in {"static"} and not request.path.startswith("/api/"):
        try:
            db().execute(
                "INSERT INTO activity_log(user_id,event,path,ip_hint,created_at) VALUES(?,?,?,?,?)",
                (uid, request.method, request.path[:180],
                 (request.remote_addr or "")[:48], stamp())
            )
            db().commit()
        except Exception:
            log.exception("Could not record activity")
    # Defensive browser headers. Do not set a restrictive CSP here because the
    # existing pages intentionally use inline scripts and external map/chart CDNs.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(self)")
    return response


# ---------- Location and weather services ----------
_WEATHER_CACHE = {}
_WEATHER_CACHE_TTL = 60 * 60
_WEATHER_STALE_TTL = 7 * 24 * 60 * 60
_WEATHER_PROVIDER_COOLDOWN_UNTIL = 0
_WEATHER_PROVIDER_COOLDOWN_SECONDS = 15 * 60
_NOMINATIM_LOCK = None  # Initialized lazily after module imports complete.
_NOMINATIM_LAST_CALL = 0.0

def _weather_http_get(url, params=None, timeout=9):
    """Call weather/geocoding providers conservatively; never retry a 429."""
    import time
    global _WEATHER_PROVIDER_COOLDOWN_UNTIL
    if "api.open-meteo.com" in url or "archive-api.open-meteo.com" in url or "seasonal-api.open-meteo.com" in url:
        if time.time() < _WEATHER_PROVIDER_COOLDOWN_UNTIL:
            raise requests.RequestException("Weather provider is cooling down after a rate limit. Cached data will be used where available.")
    try:
        if "nominatim.openstreetmap.org" in url:
            # Nominatim public endpoint policy: keep requests at or below 1/sec.
            import time as _geo_time
            global _NOMINATIM_LOCK, _NOMINATIM_LAST_CALL
            if _NOMINATIM_LOCK is None:
                import threading as _geo_threading
                _NOMINATIM_LOCK = _geo_threading.Lock()
            with _NOMINATIM_LOCK:
                wait = 1.05 - (_geo_time.monotonic() - _NOMINATIM_LAST_CALL)
                if wait > 0:
                    _geo_time.sleep(wait)
                response = requests.get(url, params=params, timeout=timeout,
                    headers={"User-Agent": "SmartAgroAI/4.41 (farm location lookup)"})
                _NOMINATIM_LAST_CALL = _geo_time.monotonic()
        else:
            response = requests.get(url, params=params, timeout=timeout,
                                    headers={"User-Agent": "SmartAgro/4.41 weather-service"})
        if response.status_code == 429:
            _WEATHER_PROVIDER_COOLDOWN_UNTIL = time.time() + _WEATHER_PROVIDER_COOLDOWN_SECONDS
            response.raise_for_status()
        response.raise_for_status()
        return response
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 429:
            _WEATHER_PROVIDER_COOLDOWN_UNTIL = time.time() + _WEATHER_PROVIDER_COOLDOWN_SECONDS
        raise

_REVERSE_LOCATION_CACHE = {}

def reverse_geocode_karnataka(lat, lon):
    """Resolve GPS coordinates with OpenStreetMap Nominatim only.

    The returned administrative boundaries are estimates; farmers should
    confirm village, taluk and district before using location-specific advice.
    No Google Maps API or key is used.
    """
    try:
        lat, lon = float(lat), float(lon)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return {}
    except (TypeError, ValueError):
        return {}
    cache_key = (round(lat, 3), round(lon, 3))
    if cache_key in _REVERSE_LOCATION_CACHE:
        return dict(_REVERSE_LOCATION_CACHE[cache_key])
    result = {}
    try:
        response = _weather_http_get(
            "https://nominatim.openstreetmap.org/reverse",
            {"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 10, "addressdetails": 1}, timeout=10)
        payload = response.json() or {}
        address = payload.get("address") or {}
        state = address.get("state", "")
        # Keep the existing Karnataka-specific administrative hint behavior.
        if "karnataka" in str(state).lower():
            district = address.get("state_district") or address.get("district") or address.get("county") or ""
            taluk = address.get("county", "") if address.get("state_district") else ""
            village = (address.get("village") or address.get("town") or address.get("suburb")
                       or address.get("municipality") or "")
            result = {"district": district, "taluk": taluk, "village": village,
                      "state": state, "display_name": payload.get("display_name", ""),
                      "source": "OpenStreetMap Nominatim; confirm administrative boundaries"}
    except (requests.RequestException, ValueError, TypeError, KeyError):
        log.warning("OpenStreetMap reverse geocoding failed", exc_info=True)
    if result:
        _REVERSE_LOCATION_CACHE[cache_key] = result
    return dict(result)


def _geocode_city(city):
    """Resolve a farmer-entered Indian place using OpenStreetMap Nominatim."""
    city = str(city or "").strip()
    if not city or len(city) > 180:
        return None
    try:
        geo = _weather_http_get("https://nominatim.openstreetmap.org/search",
            {"q": city, "format": "jsonv2", "limit": 5, "countrycodes": "in", "addressdetails": 1}, timeout=10)
        places = geo.json() or []
        if places:
            row = places[0]
            return float(row["lat"]), float(row["lon"]), row.get("name") or row.get("display_name", city).split(",")[0]
    except (requests.RequestException, ValueError, TypeError, KeyError, IndexError):
        log.warning("OpenStreetMap forward geocoding failed", exc_info=True)
    return None


def _weatherapi_result(lat, lon, place):
    """Fetch WeatherAPI current conditions and seven-day forecast."""
    if not WEATHER_API_KEY:
        raise RuntimeError("WeatherAPI key is not configured (WEATHER_API_KEY is missing).")
    response = requests.get("https://api.weatherapi.com/v1/forecast.json",
        params={"key": WEATHER_API_KEY, "q": f"{lat},{lon}", "days": 7, "aqi": "no", "alerts": "no"},
        timeout=12, headers={"User-Agent": "SmartAgro/4.40 weather-service"})
    response.raise_for_status()
    payload = response.json() or {}
    current = payload.get("current") or {}
    forecast = (payload.get("forecast") or {}).get("forecastday") or []
    if not current or not forecast:
        raise ValueError("WeatherAPI returned incomplete current or forecast data")
    days = [x.get("date") for x in forecast if x.get("date")]
    max_temps = [round(float(x["day"]["maxtemp_c"]), 1) for x in forecast if x.get("day")]
    min_temps = [round(float(x["day"]["mintemp_c"]), 1) for x in forecast if x.get("day")]
    rain_probs = [int(x["day"].get("daily_chance_of_rain", 0)) for x in forecast if x.get("day")]
    daily_rain = [round(float(x["day"].get("totalprecip_mm", 0)), 1) for x in forecast if x.get("day")]
    if not days:
        raise ValueError("WeatherAPI forecast did not contain dated forecast rows")
    return {"place": place, "temp": round(float(current["temp_c"]), 1),
        "humidity": int(current["humidity"]), "rain": round(float(current.get("precip_mm", 0)), 1),
        "wind": round(float(current.get("wind_kph", 0)) / 3.6, 1),
        "description": (current.get("condition") or {}).get("text", "Conditions unavailable"),
        "lat": lat, "lon": lon, "days": days[:7], "max_temps": max_temps[:7],
        "min_temps": min_temps[:7], "rain_probs": rain_probs[:7], "daily_rain_mm": daily_rain[:7],
        "forecast_rain_7d": round(sum(daily_rain[:7]), 1), "provider": "WeatherAPI.com",
        "cached": False, "stale": False}


def _open_meteo_result(lat, lon, place):
    """Fallback provider; normalized to the same SmartAgro weather schema."""
    params = {"latitude": lat, "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
        "forecast_days": 7, "timezone": "auto"}
    payload = _weather_http_get("https://api.open-meteo.com/v1/forecast", params, timeout=10).json()
    current, daily = payload.get("current") or {}, payload.get("daily") or {}
    required = ("temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "weather_code")
    if any(current.get(k) is None for k in required) or not daily.get("time"):
        raise ValueError("Open-Meteo returned incomplete weather data")
    descriptions = {0:"clear sky",1:"mainly clear",2:"partly cloudy",3:"overcast",45:"fog",48:"depositing rime fog",51:"light drizzle",53:"moderate drizzle",55:"dense drizzle",61:"slight rain",63:"moderate rain",65:"heavy rain",71:"slight snow",80:"rain showers",81:"moderate rain showers",82:"heavy rain showers",95:"thunderstorm",96:"thunderstorm with hail",99:"thunderstorm with hail"}
    rainfall = daily.get("precipitation_sum") or []
    return {"place": place, "temp": round(float(current["temperature_2m"]), 1),
        "humidity": int(current["relative_humidity_2m"]), "rain": round(float(current["precipitation"]), 1),
        "wind": round(float(current["wind_speed_10m"]) / 3.6, 1),
        "description": descriptions.get(int(current["weather_code"]), "changing conditions"),
        "lat": lat, "lon": lon, "days": (daily.get("time") or [])[:7],
        "max_temps": (daily.get("temperature_2m_max") or [])[:7],
        "min_temps": (daily.get("temperature_2m_min") or [])[:7],
        "rain_probs": (daily.get("precipitation_probability_max") or [])[:7],
        "daily_rain_mm": rainfall[:7], "forecast_rain_7d": round(sum(float(v or 0) for v in rainfall[:7]), 1),
        "provider": "Open-Meteo (fallback)", "cached": False, "stale": False}


def weather_for_location(lat=None, lon=None, city=None):
    """WeatherAPI primary + Open-Meteo fallback, normalized and cached.

    Recent cached values are always marked stale; they are never presented as live.
    """
    import time
    try:
        if (lat is None) != (lon is None):
            return None, "Both latitude and longitude are required for GPS weather."
        place = "Your current location"
        if lat is not None and lon is not None:
            lat, lon = float(lat), float(lon)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                return None, "The supplied GPS coordinates are outside the valid range."
        elif city and str(city).strip():
            city = str(city).strip()[:160]
            resolved = _geocode_city(city)
            if not resolved:
                return None, "Could not find that location. Try a nearby town, district or PIN code."
            lat, lon, place = resolved
        else:
            return None, "Add your farm village or district, or use GPS to fetch local weather."

        cache_key = (round(lat, 4), round(lon, 4))
        cached = _WEATHER_CACHE.get(cache_key)
        now = time.time()
        if cached and now - cached["cached_at"] <= _WEATHER_CACHE_TTL:
            result = dict(cached["data"]); result["place"] = place or result.get("place")
            result["cached"] = True
            return result, None

        errors = []
        providers = []
        if WEATHER_API_KEY:
            providers.append(("WeatherAPI.com", lambda: _weatherapi_result(lat, lon, place)))
        providers.append(("Open-Meteo", lambda: _open_meteo_result(lat, lon, place)))
        for provider_name, fetcher in providers:
            try:
                data = fetcher()
                data["provider"] = provider_name if provider_name == "WeatherAPI.com" else "Open-Meteo (fallback)"
                _WEATHER_CACHE[cache_key] = {"data": dict(data), "cached_at": now}
                return data, None
            except (requests.RequestException, ValueError, TypeError, KeyError, RuntimeError) as exc:
                errors.append(f"{provider_name}: {str(exc)[:140]}")
                log.warning("%s weather provider failed", provider_name, exc_info=True)

        if cached and now - cached["cached_at"] <= _WEATHER_STALE_TTL:
            result = dict(cached["data"]); result["place"] = place
            result["cached"] = True; result["stale"] = True
            return result, "Weather providers are unavailable; showing a recent cached observation, not live weather."
        return None, "Weather unavailable from configured providers. " + " | ".join(errors)
    except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
        log.exception("Weather lookup failed")
        return None, "Weather lookup failed: " + str(exc)[:180]

def user_default_farm(uid):
    return one("SELECT * FROM farms WHERE user_id=? ORDER BY id DESC LIMIT 1",(uid,))

# ---------- Security ----------
def csrf():
    if "_csrf" not in session: session["_csrf"]=secrets.token_urlsafe(32)
    return session["_csrf"]
@app.context_processor
def csrf_context(): return {"csrf":csrf}
@app.before_request
def check_csrf():
    if session.get("uid"):
        session.permanent = True
    if request.method=="POST":
        token=request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        if not token or not session.get("_csrf") or not secrets.compare_digest(token,session["_csrf"]):
            abort(400, "Security token invalid. Refresh and try again.")
def current_user():
    uid=session.get("uid")
    return one("SELECT * FROM users WHERE id=?",(uid,)) if uid else None
def login_required(fn):
    @wraps(fn)
    def wrap(*a,**kw):
        if not session.get("uid"): return redirect(url_for("login"))
        return fn(*a,**kw)
    return wrap
def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrap(*a,**kw):
        u=current_user()
        if not u or u["role"]!="admin": abort(403)
        return fn(*a,**kw)
    return wrap
def owned_farm(fid):
    return one("SELECT * FROM farms WHERE id=? AND user_id=?",(fid,session["uid"]))
def farmer_rich_text(value):
    """Render simple AI Markdown as safe, readable headings and lists."""
    raw = str(value or "").replace("\r", "")
    out=[]; in_list=False
    for original in raw.split("\n"):
        line=original.strip()
        if not line:
            if in_list: out.append("</ul>"); in_list=False
            continue
        heading=re.match(r"^#{1,4}\s*(.+)$", line)
        if heading:
            if in_list: out.append("</ul>"); in_list=False
            out.append("<h4 class='farmer-answer-heading'>"+str(escape(heading.group(1).strip(" *#")))+"</h4>")
            continue
        bullet=re.match(r"^(?:[-*•] |\d+[.)] )(.*)$", line)
        # Remove Markdown emphasis markers before escaping; never render model HTML.
        clean=re.sub(r"\*\*(.*?)\*\*", r"\1", line)
        clean=re.sub(r"(?<!\w)\*(.*?)\*(?!\w)", r"\1", clean)
        clean=clean.replace("`", "")
        if bullet:
            if not in_list: out.append("<ul class='farmer-answer-list'>"); in_list=True
            item=re.sub(r"^(?:[-*•] |\d+[.)] )", "", clean)
            out.append("<li>"+str(escape(item)) + "</li>")
        else:
            if in_list: out.append("</ul>"); in_list=False
            out.append("<p class='farmer-answer-paragraph'>"+str(escape(clean.lstrip("# "))) + "</p>")
    if in_list: out.append("</ul>")
    return Markup("".join(out))

def num(v,lo=None,hi=None):
    try:
        x=float(v)
        if lo is not None and x<lo: return None
        if hi is not None and x>hi: return None
        return x
    except (ValueError,TypeError): return None

# ---------- UI shell ----------
NAV=["Dashboard","My Farms","My Files","Saved Results","Satellite Land Mapping","Groundwater Intelligence","Crop Recommendation","Crop Comparison","What-If Simulator","AI Crop Doctor","Weather & Climate","Smart Irrigation","Fertilizer Advisor","Seed Selection","Crop Rotation","Intercropping","AgriRent","Market Prices","Government Schemes","Crop Insurance","AI Farming Assistant","Community Hub","Reports","Settings"]
ENDPOINTS={
"Dashboard":"dashboard","My Farms":"farms","My Files":"my_files","Saved Results":"saved_results_page","Satellite Land Mapping":"satellite_mapping","Groundwater Intelligence":"groundwater","Crop Recommendation":"recommend_page","Crop Comparison":"compare","What-If Simulator":"simulator","AI Crop Doctor":"doctor","Weather & Climate":"weather","Smart Irrigation":"irrigation","Fertilizer Advisor":"fertilizer","Seed Selection":"seed","Crop Rotation":"rotation","Intercropping":"intercropping","AgriRent":"agrirent","Market Prices":"market","Government Schemes":"schemes","Crop Insurance":"insurance","AI Farming Assistant":"assistant","Community Hub":"community","Reports":"reports","Settings":"settings"
}
app.jinja_env.filters["farmer_rich_text"] = farmer_rich_text

BASE_HTML=r"""
<!doctype html><html lang="{{lang}}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#245C3A"><link rel="manifest" href="/manifest.json">
<title>{{title}} · Agro Sphere</title>
<link rel="icon" type="image/png" sizes="192x192" href="/static/agro-sphere-icon-192.png"><link rel="apple-touch-icon" href="/static/agro-sphere-icon-192.png"><link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700;800&family=Nunito:wght@400;500;600;700;800&family=Poppins:wght@400;500;600;700;800&family=Roboto:wght@400;500;700;900&family=Lato:wght@400;700;900&family=Source+Sans+3:wght@400;600;700;800&family=Montserrat:wght@400;500;600;700;800&family=Open+Sans:wght@400;600;700;800&family=Noto+Sans:wght@400;600;700;800&family=Noto+Serif:wght@400;600;700&family=Noto+Sans+Kannada:wght@400;600;700&family=Noto+Sans+Devanagari:wght@400;600;700&family=Noto+Sans+Tamil:wght@400;600;700&family=Noto+Sans+Telugu:wght@400;600;700&family=Noto+Sans+Malayalam:wght@400;600;700&display=swap" rel="stylesheet">
<style>
:root{--forest:#245C3A;--leaf:#6FA66A;--bg:#F5F8F1;--gold:#E6B84A;--ink:#24332A}
*{box-sizing:border-box}body{background:var(--bg);color:var(--ink);font-family:var(--app-font,Manrope),Inter,'Noto Sans Kannada',sans-serif}
.sidebar{position:fixed;inset:0 auto 0 0;width:252px;background:#fff;border-right:1px solid #e6ecdf;padding:22px 14px;overflow:auto;z-index:10}
.brand{font-weight:800;color:var(--forest);font-size:21px;padding:8px 12px}.brand small{display:block;font-size:10px;color:#78907a;font-weight:500}
.navlink{display:block;padding:9px 12px;margin:2px 0;border-radius:10px;color:#506454;text-decoration:none;font-size:13px}
.navlink:hover,.navlink.active{background:#eaf2e5;color:var(--forest);font-weight:700}
.main{margin-left:252px;padding:26px;max-width:1600px}.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:25px}
.cardx{background:#fff;border:1px solid #e7ecdf;border-radius:17px;padding:20px;box-shadow:0 5px 20px #244c2b08;height:100%}
.metric{font-size:28px;font-weight:800;color:var(--forest)}.muted{color:#738276;font-size:13px}
.btn-green{background:var(--forest);color:#fff;border:0}.btn-green:hover{background:#17452a;color:#fff}
.form-control,.form-select{border-radius:10px;padding:10px}.table{--bs-table-bg:transparent}
@media(max-width:850px){.sidebar{display:none}.main{margin:0;padding:16px 14px 85px}.top{align-items:flex-start}.mobilebar{display:flex!important}}
.mobilebar{display:none;position:fixed;bottom:0;left:0;right:0;background:white;border-top:1px solid #e5ebdf;z-index:20;justify-content:space-around;padding:9px 2px}
.mobilebar a{font-size:11px;color:var(--forest);text-decoration:none;text-align:center}

/* SmartAgro AI premium visual system */
:root{--forest:#174b35;--leaf:#62a66a;--mint:#e9f5ec;--bg:#f4f8f4;--ink:#172b22;--gold:#efbd58;--line:#e3ece4}
body{background:radial-gradient(circle at 90% 0%,#e8f5e9 0,transparent 28%),var(--bg);font-family:var(--app-font,Manrope),Inter,'Noto Sans Kannada',sans-serif;letter-spacing:-.01em}
.sidebar{background:rgba(255,255,255,.94);backdrop-filter:blur(16px);border-right:1px solid var(--line);box-shadow:8px 0 32px #163c2410}
.brand{font-size:22px;letter-spacing:-.8px}.brand:before{content:'✦';display:inline-grid;place-items:center;background:linear-gradient(135deg,#174b35,#6dbb78);color:#fff;width:30px;height:30px;border-radius:10px;margin-right:8px;font-size:15px}
.navlink{padding:10px 13px;border-radius:12px;transition:background .2s,transform .2s,color .2s}.navlink:hover{transform:translateX(3px);background:#edf7ee}
.navlink.active{background:linear-gradient(100deg,#e5f3e7,#f4faf4);box-shadow:inset 3px 0 #3c8a55}
.main{padding:30px;max-width:1680px;animation:pageIn .55s ease both}
.top{padding:15px 18px;background:#ffffffc9;border:1px solid #e6eee6;border-radius:18px;backdrop-filter:blur(12px);box-shadow:0 8px 30px #173c2308}
.top h3{letter-spacing:-1px}.cardx{border:1px solid #e4ece3;border-radius:20px;padding:22px;box-shadow:0 10px 35px #193c2609;transition:transform .25s ease,box-shadow .25s ease;background:#fff}
.cardx:hover{box-shadow:0 16px 40px #193c2614}
.metric{font-size:32px;letter-spacing:-1.4px;background:linear-gradient(120deg,#174b35,#5b9d65);-webkit-background-clip:text;background-clip:text;color:transparent}
.btn-green{background:linear-gradient(120deg,#174b35,#347b4d);border-radius:11px;padding:10px 17px;box-shadow:0 7px 16px #174b3524;transition:transform .2s,box-shadow .2s}
.btn-green:hover{transform:translateY(-2px);box-shadow:0 10px 22px #174b3533}
.btn,.form-control,.form-select{border-radius:11px}.form-control:focus,.form-select:focus{border-color:#7bb989;box-shadow:0 0 0 .2rem #62a66a22}
h1,h2,h3,h4,h5{letter-spacing:-.045em}.muted{color:#738477}
.hero-panel{position:relative;overflow:hidden;border-radius:26px;padding:30px;background:linear-gradient(125deg,#123f2d 0%,#236743 58%,#78ae70 100%);color:#fff;box-shadow:0 18px 45px #174b3528}
.hero-panel:after{content:'';position:absolute;right:-3%;bottom:-38%;width:46%;height:145%;background:radial-gradient(ellipse at center,#9bd78a55,transparent 67%);transform:rotate(-18deg);pointer-events:none}.dashboard-hero-photo{height:190px;border-radius:22px;background:url('') center/cover;box-shadow:0 18px 42px #061b1240;animation:floatLeaf 7s ease-in-out infinite;border:1px solid #ffffff55}
.hero-panel .muted{color:#d5e9d8}.hero-panel h1{font-size:clamp(2rem,4vw,3.1rem);font-weight:800;max-width:720px}
.stat-card{position:relative;overflow:hidden}.stat-card:after{content:'';position:absolute;width:95px;height:95px;right:-35px;top:-35px;border-radius:50%;background:#eaf5eb}
.feature-tile{display:flex;gap:14px;align-items:flex-start;padding:17px;border:1px solid #e6eee5;border-radius:16px;background:#fff;transition:all .22s}
.feature-tile:hover{transform:translateY(-4px);box-shadow:0 12px 25px #183d2514}
.feature-icon{width:42px;height:42px;display:grid;place-items:center;border-radius:13px;background:#eaf5ec;font-size:20px;flex:none}
.pulse-dot{display:inline-block;width:8px;height:8px;background:#54ae69;border-radius:50%;box-shadow:0 0 0 5px #54ae6920}
.dashboard-grid .cardx,.stat-card,.photo-feature{animation:cardRise .65s both}.photo-feature:nth-child(2){animation-delay:.08s}.photo-feature:nth-child(3){animation-delay:.16s}.sidebar{scrollbar-width:thin}.navlink:focus-visible,.btn:focus-visible{outline:3px solid #e6b84a;outline-offset:2px}@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation-duration:.01ms!important;animation-iteration-count:1!important;scroll-behavior:auto!important;transition-duration:.01ms!important}}
@keyframes pageIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}
@keyframes floatLeaf{0%,100%{transform:translateY(0) rotate(-3deg)}50%{transform:translateY(-9px) rotate(3deg)}}
.hero-leaf{animation:floatLeaf 5s ease-in-out infinite}

/* V3.3 commercial agriculture workspace */
.dashboard-grid{display:grid;grid-template-columns:1.35fr 1fr;gap:16px}
.chart-wrap{position:relative;height:255px;width:100%}
.crop-photo{height:170px;border-radius:18px;background-size:cover;background-position:center;position:relative;overflow:hidden;box-shadow:0 12px 28px #173c2320;transition:transform .35s}
.crop-photo:hover{transform:translateY(-5px) scale(1.01)}
.result-crop-card{animation:resultReveal .65s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i,0)*90ms)}
@keyframes resultReveal{from{opacity:0;transform:translateY(18px) scale(.985)}to{opacity:1;transform:translateY(0) scale(1)}}
.result-crop-card .progress-bar{animation:barGrow 1.1s ease both;transform-origin:left}
@keyframes barGrow{from{transform:scaleX(.05)}to{transform:scaleX(1)}}
.crop-photo:after{content:'';position:absolute;inset:0;background:linear-gradient(0deg,#0d281bd9,transparent 75%)}
.crop-photo span{position:absolute;z-index:1;left:16px;bottom:14px;color:white;font-weight:800;font-size:17px}
.market-chart{height:310px;position:relative}
.weather-map{height:300px;border-radius:16px;overflow:hidden;border:1px solid var(--line)}
.insight-chip{display:inline-flex;align-items:center;gap:7px;padding:7px 11px;border-radius:999px;background:var(--surface2);font-size:12px;font-weight:700}
.live-pulse{width:8px;height:8px;border-radius:50%;background:#35a65b;box-shadow:0 0 0 5px #35a65b20;animation:pulseLive 1.8s infinite}
@keyframes pulseLive{50%{box-shadow:0 0 0 9px #35a65b08}}
@media(max-width:900px){.dashboard-grid{grid-template-columns:1fr}.crop-photo{height:145px}}
/* V3.2 visual refresh: theme presets, motion, photo-led feature panels */
:root{--accent:#2f855a;--surface:#fff;--surface2:#edf6ef;--text:#172b22}
body{color:var(--text);transition:background .35s,color .25s}
.cardx,.top,.sidebar,.feature-tile{transition:background .3s,border-color .3s,box-shadow .3s,transform .3s}
.cardx{animation:cardRise .55s both;}
.cardx:nth-of-type(2){animation-delay:.06s}.cardx:nth-of-type(3){animation-delay:.12s}
@keyframes cardRise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:translateY(0)}}
.theme-switch{border:1px solid #d8e7da;border-radius:999px;padding:7px 11px;background:#fff;color:#245c3a;font-size:12px;font-weight:700}
.photo-banner{min-height:190px;border-radius:22px;overflow:hidden;position:relative;background-size:cover;background-position:center;display:flex;align-items:end;padding:24px;color:white;margin-bottom:16px;box-shadow:0 15px 35px #173c2320}
.photo-banner:before{content:'';position:absolute;inset:0;background:linear-gradient(90deg,#102d20d9,#102d2040)}
.photo-banner>*{position:relative}.photo-banner h2{font-weight:800;text-shadow:0 2px 12px #0005}
.photo-banner p{color:#eef8ee;margin:0;max-width:620px}
.image-tile{height:135px;border-radius:15px;background-size:cover;background-position:center;position:relative;overflow:hidden}
.image-tile:after{content:'';position:absolute;inset:0;background:linear-gradient(0deg,#102d2070,transparent 65%)}
.float-slow{animation:floatLeaf 6s ease-in-out infinite}
body.theme-night{--bg:#101d18;--ink:#e8f3eb;--text:#e8f3eb;background:radial-gradient(circle at 90% 0%,#244b37 0,transparent 30%),#101d18;color:#e8f3eb}
body.theme-night .cardx,body.theme-night .top,body.theme-night .sidebar,body.theme-night .feature-tile{background:#192b22;color:#e8f3eb;border-color:#2b4737}
body.theme-night .navlink{color:#c5d8c9}body.theme-night .navlink.active,body.theme-night .navlink:hover{background:#294735;color:#fff}
body.theme-night .muted{color:#afc4b4}body.theme-night .form-control,body.theme-night .form-select{background:#20372a;color:#f4fff6;border-color:#3c5b47}
body.theme-night .table{color:#e8f3eb}body.theme-night .mobilebar{background:#192b22;border-color:#2b4737}
body.theme-sunrise{--bg:#fff7ed;--ink:#402d1d;--text:#402d1d;background:radial-gradient(circle at 90% 0%,#ffe0bd 0,transparent 32%),#fff7ed}
body.theme-sunrise .cardx,body.theme-sunrise .top,body.theme-sunrise .sidebar,body.theme-sunrise .feature-tile{background:#fffdf9;border-color:#f3dfc9}
body.theme-midnight{--bg:#090f1e;--ink:#e8edff;--text:#e8edff;background:radial-gradient(circle at 85% 0%,#283d68 0,transparent 32%),#090f1e;color:#e8edff}
body.theme-midnight .cardx,body.theme-midnight .top,body.theme-midnight .sidebar,body.theme-midnight .feature-tile{background:#141f35;color:#e8edff;border-color:#2c3d5e}
body.theme-midnight .navlink{color:#c5d1ec}body.theme-midnight .navlink.active,body.theme-midnight .navlink:hover{background:#263b60;color:#fff}body.theme-midnight .form-control,body.theme-midnight .form-select{background:#1c2b47;color:#f4f6ff;border-color:#405477}body.theme-midnight .table{color:#e8edff}
body.theme-ocean{--bg:#071b25;--ink:#e1f7fa;--text:#e1f7fa;background:radial-gradient(circle at 90% 0%,#07566a 0,transparent 35%),#071b25;color:#e1f7fa}
body.theme-ocean .cardx,body.theme-ocean .top,body.theme-ocean .sidebar,body.theme-ocean .feature-tile{background:#0e2b38;color:#e1f7fa;border-color:#205365}body.theme-ocean .form-control,body.theme-ocean .form-select{background:#123746;color:#f0fcff;border-color:#326273}body.theme-ocean .table{color:#e1f7fa}
body.theme-charcoal{--bg:#17191d;--ink:#f0f0f0;--text:#f0f0f0;background:#17191d;color:#f0f0f0}
body.theme-charcoal .cardx,body.theme-charcoal .top,body.theme-charcoal .sidebar,body.theme-charcoal .feature-tile{background:#24282e;color:#f0f0f0;border-color:#3a414a}body.theme-charcoal .form-control,body.theme-charcoal .form-select{background:#30363e;color:#fff;border-color:#525b66}body.theme-charcoal .table{color:#f0f0f0}
body.theme-purple{--bg:#160e24;--ink:#f1e8ff;--text:#f1e8ff;background:radial-gradient(circle at 90% 0%,#53317c 0,transparent 32%),#160e24;color:#f1e8ff}
body.theme-purple .cardx,body.theme-purple .top,body.theme-purple .sidebar,body.theme-purple .feature-tile{background:#27183a;color:#f1e8ff;border-color:#493264}body.theme-purple .form-control,body.theme-purple .form-select{background:#35224c;color:#fff;border-color:#614780}body.theme-purple .table{color:#f1e8ff}
body.theme-forest{--bg:#07170f;--ink:#e5f7e9;--text:#e5f7e9;background:radial-gradient(circle at 90% 0%,#1d6038 0,transparent 32%),#07170f;color:#e5f7e9}
body.theme-forest .cardx,body.theme-forest .top,body.theme-forest .sidebar,body.theme-forest .feature-tile{background:#10271a;color:#e5f7e9;border-color:#285339}body.theme-forest .form-control,body.theme-forest .form-select{background:#193724;color:#fff;border-color:#376748}body.theme-forest .table{color:#e5f7e9}

@media(max-width:850px){.photo-banner{min-height:165px;padding:18px}}
@media(prefers-reduced-motion:reduce){.cardx{animation:none}}

@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation:none!important;transition:none!important}}
@media(max-width:850px){.main{padding:14px 12px 88px}.top{padding:12px;border-radius:14px}.cardx{padding:17px}.hero-panel{padding:22px}}

/* V3.4 premium experience: larger typography, animated navigation, photographic module covers */
:root{--font-ui:Manrope,Inter,'Noto Sans Kannada',sans-serif}
body{font-family:var(--font-ui);font-size:15px;line-height:1.62}
.sidebar{width:272px;padding:20px 14px;transform:translateZ(0);animation:sidebarEnter .65s cubic-bezier(.2,.8,.2,1) both}
.sidebar .navlink{animation:navIn .45s both;animation-delay:calc(var(--nav-i,0) * 12ms)}
@keyframes navIn{from{opacity:0;transform:translateX(-8px)}to{opacity:1;transform:translateX(0)}}
.sidebar-toggle{border:1px solid var(--line);background:#fff;border-radius:10px;padding:7px 10px;color:var(--forest)}
body.sidebar-collapsed .sidebar{width:82px}body.sidebar-collapsed .sidebar .navlink{font-size:0;text-align:center;padding:12px 5px}body.sidebar-collapsed .sidebar .brand{font-size:0}body.sidebar-collapsed .sidebar .brand:before{margin:0}body.sidebar-collapsed .main{margin-left:82px}
.font-switch{border:1px solid #d8e7da;border-radius:10px;padding:7px 8px;background:#fff;color:#245c3a;font-size:12px}
.photo-feature{min-height:155px;border-radius:18px;background-size:cover;background-position:center;position:relative;overflow:hidden;color:white;padding:18px;display:flex;align-items:end;box-shadow:0 12px 30px #173c2320;transition:transform .3s}
.photo-feature:hover{transform:translateY(-5px)}.photo-feature:before{content:"";position:absolute;inset:0;background:linear-gradient(0deg,#102b20df,transparent 85%)}.photo-feature>*{position:relative}

.main{margin-left:272px;padding:28px 32px;max-width:1800px}
.brand{font-size:24px;padding:10px 12px 18px}
.navlink{font-size:14px;font-weight:600;padding:11px 13px;margin:4px 0;position:relative;overflow:hidden;transition:transform .25s,background .25s,color .25s,box-shadow .25s}
.navlink:before{content:'';position:absolute;inset:0 auto 0 0;width:3px;background:#4b9b62;transform:scaleY(0);transition:transform .25s}
.navlink:hover{transform:translateX(5px);box-shadow:0 7px 18px #1b503014}
.navlink.active:before{transform:scaleY(1)}
.top h3{font-size:clamp(1.55rem,2.4vw,2.15rem);font-weight:800}
.cardx{padding:24px;border-radius:22px}
.cardx h5{font-size:1.22rem;font-weight:800}
label{font-size:14px;font-weight:700;margin-bottom:6px}
.form-control,.form-select{font-size:15px;min-height:46px}
.photo-banner{min-height:225px;border-radius:25px;padding:30px;margin-bottom:20px;animation:photoReveal .75s ease both}
.photo-banner h2{font-size:clamp(1.9rem,3.5vw,2.7rem);font-weight:800}
.module-cover{min-height:175px;margin:0 0 18px;border-radius:24px;display:flex;align-items:end;padding:24px;color:white;background-size:cover;background-position:center;position:relative;overflow:hidden;box-shadow:0 16px 36px #173c2322;animation:photoReveal .7s ease both}
.module-cover:before{content:'';position:absolute;inset:0;background:linear-gradient(90deg,#0c2b20dc,#0c2b2050 70%,#0c2b2010)}
.module-cover>*{position:relative;z-index:1}.module-cover h2{font-size:clamp(1.7rem,3vw,2.35rem);font-weight:800;margin:0}.module-cover p{margin:6px 0 0;color:#eaf5ec}
.cardx:hover{transform:translateY(-3px)}
.feature-tile{min-height:92px}
@keyframes sidebarEnter{from{opacity:0;transform:translateX(-18px)}to{opacity:1;transform:translateX(0)}}
@keyframes photoReveal{from{opacity:0;transform:translateY(14px) scale(.99)}to{opacity:1;transform:translateY(0) scale(1)}}
@media(max-width:850px){.sidebar{display:none}.main{margin:0;padding:14px 12px 88px}.photo-banner,.module-cover{min-height:165px;padding:18px}.cardx{padding:17px}}

body.sidebar-collapsed .main{margin-left:82px}@media(max-width:850px){body.sidebar-collapsed .main{margin-left:0}}

/* V3.7 PREMIUM BOTANICAL THEME */
:root{--forest:#073c28;--leaf:#77bd52;--gold:#e6b84a;--bg:#f5f2e7;--ink:#18291f;--line:#e4dfcb;--surface:#fffdf5;--surface2:#edf4e6}
body{background:radial-gradient(ellipse at 85% 0%,#e6efda 0,transparent 36%),#f5f2e7;color:#18291f}
.sidebar{width:272px;background:linear-gradient(180deg,rgba(3,43,28,.97),rgba(5,65,39,.97)),url('/static/smartagro-hero.png') center/cover;border-right:1px solid #d9b85c55;box-shadow:12px 0 36px #082b1c28;color:#f5f4df}
.sidebar:before{content:'';position:fixed;inset:0 auto 0 0;width:272px;pointer-events:none;background:linear-gradient(0deg,#032719d9,#073c2877 48%,#052d1fdd);z-index:-1}
.brand{color:#fff7d7;font-family:Georgia,serif;font-size:23px;letter-spacing:-.6px;text-shadow:0 2px 12px #0008;padding:12px 10px 20px;border-bottom:1px solid #d7b75a55;margin-bottom:12px}
.brand:before{content:'❧';background:linear-gradient(135deg,#c6ed79,#429a50);color:#073c28;box-shadow:0 5px 18px #a5db5c55;border:1px solid #e6d58b}
.brand small{color:#d8e9b4;font-family:Manrope,sans-serif;letter-spacing:.04em}
.navlink{color:#f1f4df!important;font-family:Manrope,sans-serif;font-weight:700!important;font-size:13px!important;padding:10px 12px!important;border:1px solid transparent;border-radius:12px;margin:3px 0!important;text-shadow:0 1px 4px #00190e}
.navlink:hover{background:#ffffff18!important;border-color:#d4bd6a66;transform:translateX(4px);box-shadow:0 6px 18px #001c123d}
.navlink.active{background:linear-gradient(100deg,#b5e45b,#4d9d3e)!important;color:#102e1d!important;border:1px solid #e4e89b;box-shadow:0 0 0 2px #8bc34a44,0 8px 22px #001c124d;text-shadow:none}
.navlink.active:before{display:none}
.sidebar hr{border-color:#d6c26b66}
.sidebar .navlink:last-child{color:#ffe4c2!important}
.main{margin-left:272px;max-width:1900px;padding:25px 30px}
.top{background:#fffdf2e8;border:1px solid #e7dfc5;box-shadow:0 9px 30px #493d1910;backdrop-filter:blur(14px)}
.top h3,h1,h2,h3,h4,h5{font-family:Georgia,'Times New Roman',serif;letter-spacing:-.035em}
.top h3{font-family:Manrope,sans-serif;font-weight:850}
.cardx{background:linear-gradient(145deg,#fffef8,#f8f5e9);border:1px solid #e5dfc9;box-shadow:0 8px 24px #4a3c1710, inset 0 1px #fff;border-radius:20px}
.cardx h5{font-family:Manrope,sans-serif;font-weight:850;color:#17452f}
.metric{background:linear-gradient(120deg,#124b31,#78a83c);-webkit-background-clip:text;background-clip:text}
.feature-tile{background:linear-gradient(135deg,#fffef7,#f0f4e7);border-color:#e6e0cb}
.feature-icon{background:linear-gradient(135deg,#e7f3d8,#f6e8bb);box-shadow:inset 0 0 0 1px #fff}
.hero-panel{background:linear-gradient(90deg,#062c1ee8,#124a2c88),url('/static/smartagro-hero.png') center 52%/cover;min-height:260px;display:flex;align-items:center;box-shadow:0 18px 45px #173c2333;animation:heroDrift 24s ease-in-out infinite alternate}
.hero-panel:after{background:radial-gradient(ellipse at center,#d2ef7a35,transparent 68%)}
.dashboard-hero-photo{background:url('/static/smartagro-hero.png') center/cover;animation:heroDrift 24s ease-in-out infinite alternate}
@keyframes heroDrift{from{background-position:48% 50%}to{background-position:58% 54%}}
.module-cover{border:1px solid #d6c783;box-shadow:0 15px 36px #173c2325}
.photo-feature{border:1px solid #d8c98b}
.btn-green{background:linear-gradient(120deg,#0b5736,#69a83f);color:#fff}
.theme-switch,.font-switch{background:#fffdf2;border-color:#e0d5ae;color:#17452f}
.table{--bs-table-color:#23392a}
.result-crop-card{display:grid;grid-template-columns:155px minmax(0,1fr);gap:16px;padding:14px;border:1px solid #e4dfca;border-radius:17px;background:linear-gradient(130deg,#fffef8,#f0f5e8);margin:12px 0;box-shadow:0 6px 20px #183d2510}
.result-crop-card img{width:100%;height:142px;object-fit:cover;border-radius:13px}
.result-crop-card h5{margin:2px 0 6px;font-family:Manrope,sans-serif;font-weight:850}
.crop-proof{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0}.crop-proof span{font-size:11px;font-weight:800;padding:5px 9px;border-radius:99px;background:#e8f1dd;color:#245332}
.gw-stat{padding:13px;border-radius:14px;background:linear-gradient(135deg,#e7f1dc,#edf5fb);border:1px solid #dce8d7;height:100%}
.gw-stat b{font-size:21px;color:#15543a;display:block}
.gw-chart{height:290px;position:relative}
@media(max-width:850px){.sidebar{display:none}.main{margin:0;padding:14px 12px 88px}.result-crop-card{grid-template-columns:105px minmax(0,1fr)}.result-crop-card img{height:125px}}


/* V4.5 — animated intelligence cards and accessible motion */
.intel-results{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:18px;margin-top:18px}
.crop-result{position:relative;overflow:hidden;border:1px solid #dce8d9;border-radius:22px;padding:0;margin:0;background:linear-gradient(145deg,#fffef9 0%,#f1f7ee 100%);box-shadow:0 12px 34px #173c2310;transition:transform .35s cubic-bezier(.2,.8,.2,1),box-shadow .35s,border-color .35s;animation:smartCardIn .72s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--card-index,0)*85ms)}
.crop-result:hover{transform:translateY(-7px);box-shadow:0 22px 46px #173c2320;border-color:#9dc49a}
.crop-result:before{content:"";position:absolute;inset:0 0 auto;height:4px;background:linear-gradient(90deg,#1e6944,#8dbd5c,#e6b84a);z-index:3}
.crop-result-head{display:grid;grid-template-columns:minmax(190px,42%) minmax(0,1fr);gap:20px;padding:20px 20px 16px;align-items:center}
.crop-result-photo{height:184px;min-height:184px;border-radius:18px;overflow:hidden;position:relative;background:radial-gradient(circle at 70% 20%,#d5edb6,#83b96e 55%,#235d3c);display:grid;place-items:center;color:white;isolation:isolate}
.crop-result-photo img{width:100%;height:100%;object-fit:cover;object-position:center center;display:block;image-rendering:auto;backface-visibility:hidden;transition:transform .45s cubic-bezier(.2,.8,.2,1)}
.crop-result:hover .crop-result-photo img{transform:scale(1.08)}
.crop-result-photo .photo-fallback{font-size:46px;filter:drop-shadow(0 6px 8px #143c2540)}
.crop-result-photo .photo-label{position:absolute;bottom:7px;left:8px;right:8px;text-align:center;font-size:9px;letter-spacing:.08em;text-transform:uppercase;color:#fff;background:#092d1d9c;border-radius:99px;padding:4px}
.crop-result-title{font-size:1.24rem;font-weight:850;letter-spacing:-.04em;color:#153d2b}
.crop-result-score{display:flex;align-items:baseline;gap:4px;color:#1c7547;font-weight:900;font-size:2rem;line-height:1.05}
.crop-result-score small{font-size:.8rem;color:#718174;font-weight:700}
.crop-score-caption{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:#718174;font-weight:800}
.crop-result-body{padding:0 19px 19px}
.crop-meter{height:10px;border-radius:99px;background:#e3ecdf;overflow:hidden;box-shadow:inset 0 1px 3px #163c2410}
.crop-meter span{height:100%;display:block;border-radius:99px;background:linear-gradient(90deg,#2c8755,#9bc75b);transform-origin:left;animation:smartMeter 1.2s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(.25s + var(--card-index,0)*85ms)}
.crop-facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-top:14px}
.crop-fact{background:#ffffffb8;border:1px solid #e4eddf;border-radius:13px;padding:10px;min-width:0;transition:background .2s,transform .2s}
.crop-fact:hover{background:#edf6e8;transform:translateY(-2px)}
.crop-fact small{display:block;color:#718174;font-size:.68rem;font-weight:700;letter-spacing:.02em}
.crop-fact b{display:block;font-size:.82rem;color:#234a32;overflow-wrap:anywhere;margin-top:2px}
.crop-proof{display:flex;flex-wrap:wrap;gap:7px;margin:11px 0}
.crop-proof span{font-size:10px;font-weight:800;padding:6px 10px;border-radius:99px;background:#e5f1df;color:#245332;border:1px solid #d6e7d0}
.crop-reasons{padding:12px 13px;background:#edf5e9;border-radius:13px;border:1px solid #dfebd8;margin-top:12px}
.crop-result details{margin-top:12px;padding:10px 12px;border:1px solid #e2ebde;border-radius:13px;background:#ffffff9c}
.crop-result summary{cursor:pointer;font-weight:800;color:#276442}
.crop-result .market-note{background:#f8f4e7;border:1px solid #eee4c7;border-radius:12px;padding:11px;margin-top:12px}
@keyframes smartCardIn{from{opacity:0;transform:translateY(20px) scale(.985);filter:blur(3px)}to{opacity:1;transform:translateY(0) scale(1);filter:blur(0)}}
@keyframes smartMeter{from{transform:scaleX(.02)}to{transform:scaleX(1)}}
@media(max-width:700px){.crop-result-head{grid-template-columns:1fr;gap:14px;padding:15px 15px 12px}.crop-result-photo{height:210px;min-height:210px}}
@media(min-width:701px) and (max-width:980px){.crop-result-head{grid-template-columns:minmax(150px,40%) minmax(0,1fr);gap:14px}.crop-result-photo{height:165px;min-height:165px}}
@media(max-width:600px){.crop-result-head{grid-template-columns:100px minmax(0,1fr);gap:12px;padding:15px 14px 12px}.crop-result-photo{height:104px}.crop-result-body{padding:0 14px 15px}.crop-facts{grid-template-columns:repeat(2,minmax(0,1fr))}.crop-result-title{font-size:1.08rem}}
@media(prefers-reduced-motion:reduce){.crop-result,.crop-meter span{animation:none!important}.crop-result,.crop-result-photo img,.crop-fact{transition:none!important}.crop-result:hover{transform:none}}


/* V4.11 visual redesign — photographic, editorial and farmer-first */
.module-cover-photo{min-height:245px!important;display:flex!important;align-items:center!important;background-size:cover!important;background-position:center 48%!important;border-radius:28px!important;overflow:hidden!important;position:relative!important;isolation:isolate!important;margin:0 0 26px!important;padding:30px 34px!important;box-shadow:0 22px 55px rgba(8,45,27,.19)!important;border:1px solid rgba(255,255,255,.4)!important}
.module-cover-photo:after{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(0deg,rgba(0,0,0,.28),transparent 65%);pointer-events:none}
.module-cover-copy{max-width:650px;animation:agroReveal .75s cubic-bezier(.2,.8,.2,1) both}
.module-cover-copy h2{font-size:clamp(2rem,4vw,3.15rem)!important;line-height:1.04!important;font-weight:900!important;color:#fff!important;letter-spacing:-.045em!important;text-shadow:0 3px 18px #001d12a8!important;margin:12px 0!important}
.module-cover-copy p{font-size:1.08rem!important;color:#f4fff4!important;max-width:540px;margin:0!important;text-shadow:0 2px 9px #001d1280}
.cover-caption{display:inline-flex;margin-top:18px;padding:8px 13px;border:1px solid #ffffff70;border-radius:99px;background:#ffffff20;color:#fff;font-size:.68rem;font-weight:850;letter-spacing:.11em;backdrop-filter:blur(12px)}
.dashboard-hero-photo{height:225px!important;background-image:linear-gradient(0deg,#052d1c22,#052d1c00),url('/static/farmer-field.webp')!important;background-position:center!important;background-size:cover!important;border:1px solid #ffffff70!important}
.hero-panel{border-radius:30px!important;overflow:hidden!important;box-shadow:0 24px 60px rgba(4,47,28,.22)!important;position:relative!important}
.hero-panel h1{font-size:clamp(2.2rem,4vw,3.7rem)!important;line-height:1.03!important;letter-spacing:-.05em!important;text-shadow:0 3px 24px #001b1090!important}
.cardx,.stat-card,.feature-tile,.photo-feature,.crop-photo{border-radius:22px!important;transition:transform .35s cubic-bezier(.2,.8,.2,1),box-shadow .35s,border-color .35s!important}
.cardx{box-shadow:0 8px 26px rgba(19,54,31,.055)!important;border:1px solid rgba(34,88,48,.10)!important}
.cardx:hover,.stat-card:hover{transform:translateY(-5px)!important;box-shadow:0 18px 42px rgba(20,68,37,.12)!important}
.feature-tile{min-height:92px!important;background:linear-gradient(135deg,#fff,#f2f8ef)!important;border:1px solid #dcebd9!important;box-shadow:0 6px 18px #153d2410!important}
.feature-tile:hover{transform:translateY(-5px) scale(1.012)!important;box-shadow:0 16px 32px #153d2420!important;border-color:#8fbd83!important}
.photo-feature{min-height:205px!important;background-size:cover!important;background-position:center!important;overflow:hidden!important;position:relative!important;box-shadow:0 14px 30px #123d2526!important}
.photo-feature:before{content:"";position:absolute;inset:0;background:linear-gradient(0deg,rgba(2,25,16,.88),rgba(2,25,16,.05) 78%);transition:opacity .3s}
.photo-feature:hover{transform:translateY(-7px) scale(1.015)!important;box-shadow:0 22px 42px #123d2540!important}
.photo-feature>div{position:relative;z-index:1;padding:18px}
.photo-feature h5{font-size:1.22rem!important;font-weight:850!important;text-shadow:0 2px 12px #001b10}
.crop-photo{min-height:180px!important;background-size:cover!important;background-position:center!important;position:relative!important;overflow:hidden!important;box-shadow:0 10px 28px #173e2520!important}
.crop-photo:after{content:"";position:absolute;inset:35% 0 0;background:linear-gradient(transparent,#001d12c9)}
.crop-photo span{position:absolute!important;z-index:1!important;left:17px!important;bottom:15px!important;color:#fff!important;font-size:1.05rem!important;font-weight:850!important;text-shadow:0 2px 10px #00190f}
.stat-card{background:linear-gradient(145deg,#fff,#f2f8ef)!important;border:1px solid #e0ecdc!important;position:relative;overflow:hidden}
.stat-card:after{content:"";position:absolute;width:110px;height:110px;border-radius:50%;right:-45px;top:-45px;background:radial-gradient(circle,#d8ebcfaa,transparent 70%);pointer-events:none}
.dashboard-grid{gap:20px!important}
@keyframes agroReveal{from{opacity:0;transform:translateY(18px);filter:blur(3px)}to{opacity:1;transform:translateY(0);filter:blur(0)}}
@media(max-width:700px){.module-cover-photo{min-height:185px!important;padding:22px 19px!important;border-radius:20px!important}.cover-caption{font-size:.58rem}.dashboard-hero-photo{height:155px!important}.photo-feature{min-height:165px!important}}
@media(prefers-reduced-motion:reduce){.module-cover-copy{animation:none!important}.cardx,.stat-card,.feature-tile,.photo-feature{transition:none!important}}


/* V4.12 — distinct workspace compositions, not just recoloured cards */
.main[data-page="dashboard"]{max-width:1800px;padding:28px clamp(16px,2.4vw,42px)}
.main[data-page="dashboard"] .hero-panel{min-height:310px;padding:clamp(26px,4vw,52px);display:flex;align-items:center;background:linear-gradient(100deg,#073b2aee 0%,#0c593bdc 54%,#164e34a8 100%),url('/static/farmer-field.webp') center 46%/cover;box-shadow:0 24px 65px #123d2933}
.main[data-page="dashboard"] .dashboard-hero-photo{height:250px;background-image:url('/static/farmer-tablet.webp')!important;background-position:center 36%!important;border-radius:26px}
.main[data-page="dashboard"] .stat-card{min-height:142px;padding:23px;background:linear-gradient(145deg,#fff 0%,#f0f7ed 100%);border-radius:22px}
.main[data-page="dashboard"] .dashboard-grid{grid-template-columns:minmax(0,1.55fr) minmax(280px,.8fr);gap:22px}
.main[data-page="weather-insights"] .module-cover{min-height:250px;background-position:center 42%;border-radius:28px;box-shadow:0 20px 48px #174b3522}
.main[data-page="weather-insights"] .module-cover:after{content:'7-DAY LOCAL FORECAST  •  FARM WEATHER';position:absolute;right:24px;bottom:22px;color:#fff;font-size:11px;font-weight:800;letter-spacing:.16em}
.main[data-page="weather-insights"] .cardx{border-radius:24px;padding:clamp(20px,2.3vw,30px)}
.main[data-page="weather-insights"] .cardx:nth-of-type(2){background:linear-gradient(135deg,#fff 0%,#edf6ff 100%);border-color:#d8e8f5}
.main[data-page="weather-insights"] .metric{font-size:clamp(30px,3vw,44px);color:#143b56;background:none;-webkit-text-fill-color:currentColor}
.main[data-page="weather-insights"] .table-responsive{border:1px solid #dce8ef;border-radius:16px;padding:8px;background:#fff}
.main[data-page="groundwater-intelligence"] .module-cover{min-height:220px;background-position:center 58%;border-radius:26px}
.main[data-page="groundwater-intelligence"] #gwmap{height:clamp(390px,54vh,650px)!important;border:7px solid #fff!important;border-radius:24px!important;box-shadow:0 18px 48px #153d2520}
.main[data-page="groundwater-intelligence"] .gw-stat{min-height:120px;border-radius:18px;background:linear-gradient(145deg,#fff,#edf7f0);padding:18px;border:1px solid #dcebe0}
.main[data-page="groundwater-intelligence"] .gw-chart{height:330px!important;padding:18px;border-radius:22px;background:#fff;border:1px solid #e2ece4}
.main[data-page="market-prices"] .module-cover{min-height:230px;background-position:center 50%;border-radius:26px}
.main[data-page="market-prices"] .cardx:first-of-type{background:linear-gradient(145deg,#102c24,#1d4a37);color:#fff;border:1px solid #2e634a;box-shadow:0 20px 45px #102c242b}
.main[data-page="market-prices"] .cardx:first-of-type .muted{color:#d2e7d9}
.main[data-page="market-prices"] .cardx:first-of-type .form-control{background:#fff;color:#172b22}
.main[data-page="market-prices"] .cardx:last-of-type{border-radius:22px;overflow:hidden}
.main[data-page="market-prices"] .table{font-variant-numeric:tabular-nums}
.main[data-page="market-prices"] .table thead th{position:sticky;top:0;background:#eaf3e9;color:#163c2b;font-size:.78rem;text-transform:uppercase;letter-spacing:.06em}
.main[data-page="ai-crop-doctor"] .module-cover{min-height:245px;border-radius:26px;background-position:center 48%}
.main[data-page="ai-crop-doctor"] .cardx{border-radius:24px;padding:clamp(20px,2.4vw,32px)}
.main[data-page="ai-crop-doctor"] form{display:grid;grid-template-columns:minmax(0,1fr) minmax(280px,.85fr);gap:18px;align-items:start}
.main[data-page="ai-crop-doctor"] input[type=file]{min-height:120px;padding:28px;border:2px dashed #8ab998;background:#f2f8f2;border-radius:18px;width:100%}
.main[data-page="ai-crop-doctor"] img{max-width:100%;border-radius:20px;box-shadow:0 14px 36px #183c2420}
.main[data-page="smart-irrigation"] .module-cover{min-height:230px;background-position:center 50%;border-radius:26px}
.main[data-page="smart-irrigation"] .cardx{border-radius:22px}
.main[data-page="fertilizer-advisor"] .module-cover,.main[data-page="seed-selection"] .module-cover,.main[data-page="crop-rotation"] .module-cover,.main[data-page="intercropping"] .module-cover{min-height:215px;border-radius:24px}
.main[data-page="fertilizer-advisor"] .cardx,.main[data-page="seed-selection"] .cardx,.main[data-page="crop-rotation"] .cardx,.main[data-page="intercropping"] .cardx{border-radius:21px}
.main[data-page="weather-insights"] .cardx,.main[data-page="groundwater-intelligence"] .cardx,.main[data-page="market-prices"] .cardx,.main[data-page="ai-crop-doctor"] .cardx{animation:workspaceEnter .55s ease both}
@keyframes workspaceEnter{from{opacity:0;transform:translateY(14px) scale(.99)}to{opacity:1;transform:translateY(0) scale(1)}}
@media(max-width:850px){.main[data-page="dashboard"] .dashboard-grid{grid-template-columns:1fr}.main[data-page="ai-crop-doctor"] form{grid-template-columns:1fr}.main[data-page="dashboard"] .dashboard-hero-photo{height:170px}}
@media(prefers-reduced-motion:reduce){.main[data-page] .cardx{animation:none!important}}

/* Agro Sphere brand identity */
.brand{display:flex;align-items:center;gap:10px;font-family:Manrope,sans-serif!important;font-size:19px!important;letter-spacing:-.5px!important;padding:12px 8px 18px!important}
.brand:before{display:none!important;content:none!important}

.brand-name{display:block;color:#fff!important;font-weight:850;line-height:1.05}
.brand small{display:block;margin-top:5px;font-size:9px!important;line-height:1.3;letter-spacing:.07em;text-transform:uppercase}


.brand{gap:11px!important}.brand-logo{width:48px;height:48px;object-fit:contain;border-radius:10px;background:#fff;flex:0 0 48px}.brand-name{font-size:17px;letter-spacing:.02em}.brand small{font-size:9px!important}
.agro-intro{position:fixed;inset:0;z-index:99999;display:grid;place-items:center;overflow:hidden;background:radial-gradient(ellipse at 50% 70%,#17683d 0%,#07351f 48%,#03190f 100%);animation:intro-out .8s ease 5.2s forwards;pointer-events:auto}
.agro-intro-video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#03190f}.agro-intro:before{display:none;content:"";position:absolute;width:min(76vw,70vh);aspect-ratio:1;border:1px solid #b9e9a855;border-radius:50%;box-shadow:0 0 55px #8edc6b55,inset 0 0 45px #71c95b22;animation:intro-globe 6s ease-in-out both}
.agro-intro:after{display:none;content:"";position:absolute;left:-15%;right:-15%;bottom:8%;height:38%;border-radius:50% 50% 0 0;background:repeating-linear-gradient(168deg,transparent 0 22px,#b5dc6333 24px 27px,transparent 29px 46px),linear-gradient(0deg,#092e1c,#1c8044 70%,transparent);transform:perspective(500px) rotateX(48deg);animation:intro-fields 6s ease both}
.agro-intro-inner{position:relative;z-index:2;display:flex;flex-direction:column;align-items:center;text-align:center;padding:20px;animation:intro-brand 6s ease both}.agro-intro-logo{width:clamp(170px,28vw,270px);height:auto;object-fit:contain;border-radius:18px;box-shadow:0 15px 60px #0005;background:#fff}.agro-intro-title{margin:18px 0 0;color:#fff;font-weight:900;letter-spacing:.12em;font-size:clamp(25px,5vw,48px);text-shadow:0 4px 24px #0008}.agro-intro-tagline{color:#f4d36d;font-size:clamp(12px,2vw,17px);letter-spacing:.08em;margin-top:7px}.agro-intro-orbit{position:absolute;width:min(86vw,78vh);aspect-ratio:1;border:2px solid #d6ee8b77;border-radius:50%;animation:intro-orbit 6s linear both;box-shadow:0 0 30px #a9e66a44}
@keyframes intro-globe{0%{transform:scale(.25) rotate(-35deg);opacity:0}25%{opacity:1}65%{transform:scale(1.05) rotate(25deg)}100%{transform:scale(1.12) rotate(50deg);opacity:.5}}
@keyframes intro-fields{0%,30%{opacity:0;transform:perspective(500px) rotateX(65deg) translateY(35%)}65%,100%{opacity:1;transform:perspective(500px) rotateX(48deg) translateY(0)}}
@keyframes intro-brand{0%,55%{opacity:0;transform:translateY(24px) scale(.88)}75%,100%{opacity:1;transform:translateY(0) scale(1)}}
@keyframes intro-orbit{0%,55%{opacity:0;transform:scale(.4) rotate(0)}75%,100%{opacity:1;transform:scale(1) rotate(180deg)}}
@keyframes intro-out{0%{opacity:1;visibility:visible}100%{opacity:0;visibility:hidden;pointer-events:none}}
@media(max-width:700px){.brand-logo{width:42px;height:42px;flex-basis:42px}.agro-intro-logo{width:min(58vw,230px)}.agro-intro:before{width:78vw}.agro-intro-orbit{width:90vw}}
@media(prefers-reduced-motion:reduce){.agro-intro{animation:intro-out .2s ease 1.5s forwards}.agro-intro:before,.agro-intro:after,.agro-intro-inner,.agro-intro-orbit{animation:none}}
/* V4.53 responsive header and animated sign-in */
@media(max-width:850px){.main{width:100%;max-width:100%;min-width:0;margin:0;padding:12px 10px 86px;overflow-x:hidden}.top{width:100%;max-width:100%;min-width:0;display:flex;flex-wrap:wrap;gap:9px;align-items:center;padding:12px;margin:0 0 16px}.top>*{min-width:0;max-width:100%}.top h1,.top h2,.top h3{font-size:clamp(1.35rem,5vw,1.9rem);overflow-wrap:anywhere}.top .form-select,.top select{width:auto;max-width:42vw;min-width:0;font-size:14px}.top .user-profile,.top .profile-menu,.top .user-name{max-width:100%;overflow-wrap:anywhere}.top .d-flex{flex-wrap:wrap;min-width:0;gap:7px!important}.cardx{min-width:0;padding:15px;border-radius:16px}.row{--bs-gutter-x:.7rem;margin-left:calc(var(--bs-gutter-x)*-.5);margin-right:calc(var(--bs-gutter-x)*-.5)}.table-responsive{max-width:100%;overflow-x:auto}img,video,canvas,svg{max-width:100%}}
@media(max-width:520px){.main{padding-left:9px;padding-right:9px}.top{border-radius:15px}.top .form-select,.top select{max-width:38vw}.top .btn,.top button{max-width:100%;white-space:normal}.metric{font-size:25px}h1{font-size:clamp(1.55rem,7vw,2rem)}h2{font-size:1.4rem}.mobilebar{padding-bottom:max(9px,env(safe-area-inset-bottom))}}
.login-stage{position:relative;isolation:isolate;min-height:calc(100dvh - 90px);display:grid;place-items:center;padding:26px 12px;overflow:hidden;border-radius:24px;background:radial-gradient(circle at 50% 10%,#236c46 0,#0c3a28 45%,#061f17 100%)}.login-stage:before,.login-stage:after{content:"";position:absolute;z-index:-1;border:1px solid #d4e9a933;border-radius:50%;width:min(75vw,620px);aspect-ratio:1;animation:loginOrbit 22s linear infinite}.login-stage:after{width:min(95vw,780px);animation-duration:32s;animation-direction:reverse;border-style:dashed}.login-float{position:absolute;color:#d6efaa99;font-size:clamp(20px,4vw,38px);animation:loginFloat 7s ease-in-out infinite;pointer-events:none}.login-float:nth-child(2){top:12%;left:12%;animation-delay:-1s}.login-float:nth-child(3){top:18%;right:13%;animation-delay:-3s}.login-float:nth-child(4){bottom:18%;left:9%;animation-delay:-2s}.login-float:nth-child(5){bottom:12%;right:12%;animation-delay:-4s}.login-float:nth-child(6){top:48%;left:4%;animation-delay:-5s}.login-float:nth-child(7){top:53%;right:5%;animation-delay:-2.5s}.login-card{width:min(100%,440px);padding:clamp(22px,5vw,38px);border:1px solid #d9f0d655;border-radius:24px;background:#ffffffef;box-shadow:0 25px 90px #00180f88;backdrop-filter:blur(18px);animation:loginCardIn .8s cubic-bezier(.2,.8,.2,1) both}.login-card .form-control{min-height:48px}.login-brand{display:flex;align-items:center;justify-content:center;gap:12px;margin-bottom:18px}.login-brand img{width:76px;height:76px;object-fit:contain;border-radius:16px;background:#fff}@keyframes loginOrbit{to{transform:rotate(360deg)}}@keyframes loginFloat{0%,100%{transform:translateY(0) rotate(-8deg);opacity:.45}50%{transform:translateY(-22px) rotate(12deg);opacity:1}}@keyframes loginCardIn{from{opacity:0;transform:translateY(24px) scale(.97)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.login-stage:before,.login-stage:after,.login-float,.login-card{animation:none!important}}
</style><link rel="stylesheet" href="/static/smartagro-design-system.css?v=4.52.0"></head><body>
{% if user %}<div class="agro-intro" id="agroIntro" aria-label="AGRO SPHERE six-second app introduction"><video class="agro-intro-video" autoplay muted playsinline preload="auto"><source src="{{url_for('static',filename='agro-sphere-intro-mobile.mp4')}}" type="video/mp4" media="(max-width:700px)"><source src="{{url_for('static',filename='agro-sphere-intro-desktop.mp4')}}" type="video/mp4" media="(min-width:701px)"></video></div><script>(function(){const intro=document.getElementById('agroIntro');if(!intro)return;try{if(sessionStorage.getItem('agroSphereIntroSeen')){intro.remove();return;}sessionStorage.setItem('agroSphereIntroSeen','1');}catch(e){}const video=intro.querySelector('video');video?.addEventListener('ended',()=>intro.remove(),{once:true});setTimeout(()=>intro.remove(),6300);})();</script>{% endif %}
<aside class="sidebar" id="mobileDrawer"><div class="brand"><img src="{{url_for('static',filename='agro-sphere-logo.webp')}}" alt="AGRO SPHERE logo" class="brand-logo"><span><span class="brand-name">AGRO SPHERE</span><small>Smart Farming. Smarter Future.</small></span></div>
<div class="nav-search-wrap"><input id="navSearch" class="nav-search" type="search" placeholder="Search all modules…" aria-label="Search navigation modules"><span class="nav-search-hint">⌕</span></div>
{% set nav_icons = {'Dashboard':'⌂','My Farms':'♧','Satellite Land Mapping':'▧','Groundwater Intelligence':'≋','Crop Recommendation':'❀','Crop Comparison':'⚖','What-If Simulator':'◈','AI Crop Doctor':'✚','Weather & Climate':'☼','Smart Irrigation':'♧','Fertilizer Advisor':'✿','Seed Selection':'❋','Crop Rotation':'⟳','Intercropping':'♣','Market Prices':'▥','Government Schemes':'☆','Crop Insurance':'⬡','AI Farming Assistant':'✧','Community Hub':'♧','Reports':'▤','Settings':'⚙'} %}{% for n in nav %}<a class="navlink {% if title==n %}active{% endif %}" style="--nav-i:{{loop.index0}}" href="{{url_for(endpoints[n])}}"><span style="display:inline-block;width:24px;font-size:17px;color:#d7e99b">{{nav_icons.get(n,'✦')}}</span>{{tr(n)}}</a>{% endfor %}
<hr><a class="navlink" href="{{url_for('logout')}}">↪ {{tr('Logout')}}</a>
</aside><button class="mobile-drawer-backdrop" id="mobileDrawerBackdrop" type="button" aria-label="Close navigation menu" tabindex="-1"></button><main class="main" data-page="{{title|lower|replace(' ','-')}}" data-path="{{request.path}}"><div class="top"><div class="d-flex align-items-center gap-2"><button class="sidebar-toggle" id="sidebarToggle" type="button" title="Open navigation menu" aria-label="Open navigation menu" aria-controls="mobileDrawer" aria-expanded="false">☰</button><div><div class="muted">SMART FARMING INTELLIGENCE</div><h3 class="fw-bold mb-0">{{tr(title)}}</h3></div></div><div class="d-flex gap-2 align-items-center"><a class="btn btn-sm btn-outline-success" href="/language/en">EN</a><a class="btn btn-sm btn-outline-success" href="/language/kn">ಕನ್ನಡ</a><select class="theme-switch" id="themeToggle" aria-label="Choose colour theme"><option value="">Default</option><option value="theme-night">Night Green</option><option value="theme-midnight">Midnight Blue</option><option value="theme-ocean">Deep Ocean</option><option value="theme-charcoal">Charcoal</option><option value="theme-purple">Royal Purple</option><option value="theme-forest">Forest Green</option><option value="theme-sunrise">Sunrise</option></select><select class="font-switch" id="fontChoice" aria-label="Choose app font"><option value="Manrope">Manrope</option><option value="Inter">Inter</option><option value="Nunito">Nunito</option><option value="Poppins">Poppins</option><option value="Roboto">Roboto</option><option value="Lato">Lato</option><option value="Source Sans 3">Source Sans 3</option><option value="Montserrat">Montserrat</option><option value="Open Sans">Open Sans</option><option value="Noto Sans">Noto Sans</option><option value="Noto Serif">Noto Serif</option><option value="Noto Sans Kannada">Noto Sans Kannada</option><option value="Noto Sans Devanagari">Noto Sans Devanagari</option><option value="Noto Sans Tamil">Noto Sans Tamil</option><option value="Noto Sans Telugu">Noto Sans Telugu</option><option value="Noto Sans Malayalam">Noto Sans Malayalam</option></select>{% if user %}<a class="badge text-bg-light text-decoration-none p-2" href="{{url_for('profile')}}">👤 {{user['name']}}</a>{% else %}<span class="badge text-bg-light">Guest</span>{% endif %}</div></div>
{% with msgs=get_flashed_messages(with_categories=true) %}{% for cat,msg in msgs %}<div class="alert alert-{{cat}} alert-dismissible">{{msg}}<button class="btn-close" data-bs-dismiss="alert"></button></div>{% endfor %}{% endwith %}
{% if title not in ['Login','Register','Welcome','Market Prices','Government Schemes','Crop Insurance'] %}{% set photo_map = {'Dashboard':'section-01.webp','My Farms':'section-02.webp','Saved Results':'section-03.webp','Satellite Land Mapping':'section-04.webp','Groundwater Intelligence':'section-05.webp','Crop Recommendation':'section-06.webp','Crop Comparison':'section-07.webp','What-If Simulator':'section-08.webp','AI Crop Doctor':'section-09.webp','Weather & Climate':'section-11.webp','Smart Irrigation':'section-13.webp','Fertilizer Advisor':'section-14.webp','Seed Selection':'section-15.webp','Crop Rotation':'section-16.webp','Intercropping':'section-17.webp','Market Prices':'section-22.webp','Government Schemes':'section-25.webp','Crop Insurance':'section-31.webp','AI Farming Assistant':'section-32.webp','Community Hub':'section-33.webp','Reports':'section-34.webp','Settings':'section-38.webp','AgriRent':'section-39.webp'} %}<section class="module-cover module-cover-photo section-photo-cover"><img class="section-photo-image" src="{{url_for('static', filename='section-photos/' + photo_map.get(title, 'section-02.webp'))}}" alt="{{title}} — agricultural field photograph" loading="eager" decoding="async" onerror="this.classList.add('section-photo-missing')"><div class="module-cover-copy"><div class="small text-uppercase fw-bold cover-eyebrow">SMARTAGRO · FARMER INTELLIGENCE</div><h2>{{tr(title)}}</h2><p>Field-ready insights, visual tools and practical decisions for your farm.</p><span class="cover-caption">GROW SMART · SAVE RESOURCES · PROSPER TOGETHER</span></div><div class="cover-orbit" aria-hidden="true"><span>🌱</span></div></section>{% endif %}{{body|safe}}</main>{% if user %}<nav class="mobilebar">{% for n in ["Dashboard","My Farms","Crop Recommendation","AI Farming Assistant"] %}<a href="{{url_for(endpoints[n])}}">✦<br>{{tr(n)}}</a>{% endfor %}</nav>{% endif %}
<script defer src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script><script defer src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script><script>
(()=>{const input=document.getElementById('navSearch');if(!input)return;const links=[...document.querySelectorAll('.sidebar .navlink')];input.addEventListener('input',()=>{const q=input.value.trim().toLocaleLowerCase();links.forEach(a=>{a.hidden=!!q&&!a.textContent.toLocaleLowerCase().includes(q);});});input.addEventListener('keydown',e=>{if(e.key==='Escape'){input.value='';input.dispatchEvent(new Event('input'));input.blur();}});})();
</script>
<script>
(()=>{const themes=['','theme-night','theme-midnight','theme-ocean','theme-charcoal','theme-purple','theme-forest','theme-sunrise'];const apply=(value)=>{themes.forEach(t=>{if(t)document.body.classList.remove(t)});if(value)document.body.classList.add(value);try{localStorage.setItem('smartagro-theme',value)}catch(e){}};let saved='';try{saved=localStorage.getItem('smartagro-theme')||''}catch(e){};apply(saved);const picker=document.getElementById('themeToggle');if(picker){picker.value=themes.includes(saved)?saved:'';picker.addEventListener('change',()=>apply(picker.value));}})();
const st=document.getElementById('sidebarToggle');const drawer=document.getElementById('mobileDrawer');const backdrop=document.getElementById('mobileDrawerBackdrop');const isMobile=()=>window.matchMedia('(max-width:850px)').matches;const closeMobileDrawer=()=>{document.body.classList.remove('mobile-drawer-open');if(st){st.setAttribute('aria-expanded','false');st.setAttribute('aria-label','Open navigation menu');st.title='Open navigation menu';}};const openMobileDrawer=()=>{document.body.classList.add('mobile-drawer-open');if(st){st.setAttribute('aria-expanded','true');st.setAttribute('aria-label','Close navigation menu');st.title='Close navigation menu';}};if(st)st.onclick=()=>{if(isMobile()){document.body.classList.contains('mobile-drawer-open')?closeMobileDrawer():openMobileDrawer();}else{document.body.classList.toggle('sidebar-collapsed');try{localStorage.setItem('smartagro-sidebar',document.body.classList.contains('sidebar-collapsed')?'1':'0')}catch(e){}}};if(backdrop)backdrop.addEventListener('click',closeMobileDrawer);if(drawer)drawer.querySelectorAll('a.navlink').forEach(a=>a.addEventListener('click',()=>{if(isMobile())closeMobileDrawer();}));document.addEventListener('keydown',e=>{if(e.key==='Escape'&&document.body.classList.contains('mobile-drawer-open')){closeMobileDrawer();st?.focus();}});window.addEventListener('resize',()=>{if(!isMobile())closeMobileDrawer();});try{if(localStorage.getItem('smartagro-sidebar')==='1')document.body.classList.add('sidebar-collapsed');const fs=document.getElementById('fontChoice');const ff=localStorage.getItem('smartagro-font')||'Manrope';if(fs){fs.value=ff;document.documentElement.style.setProperty('--app-font', '"'+ff+'",sans-serif');document.body.dataset.font=ff;fs.onchange=()=>{document.documentElement.style.setProperty('--app-font', '"'+fs.value+'",sans-serif');document.body.dataset.font=fs.value;localStorage.setItem('smartagro-font',fs.value)}}}catch(e){};if('serviceWorker'in navigator){navigator.serviceWorker.register('/service-worker.js').catch(()=>{});}</script><script>
// V4.44: crop cards are text-first; no automatic crop-image generation or preview calls.
</script><script>
// V4.25: one clear section photograph only. Do not inject extra photos into content cards.
(()=> {
 const root=document.querySelector('.main[data-page]');
 if(!root)return;
 root.querySelectorAll('.smart-card-photo').forEach(img=>img.remove());
 root.querySelectorAll('.smart-photo-card').forEach(card=>card.classList.remove('smart-photo-card'));
})();
</script></body></html>
"""
def page(title,body):
    user = current_user()
    nav = list(NAV)
    endpoints = dict(ENDPOINTS)
    if user and user["role"] == "admin":
        nav.insert(0, "Admin Dashboard")
        endpoints["Admin Dashboard"] = "admin_dashboard"
    return render_template_string(BASE_HTML,title=title,body=render_template_string(body,**{}),nav=nav,endpoints=endpoints,user=user)

# ---------- Public and authentication ----------
# ---------- Verified crop photographs used on recommendation cards ----------
CROP_IMAGE_DIR = BASE / "static" / "crop-images"  # bundled, verified images
GENERATED_CROP_IMAGE_DIR = DATA_DIR / "crop-images"  # persistent generated-image cache
GENERATED_CROP_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
CROP_IMAGE_EXTENSIONS = (".webp", ".jpg", ".jpeg", ".png")
_CROP_BY_SLUG = {item["slug"]: item for item in CROP_CATALOG}


def crop_image_file(slug):
    """Return an exact-slug local photo only; never substitute another crop."""
    item = _CROP_BY_SLUG.get(slug)
    if not item:
        return None
    for folder in (CROP_IMAGE_DIR, GENERATED_CROP_IMAGE_DIR):
        for ext in CROP_IMAGE_EXTENSIONS:
            candidate = folder / (slug + ext)
            if candidate.is_file() and candidate.stat().st_size > 0:
                return candidate
    return None


# ---------- V4.46: shared Cloudflare Workers AI crop-image service ----------
import threading as _threading
import time as _time
_CROP_IMAGE_LOCK = _threading.Lock()
_CROP_IMAGE_FAILURE_UNTIL = {}
_CROP_IMAGE_FAILURE_MESSAGE = {}
_CLOUDFLARE_IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"


def _ai_crop_image_path(slug):
    return GENERATED_CROP_IMAGE_DIR / (slug + "-ai.jpg")


def crop_image_url(path):
    if path and path.parent.resolve() == GENERATED_CROP_IMAGE_DIR.resolve():
        return url_for("generated_crop_image_asset", filename=path.name)
    return url_for("static", filename="crop-images/" + path.name)


@app.get("/generated-crop-images/<path:filename>")
def generated_crop_image_asset(filename):
    # Only serve simple image filenames from the persistent generated-image cache.
    if Path(filename).name != filename or Path(filename).suffix.lower() not in CROP_IMAGE_EXTENSIONS:
        abort(404)
    return send_from_directory(GENERATED_CROP_IMAGE_DIR, filename, max_age=31536000)


def _generate_crop_image(item):
    """Generate an exact crop photograph with Cloudflare FLUX Schnell and cache it."""
    slug = item["slug"]
    for cached in (GENERATED_CROP_IMAGE_DIR / (slug + "-ai.jpg"), GENERATED_CROP_IMAGE_DIR / (slug + "-ai.png")):
        if cached.is_file() and cached.stat().st_size > 1024:
            return "cached", cached, None, 200

    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not account_id or not api_token:
        return "not_configured", None, "Cloudflare image generation is not configured. Add CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN to Render environment variables.", 503

    if _time.monotonic() < _CROP_IMAGE_FAILURE_UNTIL.get(slug, 0):
        return "temporarily_unavailable", None, _CROP_IMAGE_FAILURE_MESSAGE.get(slug, "Crop image generation is temporarily unavailable."), 503
    if not _CROP_IMAGE_LOCK.acquire(blocking=False):
        return "generating", None, "Another crop image is being generated. Please retry in a moment.", 202
    try:
        # Re-check after obtaining the lock in case another worker generated this crop.
        for cached in (GENERATED_CROP_IMAGE_DIR / (slug + "-ai.jpg"), GENERATED_CROP_IMAGE_DIR / (slug + "-ai.png")):
            if cached.is_file() and cached.stat().st_size > 1024:
                return "cached", cached, None, 200
        prompt = (
            f"Photorealistic agricultural field-guide photograph of the exact Indian crop {item['name']}. "
            "Show recognisable edible produce and botanically accurate plant features for this crop, "
            "in a realistic Indian farm setting, natural daylight, professional agriculture photography. "
            "Single crop subject, accurate species, no text, no labels, no logo, no collage, no watermark, "
            "do not substitute another crop."
        )
        endpoint = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{_CLOUDFLARE_IMAGE_MODEL}"
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"},
            json={"prompt": prompt, "steps": 4},
            timeout=(10, 120),
        )
        if response.status_code >= 400:
            detail = ""
            try:
                payload = response.json()
                errors = payload.get("errors") or []
                detail = "; ".join(str(e.get("message", e)) for e in errors[:2])
            except Exception:
                detail = (response.text or "")[:240]
            raise RuntimeError(f"Cloudflare image API returned HTTP {response.status_code}: {detail or 'provider error'}")
        payload = response.json()
        image_b64 = (payload.get("result") or {}).get("image")
        if not image_b64:
            raise ValueError("Cloudflare did not return a base64 image")
        raw = base64.b64decode(image_b64, validate=True)
        if len(raw) < 1024 or len(raw) > 15 * 1024 * 1024:
            raise ValueError("Cloudflare returned an image with an invalid size")
        # FLUX Schnell REST response is documented as base64 JPEG.
        GENERATED_CROP_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        target = GENERATED_CROP_IMAGE_DIR / (slug + "-ai.jpg")
        temp = target.with_suffix(target.suffix + ".tmp")
        temp.write_bytes(raw)
        temp.replace(target)
        _CROP_IMAGE_FAILURE_UNTIL.pop(slug, None)
        _CROP_IMAGE_FAILURE_MESSAGE.pop(slug, None)
        return "generated", target, None, 200
    except Exception as exc:
        log.warning("Cloudflare FLUX crop image request failed for %s: %s", slug, str(exc)[:300])
        msg = "Cloudflare image generation failed or its free daily allowance may be exhausted. Check the Render logs and Cloudflare Workers AI usage."
        _CROP_IMAGE_FAILURE_UNTIL[slug] = _time.monotonic() + 90
        _CROP_IMAGE_FAILURE_MESSAGE[slug] = msg
        return "unavailable", None, msg, 503
    finally:
        _CROP_IMAGE_LOCK.release()

@app.route("/api/crop-image/<slug>")
@login_required
def crop_image_api(slug):
    # Resolve only known catalogue crops, tolerating harmless case/spacing differences.
    safe_slug = re.sub(r"[^a-z0-9-]+", "-", str(slug).lower()).strip("-")
    item = _CROP_BY_SLUG.get(safe_slug)
    if not item:
        return jsonify({"status":"unknown_crop","slug":slug,"message":"Choose a crop from the crop list so the correct crop photograph can be generated."}),404
    slug = item["slug"]
    local=crop_image_file(slug)
    if local: return jsonify({"status":"found","source":"verified_local_or_cached","crop":item["name"],"image_url":crop_image_url(local)})
    status,path,message,code=_generate_crop_image(item)
    if path:
        return jsonify({"status":status,"source":"cloudflare_flux_schnell","crop":item["name"],"image_url":crop_image_url(path)})
    return jsonify({"status":status,"crop":item["name"],"image_url":None,"message":message}),code

@app.route("/api/ai-crop-image/<slug>",methods=["GET"])
@login_required
def ai_crop_image(slug):
    return crop_image_api(slug)

# Removed crop_library: retired in V4.21.


@app.get("/healthz")
def healthz():
    """Minimal deployment health probe; never exposes configuration or secrets."""
    try:
        db().execute("SELECT 1").fetchone()
        return jsonify({"status": "ok", "version": APP_VERSION, "database": "reachable"}), 200
    except Exception:
        log.exception("SmartAgro health probe failed")
        return jsonify({"status": "degraded", "version": APP_VERSION, "database": "unavailable"}), 503


@app.get("/api/platform/modules")
def platform_modules_status():
    """Return a safe, machine-readable inventory of integrated farmer modules.

    This reports route availability only; it does not imply that optional third-party
    providers, API credentials, trained models or live data feeds are configured.
    """
    module_routes = {
        "crop_planning": ["recommend_page", "compare", "simulator", "seed"],
        "fertilizer_and_crop_health": ["fertilizer", "doctor"],
        "gps_university_kvk": ["recommend_page", "satellite_mapping"],
        "weather_climate_irrigation_groundwater_satellite": ["weather", "groundwater_climate_data", "irrigation", "groundwater", "satellite_mapping"],
        "markets_and_schemes": ["market", "schemes"],
        "accounts_and_saved_results": ["login", "register", "dashboard", "saved_results_page"],
    }
    available = set(app.view_functions)
    modules = {
        name: {"status": "available" if all(route in available for route in routes) else "partial",
               "routes": {route: route in available for route in routes}}
        for name, routes in module_routes.items()
    }
    return jsonify({"version": APP_VERSION, "modules": modules,
                    "note": "Route availability only; removed modules are intentionally absent. External data services and optional models may require configuration."})


@app.route("/")
def home():
    if session.get("uid"): return redirect(url_for("dashboard"))
    body="""<div class="row align-items-center g-4"><div class="col-lg-7"><div class="badge rounded-pill text-bg-success mb-3">AGRICULTURE INTELLIGENCE PLATFORM</div><h1 class="display-4 fw-bold">Smart Farming.<br><span style="color:#6FA66A">Better Decisions.</span></h1><p class="lead muted">Soil-aware crop recommendations, farm planning, weather insights and AI-powered agricultural assistance.</p><a class="btn btn-green btn-lg" href="/register">Create farmer account</a> <a class="btn btn-outline-success btn-lg" href="/login">Login</a><a class="btn btn-link text-success" href="/public-review">Public reviews &amp; dashboard</a></div><div class="col-lg-5"><div class="cardx"><div class="crop-photo mb-3" style="height:210px;background-image:url('/static/farmer-tablet.webp')"><span>Intelligent farming</span></div><h4>Agro Sphere</h4><p class="muted">A practical digital workspace for modern farming.</p><ul><li>Crop recommendations</li><li>Farm and soil records</li><li>Planning and financial tools</li><li>Kannada and English interface</li></ul></div></div></div>"""
    return render_template_string(BASE_HTML,title="Welcome",body=render_template_string(body),nav=[],endpoints={},user=None)
@app.route("/register",methods=["GET","POST"])
def register():
    if session.get("uid"): return redirect(url_for("dashboard"))
    if request.method=="POST":
        name=request.form.get("name","").strip(); email=request.form.get("email","").strip().lower()
        password=request.form.get("password",""); confirm=request.form.get("confirm","")
        if len(name)<2 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email): flash("Enter a valid name and email.","danger")
        elif len(password)<8: flash("Password must contain at least 8 characters.","danger")
        elif password!=confirm: flash("Passwords do not match.","danger")
        elif one("SELECT id FROM users WHERE email=?",(email,)): flash("Email already registered.","warning")
        else:
            q("INSERT INTO users(name,email,mobile,password_hash,state,district,language,role,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
              (name,email,request.form.get("mobile",""),generate_password_hash(password),request.form.get("state",""),request.form.get("district",""),request.form.get("language","en"),"farmer",stamp()))
            session["uid"]=one("SELECT id FROM users WHERE email=?",(email,))["id"]; session["lang"]=request.form.get("language","en")
            session.permanent=True; return redirect(url_for("dashboard"))
    body="""<div class="row justify-content-center"><div class="col-lg-6"><div class="cardx"><h4>Create farmer account</h4><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="mb-3"><label>Full name</label><input class="form-control" name="name" required></div><div class="mb-3"><label>Email</label><input class="form-control" type="email" name="email" required></div><div class="mb-3"><label>Mobile</label><input class="form-control" name="mobile"></div><div class="row"><div class="col"><label>State</label><input class="form-control" name="state" value="Karnataka"></div><div class="col"><label>District</label><input class="form-control" name="district"></div></div><div class="row mt-3"><div class="col"><label>Password</label><input class="form-control" type="password" name="password" minlength="8" required></div><div class="col"><label>Confirm</label><input class="form-control" type="password" name="confirm" required></div></div><div class="mt-3"><label>Language</label><select class="form-select" name="language"><option value="en">English</option><option value="kn">ಕನ್ನಡ</option></select></div><button class="btn btn-green w-100 mt-4">Register</button></form></div></div></div>"""
    return render_template_string(BASE_HTML,title="Register",body=render_template_string(body,csrf=csrf),nav=[],endpoints={},user=None)
@app.route("/login",methods=["GET","POST"])
def login():
    if session.get("uid"): return redirect(url_for("dashboard"))
    if request.method=="POST":
        u=one("SELECT * FROM users WHERE email=?",(request.form.get("email","").strip().lower(),))
        if u and check_password_hash(u["password_hash"],request.form.get("password","")):
            session.clear(); session["uid"]=u["id"]; session["lang"]=u["language"] or "en"; session.permanent=True
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.","danger")
    body="""<section class="login-stage"><span class="login-float">🌱</span><span class="login-float">🌾</span><span class="login-float">🛰️</span><span class="login-float">☀️</span><span class="login-float">💧</span><span class="login-float">🍃</span><div class="login-card"><div class="login-brand"><img src="/static/agro-sphere-logo.webp" alt="AGRO SPHERE"><div><div class="fw-bold fs-4" style="color:#174b35">AGRO SPHERE</div><small class="text-secondary">Smart Farming. Smarter Future.</small></div></div><h4 class="text-center mb-4">Farmer login</h4><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Email</label><input class="form-control mb-3" name="email" type="email" autocomplete="username" required><label>Password</label><input class="form-control mb-3" name="password" type="password" autocomplete="current-password" required><button class="btn btn-green w-100">Login securely</button></form><p class="mt-3 mb-2 text-center muted">New farmer? <a href="/register">Register here</a></p><p class="text-center mb-0 small"><a href="/public-review">View public dashboard &amp; write a review</a></p></div></section>"""
    return render_template_string(BASE_HTML,title="Login",body=render_template_string(body,csrf=csrf),nav=[],endpoints={},user=None)
@app.route("/logout")
def logout(): session.clear(); return redirect(url_for("home"))


# ---------- Persistent farmer file storage ----------
ALLOWED_DOCUMENTS = {"pdf", "csv", "xlsx", "xls", "jpg", "jpeg", "png", "webp", "txt"}

@app.route("/my-files", methods=["GET", "POST"])
@login_required
def my_files():
    """Private document storage backed by DATA_DIR/uploads and SQLite metadata."""
    if request.method == "POST":
        uploaded = request.files.get("file")
        if not uploaded or not uploaded.filename:
            flash("Choose a file to upload.", "warning")
            return redirect(url_for("my_files"))
        original = uploaded.filename.strip()
        safe = secure_filename(original)
        ext = safe.rsplit(".", 1)[-1].lower() if "." in safe else ""
        if not safe or ext not in ALLOWED_DOCUMENTS:
            flash("Unsupported file type. Upload PDF, CSV, Excel, image or TXT files.", "danger")
            return redirect(url_for("my_files"))
        stored = secrets.token_hex(16) + "." + ext
        user_dir = UPLOADS / str(session["uid"])
        user_dir.mkdir(parents=True, exist_ok=True)
        target = user_dir / stored
        uploaded.save(target)
        size = target.stat().st_size
        if size <= 0 or size > 8 * 1024 * 1024:
            target.unlink(missing_ok=True)
            flash("File must be between 1 byte and 8 MB.", "danger")
            return redirect(url_for("my_files"))
        relative = str(target.relative_to(DATA_DIR))
        q("INSERT INTO uploaded_files(user_id,original_name,stored_name,relative_path,mime_type,size_bytes,created_at) VALUES(?,?,?,?,?,?,?)",
          (session["uid"], original[:255], stored, relative, uploaded.mimetype or "application/octet-stream", size, stamp()))
        flash("File uploaded and saved securely.", "success")
        return redirect(url_for("my_files"))
    files = allrows("SELECT id,original_name,mime_type,size_bytes,created_at FROM uploaded_files WHERE user_id=? ORDER BY id DESC", (session["uid"],))
    body = """<div class='cardx mb-3'><h4>My stored files</h4><p class='muted'>Upload soil reports, farm documents and datasets. Files are private to your account.</p><form method='post' enctype='multipart/form-data'><input type='hidden' name='_csrf' value='{{csrf()}}'><input class='form-control mb-3' type='file' name='file' accept='.pdf,.csv,.xlsx,.xls,.jpg,.jpeg,.png,.webp,.txt' required><button class='btn btn-green'>Upload file</button></form></div><div class='cardx'><h5>Saved documents</h5>{% if files %}<div class='table-responsive'><table class='table'><thead><tr><th>File</th><th>Size</th><th>Uploaded</th><th></th></tr></thead><tbody>{% for f in files %}<tr><td>{{f['original_name']}}</td><td>{{(f['size_bytes']/1024)|round(1)}} KB</td><td>{{f['created_at']}}</td><td><a class='btn btn-sm btn-outline-success' href='{{url_for("download_user_file",file_id=f["id"])}}'>Download</a></td></tr>{% endfor %}</tbody></table></div>{% else %}<p class='muted'>No files uploaded yet.</p>{% endif %}</div>"""
    return render_template_string(BASE_HTML, title="My Files", body=render_template_string(body, csrf=csrf, files=files), nav=NAV, endpoints=ENDPOINTS, user=current_user())

@app.route("/my-files/<int:file_id>")
@login_required
def download_user_file(file_id):
    record = one("SELECT * FROM uploaded_files WHERE id=? AND user_id=?", (file_id, session["uid"]))
    if not record:
        abort(404)
    path = (DATA_DIR / record["relative_path"]).resolve()
    if DATA_DIR not in path.parents or not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=record["original_name"], mimetype=record["mime_type"] or "application/octet-stream")



# ---------- Public AGRO SPHERE platform dashboard and community reviews ----------
@app.route("/public-admin", methods=["GET", "POST"])
@app.route("/public-review", methods=["GET", "POST"])
@app.route("/reviews", methods=["GET", "POST"])
def public_review_dashboard():
    """Public platform transparency dashboard with public farmer/user reviews."""
    if request.method == "POST":
        rating = num(request.form.get("rating"), 1, 5)
        review_text = (request.form.get("review_text") or "").strip()
        user = current_user()
        reviewer_name = ((user["name"] if user else request.form.get("reviewer_name")) or "").strip()[:80]
        if not reviewer_name or rating is None or int(rating) != rating or not review_text or len(review_text) < 8:
            flash("Enter your name, select 1–5 stars and write at least 8 characters.", "warning")
        elif len(review_text) > 1200:
            flash("Please keep your review under 1,200 characters.", "warning")
        else:
            q("INSERT INTO platform_reviews(user_id,reviewer_name,rating,review_text,created_at) VALUES(?,?,?,?,?)",
              (user["id"] if user else None, reviewer_name, int(rating), review_text, stamp()))
            flash("Thank you! Your review is now visible on the public dashboard.", "success")
            return redirect(url_for("public_review_dashboard") + "#reviews")

    def count_rows(table):
        row = one(f"SELECT COUNT(*) AS n FROM {table}")
        return int(row["n"] if row else 0)

    stats = {
        "users": count_rows("users"),
        "farmers": count_rows("users") - int(one("SELECT COUNT(*) AS n FROM users WHERE role='admin'")["n"]),
        "farms": count_rows("farms"),
        "recommendations": count_rows("recommendations"),
        "soil_records": count_rows("soil_records"),
        "assistant_messages": count_rows("chat"),
        "saved_results": count_rows("saved_results"),
        "community_posts": count_rows("posts"),
        "farm_tasks": count_rows("tasks"),
        "uploads": count_rows("uploaded_files"),
    }
    activity = allrows("""SELECT substr(created_at,1,10) AS day, COUNT(*) AS total
                         FROM activity_log WHERE created_at >= date('now','-6 day')
                         GROUP BY substr(created_at,1,10) ORDER BY day""")
    recent_total = sum(int(x["total"] or 0) for x in activity)
    max_activity = max([int(x["total"] or 0) for x in activity] or [1])
    review_stats = one("SELECT COUNT(*) AS total, COALESCE(AVG(rating),0) AS average FROM platform_reviews")
    reviews = allrows("SELECT reviewer_name,rating,review_text,created_at FROM platform_reviews ORDER BY id DESC LIMIT 100")
    body = r"""
    <style>
      .pa-wrap{max-width:1180px;margin:0 auto;padding:clamp(8px,2vw,22px)}
      .pa-hero{background:linear-gradient(125deg,#073b2b,#08734b 62%,#b58b31);color:#fff;border-radius:24px;padding:clamp(20px,4vw,38px)}
      .pa-hero p{color:#e4f3e9;max-width:720px}.pa-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:18px 0}
      .pa-stat,.pa-panel{background:#fff;border:1px solid #dce8dd;border-radius:16px;padding:18px;min-width:0;box-shadow:0 5px 18px #143b2010}
      .pa-stat{border-left:4px solid #27865b}.pa-stat .num{font-size:clamp(1.5rem,3vw,2.1rem);font-weight:800;color:#155b3c}.pa-stat .lbl{font-size:.9rem;color:#64736a}
      .pa-panel{margin-top:16px;padding:clamp(15px,2.5vw,24px)}.pa-bars{display:grid;gap:10px}.pa-bar-row{display:grid;grid-template-columns:minmax(88px,130px) 1fr 48px;gap:10px;align-items:center;font-size:.9rem}.pa-track{height:11px;border-radius:99px;background:#e8f0e8;overflow:hidden}.pa-fill{height:100%;background:linear-gradient(90deg,#1d8153,#a5c94e);border-radius:99px}
      .review-card{border:1px solid #e1eadf;border-radius:14px;padding:15px;margin-top:12px;background:#fbfdf9}.stars{color:#d99b18;letter-spacing:2px}.review-form{background:#f4f8f1;border-radius:15px;padding:18px}
      @media(max-width:850px){.pa-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:480px){.pa-wrap{padding:4px}.pa-grid{gap:9px}.pa-stat{padding:12px}.pa-panel{padding:14px}.pa-bar-row{grid-template-columns:78px 1fr 30px;gap:7px;font-size:.78rem}}
    </style>
    <main class="pa-wrap">
      <section class="pa-hero"><div class="small text-uppercase fw-bold mb-2" style="letter-spacing:.14em;color:#d9edcf">AGRO SPHERE · PLATFORM TRANSPARENCY</div>
        <h1 class="fw-bold mb-2">Public Administrative Review Dashboard</h1><p class="mb-0">Explore platform activity, share your experience and read feedback from other AGRO SPHERE users.</p></section>
      <section class="pa-grid">{% for label,key,icon in [('Total platform users','users','👥'),('Registered farmers','farmers','🧑‍🌾'),('Registered farms','farms','🌱'),('Crop recommendations','recommendations','📊'),('Soil records','soil_records','🧪'),('AI assistant messages','assistant_messages','🤖'),('Saved analysis results','saved_results','📁'),('Community posts','community_posts','🤝'),('Farm tasks','farm_tasks','🗓️'),('Uploaded resources','uploads','📄')] %}<article class="pa-stat"><div class="d-flex justify-content-between"><span class="lbl">{{label}}</span>{{icon}}</div><div class="num">{{stats[key]}}</div></article>{% endfor %}</section>
      <section class="pa-panel"><div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"><div><h4 class="mb-1">Platform activity</h4><p class="muted mb-0">Aggregated activity from the last seven days.</p></div><strong class="text-success">{{recent_total}} events</strong></div>
        <div class="pa-bars">{% for item in activity %}<div class="pa-bar-row"><span>{{item['day']}}</span><div class="pa-track"><div class="pa-fill" style="width:{{(item['total'] / max_activity * 100)|round(1)}}%"></div></div><strong class="text-end">{{item['total']}}</strong></div>{% else %}<p class="muted">No recent activity has been recorded.</p>{% endfor %}</div></section>
      <section class="pa-panel" id="reviews"><div class="d-flex flex-wrap justify-content-between align-items-center gap-2"><div><h3 class="mb-1">User reviews</h3><p class="muted mb-0">Public feedback about the AGRO SPHERE platform.</p></div><div><div class="stars fs-4">★★★★★</div><b>{{'%.1f'|format(review_stats['average'])}} / 5</b> <span class="muted">· {{review_stats['total']}} reviews</span></div></div>
        <form method="post" class="review-form mt-3"><input type="hidden" name="_csrf" value="{{csrf()}}"><h5>Write a review</h5>
          {% if not user %}<div class="mb-2"><label class="form-label">Your name</label><input class="form-control" name="reviewer_name" maxlength="80" required></div>{% endif %}
          <label class="form-label">Your rating</label><select class="form-select mb-3" name="rating" required><option value="">Select stars</option>{% for n in [5,4,3,2,1] %}<option value="{{n}}">{{'★' * n}} ({{n}}/5)</option>{% endfor %}</select>
          <label class="form-label">Your experience</label><textarea class="form-control mb-3" name="review_text" rows="3" maxlength="1200" placeholder="Tell others what works well or what can improve…" required></textarea><button class="btn btn-green">Publish review</button></form>
        <h5 class="mt-4">Recent public reviews</h5>{% for r in reviews %}<article class="review-card"><div class="d-flex flex-wrap justify-content-between gap-2"><b>{{r['reviewer_name']}}</b><span class="stars">{{'★' * r['rating']}}{{'☆' * (5-r['rating'])}}</span></div><p class="mb-1 mt-2" style="white-space:pre-wrap;overflow-wrap:anywhere">{{r['review_text']}}</p><small class="text-muted">{{r['created_at']}}</small></article>{% else %}<p class="muted">No reviews yet. Be the first to share your experience.</p>{% endfor %}
      </section>
      <section class="pa-panel"><h5>Privacy</h5><p class="muted mb-0">This public dashboard shows only aggregate platform statistics and reviews voluntarily submitted for publication. Farmer account details, farm records, uploaded files and private activity remain private.</p><div class="d-flex flex-wrap gap-2 mt-3"><a class="btn btn-green" href="/">Back to AGRO SPHERE</a><a class="btn btn-outline-success" href="/login">Sign in</a></div></section>
    </main>"""
    return render_template_string(BASE_HTML, title="Public Administrative Review Dashboard", body=render_template_string(body, stats=stats, activity=activity, recent_total=recent_total, max_activity=max_activity, review_stats=review_stats, reviews=reviews, user=current_user()), nav=[], endpoints={}, user=current_user())

# ---------- Administrator dashboard ----------
@app.route("/admin")
@admin_required
def admin_dashboard():
    stats = {
        "users": one("SELECT COUNT(*) n FROM users")["n"],
        "farmers": one("SELECT COUNT(*) n FROM users WHERE role='farmer'")["n"],
        "admins": one("SELECT COUNT(*) n FROM users WHERE role='admin'")["n"],
        "farms": one("SELECT COUNT(*) n FROM farms")["n"],
        "files": one("SELECT COUNT(*) n FROM uploaded_files")["n"],
        "recommendations": one("SELECT COUNT(*) n FROM recommendations")["n"],
        "district_records": one("SELECT COUNT(*) n FROM district_crop_history")["n"] if one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='district_crop_history'") else 0,
    }
    farmers = allrows("""SELECT u.id,u.name,u.email,u.mobile,u.state,u.district,u.role,u.created_at,
        (SELECT COUNT(*) FROM farms f WHERE f.user_id=u.id) farm_count,
        (SELECT COUNT(*) FROM uploaded_files f WHERE f.user_id=u.id) file_count
        FROM users u ORDER BY u.created_at DESC LIMIT 100""")
    files = allrows("""SELECT f.id,f.original_name,f.mime_type,f.size_bytes,f.created_at,u.name owner,u.email
        FROM uploaded_files f JOIN users u ON u.id=f.user_id ORDER BY f.created_at DESC LIMIT 50""")
    activity = allrows("""SELECT a.event,a.path,a.created_at,u.name,u.email
        FROM activity_log a LEFT JOIN users u ON u.id=a.user_id
        ORDER BY a.id DESC LIMIT 60""")
    body = r"""
    <div class="d-flex flex-wrap justify-content-between align-items-center mb-4">
      <div><h2 class="mb-1">Admin Dashboard</h2><p class="muted mb-0">Farmer accounts, registered farms, uploaded data and application activity.</p></div>
      <span class="badge text-bg-success">Administrator access</span>
    </div>
    <div class="row g-3 mb-4">
    {% for label,key in [('Accounts','users'),('Farmers','farmers'),('Administrators','admins'),('Registered farms','farms'),('Uploaded files','files'),('Recommendations','recommendations'),('District history rows','district_records')] %}
      <div class="col-6 col-lg-3"><div class="cardx"><div class="muted">{{label}}</div><div class="metric">{{stats[key]}}</div></div></div>
    {% endfor %}</div>
    <div class="cardx mb-4"><h5>Farmer accounts</h5><p class="muted">Latest 100 accounts. Public registration always creates farmer accounts.</p>
    <div class="table-responsive"><table class="table table-sm align-middle"><thead><tr><th>Name</th><th>Email</th><th>Location</th><th>Role</th><th>Farms</th><th>Files</th><th>Joined</th><th>Action</th></tr></thead><tbody>
    {% for u in farmers %}<tr><td>{{u.name}}</td><td>{{u.email}}</td><td>{{u.district or '—'}}, {{u.state or '—'}}</td><td>{{u.role}}</td><td>{{u.farm_count}}</td><td>{{u.file_count}}</td><td>{{u.created_at or '—'}}</td><td>{% if u.id != current_id %}<form method="post" action="{{url_for('admin_set_role',user_id=u.id)}}" class="d-flex gap-1"><input type="hidden" name="_csrf" value="{{csrf()}}"><select class="form-select form-select-sm" name="role"><option value="farmer" {% if u.role=='farmer' %}selected{% endif %}>Farmer</option><option value="admin" {% if u.role=='admin' %}selected{% endif %}>Admin</option></select><button class="btn btn-sm btn-outline-success">Save</button></form>{% else %}<small class="muted">You</small>{% endif %}</td></tr>{% endfor %}
    </tbody></table></div></div>
    <div class="cardx mb-4"><h5>Recent uploaded datasets and documents</h5><div class="table-responsive"><table class="table table-sm"><thead><tr><th>File</th><th>Owner</th><th>Type</th><th>Size</th><th>Uploaded</th></tr></thead><tbody>{% for f in files %}<tr><td>{{f.original_name}}</td><td>{{f.owner}} · {{f.email}}</td><td>{{f.mime_type or '—'}}</td><td>{{(f.size_bytes/1024)|round(1)}} KB</td><td>{{f.created_at}}</td></tr>{% else %}<tr><td colspan="5">No uploads yet.</td></tr>{% endfor %}</tbody></table></div></div>
    <div class="cardx"><h5>Recent SmartAgro activity</h5><div class="table-responsive"><table class="table table-sm"><thead><tr><th>User</th><th>Action</th><th>Page</th><th>Time</th></tr></thead><tbody>{% for a in activity %}<tr><td>{{a.name or 'Deleted user'}} · {{a.email or ''}}</td><td>{{a.event}}</td><td>{{a.path}}</td><td>{{a.created_at}}</td></tr>{% else %}<tr><td colspan="4">No activity recorded yet.</td></tr>{% endfor %}</tbody></table></div></div>
    """
    return render_template_string(BASE_HTML, title="Admin Dashboard",
        body=render_template_string(body, stats=stats, farmers=farmers, files=files,
                                    activity=activity, current_id=session["uid"], csrf=csrf),
        nav=NAV + ["Admin Dashboard"], endpoints={**ENDPOINTS,"Admin Dashboard":"admin_dashboard"},
        user=current_user())

@app.route("/admin/users/<int:user_id>/role", methods=["POST"])
@admin_required
def admin_set_role(user_id):
    role = request.form.get("role", "")
    if role not in {"farmer", "admin"}:
        abort(400)
    if user_id == session["uid"]:
        flash("You cannot change your own administrator role here.", "warning")
    elif not one("SELECT id FROM users WHERE id=?", (user_id,)):
        abort(404)
    else:
        q("UPDATE users SET role=? WHERE id=?", (role, user_id))
        flash("Account role updated.", "success")
    return redirect(url_for("admin_dashboard"))

# ---------- Dashboard and farms ----------


@app.route("/profile", methods=["GET", "POST"], endpoint="profile")

@login_required

def profile():

    """Allow a signed-in farmer to view and update their own profile."""

    u = current_user()

    if not u:

        session.clear()

        return redirect(url_for("login"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()

        mobile = request.form.get("mobile", "").strip()

        state = request.form.get("state", "").strip()

        district = request.form.get("district", "").strip()

        language = request.form.get("language", "en").strip()

        if len(name) < 2:

            flash("Please enter a valid name.", "danger")

        elif language not in ("en", "kn"):

            flash("Please select a supported language.", "danger")

        else:

            q("UPDATE users SET name=?, mobile=?, state=?, district=?, language=? WHERE id=?",

              (name, mobile, state, district, language, session["uid"]))

            session["lang"] = language

            flash("Your profile has been updated.", "success")

            return redirect(url_for("profile"))

        u = current_user()

    body = """<div class="row justify-content-center"><div class="col-lg-8"><div class="cardx">

    <h4 class="mb-2">Farmer profile and local farm context</h4><p class="text-muted">Keep your contact, district and preferred language current. Add each plot, soil details and crops in My Farms to improve local advice.</p>

    <form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}">

    <div class="mb-3"><label class="form-label">Full name</label><input class="form-control" name="name" value="{{u['name'] or ''}}" required minlength="2"></div>

    <div class="mb-3"><label class="form-label">Email (cannot be changed here)</label><input class="form-control" value="{{u['email'] or ''}}" disabled></div>

    <div class="mb-3"><label class="form-label">Mobile</label><input class="form-control" name="mobile" value="{{u['mobile'] or ''}}"></div>

    <div class="row"><div class="col-md-6 mb-3"><label class="form-label">State</label><input class="form-control" name="state" value="{{u['state'] or ''}}"></div>

    <div class="col-md-6 mb-3"><label class="form-label">District</label><input class="form-control" name="district" value="{{u['district'] or ''}}"></div></div>

    <div class="mb-3"><label class="form-label">Language</label><select class="form-select" name="language"><option value="en" {% if u['language']=='en' %}selected{% endif %}>English</option><option value="kn" {% if u['language']=='kn' %}selected{% endif %}>Kannada</option></select></div>

    <button class="btn btn-green" type="submit">Save profile</button> <a class="btn btn-outline-secondary" href="{{url_for('dashboard')}}">Cancel</a>

    </form></div></div></div>"""

    return page("Profile", render_template_string(body, u=u))



@app.route("/api/farm-intelligence/summary")
@login_required
def farm_intelligence_summary():
    """Return a farmer-scoped, evidence-aware snapshot for the dashboard/assistant."""
    uid = session["uid"]
    user = current_user()
    farms = allrows("SELECT * FROM farms WHERE user_id=? ORDER BY id", (uid,))
    latest_soil = one("SELECT * FROM soil_records WHERE user_id=? ORDER BY created_at DESC,id DESC LIMIT 1", (uid,))
    pending = one("SELECT COUNT(*) n FROM tasks WHERE user_id=? AND done=0", (uid,))
    return jsonify(build_farmer_context(user, farms, latest_soil, pending["n"] if pending else 0, []))


@app.route("/dashboard")
@login_required
def dashboard():
    uid=session["uid"]
    farms=one("SELECT COUNT(*) n FROM farms WHERE user_id=?",(uid,))["n"]
    area=one("SELECT COALESCE(SUM(area),0) n FROM farms WHERE user_id=?",(uid,))["n"]
    tasks=one("SELECT COUNT(*) n FROM tasks WHERE user_id=? AND done=0",(uid,))["n"]
    recs=one("SELECT COUNT(*) n FROM recommendations WHERE user_id=?",(uid,))["n"]
    recent=allrows("SELECT * FROM tasks WHERE user_id=? ORDER BY due_date LIMIT 5",(uid,))
    weather_farm=user_default_farm(uid)
    weather_city=", ".join(v for v in [weather_farm["village"],weather_farm["district"],weather_farm["state"]] if v) if weather_farm else ""
    dashboard_weather,dashboard_weather_error=weather_for_location(city=weather_city) if weather_city else (None,"Add a farm location to see local weather.")
    saved_count=one("SELECT COUNT(*) n FROM saved_results WHERE user_id=?",(uid,))["n"]
    farm_chart = [farms, tasks, recs, saved_count]
    body="""<section class="hero-panel mb-4"><div class="row align-items-center g-3"><div class="col-lg-8"><div class="small text-uppercase fw-bold mb-2" style="letter-spacing:2px;color:#c7e7cd"><span class="pulse-dot me-2"></span> Your farm command centre</div><h1>Grow smarter.<br>Farm with confidence.</h1><p class="muted mb-4">Your fields, insights and farming plans — together in one intelligent workspace.</p><a class="btn btn-light fw-semibold me-2" href="/farms">+ Add your farm</a><a class="btn btn-outline-light" href="/recommendation">Explore crop insights</a></div><div class="col-lg-4"><div class="dashboard-hero-photo" role="img" aria-label="Green agricultural fields at sunrise"></div><div class="small text-center mt-2" style="color:#d9ecdc">SMARTAGRO INTELLIGENCE · FIELD TO MARKET</div></div></div></section>
<div class="cardx mb-4"><div class="d-flex flex-wrap justify-content-between align-items-center gap-2"><div><h5 class="mb-1">Local farm weather</h5>{% if weather_data %}<div class="muted small">{{weather_data.place}} · {{weather_data.description|title}}{% if weather_data.stale %} · Recent cached data, not live{% elif weather_data.cached %} · Cached for faster loading{% else %} · Live conditions{% endif %}</div>{% else %}<div class="muted small">{{weather_error}}</div>{% endif %}</div>{% if weather_data %}<div class="d-flex gap-3 flex-wrap"><div><b class="metric">{{weather_data.temp}}°C</b><div class="muted small">Temperature</div></div><div><b class="metric">{{weather_data.humidity}}%</b><div class="muted small">Humidity</div></div><div><b class="metric">{{weather_data.forecast_rain_7d}} mm</b><div class="muted small">7-day rain</div></div></div>{% endif %}<a class="btn btn-outline-success" href="/weather">Open weather centre</a></div></div>
<div class="row g-3 mb-4">{% for label,val,ico in [('Registered farms',farms,'🌾'),('Total land',area,'🗺️'),('Pending activities',tasks,'📅'),('Saved recommendations',recs,'✨')] %}<div class="col-6 col-xl-3"><div class="cardx stat-card"><div class="d-flex justify-content-between"><div class="muted">{{label}}</div><span style="font-size:22px">{{ico}}</span></div><div class="metric mt-2">{{'%.2f'|format(val) if label=='Total land' else val}}</div><div class="muted small">Your farm overview</div></div></div>{% endfor %}</div>
<div class="row g-3 mb-4"><div class="col-lg-8"><div class="cardx h-100"><div class="d-flex justify-content-between align-items-center mb-3"><div><h5 class="mb-1">Your farming toolkit</h5><div class="muted">Quick access to your most-used tools</div></div><span class="badge rounded-pill text-bg-success">Ready to explore</span></div><div class="row g-2"><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/recommendation"><span class="feature-icon">🌱</span><span><b>Crop recommendations</b><small class="muted d-block">Find suitable crops from farm inputs</small></span></a></div><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/my-files"><span class="feature-icon">📁</span><span><b>My Files</b><small class="muted d-block">Upload and download your documents</small></span></a></div><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/weather"><span class="feature-icon">🌤️</span><span><b>Weather insights</b><small class="muted d-block">Check current local conditions</small></span></a></div><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/satellite-mapping"><span class="feature-icon">🛰️</span><span><b>Land mapping</b><small class="muted d-block">Map and measure your plots</small></span></a></div></div></div></div><div class="col-lg-4"><div class="cardx h-100"><h5>Upcoming activities</h5><p class="muted small">Stay on top of important farm work.</p>{% if recent %}<ul class="list-unstyled mb-3">{% for t in recent %}<li class="py-2 border-bottom"><b>{{t['title']}}</b><div class="muted small">{{t['due_date']}}</div></li>{% endfor %}</ul>{% else %}<div class="text-center py-4"><div style="font-size:36px">🗓️</div><p class="muted small">No upcoming tasks yet.</p></div>{% endif %}</div></div></div>
<div class="dashboard-grid mb-4"><div class="cardx"><div class="d-flex justify-content-between align-items-center mb-3"><div><h5 class="mb-1">Farm activity overview</h5><div class="muted">Your saved farm records and task progress</div></div><span class="insight-chip"><span class="live-pulse"></span> Personal data</span></div><div class="chart-wrap"><canvas id="farmActivityChart" aria-label="Farm activity chart"></canvas></div></div><div class="cardx"><h5 class="mb-1">Your farm at a glance</h5><p class="muted">A quick view of land and activity indicators.</p><div class="row g-2 mt-2"><div class="col-6"><div class="p-3 rounded-3" style="background:var(--surface2)"><div class="muted">Registered farms</div><div class="metric">{{farms}}</div></div></div><div class="col-6"><div class="p-3 rounded-3" style="background:var(--surface2)"><div class="muted">Pending tasks</div><div class="metric">{{tasks}}</div></div></div><div class="col-12"><div class="d-flex justify-content-between small mb-1"><span>Land registered</span><b>{{'%.2f'|format(area)}} acres</b></div><div class="progress" style="height:9px"><div class="progress-bar bg-success" style="width:{{[area*5,100]|min}}%"></div></div><small class="muted">Visual indicator only; scale is capped for display.</small></div></div></div></div>
<section class="mb-4"><div class="d-flex flex-wrap justify-content-between align-items-end gap-2 mb-3"><div><div class="small text-uppercase fw-bold text-success" style="letter-spacing:.14em">From the field</div><h4 class="fw-bold mb-1">Farming, seen up close</h4><p class="muted mb-0">A visual guide to the work behind a healthy harvest.</p></div></div><div class="row g-3"><div class="col-md-4"><div class="crop-photo" style="background-image:url('/static/farmer-field.webp')"><span>Healthy fields</span></div></div><div class="col-md-4"><div class="crop-photo" style="background-image:url('/static/tomato-crop.webp')"><span>Crop cultivation</span></div></div><div class="col-md-4"><div class="crop-photo" style="background-image:url('/static/drip-irrigation.webp')"><span>Precision irrigation</span></div></div></div></section>
<section class="mb-4"><div class="mb-3"><div class="small text-uppercase fw-bold text-success" style="letter-spacing:.14em">Explore by insight</div><h4 class="fw-bold mb-1">Your farm intelligence, one tap away</h4><p class="muted mb-0">Visual shortcuts to water, weather and market tools.</p></div><div class="row g-3"><div class="col-md-4"><a class="photo-feature text-decoration-none d-flex align-items-end" style="background-image:url('/static/drip-irrigation.webp')" href="/groundwater"><div><span class="small text-white fw-bold">WATER INTELLIGENCE</span><h5 class="mb-0 text-white">Groundwater explorer</h5></div></a></div><div class="col-md-4"><a class="photo-feature text-decoration-none d-flex align-items-end" style="background-image:url('/static/farmer-field.webp')" href="/weather"><div><span class="small text-white fw-bold">LOCAL CONDITIONS</span><h5 class="mb-0 text-white">Weather &amp; climate centre</h5></div></a></div><div class="col-md-4"><a class="photo-feature text-decoration-none d-flex align-items-end" style="background-image:url('/static/tomato-crop.webp')" href="/market-prices"><div><span class="small text-white fw-bold">INDIAN MANDI</span><h5 class="mb-0 text-white">Market intelligence</h5></div></a></div></div></section><div class="d-flex align-items-center justify-content-between mb-3"><div><h5 class="mb-1">Explore SmartAgro</h5><div class="muted small">Tools for better farm decisions</div></div><a href="/reports" class="small text-success">View reports →</a></div><div class="row g-3"><div class="col-6 col-lg-3"><a class="feature-tile text-decoration-none text-reset h-100" href="/modules/insurance"><span class="feature-icon">🛡️</span><span><b>Crop insurance</b><small class="muted d-block">Coverage and claim guidance</small></span></a></div><div class="col-6 col-lg-3"><a class="feature-tile text-decoration-none text-reset h-100" href="/market-prices"><span class="feature-icon">📈</span><span><b>Market prices</b><small class="muted d-block">Live mandi observations</small></span></a></div></div>"""
    dashboard_body=render_template_string(body,farms=farms,area=area,tasks=tasks,recs=recs,recent=recent,weather_data=dashboard_weather,weather_error=dashboard_weather_error)
    dashboard_body += """<script>document.addEventListener('DOMContentLoaded',()=>{const el=document.getElementById('farmActivityChart');if(el&&window.Chart){new Chart(el,{type:'bar',data:{labels:['Farms','Pending tasks','Recommendations','Saved results'],datasets:[{label:'Your records',data:__FARM_CHART__,backgroundColor:['#2d8050','#e7ad45','#6e9fd1','#8aaf72'],borderRadius:9,maxBarThickness:42}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true,ticks:{precision:0}},x:{grid:{display:false}}}}});}});</script>""".replace('__FARM_CHART__', json.dumps(farm_chart))
    return render_template_string(BASE_HTML,title="Dashboard",body=dashboard_body,nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/farms", methods=["GET", "POST"])
@login_required
def farms():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:100]
        area = num(request.form.get("area"), 0.01, 1e7)
        unit = request.form.get("unit", "acre")
        if unit not in {"acre", "hectare", "guntha", "square meter"}:
            unit = "acre"
        if not name or area is None:
            flash("Enter a farm name and valid land area.", "danger")
        else:
            q("""INSERT INTO farms(user_id,name,state,district,taluk,village,area,unit,soil,irrigation,water,previous_crops,current_crops,created_at)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (session["uid"], name, request.form.get("state", "")[:80],
               request.form.get("district", "")[:80], request.form.get("taluk", "")[:80], request.form.get("village", "")[:100],
               area, unit, request.form.get("soil", "")[:50], request.form.get("irrigation", "")[:100],
               request.form.get("water", "")[:30], request.form.get("previous", "")[:250],
               request.form.get("current", "")[:250], stamp()))
            flash("Farm saved successfully.", "success")
            return redirect(url_for("farms"))

    rows = allrows("SELECT * FROM farms WHERE user_id=? ORDER BY id DESC", (session["uid"],))
    body = r"""<div class="row g-3">
      <div class="col-lg-5"><div class="cardx"><h5 class="mb-3">Register a farm</h5>
        <form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}">
          <label class="form-label">Farm name</label><input class="form-control mb-2" name="name" maxlength="100" required>
          <div class="row"><div class="col"><label class="form-label">State</label><input class="form-control mb-2" name="state" value="Karnataka"></div>
          <div class="col"><label class="form-label">District</label><input class="form-control mb-2" name="district"></div></div>
          <label class="form-label">Taluk</label><input class="form-control mb-2" name="taluk" placeholder="Enter taluk / hobli">
          <label class="form-label">Village</label><input class="form-control mb-2" name="village">
          <label class="form-label">Land area</label><input class="form-control mb-2" name="area" type="number" min="0.01" step="any" required>
          <label class="form-label">Unit</label><select class="form-select mb-2" name="unit">{% for x in ['acre','hectare','guntha','square meter'] %}<option>{{x}}</option>{% endfor %}</select>
          <label class="form-label">Soil type</label><select class="form-select mb-2" name="soil">{% for x in ['Alluvial','Black','Red','Laterite','Sandy','Clay','Loamy','Unknown'] %}<option>{{x}}</option>{% endfor %}</select>
          <label class="form-label">Irrigation method</label><input class="form-control mb-2" name="irrigation" placeholder="Drip, sprinkler, canal...">
          <label class="form-label">Water availability</label><select class="form-select mb-2" name="water"><option>Low</option><option selected>Moderate</option><option>High</option></select>
          <label class="form-label">Previous crops</label><input class="form-control mb-2" name="previous">
          <label class="form-label">Current crops</label><input class="form-control mb-3" name="current">
          <button class="btn btn-green w-100">Save farm</button>
        </form></div></div>
      <div class="col-lg-7"><div class="cardx"><div class="d-flex justify-content-between align-items-center mb-3"><h5 class="mb-0">Your farms</h5><span class="badge text-bg-success">{{rows|length}} registered</span></div>
        {% if rows %}<div class="table-responsive"><table class="table align-middle"><thead><tr><th>Farm</th><th>Area</th><th>Soil</th><th>Actions</th></tr></thead><tbody>
        {% for f in rows %}<tr><td><b>{{f['name']}}</b><div class="muted">{{f['village'] or ''}}{% if f['taluk'] %}, {{f['taluk']}} taluk{% endif %}{% if f['district'] %}, {{f['district']}}{% endif %}{% if f['state'] %}, {{f['state']}}{% endif %}</div></td>
        <td>{{f['area']}} {{f['unit']}}</td><td>{{f['soil'] or 'Not recorded'}}</td><td class="text-nowrap"><a class="btn btn-sm btn-outline-success" href="{{url_for('satellite_mapping',farm_id=f['id'])}}">Map</a>
        <form method="post" action="{{url_for('delete_farm',farm_id=f['id'])}}" class="d-inline" onsubmit="return confirm('Delete this farm and its saved plot boundaries?')"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-outline-danger">Delete</button></form></td></tr>{% endfor %}
        </tbody></table></div>{% else %}<div class="text-center py-5"><div style="font-size:42px">🌱</div><h6>No farms registered yet</h6><p class="muted">Add your first farm to connect crop insights, weather and land mapping.</p></div>{% endif %}
      </div></div></div>"""
    return render_template_string(BASE_HTML, title="My Farms", body=render_template_string(body, rows=rows), nav=NAV, endpoints=ENDPOINTS, user=current_user())


@app.route("/farms/<int:farm_id>/delete", methods=["POST"])
@login_required
def delete_farm(farm_id):
    farm = owned_farm(farm_id)
    if not farm:
        abort(404)
    q("DELETE FROM farms WHERE id=? AND user_id=?", (farm_id, session["uid"]))
    flash("Farm and its saved plot boundaries were deleted.", "success")
    return redirect(url_for("farms"))


def _geojson_polygon_area_acres(geojson):
    """Spherical polygon area estimate from GeoJSON [longitude, latitude] rings."""
    from math import radians, sin
    if not isinstance(geojson, dict) or geojson.get("type") != "Feature":
        raise ValueError("Expected a GeoJSON Feature.")
    geom = geojson.get("geometry") or {}
    if geom.get("type") != "Polygon":
        raise ValueError("Only polygon boundaries are supported.")
    rings = geom.get("coordinates") or []
    if not rings or len(rings[0]) < 4 or len(rings[0]) > 1000:
        raise ValueError("Draw a polygon with at least three sides.")
    ring = rings[0]
    if ring[0] != ring[-1]:
        raise ValueError("Polygon boundary must be closed.")
    earth_radius = 6371008.8
    area_m2 = 0.0
    for i in range(len(ring) - 1):
        lon1, lat1 = map(float, ring[i][:2]); lon2, lat2 = map(float, ring[i + 1][:2])
        if not (-180 <= lon1 <= 180 and -90 <= lat1 <= 90 and -180 <= lon2 <= 180 and -90 <= lat2 <= 90):
            raise ValueError("Coordinates are outside valid latitude/longitude ranges.")
        area_m2 += radians(lon2 - lon1) * (2 + sin(radians(lat1)) + sin(radians(lat2)))
    return abs(area_m2) * earth_radius * earth_radius / 2 / 4046.8564224


@app.route("/satellite-mapping", methods=["GET", "POST"])
@login_required
def satellite_mapping():
    farms_list = allrows("SELECT * FROM farms WHERE user_id=? ORDER BY name", (session["uid"],))
    selected_id = request.values.get("farm_id", type=int)
    selected = owned_farm(selected_id) if selected_id else (farms_list[0] if farms_list else None)
    if request.method == "POST":
        if not selected:
            flash("Register a farm before saving a mapped boundary.", "warning")
            return redirect(url_for("farms"))
        name = request.form.get("plot_name", "My mapped plot").strip()[:100] or "My mapped plot"
        try:
            raw = request.form.get("geojson", "")
            if len(raw) > 250000:
                raise ValueError("Boundary data is too large.")
            feature = json.loads(raw)
            area_acres = _geojson_polygon_area_acres(feature)
            if not (0.0001 <= area_acres <= 1e7):
                raise ValueError("Calculated plot area is outside the supported range.")
            q("INSERT INTO farm_plots(user_id,farm_id,name,geojson,area_acres,created_at) VALUES(?,?,?,?,?,?)",
              (session["uid"], selected["id"], name, json.dumps(feature, separators=(",", ":")), area_acres, stamp()))
            flash(f"Plot boundary saved. Approximate mapped area: {area_acres:.3f} acres.", "success")
            return redirect(url_for("satellite_mapping", farm_id=selected["id"]))
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            flash(str(exc) or "Could not save this boundary.", "danger")
    saved = allrows("SELECT * FROM farm_plots WHERE user_id=? AND farm_id=? ORDER BY id DESC", (session["uid"], selected["id"])) if selected else []
    body = r"""<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"><link rel="stylesheet" href="https://unpkg.com/leaflet-draw@1.0.4/dist/leaflet.draw.css">
    <div class="row g-3"><div class="col-12"><div class="cardx"><div class="d-flex flex-wrap justify-content-between gap-2 align-items-center"><div><h5 class="mb-1">Satellite land mapping</h5><p class="muted mb-0">Draw and save your farm boundary. This is a user-drawn estimate, not a cadastral survey.</p></div>
    {% if farms %}<form method="get"><select class="form-select" name="farm_id" onchange="this.form.submit()">{% for f in farms %}<option value="{{f['id']}}" {% if selected and selected['id']==f['id'] %}selected{% endif %}>{{f['name']}}</option>{% endfor %}</select></form>{% endif %}</div>
    {% if selected %}<div class="map-searchbar d-flex flex-wrap gap-2 mt-3"><input id="mapPlaceSearch" class="form-control flex-grow-1" style="min-width:240px" placeholder="Search village, town, district, landmark or PIN code"><button type="button" class="btn btn-green" onclick="searchFarmPlace()">Search location</button><button type="button" class="btn btn-outline-success" onclick="mapUseGPS()">◎ Use my location</button></div><div id="mapSearchStatus" class="small text-muted mt-2" aria-live="polite">Search for a place to move the map, then draw your farm boundary.</div><div id="farmMap" style="height: min(78vh, 850px); min-height:620px; width:100%; border-radius:16px; margin-top:12px; background:#e8efe5"></div><form method="post" class="row g-2 mt-3"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="farm_id" value="{{selected['id']}}"><input type="hidden" name="geojson" id="geojson"><div class="col-md-5"><input class="form-control" name="plot_name" placeholder="Plot name" value="Main plot" required></div><div class="col"><button class="btn btn-green w-100" id="saveBoundary" disabled>Save drawn boundary</button></div></form><div class="muted mt-2" id="mapHint">Use the polygon tool on the map to draw your plot. Switch between satellite and street layers.</div>
    {% else %}<div class="text-center py-5"><h6>Register a farm first</h6><a class="btn btn-green" href="/farms">Add your farm</a></div>{% endif %}</div></div>
    <div class="col-12"><div class="cardx"><h5>Saved plot boundaries</h5>{% if saved %}{% for p in saved %}<div class="border-bottom py-3"><b>{{p['name']}}</b><div class="metric">{{'%.3f'|format(p['area_acres'] or 0)}} <small class="fs-6">acres</small></div><div class="muted">Saved {{p['created_at']}}</div></div>{% endfor %}{% else %}<p class="muted">No boundaries saved for this farm yet.</p>{% endif %}
    <div class="alert alert-info mt-3 small mb-0">Satellite imagery and map tiles require an internet connection. Boundaries are drawn by the user and are not automatically detected from satellite images.</div></div></div></div>
    {% if selected %}<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script><script src="https://unpkg.com/leaflet-draw@1.0.4/dist/leaflet.draw.js"></script><script>
    const map=L.map('farmMap',{zoomControl:true,preferCanvas:true}).setView([15.3173,75.7139],6);
    setTimeout(()=>map.invalidateSize(),250); window.smartAgroMap=map;
    const placeMarker=L.marker([15.3173,75.7139]);
    const street=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap'});
    const satellite=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{maxZoom:19,attribution:'Tiles © Esri'});
    satellite.addTo(map); L.control.layers({'Satellite':satellite,'Street':street}).addTo(map); L.control.scale({metric:true,imperial:true}).addTo(map);
    const drawn=new L.FeatureGroup();map.addLayer(drawn);
    const savedFeatures={{saved_geojson|safe}};
    savedFeatures.forEach(f=>{try{L.geoJSON(f).addTo(map)}catch(e){}});
    if(savedFeatures.length){const bounds=L.featureGroup(savedFeatures.map(f=>L.geoJSON(f))).getBounds();if(bounds.isValid())map.fitBounds(bounds.pad(.15));}
    map.addControl(new L.Control.Draw({draw:{polygon:{allowIntersection:false,showArea:true},polyline:false,rectangle:false,circle:false,circlemarker:false,marker:false},edit:{featureGroup:drawn}}));
    map.on(L.Draw.Event.CREATED,e=>{drawn.clearLayers();drawn.addLayer(e.layer);document.getElementById('geojson').value=JSON.stringify(e.layer.toGeoJSON());document.getElementById('saveBoundary').disabled=false;document.getElementById('mapHint').textContent='Boundary ready. Save it to attach it to this farm.';});
    map.on(L.Draw.Event.EDITED,()=>{const layer=drawn.getLayers()[0];if(layer)document.getElementById('geojson').value=JSON.stringify(layer.toGeoJSON());});
    map.on(L.Draw.Event.DELETED,()=>{document.getElementById('geojson').value='';document.getElementById('saveBoundary').disabled=true;});
    async function searchFarmPlace(){const q=document.getElementById('mapPlaceSearch').value.trim(),st=document.getElementById('mapSearchStatus');if(!q){st.textContent='Enter a village, town, district or landmark.';return;}st.textContent='Searching location…';try{const r=await fetch('/api/geocode?q='+encodeURIComponent(q));const x=await r.json();if(!r.ok)throw new Error(x.error||'Search service unavailable');const ll=[Number(x.latitude),Number(x.longitude)];map.setView(ll,16);placeMarker.setLatLng(ll).addTo(map).bindPopup(x.name).openPopup();st.textContent='Showing: '+x.name;}catch(e){st.textContent='Could not search right now. Check internet connection and try again.';}}
    document.getElementById('mapPlaceSearch').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();searchFarmPlace();}});
    function mapUseGPS(){const st=document.getElementById('mapSearchStatus');if(!navigator.geolocation){st.textContent='GPS is not supported by this browser.';return;}if(!window.isSecureContext){st.textContent='GPS requires HTTPS (localhost is supported).';return;}st.textContent='Waiting for device location permission…';navigator.geolocation.getCurrentPosition(p=>{const ll=[p.coords.latitude,p.coords.longitude];map.setView(ll,18);placeMarker.setLatLng(ll).addTo(map).bindPopup('Your current location').openPopup();st.textContent='GPS location loaded. Draw your plot boundary.';},e=>{const msg={1:'Permission denied. Allow location for this site.',2:'Device location unavailable. Check GPS/location services.',3:'GPS timed out. Try again outdoors.'};st.textContent=(msg[e.code]||'GPS unavailable.')+' Search by village or district instead.';},{enableHighAccuracy:true,timeout:20000,maximumAge:60000});}
    {% if selected and selected['village'] %}document.getElementById('mapPlaceSearch').value={{ (selected['village'] ~ ', ' ~ (selected['district'] or '') ~ ', ' ~ (selected['state'] or 'India'))|tojson }};searchFarmPlace();{% elif selected and selected['district'] %}document.getElementById('mapPlaceSearch').value={{ (selected['district'] ~ ', ' ~ (selected['state'] or 'India'))|tojson }};searchFarmPlace();{% endif %}
    </script>{% endif %}"""
    saved_geojson = [json.loads(row["geojson"]) for row in saved]
    return render_template_string(BASE_HTML, title="Satellite Land Mapping", body=render_template_string(body, farms=farms_list, selected=selected, saved=saved, saved_geojson=json.dumps(saved_geojson)), nav=NAV, endpoints=ENDPOINTS, user=current_user())

# ---------- Location-based climate history and seasonal outlook ----------
_GW_CLIMATE_CACHE = {}
_GW_CLIMATE_CACHE_TTL = 60 * 60 * 12

def _month_key(iso_value):
    return str(iso_value)[:7]

def _month_label(key):
    try: return datetime.strptime(key, "%Y-%m").strftime("%b %Y")
    except Exception: return key

def _monthly_from_hourly(payload, start_key=None, end_key=None):
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    rain = hourly.get("precipitation") or []
    humidity = hourly.get("relative_humidity_2m") or []
    grouped = {}
    for i, stamp_value in enumerate(times):
        key = _month_key(stamp_value)
        if start_key and key < start_key: continue
        if end_key and key > end_key: continue
        bucket = grouped.setdefault(key, {"rain_values": [], "humidity_values": []})
        if i < len(rain) and rain[i] is not None:
            try: bucket["rain_values"].append(float(rain[i]))
            except (TypeError, ValueError): pass
        if i < len(humidity) and humidity[i] is not None:
            try: bucket["humidity_values"].append(float(humidity[i]))
            except (TypeError, ValueError): pass
    result=[]
    for key in sorted(grouped):
        b=grouped[key]
        result.append({"month":key,"label":_month_label(key),
            "rainfall_mm":round(sum(b["rain_values"]),1) if b["rain_values"] else None,
            "humidity_pct":round(sum(b["humidity_values"])/len(b["humidity_values"]),1) if b["humidity_values"] else None,
            "rain_samples":len(b["rain_values"]),"humidity_samples":len(b["humidity_values"])})
    return result

def _month_shift(d, months):
    idx=d.year*12+(d.month-1)+months
    return date(idx//12,idx%12+1,1)


def _nasa_power_monthly(lat, lon, start_date, end_date):
    """NASA POWER daily AG-community rainfall and RH aggregated by month."""
    response = requests.get("https://power.larc.nasa.gov/api/temporal/daily/point",
        params={"parameters": "PRECTOTCORR,RH2M", "community": "AG",
                "longitude": lon, "latitude": lat,
                "start": start_date.strftime("%Y%m%d"), "end": end_date.strftime("%Y%m%d"),
                "format": "JSON"}, timeout=40,
        headers={"User-Agent": "SmartAgro/4.41 climate-service"})
    response.raise_for_status()
    payload = response.json() or {}
    parameters = (((payload.get("properties") or {}).get("parameter")) or {})
    rain = parameters.get("PRECTOTCORR") or {}
    humidity = parameters.get("RH2M") or {}
    grouped = {}
    for stamp, value in rain.items():
        if value is None or float(value) < -900:
            continue
        bucket = grouped.setdefault(str(stamp)[:6], {"rain": [], "rh": []})
        bucket["rain"].append(float(value))
    for stamp, value in humidity.items():
        if value is None or float(value) < -900:
            continue
        bucket = grouped.setdefault(str(stamp)[:6], {"rain": [], "rh": []})
        bucket["rh"].append(float(value))
    rows = []
    for key in sorted(grouped):
        bucket = grouped[key]
        month = f"{key[:4]}-{key[4:6]}"
        rows.append({"month": month, "label": _month_label(month),
            "rainfall_mm": round(sum(bucket["rain"]), 1) if bucket["rain"] else None,
            "humidity_pct": round(sum(bucket["rh"])/len(bucket["rh"]), 1) if bucket["rh"] else None,
            "rain_samples": len(bucket["rain"]), "humidity_samples": len(bucket["rh"])})
    return rows

@app.get('/api/geocode')
@login_required
def api_geocode_location():
    """Authenticated place lookup used by farm maps; OpenStreetMap Nominatim."""
    query = (request.args.get("q") or "").strip()[:250]
    if not query:
        return jsonify({"error": "Enter a village, district or PIN code."}), 400
    resolved = _geocode_city(query)
    if not resolved:
        return jsonify({"error": "Location not found. Try a nearby town or district."}), 404
    lat, lon, name = resolved
    return jsonify({"latitude": lat, "longitude": lon, "name": name})


@app.get('/groundwater/climate.json')
@login_required
def groundwater_climate_data():
    lat=num(request.args.get('lat'),-90,90); lon=num(request.args.get('lon'),-180,180)
    place=(request.args.get('place') or '').strip()[:250]
    if lat is None or lon is None:
        farm=user_default_farm(session['uid'])
        if not place and farm:
            place=', '.join(x for x in [farm['village'],farm['district'],farm['state']] if x)
        if place:
            try:
                resolved = _geocode_city(place)
                if resolved:
                    lat, lon, place = resolved
            except Exception:
                log.exception('Groundwater climate geocoding failed')
    if lat is None or lon is None:
        return jsonify({"error":"Select a location or save a farm location to load climate intelligence."}),400
    cache_key=(round(lat,3),round(lon,3))
    cached=_GW_CLIMATE_CACHE.get(cache_key)
    now=datetime.utcnow()
    if cached and (now-cached['at']).total_seconds() < _GW_CLIMATE_CACHE_TTL:
        return jsonify(cached['data'])
    try:
        # Six most recently completed calendar months; hourly reanalysis is
        # aggregated locally to monthly rainfall totals and mean RH.
        this_month=date.today().replace(day=1)
        hist_start=_month_shift(this_month,-6)
        hist_end=this_month-timedelta(days=1)
        warnings=[]
        historical=[]
        forecast=[]
        try:
            archive=_weather_http_get('https://archive-api.open-meteo.com/v1/archive',params={
                'latitude':lat,'longitude':lon,'start_date':hist_start.isoformat(),'end_date':hist_end.isoformat(),
                'hourly':'precipitation,relative_humidity_2m','timezone':'auto','models':'best_match'
            },timeout=35)
            historical=_monthly_from_hourly(archive.json(),hist_start.strftime('%Y-%m'),hist_end.strftime('%Y-%m'))
        except (requests.RequestException, ValueError) as exc:
            warnings.append('Open-Meteo historical archive unavailable; trying NASA POWER. ' + str(exc)[:120])
            try:
                historical = _nasa_power_monthly(lat, lon, hist_start, hist_end)
            except (requests.RequestException, ValueError, TypeError, KeyError) as nasa_exc:
                warnings.append('NASA POWER historical data unavailable. ' + str(nasa_exc)[:140])
        # Seasonal data is optional: a failure must not hide historical measurements.
        try:
            seasonal=_weather_http_get('https://seasonal-api.open-meteo.com/v1/seasonal',params={
                'latitude':lat,'longitude':lon,'hourly':'precipitation,relative_humidity_2m',
                'forecast_days':183,'timezone':'auto','models':'ecmwf_seasonal_seamless','cell_selection':'land'
            },timeout=45)
            forecast=_monthly_from_hourly(seasonal.json())
            next_month=_month_shift(this_month,1).strftime('%Y-%m')
            forecast=[x for x in forecast if x['month']>=next_month][:6]
        except (requests.RequestException, ValueError) as exc:
            warnings.append('Seasonal outlook unavailable. ' + str(exc)[:160])
        data={"location":{"name":place or f'{lat:.4f}, {lon:.4f}','latitude':lat,'longitude':lon},
            "historical":historical,"forecast":forecast,
            "sources":[{"name":"NASA POWER Daily API (agricultural community; fallback for historical rainfall and humidity)","url":"https://power.larc.nasa.gov/docs/services/api/temporal/daily/","type":"historical_reanalysis_fallback"},
                       {"name":"Open-Meteo Historical Weather API (ERA5/ERA5-Land reanalysis)","url":"https://open-meteo.com/en/docs/historical-weather-api","type":"historical_reanalysis"},
                       {"name":"ECMWF SEAS5 / EC46 via Open-Meteo Seasonal API","url":"https://open-meteo.com/en/docs/seasonal-forecast-api","type":"seasonal_model_outlook"}],
            "generated_at":datetime.utcnow().isoformat(timespec='seconds')+'Z',
            "notes":{"historical":"Grid-based reanalysis, not a local rain-gauge measurement. Months may be absent if the provider has no returned samples.",
                     "forecast":"Ensemble seasonal outlook at about 36 km resolution; not bias-corrected. Use as a wet/dry tendency and planning signal, not a precise village-level prediction.",
                     "humidity":"Forecast relative humidity is aggregated from the seasonal model's 6-hourly values; unavailable months remain blank."}}
        if not historical: data['warnings']=['Historical provider returned no monthly samples for this location/date range.']
        if not forecast: data.setdefault('warnings',[]).append('Seasonal provider returned no forecast months; check provider availability and retry.')
        _GW_CLIMATE_CACHE[cache_key]={'at':now,'data':data}
        return jsonify(data)
    except requests.RequestException as exc:
        log.warning('Groundwater climate provider unavailable: %s',exc)
        if cached:
            stale=dict(cached['data'])
            stale['stale']=True
            stale.setdefault('warnings',[]).append('Showing previously cached climate data because the provider is temporarily unavailable.')
            return jsonify(stale)
        return jsonify({"error":"Climate data provider is temporarily unavailable. No cached result exists yet; please retry later.","detail":str(exc)[:240]}),502
    except Exception:
        log.exception('Groundwater climate aggregation failed')
        return jsonify({"error":"Climate data could not be processed for this location."}),500

@app.route('/groundwater', methods=['GET','POST'])
@login_required
def groundwater():
    farm=user_default_farm(session["uid"]); observations=allrows("SELECT * FROM groundwater_observations WHERE user_id=? ORDER BY observation_date DESC,id DESC LIMIT 500",(session["uid"],)); loc=""; search_lat=num(request.values.get('lat'),-90,90); search_lon=num(request.values.get('lon'),-180,180)
    gw_latest = observations[0] if observations else None
    gw_distinct_wells = len({(round(float(o['latitude']), 4), round(float(o['longitude']), 4), str(o['well_name'] or '')) for o in observations})
    gw_average_depth = round(sum(float(o['depth_m']) for o in observations) / len(observations), 2) if observations else None
    gw_same_well = []
    if gw_latest:
        gw_same_well = [o for o in observations if round(float(o['latitude']),4)==round(float(gw_latest['latitude']),4) and round(float(o['longitude']),4)==round(float(gw_latest['longitude']),4) and str(o['well_name'] or '')==str(gw_latest['well_name'] or '')]
    gw_change = round(float(gw_same_well[0]['depth_m']) - float(gw_same_well[1]['depth_m']), 2) if len(gw_same_well)>1 else None
    if request.method in ('POST','GET'):
        lat=search_lat; lon=search_lon; loc=request.values.get('place','').strip()
        if lat is not None and lon is not None: loc=f"{lat:.5f}, {lon:.5f}"
        elif not loc and farm: loc=", ".join(x for x in [farm['village'],farm['district'],farm['state']] if x)
        if not loc: flash("Share your location or enter a village / district.","warning")
    body="""<div class='cardx mb-3'><h5>Groundwater intelligence · mapped well observations</h5><p class='muted'>Search a place or use GPS. The map can show location and imported well measurements. Optical satellite imagery cannot directly measure groundwater depth; depth requires CGWB/well monitoring or geophysical survey data. Potential-zone layers are screening only.</p><form method='get' id='gwform'><input type='hidden' name='lat' id='glat'><input type='hidden' name='lon' id='glon'><div class='row g-2'><div class='col-md-8'><input class='form-control' name='place' placeholder='Village, address or district' value='{{loc}}'></div><div class='col-md-4'><button class='btn btn-green w-100'>Search location</button></div></div><button type='button' class='btn btn-outline-success mt-2' onclick="if(!window.isSecureContext){alert('GPS requires HTTPS (localhost is supported).');return;}if(!navigator.geolocation){alert('This browser does not support GPS.');return;}navigator.geolocation.getCurrentPosition(p=>{document.getElementById('glat').value=p.coords.latitude;document.getElementById('glon').value=p.coords.longitude;document.getElementById('gwform').requestSubmit()},e=>{const m={1:'Allow location permission for this site.',2:'Turn on device location services.',3:'GPS timed out. Try again outdoors.'};alert((m[e.code]||'GPS unavailable.')+' You can search by address.');},{enableHighAccuracy:true,timeout:20000,maximumAge:60000})">Use my current location</button></form></div>
<div class='cardx mb-3' id='gw-climate-card'><div class='d-flex justify-content-between align-items-center flex-wrap gap-2'><div><h5 class='mb-1'>Rainfall & humidity · monthly climate intelligence</h5><p class='muted small mb-0'>Six completed months of historical reanalysis and six months of ECMWF seasonal outlook.</p></div><button type='button' class='btn btn-outline-success btn-sm' id='gw-climate-refresh'>Refresh climate data</button></div><div id='gw-climate-status' class='small muted mt-3'>Choose a location above to load climate data.</div><div class='row g-3 mt-1'><div class='col-lg-6'><h6 class='text-success'>Historical · previous 6 completed months</h6><div class='table-responsive'><table class='table table-sm' id='gw-historical-table'><thead><tr><th>Month</th><th>Rainfall (mm)</th><th>Avg humidity</th></tr></thead><tbody></tbody></table></div></div><div class='col-lg-6'><h6 class='text-primary'>Seasonal outlook · next 6 months</h6><div class='table-responsive'><table class='table table-sm' id='gw-forecast-table'><thead><tr><th>Month</th><th>Rainfall (mm)</th><th>Avg humidity</th></tr></thead><tbody></tbody></table></div></div></div><div class='small muted mt-2' id='gw-climate-notes'></div><div class='small mt-2' id='gw-climate-sources'></div></div>
<div class='cardx mb-3'><div class='d-flex justify-content-between flex-wrap gap-2'><div><h5 class='mb-1'>Groundwater health snapshot</h5><p class='muted mb-0'>Computed from your own uploaded or recorded well measurements.</p></div><span class='badge text-bg-success'>Measured records only</span></div><div class='row g-3 mt-1'><div class='col-6 col-lg-3'><div class='gw-stat'><b>{{observations|length}}</b><small>Recorded measurements</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><b>{{gw_distinct_wells}}</b><small>Distinct well locations</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><b>{{gw_average_depth if gw_average_depth is not none else "Not available"}}{% if gw_average_depth is not none %} m{% endif %}</b><small>Average recorded depth</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><b>{{gw_latest["depth_m"] if gw_latest else "Not available"}}{% if gw_latest %} m{% endif %}</b><small>Latest recorded depth</small></div></div></div>{% if gw_latest %}<div class='alert alert-info mt-3 mb-0'><b>Latest well reading:</b> {{gw_latest["well_name"] or "Monitoring point"}} on {{gw_latest["observation_date"] or "date not supplied"}}. {% if gw_change is not none %}At this same mapped well, the latest depth differs from the previous available reading by {{gw_change}} metres. A positive change means water was measured deeper below ground. This is not a regional trend.{% else %}Add an earlier dated reading from this same well to compare water levels over time.{% endif %}</div>{% else %}<div class='empty-state mt-3'><b>No well measurements yet</b><p class='mb-0'>Import dated readings from CGWB, your state groundwater department or a documented field survey to activate well-level comparisons.</p></div>{% endif %}<div class='row g-3 mt-1'><div class='col-md-6'><div class='gw-stat h-100'><b>Recharge context</b><small>Use the rainfall history and seasonal outlook as regional context. Rainfall alone does not prove aquifer recharge.</small></div></div><div class='col-md-6'><div class='gw-stat h-100'><b>Water-use planning</b><small>Combine well depth with pump discharge, pumping hours, soil moisture and crop demand before changing abstraction.</small></div></div></div></div>
<div class='cardx mb-3'><h5>Import groundwater monitoring CSV</h5><p class='muted small'>Required columns: latitude, longitude, depth_m. Optional: observation_date, well_name, source. Use real readings from a government monitoring dataset or a documented field survey.</p><form method='post' action='/groundwater/import' enctype='multipart/form-data'><input type='hidden' name='_csrf' value='{{csrf()}}'><input type='file' class='form-control mb-2' name='observations' accept='.csv,text/csv' required><button class='btn btn-outline-success'>Import readings</button></form></div>
<div class='cardx mb-3'><div class='d-flex flex-wrap justify-content-between align-items-center gap-2'><div><h5>Groundwater & satellite explorer</h5><p class='muted mb-0'>Explore terrain context and overlay verified monitoring-well readings. Satellite imagery does not directly measure groundwater depth.</p></div><a class='btn btn-outline-success btn-sm' href='https://bhuvan-app1.nrsc.gov.in' target='_blank' rel='noopener'>Open ISRO–NRSC Bhuvan layers ↗</a></div><div id='gwmap' style='height:420px;border-radius:12px;margin-top:14px'></div><small class='muted'>Satellite layer is for surface/terrain context. Actual groundwater depth must come from CGWB/state monitoring wells or field surveys.</small><details class='mt-3'><summary class='fw-bold text-success'>Bhuvan NRSC groundwater / thematic map portal</summary><p class='muted small mt-2'>The national Bhuvan portal may restrict embedding in third-party websites. If the map does not load below, use the Open Bhuvan button above.</p><iframe title='ISRO NRSC Bhuvan portal' src='https://bhuvan-app1.nrsc.gov.in' loading='lazy' referrerpolicy='strict-origin-when-cross-origin' style='width:100%;height:480px;border:1px solid var(--line);border-radius:14px' sandbox='allow-scripts allow-same-origin allow-forms allow-popups'></iframe></details></div>{% if observations %}<div class='cardx'><h5>Available well readings ({{observations|length}})</h5><div class='table-responsive mt-3'><table class='table table-sm'><thead><tr><th>Well</th><th>Depth below ground</th><th>Observation date</th><th>Source</th></tr></thead><tbody>{% for o in observations %}<tr><td>{{o.well_name or 'Monitoring point'}}</td><td>{{'%.2f'|format(o.depth_m)}} m</td><td>{{o.observation_date or 'Not provided'}}</td><td>{{o.source or 'User supplied'}}</td></tr>{% endfor %}</tbody></table></div><small class='muted'>Depths are shown as supplied in the CSV. Compare dates, measurement methods and well identifiers before making irrigation decisions.</small></div><link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'><script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script><script>const mm=L.map('gwmap').setView([15.3,75.7],6);const osm=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'});const sat=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{attribution:'Tiles © Esri'});osm.addTo(mm);L.control.layers({'Street map':osm,'Satellite imagery':sat}).addTo(mm);const searchLat={{search_lat|tojson}};const searchLon={{search_lon|tojson}};if(searchLat!==null&&searchLon!==null){mm.setView([searchLat,searchLon],13);L.marker([searchLat,searchLon]).addTo(mm).bindPopup('Selected location · no measured depth').openPopup();}const wells={{ observations|map(attribute='latitude')|list|tojson }};const pts={{ observations|map(attribute='longitude')|list|tojson }};const depths={{ observations|map(attribute='depth_m')|list|tojson }};const names={{ observations|map(attribute='well_name')|list|tojson }};const dates={{ observations|map(attribute='observation_date')|list|tojson }};let bounds=[];for(let i=0;i<wells.length;i++){let pt=[wells[i],pts[i]];bounds.push(pt);L.marker(pt).addTo(mm).bindPopup((names[i]||'Monitoring point')+' · '+depths[i]+' m · '+(dates[i]||'date not supplied'));}if(bounds.length && (searchLat===null || searchLon===null))mm.fitBounds(bounds,{padding:[25,25]});const gf=document.getElementById('gwform');gf.addEventListener('submit',async e=>{const place=gf.querySelector('[name=place]').value.trim();if(!place)return;e.preventDefault();try{const r=await fetch('/api/geocode?q='+encodeURIComponent(place));const a=await r.json();if(!r.ok)throw new Error(a.error||'Location not found');mm.setView([+a.latitude,+a.longitude],12);L.marker([+a.latitude,+a.longitude]).addTo(mm).bindPopup(a.name).openPopup();}catch(err){alert('Map search unavailable.');}});</script>{% else %}<div class='cardx muted'>No measured groundwater observations are available for this account yet. The map above remains available for GPS/address exploration. Import CGWB or verified field measurements to see actual depth values; no depth will be guessed.</div><link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'><script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script><script>document.addEventListener('DOMContentLoaded',()=>{const m=L.map('gwmap').setView([15.3,75.7],6);const osm=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'});const sat=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{attribution:'Tiles © Esri'});osm.addTo(m);L.control.layers({'Street map':osm,'Satellite imagery':sat}).addTo(m);const slat={{search_lat|tojson}};const slon={{search_lon|tojson}};if(slat!==null&&slon!==null){m.setView([slat,slon],13);L.marker([slat,slon]).addTo(m).bindPopup('Selected location · no measured depth').openPopup();}const form=document.getElementById('gwform');form.addEventListener('submit',async e=>{const place=form.querySelector('[name=place]').value.trim();if(!place)return;e.preventDefault();try{const r=await fetch('/api/geocode?q='+encodeURIComponent(place));const a=await r.json();if(!r.ok)throw new Error(a.error||'Location not found');m.setView([+a.latitude,+a.longitude],12);L.marker([+a.latitude,+a.longitude]).addTo(m).bindPopup(a.name).openPopup();}catch(err){alert('Map search unavailable.');}});});</script>{% endif %}<script>
(async function(){const status=document.getElementById('gw-climate-status'),hist=document.querySelector('#gw-historical-table tbody'),fc=document.querySelector('#gw-forecast-table tbody'),notes=document.getElementById('gw-climate-notes'),sources=document.getElementById('gw-climate-sources'),form=document.getElementById('gwform');async function loadClimate(){status.textContent='Loading location-based climate data…';hist.innerHTML='';fc.innerHTML='';notes.textContent='';sources.innerHTML='';const params=new URLSearchParams(),la=document.getElementById('glat').value,lo=document.getElementById('glon').value,place=form.querySelector('[name=place]').value.trim();if(la&&lo){params.set('lat',la);params.set('lon',lo);}else if(place){params.set('place',place);}try{const r=await fetch('/groundwater/climate.json?'+params.toString()),d=await r.json();if(!r.ok)throw new Error(d.error||'Climate data unavailable');function rows(target,data){if(!data||!data.length){target.innerHTML='<tr><td colspan="3" class="muted">No provider data returned for this period.</td></tr>';return;}data.forEach(x=>{const tr=document.createElement('tr');[x.label,x.rainfall_mm===null?'—':x.rainfall_mm.toFixed(1),x.humidity_pct===null?'—':x.humidity_pct.toFixed(1)+'%'].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td);});target.appendChild(tr);});}rows(hist,d.historical);rows(fc,d.forecast);status.textContent='Location: '+d.location.name+' · '+d.location.latitude.toFixed(4)+', '+d.location.longitude.toFixed(4)+' · Updated '+new Date(d.generated_at).toLocaleString();notes.textContent=d.notes.historical+' '+d.notes.forecast+' '+d.notes.humidity;(d.sources||[]).forEach(x=>{const a=document.createElement('a');a.href=x.url;a.target='_blank';a.rel='noopener';a.textContent=x.name;a.className='me-3';sources.appendChild(a);});(d.warnings||[]).forEach(w=>{const el=document.createElement('div');el.className='text-warning';el.textContent=w;notes.appendChild(el);});}catch(e){status.textContent=e.message;status.className='small text-danger mt-3';}}document.getElementById('gw-climate-refresh').addEventListener('click',loadClimate);const q=new URLSearchParams(location.search);if(q.has('lat')&&q.has('lon')){document.getElementById('glat').value=q.get('lat');document.getElementById('glon').value=q.get('lon');loadClimate();}else if(form.querySelector('[name=place]').value.trim()){loadClimate();}})();
</script>"""
    # Monthly groundwater trend is aggregated only from actual imported observations.
    from collections import defaultdict
    monthly=defaultdict(list)
    for ob in observations:
        try:
            key=datetime.strptime(str(ob['observation_date'])[:10],'%Y-%m-%d').strftime('%b %Y')
            monthly[key].append(float(ob['depth_m']))
        except (ValueError,TypeError):
            continue
    month_keys=[]
    dated_months=[]
    for ob in observations:
        try: dated_months.append(datetime.strptime(str(ob['observation_date'])[:10],'%Y-%m-%d').date().replace(day=1))
        except (ValueError,TypeError): pass
    cursor=max(dated_months) if dated_months else date.today().replace(day=1)
    for _ in range(12):
        month_keys.insert(0,cursor.strftime('%b %Y'))
        cursor=(cursor.replace(day=1)-timedelta(days=1)).replace(day=1)
    month_values=[round(sum(monthly[k])/len(monthly[k]),2) if monthly.get(k) else None for k in month_keys]
    body += """<section class='cardx mt-3'><div class='d-flex flex-wrap justify-content-between align-items-center gap-2'><div><h5>12-month groundwater intelligence</h5><p class='muted mb-0'>Monthly depth trend for the selected account's imported well observations. Missing months remain visible as gaps.</p></div><span class='insight-chip'>Measured records only</span></div><div class='gw-chart mt-3'><canvas id='gwMonthlyChart' aria-label='Monthly groundwater depth chart'></canvas></div><div class='row g-2 mt-2'><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>Groundwater depth</small><b id='gwLatestDepth'>—</b><small>latest measured value</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>Rainfall history</small><b>See climate panel</b><small>needs location climate data</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>Humidity history</small><b>See climate panel</b><small>needs location climate data</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>6-month forecast</small><b>ECMWF outlook</b><small>see monthly climate panel</small></div></div></div><div class='alert alert-light border small mt-3 mb-0'><b>Data quality:</b> Groundwater depth uses dated imported well measurements only. Missing months are shown as gaps. Rainfall and humidity use the separate cited climate-data panel; no groundwater forecast is inferred from climate alone.</div><div id='gw-chart-status' class='small muted mt-2' aria-live='polite'></div></section><script>document.addEventListener('DOMContentLoaded',()=>{const labels={{month_keys|tojson}};const vals={{month_values|tojson}};const cv=document.getElementById('gwMonthlyChart');if(cv&&window.Chart){new Chart(cv,{type:'line',data:{labels,datasets:[{label:'Average depth below ground (m)',data:vals,borderColor:'#16834d',backgroundColor:'#79c68b33',fill:true,tension:.3,spanGaps:false,pointRadius:5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:true}},scales:{y:{reverse:true,title:{display:true,text:'Depth (m below ground level)'}},x:{grid:{display:false}}}}});}const v=vals.filter(x=>x!==null);if(v.length)document.getElementById('gwLatestDepth').textContent=v[v.length-1]+' m';const st=document.getElementById('gw-chart-status');if(st)st.textContent=window.Chart?(v.length?'Chart displays '+v.length+' months with measured observations; gaps are intentional.':'No dated readings in the displayed period. Import a dated well-observation CSV to populate the graph.'):'Chart library did not load. Check the network connection and refresh.';});</script>"""
    return render_template_string(BASE_HTML,title='Groundwater Intelligence',body=render_template_string(body,observations=observations,loc=loc,search_lat=search_lat,search_lon=search_lon,month_keys=month_keys,month_values=month_values,gw_latest=gw_latest,gw_distinct_wells=gw_distinct_wells,gw_average_depth=gw_average_depth,gw_change=gw_change),nav=NAV,endpoints=ENDPOINTS,user=current_user())

@app.post('/groundwater/import')
@login_required
def groundwater_import():
    f=request.files.get('observations')
    if not f or not f.filename.lower().endswith('.csv'):
        flash('Choose a CSV file.','danger'); return redirect(url_for('groundwater'))
    try:
        text=f.stream.read(2*1024*1024).decode('utf-8-sig'); reader=csv.DictReader(io.StringIO(text)); required={'latitude','longitude','depth_m'}
        if not reader.fieldnames or not required.issubset({x.strip() for x in reader.fieldnames}): raise ValueError('CSV must contain latitude, longitude and depth_m columns.')
        count=0
        for row in reader:
            lat=num(row.get('latitude'),-90,90); lon=num(row.get('longitude'),-180,180); depth=num(row.get('depth_m'),0,10000)
            if lat is None or lon is None or depth is None: continue
            q("INSERT INTO groundwater_observations(user_id,latitude,longitude,depth_m,observation_date,well_name,source,created_at) VALUES(?,?,?,?,?,?,?,?)",(session['uid'],lat,lon,depth,(row.get('observation_date') or '')[:30],(row.get('well_name') or '')[:120],(row.get('source') or 'User supplied CSV')[:200],stamp())); count+=1
        if not count: raise ValueError('No valid observations found. Check the numeric coordinate and depth columns.')
        flash(f'Imported {count} groundwater observations. Their source and dates remain visible.','success')
    except Exception as exc: flash(str(exc),'danger')
    return redirect(url_for('groundwater'))


# ---------- Local service discovery and in-app booking ----------
@app.template_filter("from_json")
def _from_json_filter(value):
    try:
        data = json.loads(value or "[]")
        return data if isinstance(data, list) else []
    except (TypeError, ValueError):
        return []

# Nearby services, provider listings and booking workflows were retired in V4.33.

# ---------- AgriRent: multi-machine owner marketplace and booking ----------
AGRIRENT_CATEGORIES = ["Tractor", "Combine harvester", "Rotavator / tiller", "Seed drill", "Power weeder", "Sprayer", "Reaper", "Thresher", "Trailer", "JCB / earthmover", "Pump set", "Other"]
AGRIRENT_DEMO = {"Tractor":"tractor.webp", "Combine harvester":"combine-harvester.webp", "Rotavator / tiller":"rotavator.webp", "Sprayer":"sprayer.webp"}


def _rental_photo_url(photo):
    return url_for("agrirent_photo", photo_id=photo["id"]) if photo else ""


@app.get('/agrirent')
@login_required
def agrirent():
    category=(request.args.get('category') or '').strip()
    district=(request.args.get('district') or '').strip()
    search=(request.args.get('q') or '').strip()
    rate_sort=request.args.get('sort','newest')
    clauses=["m.is_active=1"]; args=[]
    if category and category in AGRIRENT_CATEGORIES: clauses.append('m.category=?'); args.append(category)
    if district: clauses.append('(m.district LIKE ? OR m.taluk LIKE ? OR m.village LIKE ?)'); args.extend([f'%{district}%']*3)
    if search: clauses.append('(m.title LIKE ? OR m.brand LIKE ? OR m.model LIKE ? OR m.description LIKE ?)'); args.extend([f'%{search}%']*4)
    order='m.rate ASC, m.created_at DESC' if rate_sort=='price_low' else ('m.rate DESC, m.created_at DESC' if rate_sort=='price_high' else 'm.created_at DESC')
    machines=allrows(f'''SELECT m.*,u.name owner_name,u.mobile owner_mobile,
      (SELECT p.id FROM rental_machine_photos p WHERE p.machine_id=m.id ORDER BY p.is_cover DESC,p.id LIMIT 1) cover_photo,
      (SELECT COUNT(*) FROM rental_machine_photos p WHERE p.machine_id=m.id) photo_count
      FROM rental_machines m JOIN users u ON u.id=m.owner_id WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT 120''',args)
    mine=allrows('''SELECT m.*,(SELECT p.id FROM rental_machine_photos p WHERE p.machine_id=m.id ORDER BY p.is_cover DESC,p.id LIMIT 1) cover_photo,
      (SELECT COUNT(*) FROM rental_bookings b WHERE b.machine_id=m.id AND b.status='pending') pending_count
      FROM rental_machines m WHERE m.owner_id=? ORDER BY m.created_at DESC''',(session['uid'],))
    photo_rows=allrows('SELECT id,machine_id,stored_name,is_cover FROM rental_machine_photos WHERE owner_id=? ORDER BY machine_id,is_cover DESC,id',(session['uid'],))
    photo_map={}
    for _photo in photo_rows: photo_map.setdefault(_photo['machine_id'],[]).append(_photo)
    incoming=allrows('''SELECT b.*,m.title machine_title,u.name renter_name,u.mobile renter_mobile FROM rental_bookings b
      JOIN rental_machines m ON m.id=b.machine_id JOIN users u ON u.id=b.renter_id WHERE b.owner_id=? ORDER BY b.created_at DESC LIMIT 40''',(session['uid'],))
    outgoing=allrows('''SELECT b.*,m.title machine_title,u.name owner_name,u.mobile owner_mobile FROM rental_bookings b
      JOIN rental_machines m ON m.id=b.machine_id JOIN users u ON u.id=b.owner_id WHERE b.renter_id=? ORDER BY b.created_at DESC LIMIT 40''',(session['uid'],))
    stats={"machines":len(mine),"active":sum(1 for m in mine if m['is_active']),"pending":sum(int(m['pending_count'] or 0) for m in mine),"requests":len(outgoing)}
    return render_template_string(BASE_HTML,title='AgriRent Marketplace',body=render_template_string(r'''<style>
      .rent-hero{position:relative;overflow:hidden;border-radius:24px;background:linear-gradient(115deg,#123c2b,#28663d 55%,#d4a849);color:#fff;padding:28px 30px;min-height:210px}
      .rent-hero:after{content:'🚜';position:absolute;right:5%;bottom:-25px;font-size:150px;opacity:.22;transform:rotate(-8deg)}
      .rent-pill{display:inline-flex;border:1px solid #ffffff66;background:#ffffff18;border-radius:999px;padding:6px 11px;font-size:12px;margin:4px 5px 0 0}
      .rent-card{background:#fff;border:1px solid #e6ecdf;border-radius:18px;overflow:hidden;height:100%;box-shadow:0 8px 24px #193d2410;transition:transform .18s,box-shadow .18s}.rent-card:hover{transform:translateY(-3px);box-shadow:0 14px 32px #193d241a}
      .rent-photo{height:190px;width:100%;object-fit:cover;background:#e8efe7}.rent-photo-empty{height:190px;display:grid;place-items:center;background:linear-gradient(135deg,#dcebd9,#f5edcf);font-size:62px}
      .rent-price{font-size:23px;font-weight:800;color:#1c663c}.rent-meta{font-size:12px;color:#708073}.rent-tag{font-size:11px;border-radius:999px;background:#edf5e9;color:#245c3a;padding:5px 9px}
      .rent-section{background:#fff;border:1px solid #e6ecdf;border-radius:18px;padding:20px}.rent-label{font-size:12px;color:#65766a;font-weight:700}.rent-stat{background:#f4f8f1;border-radius:13px;padding:12px}.rent-stat b{display:block;font-size:22px;color:#1e633b}
      .rent-owner-card{border:1px solid #e4ebdf;border-radius:13px;padding:13px;background:#fbfdf9}.rent-form .form-label{font-size:12px;font-weight:700;color:#526456}
      .rent-photo-preview{width:100%;height:100px;object-fit:cover;border-radius:10px}.rent-booking{border:1px solid #e6ecdf;border-radius:13px;padding:13px;background:#fff}
      @media(max-width:575px){.rent-hero{padding:22px 18px}.rent-hero:after{font-size:90px;right:-5px}.rent-photo{height:160px}}
    </style>
    <section class="rent-hero mb-3"><div class="position-relative" style="z-index:1;max-width:690px"><span class="rent-pill">SMARTAGRO · AGRIRENT</span><h2 class="fw-bold mt-3 mb-2">The right machine. The right time. Better farming.</h2><p class="mb-3" style="max-width:560px;color:#e5f2e6">Discover farm machinery near your village, compare rental terms and send a booking request. Owners can list and manage many machines from one account.</p><a href="#rent-browse" class="btn btn-light fw-bold me-2">Explore machinery</a><a href="#rent-owner" class="btn btn-outline-light fw-semibold">List your machinery</a></div></section>
    <div class="row g-2 mb-3"><div class="col-6 col-lg-3"><div class="rent-stat"><small class="rent-meta">Your listed machines</small><b>{{stats.machines}}</b></div></div><div class="col-6 col-lg-3"><div class="rent-stat"><small class="rent-meta">Active listings</small><b>{{stats.active}}</b></div></div><div class="col-6 col-lg-3"><div class="rent-stat"><small class="rent-meta">Booking requests received</small><b>{{stats.pending}}</b></div></div><div class="col-6 col-lg-3"><div class="rent-stat"><small class="rent-meta">Your rental requests</small><b>{{stats.requests}}</b></div></div></div>
    <section id="rent-browse" class="rent-section mb-3"><div class="d-flex flex-wrap justify-content-between gap-2 align-items-center mb-3"><div><h4 class="mb-1">Find farm machinery</h4><p class="rent-meta mb-0">Browse owner-listed equipment. Confirm availability and final charges with the owner.</p></div><span class="rent-tag">{{machines|length}} listings shown</span></div>
      <form class="row g-2" method="get" action="{{url_for('agrirent')}}"><div class="col-md-4"><input class="form-control" name="q" value="{{search}}" placeholder="Search tractor, brand, model…"></div><div class="col-md-3"><select class="form-select" name="category"><option value="">All machine categories</option>{% for c in categories %}<option {% if c==category %}selected{% endif %}>{{c}}</option>{% endfor %}</select></div><div class="col-md-3"><input class="form-control" name="district" value="{{district}}" placeholder="District / taluk / village"></div><div class="col-md-2"><select class="form-select" name="sort"><option value="newest" {% if sort=='newest' %}selected{% endif %}>Latest</option><option value="price_low" {% if sort=='price_low' %}selected{% endif %}>Price: low</option><option value="price_high" {% if sort=='price_high' %}selected{% endif %}>Price: high</option></select></div><div class="col-12"><button class="btn btn-green">Search machinery</button> <a class="btn btn-outline-secondary" href="{{url_for('agrirent')}}">Clear filters</a></div></form>
      <div class="row g-3 mt-1">{% for m in machines %}<div class="col-md-6 col-xl-4"><article class="rent-card">{% if m.cover_photo %}<img class="rent-photo" src="{{url_for('agrirent_photo',photo_id=m.cover_photo)}}" alt="{{m.title}} machine photograph" loading="lazy">{% elif m.category in demo %}<img class="rent-photo" src="{{url_for('static',filename='agrirent/'+demo[m.category])}}" alt="Example {{m.category}} photograph" loading="lazy">{% else %}<div class="rent-photo-empty">🚜</div>{% endif %}<div class="p-3"><div class="d-flex justify-content-between gap-2 align-items-start"><span class="rent-tag">{{m.category}}</span><span class="rent-meta">{{m.photo_count}} photo(s)</span></div><h5 class="fw-bold mt-2 mb-1">{{m.title}}</h5><div class="rent-meta">{{m.brand or 'Brand not specified'}}{% if m.model %} · {{m.model}}{% endif %} · {{m.condition}}</div><div class="rent-price mt-2">₹{{'%.0f'|format(m.rate)}} <small class="rent-meta fw-normal">/ {{m.rate_unit}}</small></div><div class="rent-meta mt-1">📍 {{m.village or m.taluk or m.district or m.state or 'Location not specified'}}{% if m.district %}, {{m.district}}{% endif %}</div><div class="d-flex flex-wrap gap-1 mt-2">{% if m.operator_available %}<span class="rent-tag">Operator available</span>{% endif %}{% if m.delivery_available %}<span class="rent-tag">Delivery possible</span>{% endif %}<span class="rent-tag">Deposit ₹{{'%.0f'|format(m.deposit or 0)}}</span></div><hr><div class="d-flex justify-content-between align-items-center"><div><b>{{m.owner_name}}</b><div class="rent-meta">Machine owner</div></div>{% if m.owner_id==uid %}<span class="badge text-bg-secondary">Your listing</span>{% else %}<button class="btn btn-green btn-sm" type="button" onclick="document.getElementById('book-{{m.id}}').classList.toggle('d-none')">Request booking</button>{% endif %}</div>{% if m.owner_id!=uid %}<form id="book-{{m.id}}" class="rent-owner-card mt-3 d-none" method="post" action="{{url_for('agrirent_book',machine_id=m.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="fw-bold mb-2">Booking request</div><div class="row g-2"><div class="col-6"><label class="rent-label">Start date</label><input class="form-control form-control-sm" type="date" name="start_date" min="{{today}}" required></div><div class="col-6"><label class="rent-label">End date</label><input class="form-control form-control-sm" type="date" name="end_date" min="{{today}}" required></div><div class="col-6"><label class="rent-label">{{m.rate_unit|title}} quantity</label><input class="form-control form-control-sm" type="number" name="quantity" min="1" max="365" step="1" value="1" required></div><div class="col-6"><label class="rent-label">Note to owner</label><input class="form-control form-control-sm" name="farmer_note" maxlength="500" placeholder="Village, crop, timing…"></div><div class="col-12"><button class="btn btn-green btn-sm w-100">Send booking request</button><small class="rent-meta">Estimated rent: ₹{{'%.0f'|format(m.rate)}} × selected {{m.rate_unit}}s. Final charges are confirmed by the owner.</small></div></div></form>{% endif %}</div></article></div>{% else %}<div class="col-12"><div class="text-center py-4"><div style="font-size:48px">🚜</div><h5>No matching machines yet</h5><p class="rent-meta">Try another district or category, or be the first owner to add a machine.</p></div></div>{% endfor %}</div>
    </section>
    <section id="rent-owner" class="rent-section mb-3"><div class="d-flex justify-content-between flex-wrap gap-2"><div><h4 class="mb-1">List your machinery</h4><p class="rent-meta mb-0">One owner account can publish multiple independent machine listings. Add real photos from your gallery.</p></div><span class="rent-tag">Owner workspace</span></div>
      <form class="rent-form row g-3 mt-1" method="post" action="{{url_for('agrirent_add_machine')}}" enctype="multipart/form-data"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="col-md-6"><label class="form-label">Machine title *</label><input class="form-control" name="title" required maxlength="100" placeholder="e.g. Mahindra 575 DI Tractor"></div><div class="col-md-3"><label class="form-label">Category *</label><select class="form-select" name="category" required>{% for c in categories %}<option>{{c}}</option>{% endfor %}</select></div><div class="col-md-3"><label class="form-label">Condition</label><select class="form-select" name="condition"><option>Excellent</option><option selected>Good</option><option>Fair</option></select></div><div class="col-md-3"><label class="form-label">Brand</label><input class="form-control" name="brand" maxlength="60"></div><div class="col-md-3"><label class="form-label">Model</label><input class="form-control" name="model" maxlength="60"></div><div class="col-md-3"><label class="form-label">Manufacturing year</label><input class="form-control" type="number" name="year" min="1960" max="{{year}}"></div><div class="col-md-3"><label class="form-label">Rental price (₹) *</label><input class="form-control" type="number" name="rate" min="1" max="10000000" step="0.01" required></div><div class="col-md-3"><label class="form-label">Price unit</label><select class="form-select" name="rate_unit"><option value="day">Per day</option><option value="hour">Per hour</option><option value="acre">Per acre</option><option value="job">Per job</option></select></div><div class="col-md-3"><label class="form-label">Security deposit (₹)</label><input class="form-control" type="number" name="deposit" min="0" max="10000000" step="1" value="0"></div><div class="col-md-3"><label class="form-label">State</label><input class="form-control" name="state" value="{{user.state or 'Karnataka'}}" maxlength="60"></div><div class="col-md-3"><label class="form-label">District *</label><input class="form-control" name="district" value="{{user.district or ''}}" required maxlength="80"></div><div class="col-md-3"><label class="form-label">Taluk</label><input class="form-control" name="taluk" maxlength="80"></div><div class="col-md-3"><label class="form-label">Village</label><input class="form-control" name="village" maxlength="80"></div><div class="col-md-4"><label class="form-label">Contact mobile</label><input class="form-control" name="contact_mobile" value="{{user.mobile or ''}}" maxlength="20"></div><div class="col-md-4"><label class="form-label">Fuel / rental terms</label><input class="form-control" name="fuel_terms" placeholder="e.g. Diesel by renter" maxlength="180"></div><div class="col-md-4"><label class="form-label">Delivery charge (₹)</label><input class="form-control" name="delivery_charge" type="number" min="0" max="1000000" step="1" value="0"></div><div class="col-12"><label class="form-label">Description and included attachments</label><textarea class="form-control" name="description" rows="3" maxlength="1500" placeholder="Working condition, implements included, suitable work, operating instructions…"></textarea></div><div class="col-md-6"><div class="form-check"><input class="form-check-input" type="checkbox" name="operator_available" value="1" id="rentOperator"><label class="form-check-label" for="rentOperator">Operator / driver available</label></div></div><div class="col-md-6"><div class="form-check"><input class="form-check-input" type="checkbox" name="delivery_available" value="1" id="rentDelivery"><label class="form-check-label" for="rentDelivery">Delivery / transport can be arranged</label></div></div><div class="col-12"><label class="form-label">Machine photographs (up to 6 images, JPG / PNG / WEBP, max 5 MB each)</label><input class="form-control" type="file" name="photos" accept="image/jpeg,image/png,image/webp" multiple><div id="rentPreview" class="row g-2 mt-1"></div><small class="rent-meta">Use actual machine photos so farmers can inspect condition. The first uploaded photo becomes the cover image.</small></div><div class="col-12"><button class="btn btn-green px-4">＋ Publish machine listing</button></div></form>
    </section>
    <section class="rent-section mb-3"><h4 class="mb-1">My machinery listings</h4><p class="rent-meta">Manage each machine independently. You can pause or reactivate a listing.</p><div class="row g-2">{% for m in mine %}<div class="col-md-6"><div class="rent-owner-card h-100"><div class="d-flex justify-content-between gap-2"><div><b>{{m.title}}</b><div class="rent-meta">{{m.category}} · ₹{{'%.0f'|format(m.rate)}} / {{m.rate_unit}}</div><div class="rent-meta">{{m.district or 'Location not set'}} · {{m.pending_count}} pending request(s)</div><div class="d-flex flex-wrap gap-2 mt-2">{% for ph in photo_map.get(m.id,[]) %}<div class="position-relative"><img src="{{url_for('agrirent_photo',photo_id=ph.id)}}" alt="Machine gallery photo" style="width:72px;height:56px;object-fit:cover;border-radius:8px"><form method="post" action="{{url_for('agrirent_delete_photo',photo_id=ph.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-danger py-0 px-1 position-absolute top-0 end-0" aria-label="Remove photo">×</button></form></div>{% endfor %}</div></div><span class="badge {{'text-bg-success' if m.is_active else 'text-bg-secondary'}}">{{'Active' if m.is_active else 'Paused'}}</span></div><div class="d-flex gap-2 mt-3"><a class="btn btn-sm btn-outline-primary" href="{{url_for('agrirent_edit_machine',machine_id=m.id)}}">Edit details</a><form method="post" enctype="multipart/form-data" action="{{url_for('agrirent_add_photos',machine_id=m.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><label class="btn btn-sm btn-outline-secondary mb-0">Add photos<input type="file" name="photos" accept="image/jpeg,image/png,image/webp" multiple hidden onchange="this.form.requestSubmit()"></label></form><form method="post" action="{{url_for('agrirent_toggle_machine',machine_id=m.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-outline-success">{{'Pause listing' if m.is_active else 'Activate listing'}}</button></form><form method="post" action="{{url_for('agrirent_delete_machine',machine_id=m.id)}}" onsubmit="return confirm('Remove this listing from the marketplace? Existing booking records will be preserved.');"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-outline-danger">Remove listing</button></form></div></div></div>{% else %}<div class="col-12"><div class="rent-owner-card rent-meta">You have not listed a machine yet. Add your first machine above. You can add more at any time.</div></div>{% endfor %}</div></section>
    <div class="row g-3"><div class="col-lg-6"><section class="rent-section h-100"><h4>Incoming booking requests</h4>{% for b in incoming %}<div class="rent-booking mt-2"><div class="d-flex justify-content-between"><b>{{b.machine_title}}</b><span class="rent-tag">{{b.status|title}}</span></div><div class="rent-meta">{{b.renter_name}} · {{b.start_date}} to {{b.end_date}} · {{b.quantity}} unit(s)</div>{% if b.status=='accepted' and b.renter_mobile %}<div class="rent-meta">Renter contact: {{b.renter_mobile}}</div>{% endif %}<b>Estimated ₹{{'%.0f'|format(b.estimated_total)}}</b>{% if b.farmer_note %}<div class="rent-meta mt-1">Farmer note: {{b.farmer_note}}</div>{% endif %}{% if b.status=='pending' %}<div class="d-flex gap-2 mt-2"><form method="post" action="{{url_for('agrirent_booking_status',booking_id=b.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="status" value="accepted"><button class="btn btn-sm btn-success">Accept</button></form><form method="post" action="{{url_for('agrirent_booking_status',booking_id=b.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="status" value="rejected"><button class="btn btn-sm btn-outline-danger">Decline</button></form></div>{% elif b.status=='accepted' %}<form class="mt-2" method="post" action="{{url_for('agrirent_booking_status',booking_id=b.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="status" value="completed"><button class="btn btn-sm btn-outline-success">Mark rental completed</button></form>{% endif %}</div>{% else %}<p class="rent-meta">No booking requests received yet.</p>{% endfor %}</section></div><div class="col-lg-6"><section class="rent-section h-100"><h4>My booking requests</h4>{% for b in outgoing %}<div class="rent-booking mt-2"><div class="d-flex justify-content-between"><b>{{b.machine_title}}</b><span class="rent-tag">{{b.status|title}}</span></div><div class="rent-meta">Owner: {{b.owner_name}} · {{b.start_date}} to {{b.end_date}}</div>{% if b.status=='accepted' and b.owner_mobile %}<div class="rent-meta">Owner contact: {{b.owner_mobile}}</div>{% endif %}<b>Estimated ₹{{'%.0f'|format(b.estimated_total)}}</b>{% if b.status=='pending' %}<form class="mt-2" method="post" action="{{url_for('agrirent_cancel_booking',booking_id=b.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-outline-danger">Cancel request</button></form>{% endif %}</div>{% else %}<p class="rent-meta">You have not requested a rental yet.</p>{% endfor %}</section></div></div>
    <script>(function(){const input=document.querySelector('input[name="photos"]'),preview=document.getElementById('rentPreview');if(!input||!preview)return;input.addEventListener('change',()=>{preview.innerHTML='';[...input.files].slice(0,6).forEach(f=>{if(!/^image\/(jpeg|png|webp)$/.test(f.type)||f.size>5*1024*1024)return;const col=document.createElement('div');col.className='col-4 col-md-2';const img=document.createElement('img');img.className='rent-photo-preview';img.alt='Selected machine photo';img.src=URL.createObjectURL(f);col.appendChild(img);preview.appendChild(col);});});})();</script>
    ''',machines=machines,mine=mine,incoming=incoming,outgoing=outgoing,stats=stats,photo_map=photo_map,categories=AGRIRENT_CATEGORIES,category=category,district=district,search=search,sort=rate_sort,uid=session['uid'],today=date.today().isoformat(),demo=AGRIRENT_DEMO,user=current_user()),nav=NAV,endpoints=ENDPOINTS,user=current_user())


@app.post('/agrirent/machines')
@login_required
def agrirent_add_machine():
    f=request.form
    title=(f.get('title') or '').strip(); category=(f.get('category') or '').strip()
    rate=num(f.get('rate'),0.01,10_000_000); deposit=num(f.get('deposit','0'),0,10_000_000); delivery_charge=num(f.get('delivery_charge','0'),0,1_000_000)
    if not title or len(title)>100 or category not in AGRIRENT_CATEGORIES or rate is None or deposit is None or delivery_charge is None or not (f.get('district') or '').strip():
        flash('Enter a valid machine title, category, rental price and district.','danger'); return redirect(url_for('agrirent')+'#rent-owner')
    year=num(f.get('year'),1960,date.today().year) if f.get('year') else None
    cur=q('''INSERT INTO rental_machines(owner_id,title,category,brand,model,year,condition,description,rate,rate_unit,deposit,operator_available,delivery_available,delivery_charge,fuel_terms,state,district,taluk,village,contact_mobile,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(
      session['uid'],title,category,(f.get('brand') or '').strip()[:60],(f.get('model') or '').strip()[:60],int(year) if year else None,(f.get('condition') or 'Good')[:20],(f.get('description') or '').strip()[:1500],rate,(f.get('rate_unit') if f.get('rate_unit') in ('day','hour','acre','job') else 'day'),deposit,int('operator_available' in f),int('delivery_available' in f),delivery_charge,(f.get('fuel_terms') or '').strip()[:180],(f.get('state') or '').strip()[:60],(f.get('district') or '').strip()[:80],(f.get('taluk') or '').strip()[:80],(f.get('village') or '').strip()[:80],(f.get('contact_mobile') or '').strip()[:20],stamp(),stamp()))
    machine_id=cur.lastrowid
    files=request.files.getlist('photos')
    if len(files)>6:
        q('DELETE FROM rental_machines WHERE id=? AND owner_id=?',(machine_id,session['uid']))
        flash('Choose no more than six photos per machine.','danger'); return redirect(url_for('agrirent')+'#rent-owner')
    try:
        from PIL import Image, ImageOps
        folder=UPLOADS/'agrirent'/str(session['uid']); folder.mkdir(parents=True,exist_ok=True)
        saved=0
        for photo in files:
            if not photo or not photo.filename: continue
            raw=photo.stream.read(5*1024*1024+1)
            if len(raw)>5*1024*1024: raise ValueError('Each photo must be 5 MB or smaller.')
            photo.stream.seek(0)
            try:
                im=Image.open(io.BytesIO(raw)); im.verify(); im=Image.open(io.BytesIO(raw)); im=ImageOps.exif_transpose(im).convert('RGB')
            except Exception: raise ValueError('One selected file is not a valid JPG, PNG or WEBP image.')
            if im.width<120 or im.height<120: raise ValueError('Machine photos must be at least 120 × 120 pixels.')
            im.thumbnail((1800,1400)); stored=f"machine-{machine_id}-{secrets.token_hex(12)}.webp"; target=folder/stored; im.save(target,'WEBP',quality=86,method=6)
            q('INSERT INTO rental_machine_photos(machine_id,owner_id,stored_name,original_name,is_cover,created_at) VALUES(?,?,?,?,?,?)',(machine_id,session['uid'],stored,secure_filename(photo.filename)[:180],int(saved==0),stamp())); saved+=1
        flash('Machine listing published. Add actual photos to build farmer trust.' if saved else 'Machine listing published. You can add photos by creating a new listing with images in this release.','success')
    except Exception as exc:
        q('DELETE FROM rental_machines WHERE id=? AND owner_id=?',(machine_id,session['uid']))
        flash(str(exc),'danger')
    return redirect(url_for('agrirent')+'#rent-owner')


@app.get('/agrirent/photo/<int:photo_id>')
@login_required
def agrirent_photo(photo_id):
    photo=one('SELECT stored_name,owner_id FROM rental_machine_photos WHERE id=?',(photo_id,))
    if not photo: abort(404)
    path=UPLOADS/'agrirent'/str(photo['owner_id'])/photo['stored_name']
    if not path.is_file(): abort(404)
    return send_file(path,mimetype='image/webp',conditional=True)


@app.route('/agrirent/machines/<int:machine_id>/edit', methods=['GET','POST'])
@login_required
def agrirent_edit_machine(machine_id):
    m=one('SELECT * FROM rental_machines WHERE id=? AND owner_id=?',(machine_id,session['uid']))
    if not m: abort(404)
    if request.method=='POST':
        f=request.form; rate=num(f.get('rate'),0.01,10_000_000); deposit=num(f.get('deposit','0'),0,10_000_000); delivery=num(f.get('delivery_charge','0'),0,1_000_000)
        if not (f.get('title') or '').strip() or rate is None or deposit is None or delivery is None or not (f.get('district') or '').strip():
            flash('Enter a valid title, rental price and district.','danger'); return redirect(url_for('agrirent_edit_machine',machine_id=machine_id))
        q('''UPDATE rental_machines SET title=?,brand=?,model=?,year=?,condition=?,description=?,rate=?,rate_unit=?,deposit=?,operator_available=?,delivery_available=?,delivery_charge=?,fuel_terms=?,state=?,district=?,taluk=?,village=?,contact_mobile=?,updated_at=? WHERE id=? AND owner_id=?''',(
          (f.get('title') or '').strip()[:100],(f.get('brand') or '').strip()[:60],(f.get('model') or '').strip()[:60],int(num(f.get('year'),1960,date.today().year)) if f.get('year') and num(f.get('year'),1960,date.today().year) else None,(f.get('condition') or 'Good')[:20],(f.get('description') or '').strip()[:1500],rate,f.get('rate_unit') if f.get('rate_unit') in ('day','hour','acre','job') else 'day',deposit,int('operator_available' in f),int('delivery_available' in f),delivery,(f.get('fuel_terms') or '').strip()[:180],(f.get('state') or '').strip()[:60],(f.get('district') or '').strip()[:80],(f.get('taluk') or '').strip()[:80],(f.get('village') or '').strip()[:80],(f.get('contact_mobile') or '').strip()[:20],stamp(),machine_id,session['uid']))
        flash('Machine details updated.','success'); return redirect(url_for('agrirent')+'#rent-owner')
    body=r'''<section class="rent-section"><a href="{{url_for('agrirent')}}#rent-owner">← Back to AgriRent</a><h3 class="mt-3">Edit machine listing</h3><form method="post" class="row g-3"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="col-md-6"><label>Machine title</label><input class="form-control" name="title" value="{{m.title}}" required></div><div class="col-md-3"><label>Brand</label><input class="form-control" name="brand" value="{{m.brand or ''}}"></div><div class="col-md-3"><label>Model</label><input class="form-control" name="model" value="{{m.model or ''}}"></div><div class="col-md-3"><label>Year</label><input class="form-control" type="number" name="year" min="1960" max="{{year}}" value="{{m.year or ''}}"></div><div class="col-md-3"><label>Condition</label><select class="form-select" name="condition">{% for x in ['Excellent','Good','Fair'] %}<option {% if x==m.condition %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-3"><label>Rental price ₹</label><input class="form-control" type="number" name="rate" min="1" step=".01" value="{{m.rate}}" required></div><div class="col-md-3"><label>Price unit</label><select class="form-select" name="rate_unit">{% for x in ['day','hour','acre','job'] %}<option {% if x==m.rate_unit %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-3"><label>Deposit ₹</label><input class="form-control" type="number" name="deposit" min="0" value="{{m.deposit or 0}}"></div><div class="col-md-3"><label>State</label><input class="form-control" name="state" value="{{m.state or ''}}"></div><div class="col-md-3"><label>District</label><input class="form-control" name="district" value="{{m.district or ''}}" required></div><div class="col-md-3"><label>Taluk</label><input class="form-control" name="taluk" value="{{m.taluk or ''}}"></div><div class="col-md-3"><label>Village</label><input class="form-control" name="village" value="{{m.village or ''}}"></div><div class="col-md-4"><label>Contact mobile</label><input class="form-control" name="contact_mobile" value="{{m.contact_mobile or ''}}"></div><div class="col-md-4"><label>Delivery charge ₹</label><input class="form-control" type="number" min="0" name="delivery_charge" value="{{m.delivery_charge or 0}}"></div><div class="col-md-4"><label>Fuel terms</label><input class="form-control" name="fuel_terms" value="{{m.fuel_terms or ''}}"></div><div class="col-12"><label>Description</label><textarea class="form-control" name="description" rows="4">{{m.description or ''}}</textarea></div><div class="col-md-6"><label><input type="checkbox" name="operator_available" value="1" {% if m.operator_available %}checked{% endif %}> Operator available</label></div><div class="col-md-6"><label><input type="checkbox" name="delivery_available" value="1" {% if m.delivery_available %}checked{% endif %}> Delivery available</label></div><div class="col-12"><button class="btn btn-green">Save changes</button></div></form></section>'''
    return render_template_string(BASE_HTML,title='Edit AgriRent Listing',body=render_template_string(body,m=m),nav=NAV,endpoints=ENDPOINTS,user=current_user())


@app.post('/agrirent/machines/<int:machine_id>/photos')
@login_required
def agrirent_add_photos(machine_id):
    m=one('SELECT id FROM rental_machines WHERE id=? AND owner_id=?',(machine_id,session['uid']))
    if not m: abort(404)
    files=[x for x in request.files.getlist('photos') if x and x.filename]
    existing=one('SELECT COUNT(*) n FROM rental_machine_photos WHERE machine_id=?',(machine_id,))['n']
    if not files or existing+len(files)>6:
        flash('Select photos and keep the gallery at six images or fewer.','warning'); return redirect(url_for('agrirent')+'#rent-owner')
    try:
        from PIL import Image,ImageOps
        folder=UPLOADS/'agrirent'/str(session['uid']); folder.mkdir(parents=True,exist_ok=True)
        for photo in files:
            raw=photo.stream.read(5*1024*1024+1)
            if len(raw)>5*1024*1024: raise ValueError('Each photo must be 5 MB or smaller.')
            im=Image.open(io.BytesIO(raw)); im.verify(); im=Image.open(io.BytesIO(raw)); im=ImageOps.exif_transpose(im).convert('RGB')
            if im.width<120 or im.height<120: raise ValueError('Photos must be at least 120 × 120 pixels.')
            im.thumbnail((1800,1400)); stored=f"machine-{machine_id}-{secrets.token_hex(12)}.webp"; im.save(folder/stored,'WEBP',quality=86,method=6)
            q('INSERT INTO rental_machine_photos(machine_id,owner_id,stored_name,original_name,is_cover,created_at) VALUES(?,?,?,?,?,?)',(machine_id,session['uid'],stored,secure_filename(photo.filename)[:180],int(existing==0),stamp())); existing+=1
        flash('Machine gallery updated.','success')
    except Exception as exc: flash('Photo upload failed: '+str(exc),'danger')
    return redirect(url_for('agrirent')+'#rent-owner')


@app.post('/agrirent/photos/<int:photo_id>/delete')
@login_required
def agrirent_delete_photo(photo_id):
    photo=one('SELECT * FROM rental_machine_photos WHERE id=? AND owner_id=?',(photo_id,session['uid']))
    if not photo: abort(404)
    q('DELETE FROM rental_machine_photos WHERE id=? AND owner_id=?',(photo_id,session['uid']))
    path=UPLOADS/'agrirent'/str(session['uid'])/photo['stored_name']
    try: path.unlink(missing_ok=True)
    except OSError: pass
    remaining=one('SELECT id FROM rental_machine_photos WHERE machine_id=? ORDER BY id LIMIT 1',(photo['machine_id'],))
    if remaining: q('UPDATE rental_machine_photos SET is_cover=1 WHERE id=?',(remaining['id'],))
    flash('Photo removed.','success'); return redirect(url_for('agrirent')+'#rent-owner')


@app.post('/agrirent/machines/<int:machine_id>/toggle')
@login_required
def agrirent_toggle_machine(machine_id):
    machine=one('SELECT id,is_active FROM rental_machines WHERE id=? AND owner_id=?',(machine_id,session['uid']))
    if not machine: abort(404)
    q('UPDATE rental_machines SET is_active=?,updated_at=? WHERE id=? AND owner_id=?',(0 if machine['is_active'] else 1,stamp(),machine_id,session['uid']))
    flash('Listing status updated.','success'); return redirect(url_for('agrirent')+'#rent-owner')


@app.post('/agrirent/machines/<int:machine_id>/delete')
@login_required
def agrirent_delete_machine(machine_id):
    machine=one('SELECT id FROM rental_machines WHERE id=? AND owner_id=?',(machine_id,session['uid']))
    if not machine: abort(404)
    q('UPDATE rental_machines SET is_active=0,updated_at=? WHERE id=? AND owner_id=?',(stamp(),machine_id,session['uid']))
    flash('Listing removed from the marketplace and archived. Existing booking records were preserved.','success'); return redirect(url_for('agrirent')+'#rent-owner')


@app.post('/agrirent/book/<int:machine_id>')
@login_required
def agrirent_book(machine_id):
    m=one('SELECT * FROM rental_machines WHERE id=? AND is_active=1',(machine_id,))
    if not m: abort(404)
    if m['owner_id']==session['uid']:
        flash('You cannot book your own machine listing.','warning'); return redirect(url_for('agrirent'))
    try:
        start=date.fromisoformat(request.form.get('start_date','')); end=date.fromisoformat(request.form.get('end_date',''))
        quantity=num(request.form.get('quantity'),1,365)
        if start<date.today() or end<start or (end-start).days>365 or quantity is None: raise ValueError('Choose valid future dates and a quantity between 1 and 365.')
        overlap=one('''SELECT id FROM rental_bookings WHERE machine_id=? AND status IN ('pending','accepted') AND start_date<=? AND end_date>=?''',(machine_id,end.isoformat(),start.isoformat()))
        if overlap: raise ValueError('This machine already has a pending or accepted request for overlapping dates. Please choose another date range or contact the owner.')
        units=(end-start).days+1 if m['rate_unit']=='day' else quantity
        total=round(m['rate']*units,2)
        q('INSERT INTO rental_bookings(machine_id,owner_id,renter_id,start_date,end_date,quantity,estimated_total,farmer_note,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(machine_id,m['owner_id'],session['uid'],start.isoformat(),end.isoformat(),quantity,total,(request.form.get('farmer_note') or '').strip()[:500],'pending',stamp(),stamp()))
        flash(f'Booking request sent. Estimated rental amount ₹{total:,.0f}; owner must confirm final terms.','success')
    except ValueError as exc: flash(str(exc),'danger')
    return redirect(url_for('agrirent')+'#rent-browse')


@app.post('/agrirent/bookings/<int:booking_id>/cancel')
@login_required
def agrirent_cancel_booking(booking_id):
    b=one('SELECT id,status FROM rental_bookings WHERE id=? AND renter_id=?',(booking_id,session['uid']))
    if not b: abort(404)
    if b['status']!='pending':
        flash('Only pending booking requests can be cancelled here. Contact the owner for an accepted booking.','warning')
    else:
        q('UPDATE rental_bookings SET status=?,updated_at=? WHERE id=? AND renter_id=?',('cancelled',stamp(),booking_id,session['uid']))
        flash('Booking request cancelled.','success')
    return redirect(url_for('agrirent'))


@app.post('/agrirent/bookings/<int:booking_id>/status')
@login_required
def agrirent_booking_status(booking_id):
    b=one('SELECT * FROM rental_bookings WHERE id=? AND owner_id=?',(booking_id,session['uid']))
    if not b: abort(404)
    status=(request.form.get('status') or '').strip()
    if b['status']=='accepted' and status=='completed':
        q('UPDATE rental_bookings SET status=?,updated_at=? WHERE id=? AND owner_id=?',(status,stamp(),booking_id,session['uid']))
        flash('Rental marked as completed.','success'); return redirect(url_for('agrirent'))
    if b['status']!='pending' or status not in ('accepted','rejected'): abort(400)
    if status=='accepted':
        conflict=one('''SELECT id FROM rental_bookings WHERE machine_id=? AND id<>? AND status='accepted' AND start_date<=? AND end_date>=?''',(b['machine_id'],booking_id,b['end_date'],b['start_date']))
        if conflict:
            flash('Cannot accept: another booking has already been accepted for overlapping dates.','danger'); return redirect(url_for('agrirent'))
    q('UPDATE rental_bookings SET status=?,updated_at=? WHERE id=? AND owner_id=?',(status,stamp(),booking_id,session['uid']))
    flash('Booking request '+status+'.','success'); return redirect(url_for('agrirent'))


# ---------- V3.8 unified crop intelligence (shared by recommendation, comparison and simulator) ----------
CROP_PROFILES = [
("Rice","Clay/loam",5.5,7.0,120,180,120,80,40,1200,2500,25,35,120,"Kharif","High"),
("Wheat","Loam/clay loam",6.0,7.5,100,150,60,40,40,450,650,10,25,120,"Rabi","Medium"),
("Maize","Loam",5.5,7.5,80,120,120,60,40,500,800,18,32,100,"Kharif/Rabi","Medium"),
("Ragi","Red/lateritic",5.0,7.0,60,100,40,20,20,400,800,20,30,110,"Kharif","Low"),
("Pearl millet","Sandy/loam",5.5,7.5,50,80,40,20,20,250,600,25,35,85,"Kharif","Low"),
("Sorghum","Black/loam",5.5,8.0,60,100,80,40,40,400,800,25,32,110,"Kharif/Rabi","Low"),
("Chickpea","Black/loam",6.0,8.0,20,40,20,40,20,400,650,15,25,110,"Rabi","Low"),
("Pigeon pea","Black/red",5.5,7.5,30,60,20,50,20,600,1000,20,30,160,"Kharif","Low"),
("Green gram","Sandy loam",6.0,7.5,20,40,20,40,20,350,600,25,35,65,"Kharif/Zaid","Low"),
("Black gram","Clay loam",6.0,7.5,20,40,20,40,20,500,750,25,35,80,"Kharif/Rabi","Low"),
("Groundnut","Sandy loam",5.5,7.0,20,40,40,40,40,500,1000,22,30,110,"Kharif/Rabi","Medium"),
("Soybean","Loam",6.0,7.5,30,60,20,60,40,600,1000,20,30,105,"Kharif","Medium"),
("Mustard","Loam",6.0,7.5,40,60,40,20,20,300,500,10,25,120,"Rabi","Low"),
("Sunflower","Loam",6.0,8.0,40,60,60,40,40,400,700,20,30,100,"Kharif/Rabi","Medium"),
("Sesame","Sandy loam",5.5,7.5,20,40,20,20,20,350,600,25,35,90,"Kharif","Low"),
("Cotton","Black soil",5.5,8.0,60,100,80,40,40,700,1300,21,30,160,"Kharif","High"),
("Sugarcane","Deep loam",6.0,8.0,150,250,150,60,60,1500,2500,20,35,300,"Year-round","High"),
("Potato","Sandy loam",5.0,6.5,100,150,120,60,100,500,750,15,25,100,"Rabi","High"),
("Tomato","Loam",5.5,7.5,100,150,100,50,50,600,1000,18,30,110,"Year-round","High"),
("Onion","Loam",6.0,7.5,80,120,100,50,50,350,550,13,25,120,"Rabi/Kharif","Medium"),
("Chilli","Well-drained loam",5.5,7.0,100,150,100,50,50,600,1000,20,30,150,"Kharif/Rabi","High"),
("Okra","Loam",6.0,7.5,80,120,80,40,40,500,800,22,32,90,"Kharif/Zaid","Medium"),
("Brinjal","Loam",5.5,7.0,100,150,100,50,50,600,1000,20,30,150,"Year-round","High"),
("Cabbage","Loam",6.0,7.5,100,150,120,60,60,400,700,15,25,100,"Rabi","Medium"),
("Cauliflower","Loam",6.0,7.5,100,150,120,60,60,400,700,15,25,100,"Rabi","Medium"),
("Carrot","Sandy loam",5.5,7.0,60,100,60,40,40,300,500,15,25,100,"Rabi","Low"),
("Cucumber","Sandy loam",5.5,7.0,80,120,80,40,40,400,700,22,32,80,"Zaid/Kharif","Medium"),
("Watermelon","Sandy loam",5.5,7.0,60,100,60,40,40,300,500,22,32,90,"Zaid","Medium"),
("Pumpkin","Loam",5.5,7.5,60,100,60,40,40,400,700,20,30,100,"Kharif/Zaid","Low"),
("Banana","Deep loam",6.0,7.5,180,250,200,60,200,1200,2200,20,35,300,"Year-round","High"),
("Papaya","Well-drained loam",6.0,7.0,100,150,100,50,50,1000,1500,22,32,240,"Year-round","High"),
("Mango","Deep loam",5.5,7.5,80,120,100,50,50,750,2500,24,35,1500,"Year-round","Medium"),
("Turmeric","Loam",5.5,7.5,100,150,100,50,50,1000,2000,20,30,240,"Kharif","Medium"),
("Ginger","Loam",5.5,6.5,100,150,100,50,50,1500,3000,20,30,240,"Kharif","Medium"),
("Garlic","Loam",6.0,7.5,80,120,100,50,50,350,550,12,25,120,"Rabi","Medium"),
("Coriander","Loam",6.0,8.0,40,60,30,20,20,300,500,15,25,100,"Rabi","Low"),
("Lentil","Loam",6.0,8.0,20,40,20,40,20,300,500,15,25,110,"Rabi","Low"),
("Peas","Loam",6.0,7.5,40,60,40,40,20,400,650,12,22,100,"Rabi","Medium"),
("Cowpea","Sandy loam",5.5,7.5,20,40,20,40,20,400,750,22,32,75,"Kharif/Zaid","Low"),
("Jowar","Black/loam",5.5,8.0,60,100,80,40,40,400,800,25,32,110,"Kharif/Rabi","Low"),
("Barley","Loam",6.0,8.0,40,60,40,20,20,300,500,12,25,110,"Rabi","Low"),
("Sweet potato","Sandy loam",5.5,7.0,60,100,60,40,40,750,1500,21,30,120,"Kharif/Rabi","Medium"),
("Capsicum","Loam",5.5,7.0,100,150,100,50,50,600,1000,18,28,120,"Rabi","High"),
("Bottle gourd","Loam",6.0,7.5,80,120,80,40,40,500,800,22,32,100,"Kharif/Zaid","Medium"),
("Cluster bean","Sandy loam",6.0,8.0,20,40,20,30,20,250,500,25,35,90,"Kharif","Low"),
("Sesbania","Clay loam",5.5,7.5,20,40,20,20,20,500,1000,22,32,90,"Kharif","Low"),
]
def _crop_score(profile, x):
    """Strict transparent farm-fit screen. Missing evidence is never guessed."""
    name,soil,phlo,phhi,nlo,nhi,plo,phi,klo,rlo,rhi,tlo,thi,dur,season,water_need=profile
    score=100.0; reasons=[]; warnings=[]; hard_reject=False
    ph=x.get("ph")
    if ph is not None:
        delta=max(phlo-ph,0,ph-phhi)
        score-=min(32,delta*16)
        reasons.append("soil pH fits" if delta==0 else f"pH outside preferred {phlo:.1f}–{phhi:.1f} range")
    st=(x.get("soil") or "").strip().lower()
    if st and st not in ("any","unknown","not sure"):
        aliases={"red soil":"red","lateritic":"lateritic","black soil":"black","sandy":"sandy","sandy loam":"sandy loam","clay":"clay","clay loam":"clay loam","loam":"loam"}
        observed=aliases.get(st,st)
        prefs=[v.strip().lower() for v in soil.replace("/"," ").split()]
        # Texture-family matches: sandy loam is not silently treated as every loam.
        match=any(observed==v or v in observed or observed in v or (observed in ("red","lateritic") and v in ("red","lateritic")) or (observed=="black" and v=="black") for v in prefs)
        if match:
            reasons.append("soil texture matches crop profile")
        else:
            score-=30; warnings.append("Soil texture differs from the crop's preferred soil")
            reasons.append("major soil-texture mismatch")
    else:
        warnings.append("Soil type not supplied; soil-fit cannot be confirmed")
    for key,lo,hi in (("n",nlo,nhi),("p",plo,phi),("k",klo,max(klo*2,klo+20))):
        val=x.get(key)
        if val is not None:
            gap=max(lo-val,0,val-hi)
            score-=min(14,gap/max(hi,1)*22)
    rain=x.get("rainfall")
    if rain is not None:
        if rain<rlo:
            deficit=(rlo-rain)/max(rlo,1)
            penalty=min(45,deficit*55)
            # Assured irrigation can offset part, but not erase a large seasonal deficit.
            if x.get("water","").lower() in ("assured","high","good"):
                penalty*=0.55
            score-=penalty
            reasons.append("seasonal rainfall below crop requirement")
            if deficit>=0.60 and x.get("water","").lower() in ("low","limited","rainfed"):
                hard_reject=True; warnings.append("Rainfall deficit is too large for the stated rainfed/low-water supply")
        elif rain>rhi:
            excess=(rain-rhi)/max(rhi,1)
            score-=min(42,excess*45)
            reasons.append("seasonal rainfall exceeds preferred range; drainage risk")
            if excess>=0.75:
                warnings.append("High rainfall may cause waterlogging; drainage must be verified")
        else: reasons.append("seasonal rainfall within crop profile range")
    else:
        warnings.append("Seasonal rainfall not supplied; climate fit is incomplete")
    temp=x.get("temp")
    if temp is not None:
        delta=max(tlo-temp,0,temp-thi)
        if delta:
            score-=min(48,delta*7)
            reasons.append("temperature outside preferred growing range")
            if delta>=6:
                hard_reject=True; warnings.append("Temperature is far outside the crop profile range")
        else: reasons.append("temperature within crop profile range")
    else:
        warnings.append("Growing-season average temperature not supplied")
    requested=(x.get("season") or "").lower()
    if requested and requested not in ("any","all") and "year-round" not in season.lower() and requested not in season.lower():
        score-=24; warnings.append("Selected season does not match the crop profile")
    availability=(x.get("water") or "").strip().lower()
    demand=water_need.lower()
    if availability in ("low","limited","rainfed"):
        if demand=="high":
            score-=42; warnings.append("Crop has high irrigation demand but farm water is limited")
            if availability in ("low","rainfed"):
                hard_reject=True
        elif demand=="medium":
            score-=22; warnings.append("Medium water-demand crop may be risky with limited water")
        else: reasons.append("low water demand fits stated availability")
    elif availability in ("medium",):
        if demand=="high": score-=25; warnings.append("High water demand may exceed medium water availability")
        else: reasons.append("water demand broadly fits stated availability")
    elif availability in ("assured","high","good"):
        reasons.append("assured water available")
    else:
        warnings.append("Water availability not supplied; water-fit cannot be confirmed")
    region_focus=set(x.get("region_crop_focus") or [])
    if region_focus:
        aliases={"Paddy":"Rice","Bengal gram":"Chickpea","Finger millet":"Ragi"}
        focus={aliases.get(v,v).casefold() for v in region_focus}
        if name.casefold() in focus:
            score+=8; reasons.append("crop appears in the documented regional university/KVK focus list")
        else:
            score-=8; warnings.append("Crop is not listed in the available regional focus summary; verify with local KVK")
    if x.get("region"):
        reasons.append("farm location recorded: "+str(x["region"])[:90])
    score=max(0,min(100,round(score)))
    pest_focus={"Rice":"Stem borer, brown planthopper, blast","Wheat":"Rusts, aphids, termites","Maize":"Fall armyworm, stem borer, leaf blights","Cotton":"Pink bollworm, whitefly, sucking pests","Tomato":"Fruit borer, whitefly, early blight","Groundnut":"Leaf spot, rust, leaf miner","Chickpea":"Pod borer, wilt","Pigeon pea":"Pod borer, wilt","Potato":"Late blight, early blight, aphids","Banana":"Rhizome / pseudostem weevil, Sigatoka","Sugarcane":"Early shoot borer, top borer, smut","Chilli":"Thrips, mites, fruit rot","Onion":"Thrips, purple blotch","Brinjal":"Shoot and fruit borer, whitefly"}.get(name,"Scout locally prevalent borers, sucking pests and foliar diseases")
    known=sum(x.get(k) is not None and x.get(k)!="" for k in ("ph","n","p","k","rainfall","temp"))+sum(bool(x.get(k)) for k in ("soil","season","water","region"))
    confidence="Low" if known<=2 else ("Moderate" if known<=5 else "Higher")
    # Per-crop explanation uses the actual profile bounds and farmer inputs, not shared generic prose.
    why=[]
    if st and st not in ("any","unknown","not sure"):
        why.append((f"{st.title()} matches this crop's profile soil ({soil})." if "major soil-texture mismatch" not in reasons else f"{st.title()} differs from the preferred {soil} soil profile."))
    if requested:
        why.append((f"{requested.title()} is within this crop's listed season ({season})." if requested in season.lower() or "year-round" in season.lower() else f"{requested.title()} is outside this crop's listed season ({season})."))
    if rain is not None:
        why.append(f"Seasonal rainfall estimate {rain:g} mm; crop profile range {rlo}–{rhi} mm.")
    else:
        why.append(f"Seasonal rainfall not available; profile reference is {rlo}–{rhi} mm, so rainfall fit is unscored.")
    if temp is not None:
        why.append(f"Seasonal mean temperature {temp:g}°C; crop profile range {tlo}–{thi}°C.")
    else:
        why.append(f"Seasonal mean temperature not available; profile reference is {tlo}–{thi}°C, so temperature fit is unscored.")
    if availability:
        why.append(f"Farm water availability is {availability}; this crop is profiled as {water_need} water demand.")
    if x.get("soil_depth"):
        why.append(f"Field soil depth recorded as {x['soil_depth'].lower()}; depth is displayed as context and is not assigned an unsupported crop-specific score.")
    if x.get("drainage"):
        why.append(f"Field drainage reported as: {x['drainage'].lower()}; check this against the crop's waterlogging sensitivity before sowing.")
    return {"name":name,"score":score,"confidence":confidence,"soil":soil,"ph":f"{phlo:.1f}–{phhi:.1f}","duration":dur,"season":season,"water_need":water_need,"pest_focus":pest_focus,"reasons":reasons[:6],"why_ranked":why,"fit_warnings":warnings,"hard_reject":hard_reject,"n":f"{nlo}-{nhi}","p":f"{plo}-{phi}","k":f"{klo}-{max(klo*2,klo+20)}","rain":f"{rlo}-{rhi}","temp":f"{tlo}-{thi}"}

def _intelligence_inputs():
    """Optional values stay None when unknown; never convert missing soil data to zero."""
    x={}
    for k in ("ph","n","p","k","rainfall","temp"):
        x[k]=num(request.values.get(k),0 if k in ("n","p","k","rainfall") else -10,5000 if k=="rainfall" else 1000)
    x["soil"]=request.values.get("soil","").strip()[:60]
    x["season"]=request.values.get("season","").strip()
    x["water"]=request.values.get("water","").strip()
    x["soil_depth"]=request.values.get("soil_depth","").strip()[:30]
    x["irrigation_type"]=request.values.get("irrigation_type","").strip()[:30]
    x["drainage"]=request.values.get("drainage","").strip()[:80]
    x["humidity"]=num(request.values.get("humidity"),0,100)
    x["previous_crop"]=request.values.get("previous_crop","").strip()[:80]
    x["district"]=request.values.get("district", "").strip()[:100]
    _saved_farm = user_default_farm(session.get("uid")) if session.get("uid") else None
    x["state"]=(request.values.get("state", "").strip() or (_saved_farm["state"] if _saved_farm else ""))[:100]
    x["agroclimatic_context"]=resolve_agroclimatic_context(x["state"], x["district"], request.values.get("taluk", ""))
    x["region"]=", ".join(v for v in (request.values.get("district", "").strip(), request.values.get("state", "").strip(), request.values.get("city", "").strip()) if v)[:160]
    x["expected_yield_qtl_acre"]=num(request.values.get("expected_yield_qtl_acre"),0,10000)
    x["cost_per_acre"]=num(request.values.get("cost_per_acre"),0,100000000)
    return x

def _market_crop_key(value):
    value=re.sub(r"[^a-z0-9 ]+"," ",str(value or "").lower())
    aliases={"maize":"maize","corn":"maize","paddy":"rice","rice":"rice",
             "pigeon pea":"arhar tur","tur":"arhar tur","red gram":"arhar tur",
             "arhar tur red gram":"arhar tur","arhar tur":"arhar tur","arhar":"arhar tur",
             "green gram":"moong","green gram moong":"moong","moong":"moong",
             "black gram":"urad","black gram urd beans":"urad","urd beans":"urad","urad":"urad",
             "chickpea":"chana","bengal gram chana":"chana","bengal gram":"chana","chana":"chana",
             "pearl millet":"bajra","sorghum":"jowar","finger millet":"ragi",
             "red chilli":"green chilli","dry chilli":"green chilli","chilli":"green chilli",
             "onion":"onion","tomato":"tomato","potato":"potato"}
    return aliases.get(value.strip(),value.strip())

_CROP_MARKET_CACHE = {"created": 0.0, "prices": {}, "state": "", "district": ""}
_CROP_MARKET_CACHE_TTL = 900
_CROP_MARKET_STALE_TTL = 48 * 60 * 60

def fetch_crop_market_prices(retry=True, state=None, district=None):
    """Return verified Agmarknet modal prices, scoped to the farmer's locality.

    Successful observations are cached. If the provider times out, recent verified
    observations may still be displayed with their original reporting dates and a
    stale-data warning. No price is estimated or generated.
    """
    import time
    state = str(state or "").strip()
    district = str(district or "").strip()
    now = time.monotonic()
    cache = _CROP_MARKET_CACHE
    same_area = (cache.get("state", "").casefold() == state.casefold() and
                 cache.get("district", "").casefold() == district.casefold())
    if cache.get("prices") and same_area and now - cache.get("created", 0) < _CROP_MARKET_CACHE_TTL:
        return dict(cache["prices"]), None
    if not MARKET_API_KEY:
        if cache.get("prices") and same_area and now-cache.get("created",0) < _CROP_MARKET_STALE_TTL:
            return dict(cache["prices"]), "Showing previously verified mandi observations because DATA_GOV_IN_API_KEY is unavailable. Check each reporting date."
        return {}, "Live mandi prices need DATA_GOV_IN_API_KEY in the hosting environment."
    try:
        filters = {}
        if state: filters["state"] = state
        if district: filters["district"] = district
        # Use the shared provider/cache layer so Market Prices and crop tools use
        # the same verified records and avoid duplicate unfiltered national calls.
        rows, error = _fetch_mandi_rows(limit=1000, filters=filters)
        prices = {}
        for row in rows:
            commodity = row.get("commodity") or ""
            key = _market_crop_key(commodity)
            try: price = float(row.get("modal_price"))
            except (TypeError, ValueError): continue
            if price <= 0: continue
            item = {"price": price, "market": row.get("market") or "Mandi",
                    "district": row.get("district") or "", "state": row.get("state") or "",
                    "date": row.get("date") or "", "min": row.get("min_price"),
                    "max": row.get("max_price"), "variety": row.get("variety") or ""}
            old = prices.get(key)
            if old is None or str(item["date"]) > str(old.get("date", "")):
                prices[key] = item
        if prices:
            cache.update({"created": now, "prices": dict(prices), "state": state, "district": district})
            return prices, ("Some mandi observations may be older than today's market. Check the reporting date." if error else None)
        # A provider timeout/error is not the same as an empty district result.
        # Do not launch a second network request from a farmer-facing page: it can
        # exhaust the Gunicorn worker timeout. Market prices are optional.
        if error and not rows:
            return {}, error
        # If exact district has no rows, try state-level records before declaring no quote.
        if district and not rows:
            rows, error = _fetch_mandi_rows(limit=1000, filters={"state": state} if state else {})
            for row in rows:
                key = _market_crop_key(row.get("commodity") or "")
                try: price = float(row.get("modal_price"))
                except (TypeError, ValueError): continue
                if price <= 0: continue
                item = {"price": price, "market": row.get("market") or "Mandi",
                        "district": row.get("district") or "", "state": row.get("state") or state,
                        "date": row.get("date") or "", "min": row.get("min_price"),
                        "max": row.get("max_price"), "variety": row.get("variety") or ""}
                if key not in prices or str(item["date"]) > str(prices[key].get("date", "")):
                    prices[key] = item
            if prices:
                cache.update({"created": now, "prices": dict(prices), "state": state, "district": ""})
                return prices, "No exact district quote was found; showing verified observations from other markets in the selected state. Check district and reporting date."
        if cache.get("prices") and now-cache.get("created",0) < _CROP_MARKET_STALE_TTL:
            return dict(cache["prices"]), error or "Showing previously verified mandi observations; live refresh returned no records. Check reporting dates."
        return {}, error or "No verified mandi price observations were returned for this location."
    except Exception:
        log.exception("Crop mandi-price lookup failed")
        if cache.get("prices") and now-cache.get("created",0) < _CROP_MARKET_STALE_TTL:
            return dict(cache["prices"]), "Mandi provider unavailable; showing previously verified observations with their original dates."
        return {}, "Live mandi observations are temporarily unavailable. No estimated prices are shown."

# Global discovery catalogue; recommendation scoring remains restricted to
# crops with explicit, documented agronomic profiles in CROP_PROFILES.
CROP_CATEGORIES = list(CROP_CATEGORY_MAP)


def _rank_crops(x, names=None, market_prices=None, category=None):
    """Rank only crops in the farmer-selected category, then score farm evidence."""
    profiles=CROP_PROFILES
    # Use only documented regional crop-focus lists where the district mapping exists.
    # These are modest tie-breakers, not village-level proof of suitability.
    try:
        district=str(x.get("district") or "")
        if district:
            regional=karnataka_local_guidance(district=district, crop="", season=x.get("season", ""), soil=x.get("soil", ""), water=x.get("water", ""))
            x["region_crop_focus"]=regional.get("regional_crop_focus") or []
    except Exception:
        log.exception("Regional crop focus lookup failed; continuing without regional modifier")
        x["region_crop_focus"]=[]
    if category in CROP_CATEGORY_MAP:
        allowed=CROP_CATEGORY_MAP[category]
        profiles=[profile for profile in profiles if profile[0] in allowed]
    ranked=_intelligence_rank(profiles, _crop_score, x, names=names, market_prices=market_prices)
    # A severe temperature or water/rainfall mismatch must not be presented as a recommendation.
    return [row for row in ranked if not row.get("hard_reject") and row.get("score", 0) >= 50]

def _intel_form(title, action, results=None, selected=None, weather_data=None, weather_error=None, market_prices=None, market_error=None, selected_crops=None, selection_error=None, karnataka_guidance=None, google_agri_guidance=None, farm=None):
    results=results or []; market_prices=market_prices or {}
    for crop in results:
        crop["market"]=market_prices.get(_market_crop_key(crop["name"]))
    return render_template_string(BASE_HTML,title=title,nav=NAV,endpoints=ENDPOINTS,user=current_user(),body=render_template_string(r"""
<style>
.crop-result{padding:0;margin:0;border:1px solid #dce8d9;border-radius:22px;background:linear-gradient(145deg,#fffef9 0%,#f1f7ee 100%)}
.crop-generated-image{width:100%;height:100%;min-height:180px;object-fit:cover;border-radius:16px}.crop-photo-generate{position:absolute;left:10px;bottom:10px;z-index:2}.crop-score{font-size:1.65rem;font-weight:800;color:#237447}.crop-meter{height:8px;border-radius:10px;background:#e8eee7;overflow:hidden}.crop-meter span{display:block;height:100%;background:linear-gradient(90deg,#8dbb62,#21834d)}
.crop-facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin-top:12px}.crop-fact{background:rgba(100,140,90,.08);border-radius:10px;padding:10px;min-width:0}.crop-fact small{display:block;color:var(--muted,#687568);font-size:.75rem}.crop-fact b{font-size:.9rem;overflow-wrap:anywhere}
@media(max-width:600px){.crop-facts{grid-template-columns:repeat(2,minmax(0,1fr))}.crop-result{padding:13px}}
</style>
<div class="cardx mb-3"><div class="d-flex justify-content-between flex-wrap gap-2 align-items-center"><div><h5 class="mb-1">Your farm conditions</h5><p class="muted mb-0">Start with location and the details you know. Soil-test values are optional.</p></div><span class="badge text-bg-success">Farmer-friendly mode</span></div>
{% if weather_data %}<div class="alert alert-success py-2 mt-3 mb-2"><b>Live local weather · {{weather_data.place}}</b><br>{{weather_data.description|title}} · {{weather_data.temp}}°C · Humidity {{weather_data.humidity}}% · Current rain {{weather_data.rain}} mm · Wind {{weather_data.wind}} m/s<br>Next 7 days: {{weather_data.forecast_rain_7d}} mm forecast rain<br><small>Weather is location-based, not a direct measurement of soil moisture. A 7-day forecast is not a seasonal rainfall normal.</small></div>{% elif weather_error %}<div class="alert alert-warning py-2 mt-3">{{weather_error}} You can still continue with the details you know.</div>{% endif %}
<form method="post" class="row g-3" id="cropIntelForm"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="latitude" id="farmLatitude" value="{{request.values.get('latitude','')}}"><input type="hidden" name="longitude" id="farmLongitude" value="{{request.values.get('longitude','')}}">
<div class="col-12"><label class="form-label">Farm location (village / district / city)</label><div class="input-group"><input class="form-control" name="city" id="farmCity" value="{{request.values.get('city', default_city)}}" placeholder="e.g. Mandya, Karnataka"><button type="button" class="btn btn-outline-success" onclick="smartAgroUseGPS()">◎ Use GPS</button></div><small class="text-muted">GPS needs browser permission and HTTPS. Saved farm location is used by default.</small></div>
<div class="col-md-4"><label class="form-label">State / Union Territory</label><select class="form-select" id="cropState" name="state" data-current="{{request.values.get('state', farm['state'] if farm else '')}}"><option value="">Loading states…</option></select><input class="form-control mt-1" id="cropStateManual" style="display:none" placeholder="Enter state / UT"></div>
<div class="col-md-4"><label class="form-label">District</label><select class="form-select" id="cropDistrict" name="district" data-current="{{request.values.get('district', farm['district'] if farm else '')}}" disabled><option value="">Select state first</option></select><input class="form-control mt-1" id="cropDistrictManual" style="display:none" placeholder="Enter district"></div>
<div class="col-md-4"><label class="form-label">Taluk / Tehsil / Sub-district</label><select class="form-select" id="cropTaluk" name="taluk" data-current="{{request.values.get('taluk', farm['taluk'] if farm else '')}}" disabled><option value="">Select district first</option></select><input class="form-control mt-1" id="cropTalukManual" style="display:none" placeholder="Enter taluk / tehsil"></div>
<div class="col-12"><small class="text-muted">Location directory: India Local Government Directory data mirror. If the directory is unavailable or your area name has changed, manual entry remains available.</small></div>

<div class="col-md-6"><label class="form-label">Crop category</label><select class="form-select" name="crop_category" required><option value="">All crop categories</option>{% for category in crop_categories %}<option value="{{category}}" {% if selected_category==category %}selected{% endif %}>{{category}}</option>{% endfor %}</select><small class="text-muted">Choose a category to restrict results to those crops only. The global catalogue includes tropical, subtropical, arid, Mediterranean and temperate crop groups.</small>
<details class="mt-2"><summary class="small fw-semibold">Browse global crop catalogue ({{catalogue_count}} crops)</summary>
<div class="mt-2 p-2 rounded-3 border" style="max-height:300px;overflow:auto">
{% for cat, names in catalogue_by_category.items() %}
<div class="mb-2"><b>{{cat}}</b><div class="small text-muted">{{names|join(', ')}}</div></div>
{% endfor %}
</div></details></div>
<div class="col-md-4"><label class="form-label">Soil type (optional)</label><select class="form-select" name="soil"><option value="">I don't know / Skip</option>{% for s in ['Loam','Sandy loam','Clay','Clay loam','Black soil','Red soil','Lateritic','Sandy'] %}<option value="{{s}}" {% if vals.get('soil')==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div>
<div class="col-md-4"><label class="form-label">Growing season</label><select class="form-select" name="season"><option value="">Any / Not sure</option>{% for s,desc in [('Kharif','Monsoon / rainy season'),('Rabi','Winter season'),('Zaid','Summer season'),('Year-round','Year-round / perennial')] %}<option value="{{s}}" {% if vals.get('season')==s %}selected{% endif %}>{{s}} — {{desc}}</option>{% endfor %}</select></div>
<div class="col-md-4"><label class="form-label">Water availability</label><select class="form-select" name="water"><option value="">Not sure</option>{% for s in ['Low','Rainfed','Medium','Assured','High'] %}<option {% if vals.get('water')==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div>
<div class="col-md-4"><label class="form-label">Soil depth</label><select class="form-select" name="soil_depth"><option value="">Not sure</option>{% for s in ['Shallow','Medium','Deep'] %}<option value="{{s}}" {% if vals.get('soil_depth')==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div>
<div class="col-md-4"><label class="form-label">Irrigation source</label><select class="form-select" name="irrigation_type"><option value="">Not specified</option>{% for s in ['Rainfed','Borewell','Canal','Mixed'] %}<option value="{{s}}" {% if vals.get('irrigation_type')==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div>
<div class="col-md-4"><label class="form-label">Field drainage after heavy rain</label><select class="form-select" name="drainage"><option value="">Not sure</option>{% for s in ['Drains within a few hours','Water stands for 1–2 days','Water stands for 3 or more days'] %}<option value="{{s}}" {% if vals.get('drainage')==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div>
<input type="hidden" name="rainfall" id="cropSeasonRain" value="{{vals.get('rainfall','')}}"><input type="hidden" name="temp" id="cropSeasonTemp" value="{{vals.get('temp','')}}"><input type="hidden" name="humidity" id="cropSeasonHumidity" value="{{vals.get('humidity','')}}">
<div class="col-12"><div class="alert alert-info py-2 mb-0" id="cropClimateAuto"><b>Automatic local climate:</b> Select state, district, taluk and season. The app will try to fetch historical seasonal rainfall, mean temperature and humidity. Current weather will not be substituted for seasonal climate. If the climate provider is unavailable, climate factors will be marked unavailable rather than guessed.</div></div>
{% if action=='compare' %}<div class="col-12"><div class="p-3 rounded-3 border" style="background:#f7fbf6"><div class="d-flex justify-content-between flex-wrap gap-2"><b>Select crops to compare</b><small class="text-muted">Choose at least two. Leave all unchecked to see the top-ranked crop options.</small></div><div class="row g-2 mt-1">{% for name in crop_names %}<div class="col-6 col-md-4 col-lg-3"><label class="form-check"><input class="form-check-input" type="checkbox" name="selected_crops" value="{{name}}" {% if name in selected_crops %}checked{% endif %}><span class="form-check-label">{{name}}</span></label></div>{% endfor %}</div></div></div>{% endif %}
<details class="col-12"><summary class="fw-semibold text-success">Advanced soil and climate values (all optional)</summary><div class="row g-3 pt-3">{% for key,label,pholder in fields %}<div class="col-md-4"><label class="form-label">{{label}}</label><input class="form-control" type="{{'text' if key=='previous_crop' else 'number'}}" {% if key!='previous_crop' %}step="any"{% endif %} name="{{key}}" value="{{vals.get(key) if vals.get(key) is not none else ''}}" placeholder="{{pholder}}"></div>{% endfor %}</div><small class="text-muted">Leave unknown values blank. N, P and K are soil-test measurements, not weather data.</small></details>
<div class="col-12"><button class="btn btn-green w-100 w-md-auto">{{button}}</button></div></form></div>
{% if karnataka_guidance %}<section class="cardx mt-3 border-success"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><h5 class="mb-1">📍 Karnataka KVK & University evidence</h5><span class="badge text-bg-success">Official source-linked</span></div><p class="muted mb-2">{{karnataka_guidance.kvk_routing.status}}</p>{% if karnataka_guidance.location_resolution_note %}<div class="alert alert-info py-2">{{karnataka_guidance.location_resolution_note}}</div>{% endif %}<div class="p-3 rounded-3 mb-2" style="background:#f3f8ef"><b>{{karnataka_guidance.kvk_routing.suggested_kvk}}</b><div class="small mt-1">{{karnataka_guidance.university_routing}}</div><div class="small mt-1">{{karnataka_guidance.seed_decision}}</div></div>{% if karnataka_guidance.kvk_routing.district_kvks %}<div class="mb-3"><b>☎️ Official district KVK contacts (ICAR Directory 2026)</b><p class="small text-muted mb-2">{{karnataka_guidance.local_contact_note}}</p><div class="row g-2">{% for k in karnataka_guidance.kvk_routing.district_kvks %}<div class="col-md-6"><div class="border rounded-3 p-2 h-100"><b>{{k.name}}</b><div class="small">{{k.head}}</div><div class="small">Office: <a href="tel:{{k.office_phone}}">{{k.office_phone}}</a> · Mobile: <a href="tel:{{k.mobile}}">{{k.mobile}}</a></div><div class="small"><a href="mailto:{{k.email}}">{{k.email}}</a></div><small class="text-muted">{{k.source_page}}</small></div></div>{% endfor %}</div></div>{% endif %}{% if karnataka_guidance.official_released_varieties %}<div class="mb-3"><b>🌱 Official UAS Bengaluru released varieties matching this crop</b><div class="table-responsive"><table class="table table-sm"><thead><tr><th>Variety / hybrid</th><th>Release year</th><th>Evidence status</th></tr></thead><tbody>{% for v in karnataka_guidance.official_released_varieties %}<tr><td>{{v.variety}}</td><td>{{v.year}}</td><td>{{v.status}}{% if v.endorsement_marked %} Endorsement mark in source list.{% endif %}</td></tr>{% endfor %}</tbody></table></div><small class="text-muted">A university release is not a village-specific recommendation. Confirm agro-climatic zone, crop duration, sowing window and certified seed stock with your KVK.</small></div>{% endif %}{% if karnataka_guidance.regional_crop_focus %}<div class="mb-3"><b>🌾 Official regional crop focus</b><div class="small">{{karnataka_guidance.regional_crop_focus|join(' · ')}}</div><small class="text-muted">{{karnataka_guidance.regional_crop_focus_scope}}</small></div>{% endif %}{% if karnataka_guidance.crop_trial_crosscheck %}<h6 class="fw-bold">University trial evidence matching the crop shortlist</h6><div class="table-responsive"><table class="table table-sm"><thead><tr><th>Shortlisted crop</th><th>Published variety / hybrid</th><th>Trial zone</th><th>Interpretation</th></tr></thead><tbody>{% for v in karnataka_guidance.crop_trial_crosscheck %}<tr><td>{{v.recommended_crop}}</td><td>{{v.variety}}</td><td>{{v.zone}}</td><td>{{v.status}}</td></tr>{% endfor %}</tbody></table></div>{% endif %}{% if karnataka_guidance.official_release_crosscheck %}<h6 class="fw-bold">🌱 Official UAS Bengaluru released varieties matching the crop shortlist</h6><div class="table-responsive"><table class="table table-sm"><thead><tr><th>Shortlisted crop</th><th>Released variety / hybrid</th><th>Release year</th><th>Evidence</th></tr></thead><tbody>{% for v in karnataka_guidance.official_release_crosscheck %}<tr><td>{{v.recommended_crop}}</td><td>{{v.variety}}</td><td>{{v.year}}</td><td>{{v.status}}</td></tr>{% endfor %}</tbody></table></div><small class="text-muted">University release status is not a village-specific suitability or current seed-stock guarantee. Confirm with the listed KVK before purchase.</small>{% endif %}{% if karnataka_guidance.uas_dharwad_crosscheck %}<h6 class="fw-bold">🌾 UAS Dharwad breeder-seed production evidence</h6><div class="table-responsive"><table class="table table-sm"><thead><tr><th>Shortlisted crop</th><th>Variety</th><th>Source status</th></tr></thead><tbody>{% for v in karnataka_guidance.uas_dharwad_crosscheck %}<tr><td>{{v.recommended_crop}}</td><td>{{v.variety}}</td><td>{{v.status}}</td></tr>{% endfor %}</tbody></table></div>{% endif %}{% if karnataka_guidance.uas_raichur_crosscheck %}<h6 class="fw-bold">🌻 UAS Raichur PPV&amp;FRA registered varieties</h6><div class="table-responsive"><table class="table table-sm"><thead><tr><th>Shortlisted crop</th><th>Registered variety</th><th>Registration number</th><th>Grant date</th></tr></thead><tbody>{% for v in karnataka_guidance.uas_raichur_crosscheck %}<tr><td>{{v.recommended_crop}}</td><td>{{v.variety}}</td><td>{{v.registration_no}}</td><td>{{v.registration_date}}</td></tr>{% endfor %}</tbody></table></div><small class="text-muted">PPV&amp;FRA registration confirms variety registration, not local suitability or current seed stock.</small>{% endif %}{% if karnataka_guidance.verified_variety_evidence %}<h6 class="fw-bold">Published UAS trial records — not automatic village recommendations</h6><div class="table-responsive"><table class="table table-sm"><thead><tr><th>Crop</th><th>Variety / hybrid</th><th>Trial zone</th><th>Status</th></tr></thead><tbody>{% for v in karnataka_guidance.verified_variety_evidence %}<tr><td>{{v.crop}}</td><td>{{v.variety}}</td><td>{{v.zone}}</td><td>{{v.status}}</td></tr>{% endfor %}</tbody></table></div>{% endif %}<h6 class="fw-bold mt-2">What the farmer should do next</h6><ol class="mb-3">{% for step in karnataka_guidance.farmer_next_steps %}<li class="mb-1">{{step}}</li>{% endfor %}</ol><div class="small fw-bold mb-1">Official references</div><div class="d-flex flex-wrap gap-2">{% for src in karnataka_guidance.official_sources %}<a class="btn btn-sm btn-outline-success" href="{{src.url}}" target="_blank" rel="noopener">{{src.name}}</a>{% endfor %}</div><small class="text-muted d-block mt-2">Checked {{karnataka_guidance.checked_date}}. A directory match is not a farm visit. Confirm the latest release, taluk coverage and seed availability with the KVK before purchase.</small></section>{% endif %}
{% if google_agri_guidance %}<section class="cardx mt-3 border-info"><div class="small text-muted mb-2">Evidence status: exact-location official records are used only after human verification. AI search results are shown separately and are not automatically promoted to official recommendations.</div><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><h5 class="mb-1">{% if google_agri_guidance.status in ['official_verified','official_source_found'] %}🏛️ Official university / ICAR crop guidance{% else %}🔎 Google agricultural research fallback{% endif %}</h5><span class="badge text-bg-info">{{google_agri_guidance.status|replace('_',' ')|title}}</span></div><p class="small mb-2">{{google_agri_guidance.message}}</p>{% if google_agri_guidance.candidates %}<div class="mb-2"><b>AI-researched candidate crops (re-scored by farm suitability engine)</b><ul class="mb-2">{% for item in google_agri_guidance.candidates %}<li><b>{{item.name}}</b> — {{item.reason}} <span class="badge text-bg-light">{{item.evidence_level}}</span></li>{% endfor %}</ul></div>{% endif %}{% if google_agri_guidance.sources %}<div class="small fw-bold mb-1">Google Search sources</div><ul class="small mb-2">{% for src in google_agri_guidance.sources %}<li><a href="{{src.url}}" target="_blank" rel="noopener noreferrer">{{src.title}}</a></li>{% endfor %}</ul>{% endif %}{% if google_agri_guidance.official_institutions_searched %}<div class="small mb-2"><b>Official university sources targeted for this state:</b> {{google_agri_guidance.official_institutions_searched|join(' · ')}} <span>— <a href="{{google_agri_guidance.official_directory_url or 'https://www.icar.org.in/en/list-agricultural-universities'}}" target="_blank" rel="noopener noreferrer">ICAR university directory</a></span></div>{% endif %}{% if google_agri_guidance.search_queries %}<details class="small mb-2"><summary>Google Search queries used</summary><ul>{% for q in google_agri_guidance.search_queries %}<li>{{q}}</li>{% endfor %}</ul></details>{% endif %}{% if google_agri_guidance.limitations %}<div class="alert alert-warning py-2 small mb-0"><b>Research limitations:</b> {{google_agri_guidance.limitations|join(' · ')}}</div>{% endif %}<small class="text-muted d-block mt-2">{% if google_agri_guidance.status=='official_verified' %}A manually verified official source record matched your district and season. Verify the latest package with your local KVK/SAU.{% elif google_agri_guidance.status=='official_source_found' %}Google Search found official-domain material and Gemini summarized it. This is not manually verified; confirm the exact package with your local KVK/SAU.{% else %}AI-researched guidance is not an official university endorsement. Crop candidates are independently checked against your farm inputs; confirm planting decisions with your local KVK/SAU.{% endif %}</small></section>{% endif %}{% if selection_error %}<div class="alert alert-warning mt-3">{{selection_error}}</div>{% endif %}
{% if results %}<div class="cardx mb-3"><h6 class="mb-1">🌍 Agro-climatic location context</h6>{% if agroclimatic_context.resolution_level == 'taluk' %}<div><b>Verified taluk-level agro-climatic zone:</b> {{agroclimatic_context.narp_zones|join(" · ")}}</div><div class="small mt-1"><b>Agro-climatic region:</b> {{agroclimatic_context.macro_regions|join(" · ")}}</div>{% elif agroclimatic_context.macro_regions %}<div><b>Broad India region (state-level context):</b> {{agroclimatic_context.macro_regions|join(" · ")}}</div>{% endif %}{% if agroclimatic_context.narp_zones and agroclimatic_context.resolution_level != 'taluk' %}<div class="mt-1"><b>Karnataka NARP district zone {% if agroclimatic_context.narp_zones|length > 1 %}candidates{% else %}classification{% endif %}:</b> {{agroclimatic_context.narp_zones|join(" · ")}}</div>{% endif %}<small class="text-muted d-block mt-1">{{agroclimatic_context.zone_scope}}</small>{% if agroclimatic_context.zone_source_url %}<small><a href="{{agroclimatic_context.zone_source_url}}" target="_blank" rel="noopener noreferrer">Source: {{agroclimatic_context.zone_source_name}}</a></small>{% endif %}</div><div class="cardx"><div class="alert alert-info py-2 mb-3"><b>Farm-fit context:</b> {{vals.get('soil') or 'Soil not specified'}} soil · {{vals.get('soil_depth') or 'Depth not specified'}} depth · {{vals.get('season') or 'Season not specified'}} · {{vals.get('water') or 'Water not specified'}} water · {{vals.get('irrigation_type') or 'Irrigation source not specified'}} irrigation. {% if vals.get('drainage') %}Drainage: {{vals.get('drainage')}}.{% else %}Drainage is unknown; confirm it before selecting a crop, especially in black soil.{% endif %}<div class="small mt-1">The suitability score is a screening score from entered conditions and bundled crop profiles, not a predicted yield or guaranteed success probability. Missing information is not treated as a measured value. Soil depth, irrigation source and drainage are passed into the grounded research context and shown for decision review; they do not receive invented numerical weights.</div></div><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><div><h5 class="mb-0">{{result_title}}</h5>{% if selected_category %}<small class="text-success fw-semibold">Selected category: {{selected_category}}</small>{% endif %}</div><span class="badge text-bg-success">{{results|length}} crop options</span></div><p class="muted mt-2">Rankings are transparent agronomic screening scores, not yield guarantees. Exact crop photographs are shown when a verified local image is installed; otherwise the card clearly indicates that a photo is not yet available.</p>
<div class="intel-results">{% for c in results %}<article class="crop-result" style="--card-index:{{loop.index0}}"><div class="crop-result-head"><div class="crop-result-photo crop-name-only" data-crop-name="{{c.name}}"><div class="photo-fallback">🌾</div><span class="photo-label">CROP PROFILE</span><button type="button" class="btn btn-sm btn-light crop-photo-generate" onclick="generateCropPhoto(this)">Generate crop photo</button></div><div class="min-w-0"><div class="text-muted small fw-bold">RECOMMENDED CROP #{{loop.index}}</div><h4 class="crop-result-title mb-2">{{c.name}}</h4><div class="crop-proof"><span>{{c.season}}</span><span>{{c.confidence}} confidence</span></div><div class="crop-result-score">{{c.score}}<small>/100</small></div><div class="crop-score-caption">Suitability screening</div></div></div><div class="crop-result-body"><div class="crop-meter"><span style="width:{{c.score}}%"></span></div>
<div class="crop-facts"><div class="crop-fact"><small>Water demand</small><b>{{c.water_need}}</b></div><div class="crop-fact"><small>Growing duration</small><b>{{c.duration}} days</b></div><div class="crop-fact"><small>Preferred soil</small><b>{{c.soil}}</b></div><div class="crop-fact"><small>Rainfall range</small><b>{{c.rain}} mm</b></div><div class="crop-fact"><small>Temperature range</small><b>{{c.temp}}°C</b></div><div class="crop-fact"><small>Preferred pH</small><b>{{c.ph}}</b></div><div class="crop-fact"><small>N target range*</small><b>{{c.n}} kg/ha</b></div><div class="crop-fact"><small>P target range*</small><b>{{c.p}} kg/ha</b></div><div class="crop-fact"><small>K target range*</small><b>{{c.k}} kg/ha</b></div></div>
<div class="mt-3"><b>Why this crop ranked here</b><p class="mb-1 small">{{c.why_ranked|join(' ') or 'Insufficient farm evidence; this crop is not fully assessed.'}}</p>{% if c.fit_warnings %}<div class="alert alert-warning py-2 my-2 small"><b>Check before planting:</b> {{c.fit_warnings|join(' · ')}}</div>{% endif %}<b class="small">Pest scouting focus:</b> <span class="small">{{c.pest_focus}}</span></div>
<details class="mt-2"><summary class="small fw-semibold text-success">View 9 intelligence engines and evidence</summary><div class="table-responsive mt-2"><table class="table table-sm"><thead><tr><th>Engine</th><th>Signal</th><th>Evidence / limitation</th></tr></thead><tbody>{% for key,label in [('agronomic','Agronomic'),('climate','Climate'),('seasonal','Seasonal'),('water','Water'),('rotation','Crop rotation'),('disease','Disease-risk compatibility'),('market','Market'),('economic','Economics'),('ml','Machine learning')] %}<tr><td>{{label}}</td><td>{% if c.intelligence.get(key) is not none %}{{'%.0f'|format(c.intelligence.get(key))}}/100{% else %}Not scored{% endif %}</td><td class="small">{{c.intelligence_notes.get(key)}}</td></tr>{% endfor %}</tbody></table></div><small class="text-muted">{{c.method}}. {{c.ml_status}}. Evidence coverage: {{(c.evidence_coverage*100)|round|int}}%. Missing inputs are not treated as zero.</small></details>
<div class="market-note"><b>Current mandi price</b><div>{% if c.market %}<strong>₹{{'%.0f'|format(c.market.price)}} / quintal</strong> <span class="small text-muted">· {{c.market.market}}, {{c.market.district}}, {{c.market.state}} · {{c.market.date}}</span>{% if c.market.min or c.market.max %}<div class="small text-muted">Min: {{c.market.min or '—'}} · Max: {{c.market.max or '—'}}</div>{% endif %}{% else %}<span class="small text-muted">No verified mandi quote matched this crop.</span>{% if market_error %}<div class="small text-warning mt-1">{{market_error}}</div>{% else %}<div class="small text-muted mt-1">Try Market Prices for the latest available district and commodity observations.</div>{% endif %}{% endif %}</div></div>
</article>{% endfor %}</div><p class="small text-muted">*N-P-K ranges are broad profile reference ranges, not fertilizer application doses. Confirm nutrient needs using a soil test and local agricultural recommendations. Market prices are provider observations and may vary by mandi, grade and arrival date.</p></div>
{% elif market_error %}<div class="small text-muted mt-2">Market data note: {{market_error}}</div>{% endif %}
<script>
async function generateCropPhoto(button){const card=button.closest('[data-crop-name]');const name=card?.dataset.cropName||'';const slug=name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');button.disabled=true;button.textContent='Generating…';try{const r=await fetch('/api/ai-crop-image/'+encodeURIComponent(slug));const d=await r.json();if(d.image_url){const img=document.createElement('img');img.src=d.image_url;img.alt=name+' crop photograph';img.className='crop-generated-image';card.querySelector('.photo-fallback')?.remove();card.prepend(img);button.remove();}else{button.disabled=false;button.textContent='Retry crop photo';button.title=d.message||'Image provider unavailable';}}catch(e){button.disabled=false;button.textContent='Retry crop photo';}}
// V4.64: generate recommendation-card photos automatically after ranked results render.
window.addEventListener('DOMContentLoaded',()=>{const cards=[...document.querySelectorAll('.crop-result-photo[data-crop-name]')];cards.forEach((card,index)=>{const button=card.querySelector('.crop-photo-generate');if(button&&card.querySelector('.photo-fallback')){button.textContent='Preparing crop photo…';window.setTimeout(()=>generateCropPhoto(button),index*1100);}});});
// Cascading India LGD location directory (state -> district -> sub-district/taluk).
(async function initIndiaLocation(){
 const api='https://india-lgd-index-api.vercel.app/v1';
 const state=document.getElementById('cropState'),district=document.getElementById('cropDistrict'),taluk=document.getElementById('cropTaluk');
 if(!state||!district||!taluk)return;
 const manual=[['cropState','cropStateManual','state'],['cropDistrict','cropDistrictManual','district'],['cropTaluk','cropTalukManual','taluk']];
 function enableManual(){manual.forEach(([sid,iid,name])=>{const sel=document.getElementById(sid),inp=document.getElementById(iid);if(sel&&inp){inp.name=name;inp.value=sel.dataset.current||'';inp.style.display='';sel.removeAttribute('name');sel.style.display='none';}});}
 function fill(sel,rows,placeholder,selected){sel.innerHTML='';const first=document.createElement('option');first.value='';first.textContent=placeholder;sel.appendChild(first);(rows||[]).forEach(r=>{const o=document.createElement('option');o.value=r.name;o.textContent=r.name;o.dataset.code=r.code;if((r.name||'').toLowerCase()===(selected||'').toLowerCase())o.selected=true;sel.appendChild(o);});sel.disabled=!(rows||[]).length;}
 async function get(path){const r=await fetch(api+path,{headers:{'Accept':'application/json'}});if(!r.ok)throw new Error('Location directory unavailable');const d=await r.json();if(!d.success||!Array.isArray(d.data))throw new Error('Invalid location directory response');return d.data;}
 try{
 const states=await get('/states');fill(state,states,'Select state / UT',state.dataset.current);
 async function loadDistricts(selected){const opt=state.options[state.selectedIndex];fill(district,[], 'Loading districts…','');fill(taluk,[],'Select district first','');if(!opt||!opt.dataset.code)return;const rows=await get('/districts?state='+encodeURIComponent(opt.dataset.code));fill(district,rows,'Select district',selected);}
 async function loadTaluks(selected){const opt=district.options[district.selectedIndex];fill(taluk,[],'Loading taluks…','');if(!opt||!opt.dataset.code)return;const rows=await get('/subdistricts?district='+encodeURIComponent(opt.dataset.code));fill(taluk,rows,'Select taluk / sub-district',selected);if(taluk.value)taluk.dispatchEvent(new Event('change'));}
 state.addEventListener('change',()=>{loadDistricts('').catch(enableManual);});district.addEventListener('change',()=>{loadTaluks('').catch(enableManual);});
 const savedState=state.dataset.current||'';if(savedState){await loadDistricts(district.dataset.current||'');if(district.value)await loadTaluks(taluk.dataset.current||'');}
 }catch(e){enableManual();}
})();
// Auto-fetch five-year seasonal rainfall, mean temperature and humidity after location/season selection.
(function initCropClimate(){const form=document.getElementById('cropIntelForm');if(!form)return;const status=document.getElementById('cropClimateAuto');const fields={rain:document.getElementById('cropSeasonRain'),temp:document.getElementById('cropSeasonTemp'),humidity:document.getElementById('cropSeasonHumidity')};
 const val=n=>form.querySelector('[name="'+n+'"]')?.value?.trim()||'';
 async function load(){const place=[val('taluk'),val('district'),val('state')].filter(Boolean).join(', ');const season=val('season');if(!place||!season||season==='Year-round'){status.innerHTML='<b>Automatic local climate:</b> Select a state, district, taluk and Kharif/Rabi/Zaid season to fetch a five-year seasonal climate estimate.';return;}
 status.textContent='Fetching historical seasonal rainfall, temperature and humidity for '+place+'…';try{const u='/api/crop-climate?place='+encodeURIComponent(place)+'&season='+encodeURIComponent(season);const r=await fetch(u);const d=await r.json();if(!r.ok||!d.available)throw new Error(d.message||'Climate data unavailable');fields.rain.value=d.rainfall_mm??'';fields.temp.value=d.temperature_c??'';fields.humidity.value=d.humidity_pct??'';status.textContent='Automatic '+d.period+' '+d.season+' climate for '+d.location+': rainfall '+d.rainfall_mm+' mm; mean temperature '+(d.temperature_c==null?'not available':d.temperature_c+'°C')+'; mean humidity '+(d.humidity_pct==null?'not available':d.humidity_pct+'%')+'. Source: '+d.source;}
 catch(e){fields.rain.value='';fields.temp.value='';fields.humidity.value='';status.textContent=e.message+' No climate values were guessed; climate suitability will remain unscored.';}}
 ['state','district','taluk','season'].forEach(n=>form.querySelector('[name="'+n+'"]')?.addEventListener('change',()=>{if(n==='season'||n==='taluk')load();}));
 form.addEventListener('submit',()=>{if(!fields.rain.value){/* no invented climate values; backend receives blank */}});
 setTimeout(load,900);
})();
function smartAgroUseGPS(){const b=document.querySelector('#cropIntelForm button[onclick]');if(!navigator.geolocation){alert('GPS is not supported by this browser.');return;}if(!window.isSecureContext){alert('GPS requires HTTPS (localhost is supported). Open the secure website and retry.');return;}b.disabled=true;b.textContent='Locating…';navigator.geolocation.getCurrentPosition(p=>{document.getElementById('farmLatitude').value=p.coords.latitude;document.getElementById('farmLongitude').value=p.coords.longitude;document.getElementById('farmCity').value='GPS location';b.disabled=false;b.textContent='✓ GPS added';},e=>{b.disabled=false;b.textContent='◎ Use GPS';const m={1:'Allow location permission for this site.',2:'Turn on device location services.',3:'GPS timed out. Try again outdoors.'};alert((m[e.code]||'GPS unavailable.')+' Or enter your village/district manually.');},{enableHighAccuracy:true,timeout:20000,maximumAge:60000});}
</script>
""",fields=[("ph","Soil pH","e.g. 6.5"),("n","Nitrogen (kg/ha)","soil test result"),("p","Phosphorus (kg/ha)","soil test result"),("k","Potassium (kg/ha)","soil test result"),("previous_crop","Previous crop","optional"),("expected_yield_qtl_acre","Expected yield (quintal/acre)","optional"),("cost_per_acre","Cultivation cost per acre (₹)","optional")],vals=request.values,results=results,button={"recommend":"Find suitable crops","compare":"Compare crop suitability","simulator":"Simulate changed conditions"}[action],result_title={"recommend":"Top 8 recommended crops","compare":"Crop comparison – shared scoring engine","simulator":"What-if results"}[action],action=action,weather_data=weather_data,weather_error=weather_error,market_error=market_error,default_city=selected or "",selected_crops=selected_crops or [],selection_error=selection_error,crop_names=sorted({p[0] for p in CROP_PROFILES}),selected_category=request.values.get("crop_category", ""),crop_categories=CROP_CATEGORIES,catalogue_count=len(CROP_CATALOG),catalogue_by_category={k:sorted(v,key=str.casefold) for k,v in CROP_CATEGORY_MAP.items()},agroclimatic_context=resolve_agroclimatic_context(request.values.get("state", "") or (farm["state"] if farm else ""), request.values.get("district", "") or (farm["district"] if farm else ""), request.values.get("taluk", "") or (farm["taluk"] if farm else "")),crop_photo_url=lambda name: (crop_image_url(photo) if (photo:=(crop_image_file(crop_slug(name)) or (CROP_IMAGE_DIR/(crop_slug(name)+"-ai.png") if (CROP_IMAGE_DIR/(crop_slug(name)+"-ai.png")).is_file() else None))) else None),google_agri_guidance=google_agri_guidance or {}))


_CROP_CLIMATE_CACHE = {}
@app.get('/api/crop-climate')
@login_required
def api_crop_climate():
    """Fetch five-year seasonal climate context from NASA POWER; never use today's weather as a season normal."""
    place = (request.args.get('place') or '').strip()[:240]
    season = (request.args.get('season') or '').strip().lower()
    months = {'kharif': {6,7,8,9}, 'rabi': {10,11,12,1,2,3}, 'zaid': {2,3,4,5}, 'summer': {2,3,4,5}}
    if season not in months or not place:
        return jsonify({'available': False, 'message': 'Choose a location and growing season to fetch climate context.'}), 400
    try:
        resolved = _geocode_city(place)
        if not resolved:
            return jsonify({'available': False, 'message': 'Location could not be geocoded; climate values were not guessed.'}), 404
        lat, lon, resolved_name = resolved
        key=(round(float(lat),3),round(float(lon),3),season)
        cached=_CROP_CLIMATE_CACHE.get(key)
        if cached and (datetime.utcnow()-cached['at']).total_seconds()<86400:
            return jsonify(cached['data'])
        end=date.today()-timedelta(days=2)
        start=end.replace(year=end.year-5)
        response=requests.get('https://power.larc.nasa.gov/api/temporal/daily/point',params={
            'parameters':'PRECTOTCORR,T2M,RH2M','community':'AG','longitude':lon,'latitude':lat,
            'start':start.strftime('%Y%m%d'),'end':end.strftime('%Y%m%d'),'format':'JSON'},timeout=22,
            headers={'User-Agent':'AGRO-SPHERE/4.67 climate-context'})
        response.raise_for_status()
        params=((response.json().get('properties') or {}).get('parameter') or {})
        rain=params.get('PRECTOTCORR') or {}; temps=params.get('T2M') or {}; rhs=params.get('RH2M') or {}
        year_totals={}
        for stamp, rv in rain.items():
            try:
                dt=datetime.strptime(stamp,'%Y%m%d')
                if dt.month not in months[season] or rv is None or float(rv)<-900: continue
                b=year_totals.setdefault(dt.year,{'rain':[],'temp':[],'rh':[]})
                b['rain'].append(float(rv))
                tv=temps.get(stamp); hv=rhs.get(stamp)
                if tv is not None and float(tv)>-900: b['temp'].append(float(tv))
                if hv is not None and float(hv)>-900: b['rh'].append(float(hv))
            except (ValueError,TypeError): continue
        years=[v for v in year_totals.values() if v['rain']]
        if not years: raise ValueError('NASA POWER returned no usable daily samples for the selected season.')
        data={'available':True,'location':resolved_name or place,'season':season.title(),
              'rainfall_mm':round(sum(sum(y['rain']) for y in years)/len(years),1),
              'temperature_c':round(sum(sum(y['temp'])/len(y['temp']) for y in years if y['temp'])/max(1,sum(bool(y['temp']) for y in years)),1) if any(y['temp'] for y in years) else None,
              'humidity_pct':round(sum(sum(y['rh'])/len(y['rh']) for y in years if y['rh'])/max(1,sum(bool(y['rh']) for y in years)),1) if any(y['rh'] for y in years) else None,
              'years_used':len(years),'period':f'{start.year}–{end.year}',
              'source':'NASA POWER Agroclimatology daily data (five-year seasonal average; gridded estimate, not a local rain-gauge measurement).'}
        _CROP_CLIMATE_CACHE[key]={'at':datetime.utcnow(),'data':data}
        return jsonify(data)
    except Exception as exc:
        log.warning('Automatic crop climate lookup unavailable: %s',exc)
        return jsonify({'available':False,'message':'Automatic seasonal climate data is temporarily unavailable. The app will leave rainfall, temperature and humidity unscored rather than use current weather or invented values.'}),503

@app.route("/crop-recommendation",methods=["GET","POST"],endpoint="recommend_page")
@login_required
def recommend_page():
    farm=user_default_farm(session["uid"])
    saved_city=", ".join(v for v in ([farm["village"],farm["district"],farm["state"]] if farm else []) if v)
    city=request.values.get("city","").strip() or saved_city
    lat=num(request.values.get("latitude"),-90,90); lon=num(request.values.get("longitude"),-180,180)
    try:
        weather_data,weather_error=weather_for_location(lat=lat,lon=lon) if lat is not None and lon is not None else (weather_for_location(city=city) if city else (None,"Add your farm location or use GPS for automatic local weather."))
    except Exception:
        log.exception("Crop recommendation weather enrichment failed")
        weather_data,weather_error=None,"Weather service is temporarily unavailable. Crop screening can continue without live weather."
    inputs=_intelligence_inputs()
    if not inputs.get("previous_crop") and farm and farm["previous_crops"]:
        inputs["previous_crop"]=str(farm["previous_crops"]).split(",")[-1].strip()
    if inputs.get("humidity") is None and weather_data: inputs["humidity"]=weather_data["humidity"]
    try:
        market_prices,market_error=fetch_crop_market_prices(state=(farm["state"] if farm else None), district=(request.values.get("district", "").strip() or (farm["district"] if farm else None))) if request.method=="POST" else ({},None)
    except Exception:
        log.exception("Crop recommendation market enrichment failed")
        market_prices,market_error={},"Live mandi data is unavailable; crop screening can continue."
    try:
        selected_category=(request.form.get("crop_category") or "").strip()
        results=_rank_crops(inputs,market_prices=market_prices,category=selected_category or None)[:8] if request.method=="POST" else []
    except Exception:
        log.exception("Crop recommendation ranking failed")
        flash("Crop recommendation could not complete with the submitted values. Please check the entries and try again.", "danger")
        results=[]
    # Prefer an explicitly entered district, then saved farm details. If the
    # farmer used GPS without a saved district, reverse-geocode the submitted
    # coordinates instead of passing the literal text "GPS location" to routing.
    _gps_place = {}
    if request.values.get("latitude") and request.values.get("longitude"):
        try:
            _gps_place = reverse_geocode_karnataka(request.values.get("latitude"), request.values.get("longitude"))
        except Exception:
            log.exception("Crop recommendation GPS enrichment failed")
            _gps_place = {}
    _farm_district = (request.values.get("district", "").strip() or
                      (farm["district"] if farm else "") or _gps_place.get("district", "") or
                      (city.split(",")[-2].strip() if "," in city else ("" if city.strip().lower() == "gps location" else city)))
    _farm_taluk = (request.values.get("taluk", "").strip() or
                   (farm["taluk"] if farm else "") or _gps_place.get("taluk", ""))
    _farm_village = ((farm["village"] if farm else "") or _gps_place.get("village", ""))
    try:
        _karnataka_guidance=karnataka_local_guidance(district=_farm_district, taluk=_farm_taluk, village=_farm_village, crop="", season=request.values.get("season", ""), soil=request.values.get("soil", ""), water=request.values.get("water", ""))
    except Exception:
        log.exception("Crop recommendation local guidance enrichment failed")
        _karnataka_guidance={"kvk_routing":{"status":"Local KVK evidence is temporarily unavailable.","suggested_kvk":"Confirm locally with the nearest KVK."},"university_routing":"Use local agricultural university guidance.","seed_decision":"Confirm seed suitability with a local extension officer."}
    if _gps_place and _farm_district:
        _karnataka_guidance["location_resolution_note"] = ("GPS place names were estimated by the configured geocoding provider. Please confirm the district/taluk; administrative boundaries can differ from postal or map labels.")
    elif request.values.get("latitude") and not _farm_district:
        _karnataka_guidance["location_resolution_note"] = ("GPS coordinates were received, but a Karnataka district could not be verified. Enter your district and taluk to route university/KVK information correctly.")
    _karnataka_guidance["crop_trial_crosscheck"]=[]
    _karnataka_guidance["official_release_crosscheck"]=[]
    _karnataka_guidance["uas_dharwad_crosscheck"]=[]
    _karnataka_guidance["uas_raichur_crosscheck"]=[]
    for _crop_result in results:
        try:
            _crop_evidence=karnataka_local_guidance(district=_farm_district, crop=_crop_result.get("name", ""))
        except Exception:
            log.exception("Crop-specific KVK/SAU evidence lookup failed for %s", _crop_result.get("name", "unknown"))
            continue
        for _trial in _crop_evidence.get("verified_variety_evidence", []):
            _karnataka_guidance["crop_trial_crosscheck"].append({"recommended_crop":_crop_result.get("name"), **_trial})
        for _release in _crop_evidence.get("official_released_varieties", []):
            _karnataka_guidance["official_release_crosscheck"].append({"recommended_crop":_crop_result.get("name"), **_release})
        for _seed_record in _crop_evidence.get("uas_dharwad_breeder_seed_evidence", []):
            _karnataka_guidance["uas_dharwad_crosscheck"].append({"recommended_crop":_crop_result.get("name"), **_seed_record})
        for _registered in _crop_evidence.get("uas_raichur_registered_varieties", []):
            _karnataka_guidance["uas_raichur_crosscheck"].append({"recommended_crop":_crop_result.get("name"), **_registered})
    _google_agri_guidance = {}
    if request.method == "POST":
        # The bundled Karnataka sources currently contain KVK routing, trials,
        # released-variety and seed-registration evidence, but no structured
        # district × taluk × season crop-recommendation table. Trials/releases
        # are not misrepresented as crop recommendations, so use grounded
        # Gemini research as a clearly-labelled fallback until verified
        # university package-of-practice records are added.
        try:
            _category = request.form.get("crop_category", "").strip()
            _allowed_ai_crops = sorted(CROP_CATEGORY_MAP.get(_category, {p[0] for p in CROP_PROFILES}))
            _research_context = {
                "country": "India", "state": request.values.get("state", "").strip() or (farm["state"] if farm else ""),
                "district": _farm_district, "taluk": _farm_taluk, "village": _farm_village,
                "agroclimatic_context": resolve_agroclimatic_context(request.values.get("state", "") or (farm["state"] if farm else ""), _farm_district, _farm_taluk),
                "crop_category": _category or "All crop categories", "soil_type": inputs.get("soil"),
                "soil_ph": inputs.get("ph"), "nitrogen_kg_ha": inputs.get("n"),
                "phosphorus_kg_ha": inputs.get("p"), "potassium_kg_ha": inputs.get("k"),
                "season": inputs.get("season"), "seasonal_rainfall_mm": inputs.get("rainfall"),
                "seasonal_average_temperature_c": inputs.get("temp"), "water_availability": inputs.get("water"),
                "soil_depth": inputs.get("soil_depth"), "irrigation_source": inputs.get("irrigation_type"),
                "field_drainage_after_heavy_rain": inputs.get("drainage"),
                "previous_crop": inputs.get("previous_crop"),
            }
            _official_crop_guidance = find_official_crop_recommendations(_research_context, _allowed_ai_crops)
            if _official_crop_guidance.get("status") == "official_verified":
                _google_agri_guidance = _official_crop_guidance
            else:
                _google_agri_guidance = grounded_crop_candidates(_research_context, _allowed_ai_crops)
            _ai_names = [x["name"] for x in _google_agri_guidance.get("candidates", [])]
            if _ai_names:
                _ai_ranked = _rank_crops(inputs, names=_ai_names, market_prices=market_prices, category=_category or None)[:8]
                if _ai_ranked:
                    _ai_reason = {x["name"]: x.get("reason", "") for x in _google_agri_guidance.get("candidates", [])}
                    for _row in _ai_ranked:
                        _row["google_research_reason"] = _ai_reason.get(_row["name"], "")
                    results = _ai_ranked
                    _google_agri_guidance["ranking_note"] = "Google Search suggested candidate crops; the local strict farm-fit engine independently filtered and ranked them."
                else:
                    _google_agri_guidance["ranking_note"] = "Google-researched candidates did not pass strict farm-fit screening; the existing local screening shortlist is shown instead."
        except Exception:
            log.exception("Google grounded agriculture fallback failed; retaining local crop screening")
            _google_agri_guidance = {"status":"unavailable", "message":"Google agricultural research could not be completed. Local crop screening remains available.", "candidates":[], "sources":[], "search_queries":[]}
    if request.method=="POST" and results:
        try:
            q("INSERT INTO recommendations(user_id,farm_id,input_json,result_json,method,created_at) VALUES(?,?,?,?,?,?)",
              (session["uid"], farm["id"] if farm else None, json.dumps({**inputs,"crop_category":request.form.get("crop_category", "")},ensure_ascii=False),
               json.dumps({"crops":results,"crop_category":request.form.get("crop_category", ""),"karnataka_verified_guidance":_karnataka_guidance},ensure_ascii=False,default=str), "V4.64 farm-fit screening: soil, depth, drainage, season, water and irrigation source + regional KVK/SAU cross-check + official-first grounded research", stamp()))
            q("INSERT INTO saved_results(user_id,module,title,input_json,result_json,created_at) VALUES(?,?,?,?,?,?)",
              (session["uid"], "crop_recommendation", "Crop recommendation · "+(city or "Farm"),
               json.dumps({**inputs,"crop_category":request.form.get("crop_category", "")},ensure_ascii=False), json.dumps({"crops":results,"crop_category":request.form.get("crop_category", ""),"karnataka_verified_guidance":_karnataka_guidance},ensure_ascii=False,default=str), stamp()))
        except Exception:
            log.exception("Could not persist crop recommendation")
    return _intel_form("Crop Recommendation","recommend",results,selected=city,weather_data=weather_data,weather_error=weather_error,market_prices=market_prices,market_error=market_error,karnataka_guidance=_karnataka_guidance,google_agri_guidance=_google_agri_guidance,farm=farm)

@app.route("/crop-comparison",methods=["GET","POST"],endpoint="compare")
@login_required
def compare():
    farm=user_default_farm(session["uid"])
    saved_city=", ".join(v for v in ([farm["village"],farm["district"],farm["state"]] if farm else []) if v)
    city=request.values.get("city","").strip() or saved_city
    lat=num(request.values.get("latitude"),-90,90); lon=num(request.values.get("longitude"),-180,180)
    weather_data,weather_error=weather_for_location(lat=lat,lon=lon) if lat is not None and lon is not None else (weather_for_location(city=city) if city else (None,"Add your farm location or use GPS for automatic local weather."))
    inputs=_intelligence_inputs()
    if not inputs.get("previous_crop") and farm and farm["previous_crops"]:
        inputs["previous_crop"]=str(farm["previous_crops"]).split(",")[-1].strip()
    if inputs.get("humidity") is None and weather_data: inputs["humidity"]=weather_data["humidity"]
    market_prices,market_error=fetch_crop_market_prices(state=(farm["state"] if farm else None), district=(farm["district"] if farm else None)) if request.method=="POST" else ({},None)
    selected_crops=[]
    selection_error=None
    if request.method=="POST":
        allowed={p[0] for p in CROP_PROFILES}
        selected_crops=list(dict.fromkeys(x for x in request.form.getlist("selected_crops") if x in allowed))
        if selected_crops and len(selected_crops)<2:
            selection_error="Select at least two crops to compare, or clear the selection to view the top crop options."
            results=[]
        else:
            results=_rank_crops(inputs,names=selected_crops or None,market_prices=market_prices)
    else:
        results=[]
    if request.method=="POST" and results:
        try:
            q("INSERT INTO saved_results(user_id,module,title,input_json,result_json,created_at) VALUES(?,?,?,?,?,?)",
              (session["uid"], "crop_comparison", "Crop comparison · "+(city or "Farm"),
               json.dumps(inputs,ensure_ascii=False), json.dumps(results,ensure_ascii=False,default=str), stamp()))
        except Exception:
            log.exception("Could not persist crop comparison")
    return _intel_form("Crop Comparison","compare",results,selected=city,weather_data=weather_data,weather_error=weather_error,market_prices=market_prices,market_error=market_error,selected_crops=selected_crops,selection_error=selection_error,farm=farm)
@app.route("/what-if-simulator",methods=["GET","POST"],endpoint="simulator")
@login_required
def simulator():
    baseline=[]; scenario=[]
    if request.method=="POST":
        shared={"soil":request.form.get("soil",""),"season":request.form.get("season",""),"water":request.form.get("water","")}
        base={k:num(request.form.get("base_"+k),0 if k in ("n","p","k","rainfall") else -10,5000 if k=="rainfall" else 1000) for k in ("ph","n","p","k","rainfall","temp")}
        after={k:num(request.form.get(k),0 if k in ("n","p","k","rainfall") else -10,5000 if k=="rainfall" else 1000) for k in ("ph","n","p","k","rainfall","temp")}
        base_all=_rank_crops({**base,**shared})
        baseline=base_all[:8]
        scenario=_rank_crops({**after,**shared})[:8]
        base_scores={c["name"]:c["score"] for c in base_all}
        for c in scenario: c["change"]=c["score"]-base_scores.get(c["name"],0)
    body=render_template_string(r"""
<div class="cardx mb-3"><h5>What-if crop simulator</h5><p class="muted">Enter current farm conditions, then change scenario values. Both sets use the same crop recommendation scoring engine.</p>
<form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="row g-3">
<div class="col-lg-6"><h6>Current / baseline conditions</h6>{% for k,label in fields %}<label>{{label}}</label><input class="form-control mb-2" name="base_{{k}}" placeholder="Baseline {{label}}" required>{% endfor %}</div>
<div class="col-lg-6"><h6>What-if scenario</h6>{% for k,label in fields %}<label>{{label}}</label><input class="form-control mb-2" name="{{k}}" placeholder="Scenario {{label}}" required>{% endfor %}</div>
<div class="col-md-4"><label>Soil texture</label><select class="form-select" name="soil"><option>Loam</option><option>Sandy loam</option><option>Clay</option><option>Clay loam</option><option>Black soil</option><option>Red soil</option><option>Lateritic</option></select></div>
<div class="col-md-4"><label>Season</label><select class="form-select" name="season"><option>Kharif</option><option>Rabi</option><option>Zaid</option><option>Year-round</option></select></div>
<div class="col-md-4"><label>Water availability</label><select class="form-select" name="water"><option>Low</option><option>Rainfed</option><option>Medium</option><option>Assured</option><option>High</option></select></div>
<div class="col-12"><button class="btn btn-green">Compare baseline vs scenario</button></div></div></form></div>
{% if baseline %}<div class="row g-3"><div class="col-lg-6"><div class="cardx"><h5>Baseline top 8</h5>{% for c in baseline %}<div class="d-flex justify-content-between border-bottom py-2"><b>{{loop.index}}. {{c.name}}</b><span>{{c.score}}/100</span></div>{% endfor %}</div></div><div class="col-lg-6"><div class="cardx"><h5>Scenario top 8</h5>{% for c in scenario %}<div class="d-flex justify-content-between border-bottom py-2"><b>{{loop.index}}. {{c.name}}</b><span>{{c.score}}/100 · {% if c.change>0 %}+{% endif %}{{c.change}}</span></div>{% endfor %}</div></div></div>{% endif %}
""",fields=[("ph","Soil pH"),("n","Nitrogen kg/ha"),("p","Phosphorus kg/ha"),("k","Potassium kg/ha"),("rainfall","Seasonal rainfall mm"),("temp","Average temperature °C")],baseline=baseline,scenario=scenario)
    return page("What-If Simulator",body)
@app.route("/weather",methods=["GET","POST"],endpoint="weather")
@login_required
def weather():
    farm=user_default_farm(session["uid"]); city=request.values.get("city","").strip()
    lat=num(request.values.get("lat"),-90,90); lon=num(request.values.get("lon"),-180,180)
    if not city and farm: city=", ".join(v for v in [farm["village"],farm["district"],farm["state"]] if v)
    if lat is not None and lon is not None:
        data,error=weather_for_location(lat=lat,lon=lon)
    else:
        data,error=weather_for_location(city=city) if city else (None,"Enter your farm village, district or city, or use GPS.")
    body=render_template_string("""<div class='cardx mb-3'><h5>🌦️ Farm weather & climate intelligence</h5><p class='small text-muted mb-2'>Weather = current conditions and the next 7 days. Climate = recent historical patterns and a model-based seasonal outlook. They are related, but not interchangeable.</p><form method='get' class='row g-2'><div class='col-md-7'><input class='form-control' name='city' value='{{city}}' placeholder='Village, district or city'></div><input type='hidden' name='lat' id='weatherLat' value='{{lat if lat is not none else ''}}'><input type='hidden' name='lon' id='weatherLon' value='{{lon if lon is not none else ''}}'><div class='col-md-3'><button class='btn btn-green w-100'>Fetch weather</button></div><div class='col-md-2'><button class='btn btn-outline-success w-100' type='button' onclick='weatherGPS()'>◎ Use GPS</button></div></form><p class='muted mt-2'>Weather uses WeatherAPI.com with Open-Meteo fallback. GPS requires browser permission and a secure HTTPS origin (localhost is also supported).</p><div class='small text-success' id='weatherGpsStatus'></div></div>{% if error %}<div class='alert alert-warning'>{{error}}</div>{% endif %}{% if data %}<div class='cardx'><h5>{{data.place}}</h5>{% if data.stale %}<div class="alert alert-warning py-2">Weather service is temporarily unavailable. These are recent cached observations, not live conditions.</div>{% elif data.cached %}<div class="small text-muted mb-2">Recently cached to speed up loading.</div>{% endif %}<div class='row g-3'><div class='col-md-3'><div class='metric'>{{data.temp}}°C</div><small>Temperature</small></div><div class='col-md-3'><div class='metric'>{{data.humidity}}%</div><small>Humidity</small></div><div class='col-md-3'><div class='metric'>{{data.rain}} mm</div><small>Current precipitation</small></div><div class='col-md-3'><div class='metric'>{{data.wind}} m/s</div><small>Wind speed</small></div></div><p class='mt-3'>Conditions: <b>{{data.description}}</b></p><p class='small text-muted'>Weather source: {{data.provider or 'Provider not reported'}} · {% if data.cached %}Cached observation{% else %}Latest provider response{% endif %}</p><h6>7-day forecast</h6><div class='table-responsive'><table class='table'><tr><th>Date</th><th>Min °C</th><th>Max °C</th><th>Rain probability</th><th>Rainfall mm</th></tr>{% for i in range(data.days|length) %}<tr><td>{{data.days[i]}}</td><td>{{data.min_temps[i]}}</td><td>{{data.max_temps[i]}}</td><td>{{data.rain_probs[i]}}%</td><td>{{data.daily_rain_mm[i] if data.daily_rain_mm|length>i else "—"}}</td></tr>{% endfor %}</table></div></div>{% endif %}<div class='cardx mt-3'><h5>📊 Climate patterns & seasonal outlook</h5><p class='small text-muted'>Historical rainfall is grid-based reanalysis; seasonal outlook is a model tendency, not a village-level guarantee.</p><div id='climateStatus' class='small text-muted mb-2'>Loading historical and seasonal climate data…</div><div class='row g-3'><div class='col-lg-6'><h6>Previous six completed months</h6><div class='table-responsive'><table class='table table-sm' id='climateHistory'><thead><tr><th>Month</th><th>Rainfall (mm)</th><th>Mean RH</th></tr></thead><tbody></tbody></table></div></div><div class='col-lg-6'><h6>Next seasonal outlook</h6><div class='table-responsive'><table class='table table-sm' id='climateForecast'><thead><tr><th>Month</th><th>Rainfall (mm)</th><th>Mean RH</th></tr></thead><tbody></tbody></table></div></div></div><div id='climateNotes' class='small text-muted mt-2'></div></div><script>function weatherGPS(){const s=document.getElementById('weatherGpsStatus');const form=document.getElementById('weatherLat')?.form;if(!navigator.geolocation){s.textContent='This browser does not support location. Enter your village or district.';return;}if(!window.isSecureContext){s.textContent='GPS requires HTTPS (or localhost). Open the secure HTTPS website and try again.';return;}s.textContent='Requesting precise location permission…';navigator.geolocation.getCurrentPosition(p=>{document.getElementById('weatherLat').value=p.coords.latitude;document.getElementById('weatherLon').value=p.coords.longitude;s.textContent='Coordinates received. Resolving address and weather…';if(form)form.requestSubmit();},e=>{const msgs={1:'Location permission was denied. Enable location permission for this site in browser settings.',2:'Your device could not determine location. Check device Location/GPS and try again.',3:'GPS timed out. Move outdoors or try again.'};s.textContent=(msgs[e.code]||'GPS unavailable.')+' You can enter your village or district manually.';},{enableHighAccuracy:true,timeout:20000,maximumAge:60000});}async function loadClimatePatterns(){const status=document.getElementById('climateStatus');if(!status)return;const params=new URLSearchParams();const lat=document.getElementById('weatherLat')?.value,lon=document.getElementById('weatherLon')?.value;if(lat&&lon){params.set('lat',lat);params.set('lon',lon);}else{params.set('place',{{ city|tojson }});}try{const r=await fetch('/groundwater/climate.json?'+params.toString());const d=await r.json();if(!r.ok)throw new Error(d.error||'Climate data unavailable');function fill(id,rows){const body=document.querySelector('#'+id+' tbody');body.innerHTML='';(rows||[]).forEach(x=>{const tr=document.createElement('tr');[x.label,x.rainfall_mm==null?'—':x.rainfall_mm.toFixed(1),x.humidity_pct==null?'—':x.humidity_pct.toFixed(1)+'%'].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td);});body.appendChild(tr);});if(!rows||!rows.length){body.innerHTML='<tr><td colspan=3>No data returned.</td></tr>';}}fill('climateHistory',d.historical);fill('climateForecast',d.forecast);status.textContent='Location: '+d.location.name+' · Updated '+new Date(d.generated_at).toLocaleString();document.getElementById('climateNotes').textContent=d.notes.historical+' '+d.notes.forecast;}catch(e){status.textContent=e.message;}}loadClimatePatterns();</script>""",city=city,data=data,error=error,lat=lat,lon=lon)
    return page("Weather & Climate",body)

@app.route("/fertilizer",methods=["GET","POST"],endpoint="fertilizer")
@login_required
def fertilizer():
    crop=request.values.get("crop","Rice").strip()[:60]
    stage=request.values.get("stage","Vegetative").strip()[:50]
    area=num(request.values.get("area","1"),0.01,100000) or 1
    kind=request.values.get("kind","All").strip()[:40]
    issue=request.values.get("issue","").strip()[:80]
    query=request.values.get("q","").strip()[:100]
    # Searchable learning catalogue. Chemical crop-protection entries are discovery
    # references only: final recommendation requires current CIBRC crop/pest label match.
    catalog=[
      dict(name="Urea 46% N",kind="Fertilizer",group="Nitrogen fertilizer",crops=["Rice","Wheat","Maize","Sugarcane"],stages=["Basal","Vegetative","Tillering"],targets=["Nitrogen deficiency"],use="Nitrogen source for leafy and vegetative growth; split timing depends on crop and local package.",how="Soil application or placement as directed by local package.",image="https://images.unsplash.com/photo-1589923188900-85dae523342b?auto=format&fit=crop&w=900&q=85",tags="nitrogen growth yellow leaves"),
      dict(name="DAP 18-46-0",kind="Fertilizer",group="Phosphatic fertilizer",crops=["Rice","Wheat","Maize","Groundnut"],stages=["Basal"],targets=["Phosphorus deficiency"],use="Supplies phosphorus and starter nitrogen for early root development.",how="Usually incorporated at basal stage when soil test and local recommendation call for it.",image="https://images.unsplash.com/photo-1586771107445-d3ca888129ce?auto=format&fit=crop&w=900&q=85",tags="phosphorus roots basal"),
      dict(name="MOP 0-0-60",kind="Fertilizer",group="Potassic fertilizer",crops=["Rice","Wheat","Maize","Tomato","Groundnut"],stages=["Basal","Flowering","Fruiting / grain filling"],targets=["Potassium deficiency"],use="Potassium source supporting water regulation, crop strength and produce development.",how="Use only when soil test or crop recommendation indicates potassium need.",image="https://images.unsplash.com/photo-1592982537447-6f2a6a0b4f80?auto=format&fit=crop&w=900&q=85",tags="potassium fruit grain filling"),
      dict(name="NPK 19-19-19",kind="Fertilizer",group="Water-soluble NPK",crops=["Tomato","Chilli","Maize","Rice"],stages=["Vegetative","Flowering","Fruiting / grain filling"],targets=["General nutrient support"],use="Balanced water-soluble NPK grade used in fertigation or foliar programmes only where label permits.",how="Follow product label and local crop advisory; do not assume foliar use is permitted for every formulation.",image="https://images.unsplash.com/photo-1589923188900-85dae523342b?auto=format&fit=crop&w=900&q=85",tags="balanced npk fertigation"),
      dict(name="Zinc sulphate",kind="Micronutrient",group="Micronutrient",crops=["Rice","Maize","Wheat"],stages=["Basal","Vegetative"],targets=["Zinc deficiency"],use="Corrects zinc deficiency where symptoms and preferably soil/plant test support it.",how="Soil or foliar method and grade depend on formulation and local recommendation.",image="https://images.unsplash.com/photo-1586771107445-d3ca888129ce?auto=format&fit=crop&w=900&q=85",tags="zinc micronutrient chlorosis"),
      dict(name="Single Super Phosphate (SSP) 0-16-0",kind="Fertilizer",group="Phosphatic + sulphur fertilizer",crops=["Groundnut","Wheat","Rice","Maize"],stages=["Basal"],targets=["Phosphorus deficiency","Sulphur deficiency"],use="Supplies phosphorus and sulphur; useful where soil testing and crop recommendations indicate these nutrients.",how="Apply as per soil test and local package; do not use as a universal substitute for DAP.",image="",tags="ssp phosphorus sulphur basal"),
      dict(name="NPK 10-26-26",kind="Fertilizer",group="Complex NPK fertilizer",crops=["Potato","Tomato","Chilli","Groundnut","Maize"],stages=["Basal","Flowering"],targets=["General nutrient support","Potassium deficiency"],use="Compound grade supplying nitrogen, phosphate and potash; the ratio may suit some basal programmes when locally recommended.",how="Use the crop- and soil-test-based quantity; avoid duplicate nutrient application.",image="",tags="10 26 26 compound basal"),
      dict(name="NPK 12-32-16",kind="Fertilizer",group="Complex NPK fertilizer",crops=["Rice","Wheat","Maize","Potato","Groundnut"],stages=["Basal"],targets=["Phosphorus deficiency","General nutrient support"],use="Compound fertilizer with relatively high phosphate content for basal nutrition where recommended.",how="Place/incorporate according to crop package and label; do not contact seed directly unless label permits.",image="",tags="12 32 16 phosphate"),
      dict(name="NPK 20-20-0",kind="Fertilizer",group="Nitrogen-phosphorus fertilizer",crops=["Rice","Wheat","Maize"],stages=["Basal","Tillering"],targets=["Nitrogen deficiency","Phosphorus deficiency"],use="Provides nitrogen and phosphate without potash; only suitable when soil potassium supply is adequate or separately managed.",how="Base rate on soil test and nutrient balance; do not overlook potassium requirement.",image="",tags="20 20 0 np"),
      dict(name="Magnesium sulphate",kind="Micronutrient",group="Secondary nutrient source",crops=["Tomato","Chilli","Potato","Rice","Groundnut"],stages=["Vegetative","Flowering"],targets=["Magnesium deficiency"],use="Supplies magnesium and sulphur; magnesium is central to chlorophyll formation.",how="Confirm deficiency and follow the exact product grade and crop-specific soil/foliar label.",image="",tags="magnesium sulphate chlorosis"),
      dict(name="Ferrous sulphate",kind="Micronutrient",group="Iron micronutrient",crops=["Rice","Groundnut","Tomato","Chilli"],stages=["Vegetative","Early growth"],targets=["Iron deficiency"],use="Iron source used for confirmed iron deficiency; soil pH and waterlogging can affect availability.",how="Confirm diagnosis and follow local extension guidance and product label; avoid repeated blind sprays.",image="",tags="iron ferrous sulphate chlorosis"),
      dict(name="Borax / Boron fertilizer",kind="Micronutrient",group="Boron micronutrient",crops=["Cauliflower","Cabbage","Groundnut","Sunflower","Tomato"],stages=["Basal","Flowering"],targets=["Boron deficiency"],use="Boron is needed in small quantities for reproductive growth; the margin between deficiency and toxicity is narrow.",how="Apply only on soil/plant-test or extension recommendation; never guess a dose.",image="",tags="boron borax flower fruit set"),
      dict(name="Neem cake organic manure",kind="Fertilizer",group="Organic soil amendment",crops=["Rice","Tomato","Chilli","Groundnut","Sugarcane"],stages=["Basal"],targets=["Organic matter support"],use="Organic amendment that contributes organic matter and plant nutrients; composition varies by source and processing.",how="Use mature, quality-assured material and account for nutrient contribution in the farm nutrient plan.",image="",tags="neem cake organic manure"),
      dict(name="Azadirachtin / Neem-based biopesticide",kind="Bio-chemical",group="Botanical biopesticide",crops=["Rice","Tomato","Chilli","Groundnut","Maize"],stages=["Vegetative","Flowering","Fruiting / grain filling"],targets=["Sucking pests","Chewing insects"],use="Botanical pest-management option; effectiveness and approved crop-pest claim depend on the registered formulation.",how="Use only a registered product whose label lists this crop and target pest; protect pollinators and beneficial insects.",image="https://images.unsplash.com/photo-1599940824399-b87987ceb72a?auto=format&fit=crop&w=900&q=85",tags="neem aphid whitefly caterpillar"),
      dict(name="Bacillus thuringiensis (Bt)",kind="Bio-chemical",group="Microbial bio-insecticide",crops=["Rice","Tomato","Chilli","Maize","Cabbage"],stages=["Vegetative","Flowering"],targets=["Caterpillars","Leaf-eating larvae"],use="Microbial option targeting susceptible caterpillar larvae; it does not control every insect.",how="Match strain and formulation to the registered crop-pest label; best timing depends on small actively feeding larvae.",image="https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=900&q=85",tags="caterpillar bollworm armyworm"),
      dict(name="Trichoderma spp.",kind="Bio-chemical",group="Microbial bio-fungicide",crops=["Rice","Tomato","Chilli","Groundnut"],stages=["Seed treatment","Basal","Early growth"],targets=["Soil-borne fungal pathogens"],use="Beneficial fungus used in selected seed/soil programmes to suppress certain soil-borne pathogens.",how="Check strain, viable count, crop label, compatibility and storage directions; do not mix casually with fungicides.",image="https://images.unsplash.com/photo-1501004318641-b39e6451bec6?auto=format&fit=crop&w=900&q=85",tags="root rot damping off seedling"),
      dict(name="Pseudomonas fluorescens",kind="Bio-chemical",group="Microbial bio-control",crops=["Rice","Tomato","Chilli","Groundnut"],stages=["Seed treatment","Basal","Early growth"],targets=["Selected fungal and bacterial diseases"],use="Beneficial bacterium used in integrated disease-management programmes for specific crops and formulations.",how="Use a quality-assured formulation and locally validated crop/disease directions.",image="https://images.unsplash.com/photo-1497250681960-ef046c08a56e?auto=format&fit=crop&w=900&q=85",tags="seedling root disease leaf spot"),
      dict(name="Rhizobium seed inoculant",kind="Bio-chemical",group="Biofertilizer / nitrogen-fixing bacteria",crops=["Groundnut","Green gram","Black gram","Chickpea"],stages=["Seed treatment"],targets=["Biological nitrogen support"],use="Crop-specific Rhizobium strains form root nodules on compatible legumes and help fix atmospheric nitrogen.",how="Use a crop-compatible strain, check expiry and viable count, and follow the inoculant label; avoid incompatible chemical seed treatments.",image="https://images.unsplash.com/photo-1501004318641-b39e6451bec6?auto=format&fit=crop&w=900&q=85",tags="legume nodules nitrogen seed"),
      dict(name="Phosphate-solubilizing bacteria (PSB)",kind="Bio-chemical",group="Biofertilizer",crops=["Rice","Groundnut","Maize","Tomato","Chilli"],stages=["Seed treatment","Basal"],targets=["Phosphorus availability support"],use="Selected beneficial bacteria can help make some soil phosphorus more available; they do not replace a needed phosphorus fertilizer dose.",how="Use a quality-assured crop-compatible formulation and follow label storage and application directions.",image="https://images.unsplash.com/photo-1497250681960-ef046c08a56e?auto=format&fit=crop&w=900&q=85",tags="phosphorus soil bacteria biofertilizer"),
      dict(name="Copper oxychloride",kind="Pesticide",group="Fungicide / bactericide",crops=["Tomato","Chilli","Rice","Groundnut"],stages=["Vegetative","Flowering"],targets=["Fungal leaf spots","Selected bacterial diseases"],use="Protectant fungicide used for certain labelled diseases; not a universal cure and not suitable for every crop or pathogen.",how="Only consider if current CIBRC label explicitly lists the crop and disease; follow label PPE, interval and pre-harvest interval.",image="https://images.unsplash.com/photo-1589923188900-85dae523342b?auto=format&fit=crop&w=900&q=85",tags="leaf spot blight fungal"),
      dict(name="Mancozeb",kind="Pesticide",group="Protectant fungicide",crops=["Tomato","Chilli","Potato","Groundnut"],stages=["Vegetative","Flowering"],targets=["Label-listed fungal diseases"],use="Protectant fungicide for specified labelled fungal diseases; it will not treat insect damage or nutrient deficiency.",how="Verify exact crop-disease registration, formulation and label directions before use.",image="https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=900&q=85",tags="fungal disease blight leaf spot"),
      dict(name="Beauveria bassiana",kind="Bio-chemical",group="Microbial bio-insecticide",crops=["Rice","Groundnut","Chilli","Vegetables"],stages=["Vegetative"],targets=["Selected insect pests"],use="Entomopathogenic fungus used against selected insects in suitable field conditions; efficacy depends on strain and environment.",how="Check registered crop-pest claim, formulation quality, humidity needs and label instructions.",image="https://images.unsplash.com/photo-1471193945509-9ad0617afabf?auto=format&fit=crop&w=900&q=85",tags="insect whitefly thrips"),
    ]
    for p in catalog:
        group=(p.get("group","")+" "+p.get("name","")).casefold()
        if "urea" in group: image_key="urea"
        elif "phosph" in group or "dap" in group or "ssp" in group: image_key="phosphatic"
        elif "potash" in group or "mop" in group: image_key="potash"
        elif "micro" in group or "zinc" in group or "sulphate" in group or "boron" in group: image_key="micronutrient"
        elif "bio" in group or "rhizobium" in group or "trichoderma" in group or "pseudomonas" in group or "bacillus" in group: image_key="biofertilizer"
        elif "pesticide" in p.get("kind","").casefold() or "fungicide" in group: image_key="crop-protection"
        else: image_key="npk"
        p["image"]=url_for("static",filename="fertilizer-images/"+image_key+".svg")
        if p["kind"]=="Fertilizer" or p["kind"]=="Micronutrient":
            p["action"]="Adds a specific plant nutrient. The crop response depends on whether that nutrient is actually limiting; excess can damage crops or waste money."
        elif p["kind"]=="Pesticide":
            p["action"]="Acts against only the labelled pest or disease. It will not correct nutrient deficiency, viral disease or unrelated symptoms."
        else:
            p["action"]="Uses a living microbe or botanical ingredient. Performance depends on strain/formulation quality, storage, timing and field conditions."
    # Farmer equipment discovery cards; indicative price bands only, not live dealer quotes.
    equipment_catalog=[
      dict(name="16 Litre Manual Knapsack Sprayer",kind="Sprayer & Equipment",group="Manual sprayer",crops=sorted({p[0] for p in CROP_PROFILES}),stages=["Vegetative","Flowering","Fruiting / grain filling"],targets=["Foliar application","Field sanitation"],use="Hand-operated tank sprayer for small plots and spot applications.",how="Calibrate output with clean water first; use the nozzle and PPE specified for the product label.",image="/static/fertilizer-images/sprayer-knapsack.svg",tags="manual knapsack sprayer 16 litre",price="Indicative ₹1,200–₹2,800"),
      dict(name="Battery Knapsack Sprayer (12 V)",kind="Sprayer & Equipment",group="Battery sprayer",crops=sorted({p[0] for p in CROP_PROFILES}),stages=["Vegetative","Flowering","Fruiting / grain filling"],targets=["Foliar application","Field sanitation"],use="Rechargeable sprayer for more uniform application with less manual pumping.",how="Check battery capacity, pressure control, nozzle compatibility, warranty and spare parts.",image="/static/fertilizer-images/sprayer-battery.svg",tags="battery sprayer 12v",price="Indicative ₹2,500–₹6,500"),
      dict(name="Power / Petrol Mist Blower Sprayer",kind="Sprayer & Equipment",group="Power sprayer",crops=sorted({p[0] for p in CROP_PROFILES}),stages=["Vegetative","Flowering","Fruiting / grain filling"],targets=["Orchard spraying","Large-area application"],use="Motorised mist blower for suitable orchard and larger field uses; drift risk is higher.",how="Use only where the product label and local advisory permit this application method; avoid windy conditions and protect neighbours and water bodies.",image="/static/fertilizer-images/sprayer-power.svg",tags="power petrol mist blower",price="Indicative ₹8,000–₹22,000"),
      dict(name="Hollow Cone / Flat Fan Nozzle Set",kind="Sprayer & Equipment",group="Sprayer accessories",crops=sorted({p[0] for p in CROP_PROFILES}),stages=["All stages"],targets=["Sprayer calibration"],use="Replacement nozzles for matching spray pattern to the label-approved application.",how="Confirm nozzle type, flow rate and sprayer model; never change nozzle to exceed label rate.",image="/static/fertilizer-images/sprayer-nozzles.svg",tags="nozzle flat fan hollow cone",price="Indicative ₹150–₹900"),
    ]
    if kind in ("All","Sprayer & Equipment"):
        catalog.extend(equipment_catalog)
    matches=[]
    category_alias={"Insecticide":"Pesticide","Fungicide":"Pesticide","Herbicide":"Pesticide"}
    effective_kind=category_alias.get(kind,kind)
    for p in catalog:
        if effective_kind!="All" and p["kind"]!=effective_kind: continue
        if kind in ("Insecticide","Fungicide","Herbicide") and kind.lower() not in (p["name"]+" "+p["group"]+" "+p["tags"]).lower(): continue
        if crop not in p["crops"]: continue
        if stage and stage not in p["stages"] and "All stages" not in p["stages"]: continue
        if issue and not any(issue.lower() in x.lower() for x in p["targets"]): continue
        if query and query.lower() not in (p["name"]+" "+p["group"]+" "+p["use"]+" "+p["tags"]).lower(): continue
        matches.append(p)
    match_mode = "exact"
    if not matches:
        # If stage/issue metadata is incomplete, keep the crop/category boundary
        # but show the broader crop-fit catalogue instead of a misleading empty state.
        for p in catalog:
            if effective_kind!="All" and p["kind"]!=effective_kind: continue
            if kind in ("Insecticide","Fungicide","Herbicide") and kind.lower() not in (p["name"]+" "+p["group"]+" "+p["tags"]).lower(): continue
            if crop not in p["crops"]: continue
            if query and query.lower() not in (p["name"]+" "+p["group"]+" "+p["use"]+" "+p["tags"]).lower(): continue
            matches.append(p)
        if matches:
            match_mode = "broader_crop_fit"
    # Hybrid catalogue: manufacturer product data + dated retail price snapshots.
    # Product claims are discovery metadata; pesticide approval must still be label-verified.
    hybrid_products=[
      dict(name="Atulya Potash PMB Bio-Fertilizer",brand="Adhunik",kind="Bio-chemical",ingredient="Frateuria aurantia / potash-mobilizing bacteria",pack="2 kg",price="₹349",old_price="₹450",image="https://adhunikcropcare.com/uploads/product/90.jpg",url="https://adhunikcropcare.com/products/msrem894blmt",seller="Adhunik Crop Care (manufacturer store)",crop_fit=["Rice","Maize","Wheat","Sugarcane"],stage_fit=["Flowering","Vegetative","Fruiting / grain filling"],purpose="Helps mobilize some soil potassium into plant-available forms; a biofertilizer, not a fungicide.",status="Crop category fit: cereals listed by manufacturer; confirm exact rice label and need from soil test.",kind_filter=["Bio-chemical","Fertilizer"]),
      dict(name="ADHUNIK TOP Fungicide",brand="Adhunik",kind="Pesticide",ingredient="Azoxystrobin 18.2% + Difenoconazole 11.4% SC",pack="500 ml / 1 L variants",price="₹3,039",old_price="₹3,710",image="https://adhunikcropcare.com/uploads/product/67.jpg",url="https://adhunikcropcare.com/products",seller="Adhunik Crop Care (manufacturer store)",crop_fit=["Rice"],stage_fit=["Flowering"],purpose="Manufacturer listing identifies paddy among crops for this fungicide formulation. The listing alone does not establish the exact fungal disease claim or legal label directions.",status="Rice/paddy is named on manufacturer product information; verify current CIBRC label for the specific disease, stage, dose and PHI before use.",kind_filter=["Pesticide","Bio-chemical"])
    ]
    # Only show products whose discovery category aligns with the chosen category and selected crop.
    hybrid_matches=[p for p in hybrid_products
                    if (kind=="All" or kind in p["kind_filter"])
                    and crop in p["crop_fit"]
                    and (not query or query.lower() in (p["name"]+" "+p["brand"]+" "+p["ingredient"]+" "+p["purpose"]).lower())]
    body=render_template_string("""<style>
    .fa-hero{border-radius:22px;padding:28px;color:#fff;background:linear-gradient(100deg,#103d29ed,#1d6945a8),url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=1500&q=85') center/cover}
    .fa-card{border:1px solid #e1ebe2;border-radius:18px;overflow:hidden;height:100%;background:#fff;box-shadow:0 7px 22px #153c2410}
    .fa-product-image{height:175px;position:relative;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#edf5eb,#f9fbf7);overflow:hidden}.fa-product-image img{width:100%;height:100%;object-fit:cover}.fa-product-image .image-caption{position:absolute;bottom:8px;left:10px;padding:4px 9px;border-radius:20px;background:#ffffffeb;color:#31583a;font-size:11px;font-weight:700}.fa-product-image.image-fallback{background:linear-gradient(135deg,#e5f1e4,#f8f4e8)}.fa-body{padding:16px}.fa-tag{display:inline-block;padding:5px 10px;border-radius:20px;background:#eaf5eb;color:#176b3c;font-size:.75rem;font-weight:700}
    </style>
    <section class="fa-hero mb-4"><span class="badge text-bg-light text-success">SMARTAGRO INPUT INTELLIGENCE</span><h2 class="display-6 fw-bold mt-2">Fertilizer & Crop Protection Advisor</h2><p class="mb-0">Find input options by crop, growth stage and the problem you see in your field.</p></section>
    <div class="cardx mb-3"><h5>🔎 Find relevant products</h5><form method="get" class="row g-3">
    <div class="col-md-3"><label class="form-label">Crop</label><select name="crop" class="form-select">{% for c in crops %}<option value="{{c}}" {{'selected' if crop==c else ''}}>{{c}}</option>{% endfor %}</select></div>
    <div class="col-md-3"><label class="form-label">Product category</label><select name="kind" class="form-select">{% for k in kinds %}<option {{'selected' if kind==k else ''}}>{{k}}</option>{% endfor %}</select></div>
    <div class="col-md-3"><label class="form-label">Crop growth stage</label><select name="stage" class="form-select">{% for st in stages %}<option {{'selected' if stage==st else ''}}>{{st}}</option>{% endfor %}</select></div>
    <div class="col-md-3"><label class="form-label">Observed issue / target</label><select name="issue" class="form-select"><option value="">All targets</option>{% for x in issues %}<option value="{{x}}" {{'selected' if issue==x else ''}}>{{x}}</option>{% endfor %}</select></div>
    <div class="col-md-9"><label class="form-label">Search product or active ingredient</label><input class="form-control" name="q" value="{{query}}" placeholder="e.g. neem, zinc, caterpillar, root rot"></div>
    <div class="col-md-3 d-flex align-items-end"><button class="btn btn-green w-100">Search matching inputs</button></div></form></div>
    <div class="d-flex justify-content-between align-items-center flex-wrap mb-3"><div><h5 class="mb-1">Products matching your filters</h5><small class="text-muted">{{matches|length}} crop-fit items for {{crop}} · {{stage}}</small></div><span class="fa-tag">Crop-aware results</span></div>{% if match_mode == 'broader_crop_fit' %}<div class="alert alert-info small">No exact growth-stage/target match was found. Showing products recorded for this crop and category; review the label and local recommendation before use.</div>{% endif %}
    {% if matches %}<div class="row g-3">{% for p in matches %}<div class="col-md-6 col-xl-4"><article class="fa-card"><div class="fa-product-image"><img src="{{p.image}}" alt="{{p.name}} crop-input reference image" loading="lazy" onerror="this.parentElement.classList.add('image-fallback');this.remove()"><span class="image-caption">{{p.group}} · reference image</span></div><div class="fa-body"><span class="fa-tag">{{p.kind}} · {{p.group}}</span><h5 class="fw-bold mt-2 mb-1">{{p.name}}</h5><div class="small text-secondary mb-2">Suitable crop filter: {{p.crops|join(', ')}}</div><p class="mb-2">{{p.use}}</p><div class="small"><b>Target / use:</b> {{p.targets|join(', ')}}</div><div class="small mt-2"><b>How it acts:</b> {{p.action}}</div><div class="small mt-2"><b>How it is used:</b> {{p.how}}</div>{% if p.price %}<div class="fw-bold text-success mt-2">{{p.price}}</div><small class="text-muted">Indicative retail band; confirm current local dealer quote.</small>{% endif %}<div class="alert alert-light border small mt-3 mb-0">Before buying: check exact formulation, crop + pest/disease claim, dose, waiting period and expiry on the current approved label.</div></div></article></div>{% endfor %}</div>{% else %}<div class="cardx text-center p-5"><div class="fs-1">🌱</div><h5>No catalogue match for these filters</h5><p class="text-muted">No exact crop/category/issue match was found in the learning catalogue. Broaden the category or clear the target filter. Retail price listings are shown separately below when available.</p><a class="btn btn-outline-success" href="/fertilizer">Clear filters</a></div>{% endif %}
    <div class="alert alert-warning mt-4"><b>Safety and accuracy:</b> These are input-discovery cards, not prescriptions. Chemical pesticide use must match the current CIB&amp;RC approved crop–pest label. Never infer dose from another crop. Confirm nutrient quantity with soil test and the local package of practices. This page does not show live stock, price or brand endorsement.</div>
    <section class="cardx mt-4"><div class="d-flex justify-content-between flex-wrap align-items-center"><div><h5 class="mb-1">🛒 Hybrid product catalogue</h5><small class="text-muted">Product-pack photographs, listed prices and seller pages where available</small></div><span class="fa-tag">Seller listing · verify at checkout</span></div>
    <div class="small text-muted mt-2 mb-3">Products below are seller/manufacturer discovery listings, not automatic prescriptions. Only listings that identify the selected crop are shown. Prices and stock are not live-verified by SmartAgro; confirm the current amount, formulation, pack size and availability on the seller page before purchase.</div>
    {% if hybrid_matches %}{% for p in hybrid_matches %}<div class="d-flex gap-3 py-3 border-bottom align-items-start"><img src="{{p.image}}" alt="{{p.name}} product pack" loading="lazy" style="width:112px;height:140px;object-fit:contain;border-radius:12px;background:#f4f7f3" onerror="this.style.display='none'"><div class="flex-grow-1"><div class="fw-bold">{{p.name}}</div><div class="small text-secondary">{{p.brand}} · {{p.ingredient}} · {{p.pack}}</div><div class="d-flex gap-2 align-items-baseline mt-1"><strong class="text-success fs-5">{{p.price}}</strong></div><div class="small text-secondary">{{p.seller}}</div><p class="small mt-2 mb-1">{{p.purpose}}</p><div class="small"><b>Crop relevance:</b> {% if crop in p.crop_fit %}{{p.status}}{% else %}This product listing does not include {{crop}} in its current crop-fit information. Shown for price discovery only — do not use unless its current label explicitly supports your crop and target.{% endif %}</div><div class="small mt-1"><b>How it works:</b> {{p.ingredient}} — see manufacturer technical details.</div><div class="small mt-2"><a href="{{p.url}}" target="_blank" rel="noopener">View product, pack details & seller price ↗</a></div></div></div>{% endfor %}{% else %}<p class="text-secondary mt-3">No retail catalogue listings match this crop, category and search. Try another crop/category or clear the search. No unrelated-crop products are shown.</p>{% endif %}
    <div class="small text-muted mt-3">Safety: crop suitability in a seller/manufacturer listing is not equivalent to pesticide registration. For pesticides, confirm the current CIB&amp;RC approved crop–pest label, formulation, dose, waiting period and PPE before any use. Do not use ADHUNIK TOP for a rice disease unless that exact disease appears on the approved label.</div>
    </section>

    <section class="cardx mt-4"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><div><h5 class="mb-1">🇮🇳 Fertilizer price reference – India</h5><small class="text-muted">Published government / agricultural university reference rates; verify printed MRP and local dealer stock before purchase.</small></div><span class="fa-tag">Reference prices · not a live shop quote</span></div><div class="table-responsive mt-3"><table class="table table-hover align-middle"><thead><tr><th>Fertilizer</th><th>Pack</th><th>Reference price</th><th>Price basis / source date</th></tr></thead><tbody>
    <tr><td>Urea (46% N)</td><td>45 kg</td><td><b>₹242</b></td><td>Government notified base MRP; coating/tax extras may apply</td></tr>
    <tr><td>DAP (18:46:0)</td><td>50 kg</td><td><b>₹1,350</b></td><td>Government-supported MRP reference, Rabi 2026–27</td></tr>
    <tr><td>Single Super Phosphate (SSP)</td><td>50 kg</td><td>₹420</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>Muriate of Potash (MOP)</td><td>50 kg</td><td>₹980</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>NPK 10:26:26</td><td>50 kg</td><td>₹1,200</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>NPK 20:20:0</td><td>50 kg</td><td>₹850</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>NPK 16:20</td><td>50 kg</td><td>₹780</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>NPK 17:17:17</td><td>50 kg</td><td>₹900</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>NPK 15:15:15</td><td>50 kg</td><td>₹1,100</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>Zinc sulphate</td><td>1 kg</td><td>₹58</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>Copper sulphate</td><td>1 kg</td><td>₹190</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>Magnesium sulphate</td><td>1 kg</td><td>₹110</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>Ferrous sulphate</td><td>1 kg</td><td>₹15</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>Neem cake</td><td>1 kg</td><td>₹20</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    <tr><td>19:19:19 water-soluble NPK</td><td>1 kg</td><td>₹190</td><td>TNAU local market reference, updated 29 Sep 2026</td></tr>
    </tbody></table></div><div class="small text-muted">P&amp;K fertilizers other than protected products are priced by manufacturers; prices vary by brand, grade, pack and district. Government NBS subsidy rates are not retail prices. <a href="https://www.agritech.tnau.ac.in/agriculture/agri_nutrientmgt_priceoffertilizers.html" target="_blank" rel="noopener">TNAU fertilizer price reference ↗</a> · <a href="https://www.pib.gov.in/PressReleasePage.aspx?PRID=2353160&amp;lang=1&amp;reg=3" target="_blank" rel="noopener">PIB official price update ↗</a>.</div></section>
    <div class="cardx"><h6>Trusted references</h6><a href="https://ppqs.gov.in/divisions/cib-rc" target="_blank" rel="noopener">CIB&amp;RC / PPQS approved-use references</a> · <a href="https://agritech.tnau.ac.in/crop_protection/crop_prot_pestisides.html" target="_blank" rel="noopener">TNAU crop protection reference</a> · <a href="https://www.iffco.in/en/primary-nutrients" target="_blank" rel="noopener">IFFCO nutrient grades</a></div>
    """,crop=crop,stage=stage,kind=kind,issue=issue,query=query,matches=matches,match_mode=match_mode,hybrid_matches=hybrid_matches,crops=sorted({p[0] for p in CROP_PROFILES}),kinds=["All","Fertilizer","Micronutrient","Pesticide","Insecticide","Fungicide","Herbicide","Bio-chemical","Sprayer & Equipment"],stages=["Basal","Vegetative","Tillering","Flowering","Fruiting / grain filling","Seed treatment","Early growth"],issues=sorted({t for p in catalog for t in p["targets"]}))
    return page("Fertilizer & Crop Input Advisor",body)
# Pest-risk screening was retired in V4.33.
# ---------- V4.4: irrigation, mandi, district history and crop locations ----------
@app.route("/irrigation", methods=["GET"], endpoint="irrigation")
@login_required
def irrigation():
    farm = user_default_farm(session["uid"])
    crop_names = sorted({p[0] for p in CROP_PROFILES if p[0].strip().lower() in CROP_WATER_MM})
    crop = request.args.get("crop", "Rice").strip()
    area = num(request.args.get("area"), 0.01, 1e7)
    unit = request.args.get("unit", (farm["unit"] if farm else "acre"))
    rainfall = num(request.args.get("rainfall"), 0, 10000)
    method = request.args.get("method", "drip")
    stage = request.args.get("stage", "Vegetative").strip()[:40]
    soil_texture = request.args.get("soil", "Loamy").strip()[:40]
    irrigation_guidance = []
    if soil_texture.lower() == "sandy": irrigation_guidance.append("Sandy soil stores less water. Check root-zone moisture more frequently and use shorter irrigation runs rather than one long application.")
    elif soil_texture.lower() in ("clayey", "black soil"): irrigation_guidance.append("Clay-rich soil holds water longer and may drain slowly. Apply cautiously, check for standing water and keep field outlets clear.")
    elif soil_texture.lower() == "red soil": irrigation_guidance.append("Many red soils have moderate to low water-holding capacity. Check moisture below the surface and avoid allowing the root zone to dry out.")
    else: irrigation_guidance.append("Loamy soil often balances drainage and water storage. Confirm moisture at root depth before deciding the next irrigation.")
    if stage.lower() == "flowering": irrigation_guidance.append("Flowering is often sensitive to moisture stress. Avoid letting the crop wilt; follow the crop-specific local irrigation schedule.")
    elif stage.lower() in ("fruit / grain filling", "fruiting / grain filling"): irrigation_guidance.append("During fruit or grain filling, maintain suitable soil moisture and avoid sudden water stress, while preventing waterlogging.")
    elif stage.lower() == "maturity": irrigation_guidance.append("As the crop approaches maturity, reduce or stop irrigation according to the crop and local harvest guidance; do not apply a generic rule to every crop.")
    else: irrigation_guidance.append("During establishment and vegetative growth, maintain even moisture around the active root zone without keeping the field continuously saturated unless the crop system requires it.")
    result = None
    if request.args.get("calculate") == "1":
        if area is None or rainfall is None:
            result = {"available": False, "message": "Enter valid farm area and expected seasonal rainfall."}
        else:
            result = estimate_irrigation(crop, area, unit, rainfall, method)
    template = r"""<div class="row g-3"><div class="col-lg-5"><div class="cardx">
      <h5>Seasonal crop water planner</h5><p class="muted">Estimate crop water need and irrigation volume from an indicative seasonal crop-water range.</p>
      <form method="get" class="row g-3"><input type="hidden" name="calculate" value="1">
      <div class="col-12"><label class="form-label">Crop</label><select class="form-select" name="crop">{% for c in crops %}<option {% if c==crop %}selected{% endif %}>{{c}}</option>{% endfor %}</select></div>
      <div class="col-7"><label class="form-label">Farm area</label><input class="form-control" name="area" type="number" min=".01" step="any" value="{{area or ''}}" required></div>
      <div class="col-5"><label class="form-label">Unit</label><select class="form-select" name="unit">{% for u in ['acre','hectare','guntha','square meter'] %}<option {% if unit==u %}selected{% endif %}>{{u}}</option>{% endfor %}</select></div>
      <div class="col-12"><label class="form-label">Expected seasonal rainfall (mm)</label><input class="form-control" name="rainfall" type="number" min="0" step="any" value="{{rainfall if rainfall is not none else ''}}" required><small class="muted">Enter a seasonal total, not today's rainfall.</small></div>
      <div class="col-6"><label class="form-label">Crop growth stage</label><select class="form-select" name="stage"><option {% if stage=='Establishment' %}selected{% endif %}>Establishment</option><option {% if stage=='Vegetative' %}selected{% endif %}>Vegetative</option><option {% if stage=='Flowering' %}selected{% endif %}>Flowering</option><option {% if stage=='Fruit / grain filling' %}selected{% endif %}>Fruit / grain filling</option><option {% if stage=='Maturity' %}selected{% endif %}>Maturity</option></select></div>
      <div class="col-6"><label class="form-label">Soil texture</label><select class="form-select" name="soil"><option {% if soil_texture=='Loamy' %}selected{% endif %}>Loamy</option><option {% if soil_texture=='Sandy' %}selected{% endif %}>Sandy</option><option {% if soil_texture=='Clayey' %}selected{% endif %}>Clayey</option><option {% if soil_texture=='Black soil' %}selected{% endif %}>Black soil</option><option {% if soil_texture=='Red soil' %}selected{% endif %}>Red soil</option></select></div>
      <div class="col-12"><label class="form-label">Irrigation method</label><select class="form-select" name="method">{% for m in ['drip','sprinkler','surface / furrow','flood'] %}<option {% if method==m %}selected{% endif %}>{{m}}</option>{% endfor %}</select></div>
      <div class="col-12"><button class="btn btn-green w-100">Calculate water demand</button></div></form>
      {% if farm %}<p class="muted mt-3 mb-0">Saved farm: {{farm['name']}} · {{farm['district'] or 'District not entered'}}</p>{% endif %}</div></div>
      <div class="col-lg-7"><div class="cardx"><h5>Water requirement results</h5>{% if result and result.available %}
      <div class="row g-3"><div class="col-6"><div class="metric">{{result.reference_low_mm|int}}–{{result.reference_high_mm|int}} mm</div><small>Reference seasonal crop-water need</small></div><div class="col-6"><div class="metric">{{result.net_irrigation_mid_mm|int}} mm</div><small>Estimated net irrigation (mid-range)</small></div><div class="col-6"><div class="metric">{{result.gross_volume_m3}} m³</div><small>Estimated gross irrigation volume</small></div><div class="col-6"><div class="metric">{{result.efficiency_pct}}%</div><small>Assumed application efficiency</small></div></div>
      <hr><p>Effective rainfall assumed: <b>{{result.effective_rainfall_mm}} mm</b>. Net seasonal irrigation range: <b>{{result.net_irrigation_low_mm}}–{{result.net_irrigation_high_mm}} mm</b>.</p>
      <p class="muted">{{result.source_note}}</p>
      <hr><h6>Guidance for {{stage}} stage · {{soil_texture}} soil</h6><ul>{% for advice in irrigation_guidance %}<li>{{advice}}</li>{% endfor %}<li>Check soil moisture at root depth before irrigating; do not water only by calendar.</li><li>After rainfall, re-check the field before running the pump and record pump hours for future planning.</li></ul>
      <div class="alert alert-info small mb-0">Use a soil-moisture meter or field check to adjust this seasonal estimate. This planner does not automatically switch pumps or provide sensor readings.</div>{% elif result %}<div class="alert alert-warning">{{result.message}}</div>{% else %}<div class="text-center py-5"><div style="font-size:42px">💧</div><h6>Enter crop and field details</h6><p class="muted">Your estimate will appear here. Unknown or unsupported crop values are not guessed.</p></div>{% endif %}
      <div class="alert alert-info small mt-3 mb-0">Planning estimate only. Seasonal reference ranges: <a href="https://www.fao.org/4/s2022e/s2022e02.htm" target="_blank" rel="noopener">FAO Crop Water Needs</a>. Actual irrigation scheduling depends on crop stage, soil texture/depth, local reference evapotranspiration (ETo), crop coefficient (Kc), effective rainfall and measured soil moisture.</div></div></div></div>"""
    body = render_template_string(template, crops=crop_names, crop=crop, area=area or (farm["area"] if farm else ""), unit=unit, rainfall=rainfall, method=method, stage=stage, soil_texture=soil_texture, irrigation_guidance=irrigation_guidance, result=result, farm=farm)
    return render_template_string(BASE_HTML, title="Smart Irrigation", body=body, nav=NAV, endpoints=ENDPOINTS, user=current_user())


def _fetch_mandi_rows_uncached(limit=1000, retry=True, filters=None):
    """Fetch provider-returned Agmarknet rows, optionally filtered at source; never synthesize prices."""
    if not MARKET_API_KEY:
        return [], "Live mandi prices require DATA_GOV_IN_API_KEY in the hosting environment."
    try:
        params={"api-key": MARKET_API_KEY, "format": "json", "limit": min(max(int(limit), 1), 1000), "offset": 0}
        # data.gov.in supports exact field filters. Use the same cascade as the UI so
        # a farmer is not restricted to whichever states happened to fit page 1.
        # data.gov.in resource field identifiers are lowercase (state, district, market, etc.).
        # Using title-case keys can cause the provider to ignore or reject filter parameters.
        field_names={"state":"state", "district":"district", "commodity":"commodity", "market":"market", "variety":"variety", "grade":"grade"}
        for key, value in (filters or {}).items():
            if key in field_names and str(value or "").strip():
                params[f"filters[{field_names[key]}]"]=str(value).strip()
        response = requests.get(f"{MARKET_API_BASE_URL}/{MARKET_RESOURCE_ID}", params=params, timeout=(2, 4))
        response.raise_for_status()
        payload = response.json()
        records = payload.get("records") or []
        if not records:
            return [], "The data.gov.in resource returned no records. Check API activation, resource ID and provider availability."
        def val(row, *keys):
            lower = {str(k).lower().replace(" ", "_"): v for k, v in row.items()}
            for key in keys:
                if key.lower().replace(" ", "_") in lower:
                    return lower[key.lower().replace(" ", "_")]
            return ""
        clean = []
        for row in records:
            item = {"state": str(val(row,"state") or "").strip(), "district": str(val(row,"district") or "").strip(),
                "market": str(val(row,"market") or "").strip(), "commodity": str(val(row,"commodity") or "").strip(),
                "variety": str(val(row,"variety") or "").strip(), "grade": str(val(row,"grade") or "").strip(),
                "date": str(val(row,"arrival_date","date") or "").strip()}
            for key, aliases in {"min_price":("min_price",),"max_price":("max_price",),"modal_price":("modal_price",)}.items():
                raw = val(row, *aliases)
                try: item[key] = float(str(raw).replace(",", "").strip())
                except (TypeError, ValueError): item[key] = None
            if item["commodity"] and item["modal_price"] is not None and item["modal_price"] > 0:
                clean.append(item)
        clean.sort(key=lambda x: (x["date"], x["commodity"]), reverse=True)
        return clean, None if clean else "The provider returned records, but none contained a valid commodity and modal price."
    except requests.HTTPError as exc:
        status=exc.response.status_code if exc.response is not None else 502
        log.warning("Mandi records provider returned HTTP %s",status)
        if status in (401,403): message="The data.gov.in API key is invalid, inactive or not authorised for this resource. Verify DATA_GOV_IN_API_KEY and resource access."
        elif status==404: message="The configured mandi resource was not found. Verify MARKET_RESOURCE_ID."
        elif status==429: message="The mandi provider rate limit was reached. Retry later."
        else: message=f"The mandi provider returned HTTP {status}. Check resource availability and provider status."
        return [],message
    except requests.Timeout:
        log.warning("Mandi provider timed out; fast-fail enabled to keep the workspace responsive")
        return [],"The mandi provider is taking too long. Your page is still available; please retry in a moment. No estimated prices are shown."
    except requests.RequestException:
        log.exception("Mandi records network failure")
        return [],"Could not connect to data.gov.in. Check outbound HTTPS/DNS from the hosting server."
    except Exception:
        log.exception("Mandi records request failed")
        return [], "Live mandi observations are temporarily unavailable. Check server logs for details."


_MANDI_CACHE = {"created": 0.0, "rows": None}
_MANDI_CACHE_TTL = 900

def _fetch_mandi_rows(limit=1000, retry=False, force_refresh=False, filters=None):
    """Cached official records. A cached state response can serve narrower filters instantly."""
    import time
    filters={k:str(v).strip() for k,v in (filters or {}).items() if str(v or "").strip()}
    cache_key="|".join(f"{k}={v.casefold()}" for k,v in sorted(filters.items())) or "all"
    now=time.monotonic()
    cached=_MANDI_CACHE.get(cache_key)
    if not force_refresh and cached is not None and now-cached["created"]<_MANDI_CACHE_TTL:
        return list(cached["rows"]), None
    # Reuse a fresh state-level response for district/commodity/APMC/variety filters.
    if not force_refresh and filters.get("state"):
        state_key=f"state={filters['state'].casefold()}"
        base=_MANDI_CACHE.get(state_key)
        if base is not None and now-base["created"]<_MANDI_CACHE_TTL:
            rows=list(base["rows"])
            for key,value in filters.items():
                rows=[r for r in rows if str(r.get(key) or "").casefold()==value.casefold()]
            _MANDI_CACHE[cache_key]={"created":now,"rows":rows}
            return rows,None
    rows,error=_fetch_mandi_rows_uncached(limit=limit,retry=False,filters=filters)
    if not error:
        _MANDI_CACHE[cache_key]={"created":now,"rows":list(rows)}
        return rows,None
    # Stale-if-error: a prior official response can remain useful during provider
    # outages. Keep the original date fields and expose the live error to the UI.
    stale = _MANDI_CACHE.get(cache_key)
    if stale is None and filters.get("state"):
        stale = _MANDI_CACHE.get(f"state={filters['state'].casefold()}")
    if stale is not None and now-stale.get("created",0) < 48*60*60:
        stale_rows=list(stale.get("rows") or [])
        for key,value in filters.items():
            stale_rows=[r for r in stale_rows if str(r.get(key) or "").casefold()==value.casefold()]
        if stale_rows:
            return stale_rows, "Live mandi refresh failed; displaying previously verified official observations with their original reporting dates. " + str(error)
    return rows,error


INDIA_STATES_AND_UTS = [
    "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh","Goa","Gujarat","Haryana","Himachal Pradesh","Jharkhand","Karnataka","Kerala","Madhya Pradesh","Maharashtra","Manipur","Meghalaya","Mizoram","Nagaland","Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu","Telangana","Tripura","Uttar Pradesh","Uttarakhand","West Bengal",
    "Andaman and Nicobar Islands","Chandigarh","Dadra and Nagar Haveli and Daman and Diu","Delhi","Jammu and Kashmir","Ladakh","Lakshadweep","Puducherry"
]

# Offline administrative fallback for geography filters. APMC, variety, grade and
# price data are never fabricated and continue to require official mandi records.
MANDI_DISTRICT_MASTER = {
    "Karnataka": ["Bagalkot","Ballari","Belagavi","Bengaluru Rural","Bengaluru Urban","Bidar","Chamarajanagar","Chikkaballapur","Chikkamagaluru","Chitradurga","Dakshina Kannada","Davanagere","Dharwad","Gadag","Hassan","Haveri","Kalaburagi","Kodagu","Kolar","Koppal","Mandya","Mysuru","Raichur","Ramanagara","Shivamogga","Tumakuru","Udupi","Uttara Kannada","Vijayapura","Yadgir"],
    "Chhattisgarh": ["Balod","Baloda Bazar","Balrampur","Bastar","Bemetara","Bijapur","Bilaspur","Dantewada","Dhamtari","Durg","Gariyaband","Janjgir-Champa","Jashpur","Kabirdham","Kanker","Kondagaon","Korba","Korea","Mahasamund","Manendragarh-Chirmiri-Bharatpur","Mohla-Manpur-Ambagarh Chowki","Mungeli","Narayanpur","Raigarh","Raipur","Rajnandgaon","Sakti","Sarangarh-Bilaigarh","Sukma","Surajpur","Surguja"],
    "Andhra Pradesh": ["Alluri Sitharama Raju","Anakapalli","Anantapur","Annamayya","Bapatla","Chittoor","Dr. B.R. Ambedkar Konaseema","East Godavari","Eluru","Guntur","Kakinada","Krishna","Kurnool","Nandyal","NTR","Palnadu","Parvathipuram Manyam","Prakasam","Sri Potti Sriramulu Nellore","Sri Sathya Sai","Srikakulam","Tirupati","Visakhapatnam","Vizianagaram","West Godavari","YSR Kadapa"],
    "Goa": ["North Goa","South Goa"],
    "Kerala": ["Alappuzha","Ernakulam","Idukki","Kannur","Kasaragod","Kollam","Kottayam","Kozhikode","Malappuram","Palakkad","Pathanamthitta","Thiruvananthapuram","Thrissur","Wayanad"],
    "Tamil Nadu": ["Ariyalur","Chengalpattu","Chennai","Coimbatore","Cuddalore","Dharmapuri","Dindigul","Erode","Kallakurichi","Kancheepuram","Kanniyakumari","Karur","Krishnagiri","Madurai","Mayiladuthurai","Nagapattinam","Namakkal","Nilgiris","Perambalur","Pudukkottai","Ramanathapuram","Ranipet","Salem","Sivaganga","Tenkasi","Thanjavur","Theni","Thoothukudi","Tiruchirappalli","Tirunelveli","Tirupathur","Tiruppur","Tiruvallur","Tiruvannamalai","Tiruvarur","Vellore","Viluppuram","Virudhunagar"],
    "Telangana": ["Adilabad","Bhadradri Kothagudem","Hanumakonda","Hyderabad","Jagtial","Jangaon","Jayashankar Bhupalpally","Jogulamba Gadwal","Kamareddy","Karimnagar","Khammam","Komaram Bheem Asifabad","Mahabubabad","Mahabubnagar","Mancherial","Medak","Medchal-Malkajgiri","Mulugu","Nagarkurnool","Nalgonda","Narayanpet","Nirmal","Nizamabad","Peddapalli","Rajanna Sircilla","Rangareddy","Sangareddy","Siddipet","Suryapet","Vikarabad","Wanaparthy","Warangal","Yadadri Bhuvanagiri"],
    "Maharashtra": ["Ahmednagar","Akola","Amravati","Aurangabad","Beed","Bhandara","Buldhana","Chandrapur","Dhule","Gadchiroli","Gondia","Hingoli","Jalgaon","Jalna","Kolhapur","Latur","Mumbai City","Mumbai Suburban","Nagpur","Nanded","Nandurbar","Nashik","Osmanabad","Palghar","Parbhani","Pune","Raigad","Ratnagiri","Sangli","Satara","Sindhudurg","Solapur","Thane","Wardha","Washim","Yavatmal"],
    "Madhya Pradesh": ["Agar Malwa","Alirajpur","Anuppur","Ashoknagar","Balaghat","Barwani","Betul","Bhind","Bhopal","Burhanpur","Chhatarpur","Chhindwara","Damoh","Datia","Dewas","Dhar","Dindori","Guna","Gwalior","Harda","Indore","Jabalpur","Jhabua","Katni","Khandwa","Khargone","Mandla","Mandsaur","Morena","Narmadapuram","Narsinghpur","Neemuch","Panna","Raisen","Rajgarh","Ratlam","Rewa","Sagar","Satna","Sehore","Seoni","Shahdol","Shajapur","Sheopur","Shivpuri","Sidhi","Singrauli","Tikamgarh","Ujjain","Umaria","Vidisha"],
}
MANDI_COMMON_COMMODITIES = [
    "Arecanut","Arhar (Tur/Red Gram)","Bajra","Banana","Beans","Bengal Gram (Chana)","Bhindi","Bitter gourd","Black Gram (Urd Beans)","Brinjal","Cabbage","Cardamom","Carrot","Castor Seed","Cauliflower","Chilli","Coconut","Coffee","Cotton","Cucumber","Drumstick","Garlic","Ginger","Grapes","Green Gram (Moong)","Groundnut","Jowar","Maize","Mango","Mustard","Onion","Papaya","Paddy","Potato","Ragi","Red Chilli","Rice","Soyabean","Sugarcane","Sunflower","Tomato","Turmeric","Urad","Wheat"
]

@app.get("/api/mandi-options")
@login_required
def mandi_filter_options():
    """Fast dependent filters; local geography fallback survives a provider outage."""
    try:
        state=request.args.get("state","").strip()
        filters={k:request.args.get(k,"").strip() for k in ("state","district","commodity","market") if request.args.get(k,"").strip()}
        if not state:
            return jsonify({"districts":[],"commodities":MANDI_COMMON_COMMODITIES,"markets":[],"varieties":[],"grades":[],"source_error":"Choose a state. Common crop filters are available; official market options load after state selection."})
        rows,error=_fetch_mandi_rows(limit=1000,filters=filters)
        def values(key):
            return sorted({str(r.get(key) or "").strip() for r in rows if str(r.get(key) or "").strip()},key=str.casefold)
        districts=values("district") or MANDI_DISTRICT_MASTER.get(state, [])
        commodities=values("commodity") or MANDI_COMMON_COMMODITIES
        markets, varieties, grades=values("market"), values("variety"), values("grade")
        if error:
            error += " Local district and common crop filters remain available; APMC, variety and grade options require official records."
        return jsonify({"districts":districts,"commodities":commodities,"markets":markets,"varieties":varieties,"grades":grades,"source_error":error})
    except Exception:
        log.exception("Mandi filter-options endpoint failed")
        state=request.args.get("state","").strip()
        return jsonify({"districts":MANDI_DISTRICT_MASTER.get(state,[]),"commodities":MANDI_COMMON_COMMODITIES,"markets":[],"varieties":[],"grades":[],"source_error":"Mandi provider unavailable. Local district and common crop filters remain available."}),200

@app.route("/market-prices", methods=["GET"], endpoint="market")
@login_required
def market_prices_page():
    # Government-style mandi search; show provider observations only, never estimates.
    state = request.args.get("state", "").strip()
    district = request.args.get("district", "").strip()
    commodity = request.args.get("commodity", "").strip()
    market_name = request.args.get("market", "").strip()
    variety = request.args.get("variety", "").strip()
    grade = request.args.get("grade", "").strip()
    selected_filters={"state":state,"district":district,"commodity":commodity,"market":market_name,"variety":variety,"grade":grade}
    try:
        if any(selected_filters.values()) or request.args.get("refresh")=="1":
            rows,error=_fetch_mandi_rows(force_refresh=request.args.get("refresh")=="1",filters=selected_filters)
        else:
            rows,error=[],"Select a state and search to load official mandi observations. This avoids an expensive unfiltered national request."
    except Exception:
        log.exception("Market prices page could not load mandi data")
        rows,error=[],"The mandi service is temporarily unavailable. Your filters are safe; please retry shortly."
    # Remaining values are read below from the filtered official response.
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    sort = request.args.get("sort", "date_desc").strip()
    filtered = list(rows)
    def contains(row, key, value):
        return not value or value.casefold() in str(row.get(key) or "").casefold()
    def parsed_mandi_date(value):
        raw = str(value or "").strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%Y/%m/%d"):
            try: return datetime.strptime(raw[:10], fmt).date()
            except ValueError: pass
        return date.min
    from_date = parsed_mandi_date(date_from) if date_from else date.min
    to_date = parsed_mandi_date(date_to) if date_to else date.max
    filtered = [r for r in filtered if contains(r,"state",state) and contains(r,"district",district)
                and contains(r,"commodity",commodity) and contains(r,"market",market_name)
                and contains(r,"variety",variety) and contains(r,"grade",grade)
                and (not date_from or parsed_mandi_date(r.get("date")) >= from_date)
                and (not date_to or parsed_mandi_date(r.get("date")) <= to_date)]
    if sort == "price_high": filtered.sort(key=lambda r: (r.get("modal_price") or 0), reverse=True)
    elif sort == "price_low": filtered.sort(key=lambda r: (r.get("modal_price") or 0))
    elif sort == "commodity": filtered.sort(key=lambda r: (r.get("commodity") or "").casefold())
    else: filtered.sort(key=lambda r: (parsed_mandi_date(r.get("date")), r.get("commodity") or ""), reverse=True)
    states = INDIA_STATES_AND_UTS
    districts = sorted({r.get("district") for r in rows if r.get("district")})
    markets = sorted({r.get("market") for r in rows if r.get("market")})
    commodities = sorted({r.get("commodity") for r in rows if r.get("commodity")})
    varieties = sorted({r.get("variety") for r in rows if r.get("variety")})
    grades = sorted({r.get("grade") for r in rows if r.get("grade")})
    latest_row = max(filtered, key=lambda r: parsed_mandi_date(r.get("date")), default=None)
    latest_date = str(latest_row.get("date") or "") if latest_row else ""
    latest_day = parsed_mandi_date(latest_date) if latest_date else date.min
    latest_rows = [r for r in filtered if parsed_mandi_date(r.get("date")) == latest_day] if latest_date else []
    template = r'''<style>
    .gov-portal-head{background:#fff;border:1px solid #d8e0d8;border-top:5px solid #245c3a;padding:20px 22px;margin-bottom:16px;border-radius:5px}
    .gov-kicker{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#53675a;font-weight:700}
    .gov-portal-head h2{font-size:25px;font-weight:750;color:#183c29;margin:5px 0}
    .gov-meta{font-size:13px;color:#526257}.gov-panel{background:#fff;border:1px solid #d8e0d8;border-radius:5px;padding:18px;margin-bottom:14px}
    .gov-panel h5,.gov-panel h6{color:#234b34;font-weight:700}.gov-table thead th{background:#eaf0eb;color:#243b2d;white-space:nowrap;font-size:13px;position:sticky;top:0}
    .gov-table td{font-size:14px;vertical-align:middle}.gov-filter label{font-size:13px;font-weight:700;color:#314a39}
    .gov-source{background:#f3f6f3;border-left:4px solid #6f966f;padding:11px 14px;font-size:13px;color:#46584b}
    .price-stat{border:1px solid #dce6dc;background:#f8fbf8;padding:13px;border-radius:5px;height:100%}.price-stat b{font-size:20px;color:#204c32}
    </style>
    <div class="gov-portal-head"><div class="gov-kicker">Agricultural Marketing Information · SmartAgro</div><h2>Daily Mandi Prices &amp; Market Arrivals</h2><div class="gov-meta">Search official mandi observations by state, district, APMC market, commodity, variety, grade and reporting date. Prices are in ₹ per quintal unless the source specifies otherwise.</div></div>
    <div class="gov-panel gov-filter"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><h5 class="mb-0">Market search filters</h5><a class="btn btn-sm btn-outline-success" href="{{url_for('market',state=state,district=district,commodity=commodity,market=market_name,variety=variety,grade=grade,date_from=date_from,date_to=date_to,sort=sort,refresh=1)}}">↻ Refresh latest data</a></div>
    <form method="get" class="row g-3 mt-1">
      <div class="col-md-3"><label class="form-label">State</label><select class="form-select" name="state"><option value="">All states</option>{% for x in states %}<option value="{{x}}" {% if state==x %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div>
      <div class="col-md-3"><label class="form-label">District</label><select class="form-select" name="district" id="mandiDistrict"><option value="">All districts</option>{% for x in districts %}<option value="{{x}}" {% if district==x %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div>
      <div class="col-md-3"><label class="form-label">Commodity / crop</label><select class="form-select" name="commodity" id="mandiCommodity"><option value="">All crops / commodities</option>{% for x in commodities %}<option value="{{x}}" {% if commodity==x %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div>
      <div class="col-md-3"><label class="form-label">APMC / market</label><select class="form-select" name="market" id="mandiMarket"><option value="">All markets</option>{% for x in markets %}<option value="{{x}}" {% if market_name==x %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div>
      <div class="col-md-3"><label class="form-label">Variety</label><select class="form-select" name="variety" id="mandiVariety"><option value="">All varieties</option>{% for x in varieties %}<option value="{{x}}" {% if variety==x %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div>
      <div class="col-md-3"><label class="form-label">Grade (if reported by market)</label><select class="form-select" name="grade" id="mandiGrade"><option value="">All grades</option>{% for x in grades %}<option value="{{x}}" {% if grade==x %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div>
      <div class="col-md-2"><label class="form-label">From date</label><input class="form-control" type="date" name="date_from" value="{{date_from}}"></div>
      <div class="col-md-2"><label class="form-label">To date</label><input class="form-control" type="date" name="date_to" value="{{date_to}}"></div>
      <div class="col-md-3"><label class="form-label">Sort records</label><select class="form-select" name="sort"><option value="date_desc" {% if sort=='date_desc' %}selected{% endif %}>Latest reporting date</option><option value="price_high" {% if sort=='price_high' %}selected{% endif %}>Highest modal price</option><option value="price_low" {% if sort=='price_low' %}selected{% endif %}>Lowest modal price</option><option value="commodity" {% if sort=='commodity' %}selected{% endif %}>Commodity name</option></select></div>
      <div class="col-md-3 d-flex align-items-end"><button class="btn btn-green w-100" id="mandiSearchBtn">Search mandi prices</button></div><div class="col-md-2 d-flex align-items-end"><a class="btn btn-outline-secondary w-100" href="{{url_for('market')}}">Clear filters</a></div>
    </form><div class="gov-meta mt-3" id="mandiOptionsStatus" aria-live="polite">Choose a state first. Districts, crops, APMC markets, varieties and grades are loaded from matching government mandi records. Prices are displayed only when the official source returns a valid observation.</div></div>
    <script>
    (function(){const form=document.querySelector('.gov-filter form');if(!form)return;
      const fields={state:form.elements.state,district:form.elements.district,commodity:form.elements.commodity,market:form.elements.market,variety:form.elements.variety,grade:form.elements.grade};
      const ids={district:'mandiDistrict',commodity:'mandiCommodity',market:'mandiMarket',variety:'mandiVariety',grade:'mandiGrade'};const status=document.getElementById('mandiOptionsStatus');
      async function refreshOptions(changed){const params=new URLSearchParams();['state','district','commodity','market'].forEach(k=>{if(fields[k]?.value)params.set(k,fields[k].value)});
        try{if(status)status.textContent='Loading districts and matching mandi filters…';const res=await fetch('/api/mandi-options?'+params.toString(),{headers:{Accept:'application/json'}});if(!res.ok)throw new Error('Options unavailable');const data=await res.json();
          [['district','districts','All districts'],['commodity','commodities','All crops / commodities'],['market','markets','All markets'],['variety','varieties','All varieties'],['grade','grades','All grades']].forEach(([key,list,placeholder])=>{
            if(key===changed)return;const el=fields[key];if(!el)return;const old=el.value;const incoming=data[list]||[];if(!incoming.length&&el.options.length>1)return;el.innerHTML='';const first=document.createElement('option');first.value='';first.textContent=placeholder;el.appendChild(first);
            incoming.forEach(v=>{const o=document.createElement('option');o.value=v;o.textContent=v;el.appendChild(o)});if(incoming.includes(old))el.value=old;
          });if(status)status.textContent=data.source_error||'Filters loaded from official mandi observations.';
        }catch(e){if(status)status.textContent='Could not load official filter lists. Check the API key/resource and retry. Existing selections were preserved.';}}
      ['state','district','commodity','market'].forEach(k=>fields[k]?.addEventListener('change',()=>{const order=['district','commodity','market','variety','grade'];const start={state:0,district:1,commodity:2,market:3}[k];order.slice(start).forEach(name=>{if(fields[name])fields[name].value=''});refreshOptions(k)}));
      form.addEventListener('submit',()=>{const b=document.getElementById('mandiSearchBtn');if(b){b.disabled=true;b.dataset.oldText=b.textContent;b.textContent='Fetching official mandi records…';setTimeout(()=>{if(document.contains(b)){b.disabled=false;b.textContent=b.dataset.oldText||'Search mandi prices';}},12000);}});
      if(fields.state?.value)refreshOptions('');
    })();
    </script>
    {% if error %}<div class="alert alert-warning mb-3"><b>Live data service notice:</b> {{error}} <div class="mt-2"><a href="https://agmarknet.gov.in/" target="_blank" rel="noopener">Check Agmarknet directly ↗</a></div></div>{% endif %}
    {% if latest_date %}<div class="row g-3 mb-3"><div class="col-md-4"><div class="price-stat"><div class="gov-meta">Latest reporting date in results</div><b>{{latest_date}}</b></div></div><div class="col-md-4"><div class="price-stat"><div class="gov-meta">Records for latest date</div><b>{{latest_rows|length}}</b></div></div><div class="col-md-4"><div class="price-stat"><div class="gov-meta">Filtered observations</div><b>{{filtered_count}}</b></div></div></div>{% endif %}
    {% if not error and not rows %}<div class="alert alert-info">No mandi records matched these filters in the current provider response. Clear one or more filters or check Agmarknet directly.</div>{% endif %}
    <div class="gov-panel"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3"><h5 class="mb-0">Mandi price observations</h5><span class="gov-meta">Showing {{rows|length}} of {{filtered_count}} matching records</span></div><div class="table-responsive" style="max-height:650px"><table class="table table-bordered table-hover gov-table mb-2"><thead><tr><th>Sl. No.</th><th>Commodity</th><th>Variety</th><th>Grade</th><th>Market / APMC</th><th>District</th><th>State</th><th>Reporting date</th><th>Min. ₹/qtl</th><th>Max. ₹/qtl</th><th>Modal ₹/qtl</th></tr></thead><tbody>{% for r in rows %}<tr><td>{{loop.index}}</td><td><b>{{r.commodity}}</b></td><td>{{r.variety or '—'}}</td><td>{{r.grade or '—'}}</td><td>{{r.market or '—'}}</td><td>{{r.district or '—'}}</td><td>{{r.state or '—'}}</td><td>{{r.date or 'Not supplied'}}</td><td>{{'₹%.2f'|format(r.min_price) if r.min_price is not none else '—'}}</td><td>{{'₹%.2f'|format(r.max_price) if r.max_price is not none else '—'}}</td><td><b>{{'₹%.2f'|format(r.modal_price)}}</b></td></tr>{% else %}<tr><td colspan="11" class="text-center text-muted py-4">No records available for the selected filters.</td></tr>{% endfor %}</tbody></table></div>
    <div class="gov-source mt-3"><b>Official data source:</b> data.gov.in / Agmarknet market arrivals and prices. The date shown is the source reporting/arrival date, not a promise that the record was updated today. Modal price is the most frequently quoted price in the reported transaction range; compare market, variety, grade and date before transporting produce. <a href="https://agmarknet.gov.in/" target="_blank" rel="noopener">Agmarknet portal ↗</a> · <a href="https://enam.gov.in/" target="_blank" rel="noopener">e-NAM ↗</a>.</div></div>'''
    body = render_template_string(template, rows=filtered[:500], filtered_count=len(filtered), latest_date=latest_date,
        latest_rows=latest_rows, states=states, districts=districts, markets=markets, commodities=commodities, varieties=varieties, grades=grades,
        error=error, state=state, district=district, commodity=commodity, market_name=market_name,
        variety=variety, grade=grade, date_from=date_from, date_to=date_to, sort=sort)
    return render_template_string(BASE_HTML, title="Market Prices", body=body, nav=NAV, endpoints=ENDPOINTS, user=current_user())


@app.route("/saved-results", methods=["GET"])
@login_required
def saved_results_page():
    rows=allrows("SELECT id,module,title,input_json,result_json,created_at FROM saved_results WHERE user_id=? ORDER BY created_at DESC LIMIT 100",(session["uid"],))
    readable=[]
    labels={"score":"Suitability score","season":"Season","duration_days":"Growing duration (days)","water":"Water requirement","soil":"Soil preference","reasons":"Why this crop is suggested","risks":"Risks to monitor","analysis":"AI analysis","answer":"Assistant response","location":"Location","temp":"Temperature (°C)","humidity":"Humidity (%)","forecast_rain_7d_mm":"7-day forecast rain (mm)","crop":"Crop","assessment":"Assessment","message":"Result","note":"Important note","limitation":"Limitations","interpretation":"Interpretation"}
    for row in rows:
        try: payload=json.loads(row["result_json"] or "null")
        except (TypeError,ValueError): payload=None
        fields=[]; crop_rows=[]
        if isinstance(payload,list):
            for item in payload[:12]:
                if isinstance(item,dict):
                    crop_rows.append({"name":item.get("name","Crop"),"score":item.get("score"),"season":item.get("season"),"duration":item.get("duration_days"),"water":item.get("water"),"reasons":item.get("reasons") or []})
        elif isinstance(payload,dict):
            for key,value in payload.items():
                if isinstance(value,(dict,list)):
                    if isinstance(value,list) and value and all(isinstance(x,str) for x in value):
                        fields.append({"label":labels.get(key,key.replace("_"," ").title()),"value":" · ".join(value[:12]),"list":True})
                    elif isinstance(value,dict):
                        for subkey,subvalue in value.items():
                            if isinstance(subvalue,(str,int,float,bool)):
                                fields.append({"label":labels.get(subkey,subkey.replace("_"," ").title()),"value":str(subvalue),"list":False})
                elif value is not None and value != "":
                    fields.append({"label":labels.get(key,key.replace("_"," ").title()),"value":str(value),"list":False})
        readable.append({"id":row["id"],"module":row["module"].replace("_"," ").title(),"title":row["title"],"created_at":row["created_at"],"fields":fields,"crops":crop_rows,"has_data":bool(payload)})
    body=render_template_string(r"""
<style>
.saved-card{height:100%;border:1px solid #dce8d9;border-radius:20px;background:linear-gradient(145deg,#fff,#f5faf3);padding:18px;box-shadow:0 8px 24px #193c2609;animation:cardRise .5s both}
.saved-field{display:flex;justify-content:space-between;gap:16px;padding:8px 0;border-bottom:1px solid #e9f0e7}.saved-field:last-child{border:0}.saved-field span{color:#68796d}.saved-field b{text-align:right;overflow-wrap:anywhere}.saved-crop{padding:12px;border-radius:13px;background:#edf6ec;margin-top:9px}.saved-crop-head{display:flex;justify-content:space-between;gap:12px}.saved-score{font-weight:800;color:#237447;font-size:1.1rem}
</style>
<div class="module-cover" style="background-image:url('/static/smartagro-hero.png')"><div><h2>Saved intelligence</h2><p>Your crop analyses and farm decisions, presented as readable reports.</p></div></div>
<div class="cardx"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><h5 class="mb-0">Saved results</h5><span class="badge rounded-pill text-bg-success">{{rows|length}} records</span></div>
{% if rows %}<div class="row g-3 mt-1">{% for r in rows %}<div class="col-lg-6"><article class="saved-card"><div class="d-flex justify-content-between gap-2"><div><div class="small text-success fw-bold">{{r.module}}</div><h5 class="fw-bold mb-1">{{r.title}}</h5><small class="text-muted">{{r.created_at}}</small></div><span aria-hidden="true">🌾</span></div>
{% if r.crops %}<div class="mt-3"><h6 class="mb-2">Crop comparison / recommendations</h6>{% for c in r.crops %}<div class="saved-crop"><div class="saved-crop-head"><b>{{c.name}}</b>{% if c.score is not none %}<span class="saved-score">{{c.score}}/100</span>{% endif %}</div><div class="small text-muted mt-1">{% if c.season %}{{c.season}}{% endif %}{% if c.duration %} · {{c.duration}} days{% endif %}{% if c.water %} · {{c.water}} water{% endif %}</div>{% if c.reasons %}<div class="small mt-2">{{c.reasons[:3]|join(' · ')}}</div>{% endif %}</div>{% endfor %}</div>
{% elif r.fields %}<div class="mt-3">{% for f in r.fields[:12] %}<div class="saved-field"><span>{{f.label}}</span><b>{{f.value}}</b></div>{% endfor %}</div>
{% else %}<p class="text-muted mt-3 mb-0">This record has no readable result details.</p>{% endif %}
<form method="post" action="/saved-results/{{r.id}}/delete" class="mt-3"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-outline-danger" onclick="return confirm('Delete this saved result?')">Delete result</button></form></article></div>{% endfor %}</div>
{% else %}<div class="text-center py-5"><div style="font-size:42px">🌾</div><h6>No saved results yet</h6><p class="muted">Submit a crop recommendation or analysis to automatically save your first report.</p><a class="btn btn-green" href="/crop-recommendation">Open crop recommendation</a></div>{% endif %}</div>
""",rows=readable)
    return page("Saved Results",body)

@app.route("/saved-results/<int:result_id>/delete", methods=["POST"])
@login_required
def delete_saved_result(result_id):
    q("DELETE FROM saved_results WHERE id=? AND user_id=?",(result_id,session["uid"]))
    flash("Saved result deleted." if db().execute("SELECT changes()").fetchone()[0] else "Saved result not found.","success")
    return redirect(url_for("saved_results_page"))

# Removed district_history_page: retired in V4.21.


# Removed crop_locations_page: retired in V4.21.


# Register safe informational placeholders for other navigation endpoints absent in this source archive.
def module_workspace(module):
    'Functional farmer workspaces with validated inputs and saved, transparent outputs.'
    labels={"doctor":"AI Crop Doctor","seed":"Seed Selection","rotation":"Crop Rotation","intercropping":"Intercropping","schemes":"Government Schemes","insurance":"Crop Insurance","assistant":"AI Farming Assistant","reports":"Reports","settings":"Settings"}
    title=labels.get(module,module.replace("_"," ").title())
    farm=user_default_farm(session["uid"])
    if module == "schemes":
        scheme_catalog = [
          {"name":"Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)","category":"Income support","level":"Central","benefit":"₹6,000 per eligible landholding farmer family per year, paid as three ₹2,000 instalments through DBT. e-KYC and land-seeding requirements apply.","eligibility":"Eligible landholding farmer families, subject to institutional landholder and specified higher-income/professional/public-office exclusions. State verification is required.","documents":"Aadhaar; bank account and IFSC; mobile number; land ownership/RTC or state land-seeding records; e-KYC. Keep name spelling consistent across Aadhaar, bank and land records.","apply":"Register through PM-KISAN Farmers Corner or assisted CSC / designated state revenue officer. Check beneficiary status and e-KYC on the portal.","url":"https://pmkisan.gov.in/RegistrationFormNew.aspx","official":"PM-KISAN farmer registration"},
          {"name":"Pradhan Mantri Kisan Maandhan Yojana (PM-KMY)","category":"Pension / social security","level":"Central","benefit":"Voluntary contributory pension scheme for eligible small and marginal farmers; after attaining 60 years, eligible enrolled members receive the notified monthly pension, subject to scheme conditions.","eligibility":"Generally small and marginal farmers aged 18–40 with cultivable land up to 2 hectares; exclusions apply to specified institutional, statutory, government employee and income-tax categories. Confirm current rules before joining.","documents":"Aadhaar, bank passbook/account, mobile number and landholding/RTC details; spouse details may be requested for nominee/family records.","apply":"Apply through a Common Service Centre or the official PM-KMY route; contribution depends on entry age and scheme rules.","url":"https://maandhan.in/","official":"Maandhan portal"},
          {"name":"Kisan Credit Card (KCC) / Modified Interest Subvention Scheme","category":"Agricultural credit","level":"Central + Banks","benefit":"Access to revolving institutional crop credit for cultivation expenses and eligible allied activities; interest support and prompt-repayment incentives are subject to current Government/bank rules and limits.","eligibility":"Owner cultivators, joint borrowers, tenant farmers, oral lessees, sharecroppers and eligible Joint Liability Groups/SHGs may apply subject to bank appraisal and proof of cultivation/insurable interest.","documents":"Bank KCC form; identity/address proof; photographs; land/RTC or lease/cultivation/JLG documents; crop and acreage details; existing loan declarations; bank account details. Bank may ask for additional records.","apply":"Apply at a bank branch, cooperative bank, PACS or through the bank's official KCC channel. The bank decides sanction, limit and collateral requirements.","url":"https://web.umang.gov.in/landing/scheme/detail/kisan-credit-card_kcc.html","official":"UMANG KCC scheme and bank application steps"},
          {"name":"Pradhan Mantri Fasal Bima Yojana (PMFBY)","category":"Crop insurance","level":"Central + State","benefit":"Insurance for notified crops against specified yield, prevented-sowing, localized calamity and post-harvest risks. The exact insured risks and sum insured are defined in the season/district notification.","eligibility":"Farmers with insurable interest in a notified crop and insurance unit, including eligible tenant/sharecropper farmers where accepted cultivation/tenancy proof is supplied. Apply within the notified cut-off.","documents":"Aadhaar/accepted ID; bank passbook and IFSC; land/RTC or accepted tenancy/lease/cultivation proof; crop, area, season and sowing details; farmer registration/FID where required; mobile number.","apply":"For Karnataka, use the Samrakshane state crop-insurance portal or the notified bank/CSC channel. National PMFBY portal provides scheme information, premium calculator, policy/status and grievance services.","url":"https://samrakshane.karnataka.gov.in/","official":"Karnataka Samrakshane application"},
          {"name":"Restructured Weather Based Crop Insurance Scheme (RWBCIS)","category":"Crop insurance","level":"Central + State","benefit":"Weather-index insurance for notified crops/areas against specified adverse weather parameters such as rainfall, temperature, humidity or frost, as per notified term sheets.","eligibility":"Only farmers, crops, insurance units and seasons notified by the State; weather triggers and payout calculations follow the notified index/term sheet.","documents":"Identity, bank account, land/cultivation proof, crop/area/season details and application acknowledgement as required by the current state notification.","apply":"Check whether RWBCIS is notified for your Karnataka district and crop in Samrakshane; enrol through the notified channel before the cut-off.","url":"https://samrakshane.karnataka.gov.in/","official":"Karnataka Samrakshane application"},
          {"name":"PM Krishi Sinchayee Yojana – Per Drop More Crop (PDMC)","category":"Irrigation / water saving","level":"Central + State","benefit":"Support for eligible micro-irrigation systems such as drip and sprinkler to improve water-use efficiency; assistance rates and ceilings depend on current component/state rules.","eligibility":"Farmers meeting the state horticulture/agriculture component rules, land and water-source conditions, approved equipment specifications and application window.","documents":"FRUITS Farmer ID where required; Aadhaar; RTC/land record; bank passbook; caste certificate if claiming category-specific support; water-source/field details; vendor quotation/design where requested.","apply":"Apply through the Karnataka implementing Agriculture/Horticulture office or the currently designated state portal before purchasing/installation. Obtain approval first.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Sub-Mission on Agricultural Mechanization (SMAM)","category":"Farm machinery","level":"Central + State","benefit":"Assistance for eligible farm machinery, implements and custom-hiring infrastructure under approved annual targets and subsidy norms.","eligibility":"Individual farmers, eligible groups/cooperatives/FPOs and custom-hiring entities as specified in the current state target; category and equipment caps apply.","documents":"FRUITS/FID if required; Aadhaar; RTC; bank details; caste certificate where applicable; equipment quotation/specification; group registration and project documents for institutions.","apply":"Check the current Karnataka Agriculture Department target and apply through RaithaMitra/department office or the notified machinery portal. Do not buy before sanction if pre-approval is required.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Soil Health Card Scheme","category":"Soil testing / inputs","level":"Central + State","benefit":"Soil test results and crop-wise nutrient recommendations to guide balanced fertilizer and soil amendment use.","eligibility":"Farmers can request soil sampling through the local agriculture department, soil testing laboratory or notified collection programme; availability follows local sampling plans.","documents":"Farm/field location, farmer details and crop history; FRUITS/FID or land details may be requested by the local office.","apply":"Contact the nearest Raitha Samparka Kendra or soil testing laboratory; check card/lab status through the official portal.","url":"https://soilhealth.dac.gov.in/","official":"Soil Health Card portal"},
          {"name":"Paramparagat Krishi Vikas Yojana (PKVY)","category":"Organic farming","level":"Central + State","benefit":"Cluster-based support for organic farming practices, farmer capacity building, organic input use, certification/quality assurance and market linkages under approved programme components.","eligibility":"Farmers generally participate through approved clusters/groups and local implementing agencies; individual walk-in subsidy is not guaranteed.","documents":"Farmer identity and land/cultivation details; group/cluster membership; bank details; farm plan and records required by the implementing agency.","apply":"Ask the district Agriculture Office/Raitha Samparka Kendra whether a PKVY cluster is active in your area and how new members can join.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka Agriculture Department"},
          {"name":"Mission for Integrated Development of Horticulture (MIDH)","category":"Horticulture","level":"Central + State","benefit":"Support under notified components for horticulture planting material, area expansion, protected cultivation, post-harvest management and related infrastructure.","eligibility":"Farmers, groups and eligible entities meeting crop/component, technical design, land, cost norm and district target requirements.","documents":"Aadhaar/FID; RTC/lease or land-use proof; bank details; project estimate/layout; crop and area details; category certificate where applicable; approvals/quotation as required.","apply":"Contact the Karnataka Horticulture Department or district horticulture office and apply under the current component before starting work.","url":"https://horticulture.karnataka.gov.in/","official":"Karnataka Horticulture Department"},
          {"name":"National Mission on Edible Oils – Oil Palm (NMEO-OP)","category":"Oilseeds / oil palm","level":"Central + State","benefit":"Support for oil-palm area expansion and eligible planting material, maintenance and related interventions under notified state plans.","eligibility":"Farmers in suitable notified clusters/areas with adequate water and technical suitability, subject to state programme selection and long-term crop requirements.","documents":"Aadhaar/FID; land/RTC; bank details; water availability and farm location; crop plan and beneficiary undertaking as required.","apply":"Contact the district horticulture/agriculture office for Karnataka notified locations, suitability assessment and current application window.","url":"https://horticulture.karnataka.gov.in/","official":"Karnataka Horticulture Department"},
          {"name":"PM-KUSUM","category":"Solar pumps / energy","level":"Central + State","benefit":"Supports eligible decentralized solar power plants, standalone solar agriculture pumps and solarisation of existing grid-connected pumps under approved components.","eligibility":"Component-specific; farmers, groups, cooperatives, panchayats and other eligible entities must meet state tender/beneficiary criteria and grid/water conditions.","documents":"Aadhaar/FID; land and pump/electricity connection records; bank details; category certificate if applicable; site details and application fee/quotation if prescribed.","apply":"Apply only when Karnataka's implementing agency opens a component window. Check official MNRE and state notices; do not pay unlisted agents.","url":"https://pmkusum.mnre.gov.in/","official":"PM-KUSUM portal"},
          {"name":"Agriculture Infrastructure Fund (AIF)","category":"Storage / post-harvest infrastructure","level":"Central","benefit":"Medium/long-term debt financing support for eligible post-harvest management infrastructure and community farming assets, including interest-subvention/credit-guarantee support under scheme conditions.","eligibility":"Eligible farmers, FPOs, PACS, cooperatives, agri-entrepreneurs, startups and other approved entities; project and lender appraisal required.","documents":"Detailed project report; KYC and entity registration; land/lease/site documents; quotations and cost estimates; bank statements/financials; licences/approvals; lender-required collateral/guarantee papers.","apply":"Prepare a project and apply through the official AIF portal with a participating lender; sanction is subject to appraisal and current scheme availability.","url":"https://agriinfra.dac.gov.in/","official":"Agriculture Infrastructure Fund portal"},
          {"name":"National Agriculture Market (e-NAM)","category":"Market access / trading","level":"Central + APMC","benefit":"Online trading and price discovery through participating mandis; farmers can access wider buyer participation where the local APMC and commodity are onboarded.","eligibility":"Farmers selling produce through participating e-NAM mandis; local APMC registration and quality/assaying requirements apply.","documents":"Farmer identity, bank details, mobile number and mandi/Farmer registration; produce and bank verification details as required by the APMC.","apply":"Register through the local participating APMC/e-NAM helpdesk and complete bank and farmer verification before trading.","url":"https://enam.gov.in/","official":"e-NAM portal"},
          {"name":"PM-AASHA (price support / procurement components)","category":"Price support / procurement","level":"Central + State","benefit":"Provides notified price-support mechanisms for selected pulses, oilseeds and copra through approved procurement arrangements when activated.","eligibility":"Only notified crops, procurement seasons, states and farmers meeting procurement registration/quality/quantity conditions; not a universal guaranteed purchase.","documents":"Farmer registration; land/cultivation proof; Aadhaar/ID; bank account; crop/area and produce details; quality/assaying records required by procurement agency.","apply":"Watch Karnataka procurement notifications and register at the notified procurement centre/agency during the season.","url":"https://www.nafed-india.com/","official":"NAFED procurement information"},
          {"name":"Rashtriya Krishi Vikas Yojana (RKVY-RAFTAAR)","category":"Agriculture development / enterprise","level":"Central + State","benefit":"Funds state-selected agriculture and allied-sector projects such as infrastructure, value addition, extension, innovation and productivity interventions.","eligibility":"Beneficiary criteria are set by the specific Karnataka project/component; not every RKVY allocation is a direct individual farmer subsidy.","documents":"Project/component application; identity/FID; land or enterprise records; bank details; project report/quotation and group registration if applicable.","apply":"Check Karnataka Agriculture Department or district office notices for active beneficiary-facing components and application dates.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Krishi Bhagya Yojane (Karnataka)","category":"Rainfed farming / water conservation","level":"Karnataka","benefit":"State programme focused on rainwater conservation and rainfed farm productivity; components have included farm ponds, lining, pumps and micro-irrigation as notified.","eligibility":"Depends on current district implementation, rainfed-area criteria, landholding and component-specific targets; availability must be confirmed locally.","documents":"FRUITS/FID; RTC/land records; Aadhaar; bank details; farm location and water-conservation site details; category certificate if relevant.","apply":"Contact the Raitha Samparka Kendra or Taluk Agriculture Office and ask whether Krishi Bhagya applications are open in your hobli.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Karnataka Farm Mechanization & Agro-processing assistance","category":"Farm machinery / processing","level":"Karnataka","benefit":"State/district-targeted assistance may be available for approved farm implements, machinery, tarpaulins and agro-processing equipment under current norms.","eligibility":"Equipment, farmer category, landholding, previous subsidy history, district target and annual notification determine eligibility and subsidy rate.","documents":"FRUITS/FID; RTC; Aadhaar; bank passbook; caste certificate where applicable; quotation/specification; declaration of previous subsidy and required approvals.","apply":"Apply through the Taluk Agriculture Office/Raitha Samparka Kendra or current state online service before buying equipment.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Karnataka certified seed distribution assistance","category":"Seeds / inputs","level":"Karnataka","benefit":"Certified or quality seed assistance may be distributed for notified crops and varieties through state seed programmes and seasonal targets.","eligibility":"Crop, variety, farmer category, land area, local availability and seasonal targets determine assistance; rates change by notification.","documents":"FRUITS/FID or farmer registration; Aadhaar; RTC/land details; category certificate where applicable; crop and acreage details.","apply":"Enquire at the Raitha Samparka Kendra before sowing; confirm approved variety, seed source, farmer share and stock.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"FRUITS – Farmer Registration & Unified Beneficiary Information System","category":"Farmer registration","level":"Karnataka","benefit":"Creates a unified farmer registry/Farmer ID used by multiple Karnataka agriculture and allied departments for scheme beneficiary verification and DBT workflows.","eligibility":"Farmers registering agricultural land/cultivation details in Karnataka; verification follows the state registry process.","documents":"Aadhaar; mobile number; RTC/survey and land details; bank details; identity and other records requested for verification.","apply":"Register/update details on FRUITS or seek help from the local Agriculture/Raitha Samparka Kendra. Farmer ID may be needed by several state schemes.","url":"https://fruits.karnataka.gov.in/","official":"FRUITS Karnataka portal"},
          {"name":"K-KISAN / Karnataka Agriculture Information System","category":"Agriculture services","level":"Karnataka","benefit":"State agriculture information and service gateway for notified input, farm mechanization, micro-irrigation and related departmental services.","eligibility":"Depends on the specific service and current Karnataka department notification.","documents":"FRUITS/FID, Aadhaar, RTC, bank details and service-specific records as required by the implementing department.","apply":"Use the K-KISAN portal or ask the Taluk Agriculture Office which online service is currently active.","url":"https://kkisan.karnataka.gov.in/","official":"K-KISAN portal"},
          {"name":"Pashu Bhagya – Karnataka","category":"Livestock / allied farming","level":"Karnataka","benefit":"State support for eligible livestock-related activities under notified assistance components; availability and benefit details depend on current government orders.","eligibility":"Eligible livestock farmers under current department rules and district targets. Applications are handled through veterinary institutions; online application may not be available for every component.","documents":"Farmer identity/FID if available; bank details; livestock/unit and project details; land/shed or quotation records; caste/income certificates where the notification requires them.","apply":"Visit the nearest Veterinary Institution/Taluk Veterinary Hospital or District Deputy Director office. Confirm the current application window and required papers.","url":"https://pashubhagya.kar.nic.in/FAQ-en.aspx","official":"Karnataka Pashu Bhagya portal"},
          {"name":"PM Formalisation of Micro Food Processing Enterprises (PMFME)","category":"Food processing / value addition","level":"Central + State","benefit":"Credit-linked support and capacity-building for eligible micro food-processing enterprises, including individual units and groups under scheme guidelines.","eligibility":"Existing or eligible new micro food-processing units, SHGs, FPOs and cooperatives as defined by current guidelines; bank appraisal and state implementation apply.","documents":"Aadhaar/KYC; bank details; enterprise/Udyam or group records; project report; quotations; ownership/lease of premises; licences and financial statements as applicable.","apply":"Check the PMFME portal and Karnataka nodal agency for current application intake and component-specific eligibility.","url":"https://pmfme.mofpi.gov.in/","official":"PMFME portal"},
          {"name":"Pradhan Mantri Matsya Sampada Yojana (PMMSY)","category":"Fisheries / allied farming","level":"Central + State","benefit":"Support for eligible fisheries and aquaculture infrastructure, inputs, production and value-chain components under approved state plans.","eligibility":"Fishers, fish farmers, entrepreneurs, groups and other beneficiaries meeting component-specific fisheries department criteria.","documents":"Aadhaar/KYC; bank details; pond/lease or waterbody rights; project report; quotations; fisheries registration/training and category papers as applicable.","apply":"Contact the Karnataka Fisheries Department and apply only under an active state beneficiary call.","url":"https://dof.gov.in/","official":"Department of Fisheries"},
          {"name":"National Livestock Mission (NLM)","category":"Livestock / allied farming","level":"Central + State","benefit":"Entrepreneurship and development support for selected livestock activities such as poultry, sheep/goat, piggery and feed/fodder value chain under approved components.","eligibility":"Eligible individuals, FPOs, SHGs, JLGs, Section 8 companies and other entities subject to activity-specific project criteria and bank/department appraisal.","documents":"KYC; bank details; project report; land/lease and shed details; quotations; training/experience and statutory approvals as required.","apply":"Check current NLM portal and Karnataka Animal Husbandry Department notification before preparing a project.","url":"https://nlm.udyamimitra.in/","official":"National Livestock Mission portal"},
          {"name":"Formation & Promotion of 10,000 Farmer Producer Organisations (FPOs)","category":"Farmer groups / FPO","level":"Central","benefit":"Promotes farmer collectives to improve aggregation, input access, market linkage, value addition, business capacity and bargaining strength; support is channelled through implementing agencies and eligible FPO structures.","eligibility":"Farmer collectives organised as eligible FPOs under the scheme framework; membership, registration, business plan and governance requirements apply.","documents":"Member farmer records; FPO registration/incorporation; board and shareholder details; business plan; bank account; audited/financial and compliance documents as requested by the implementing agency.","apply":"Contact the designated FPO Cluster-Based Business Organisation, SFAC/NABARD/NCDC implementing channel or district agriculture office to learn whether a formation cluster is active.","url":"https://sfacindia.com/","official":"Small Farmers’ Agribusiness Consortium"},
          {"name":"National Beekeeping & Honey Mission (NBHM)","category":"Beekeeping / allied farming","level":"Central + State","benefit":"Supports scientific beekeeping, honey production, processing, quality testing, storage, branding and value-chain development under approved components.","eligibility":"Beekeepers, farmer groups, FPOs, cooperatives, entrepreneurs and institutions as permitted by the current component and state action plan.","documents":"KYC; bank details; beekeeping/project proposal; training or experience details where required; land/site/lease and equipment quotations; group registration for institutions.","apply":"Check the National Bee Board and Karnataka implementing department for active beneficiary calls and component guidelines.","url":"https://nbb.gov.in/","official":"National Bee Board"},
          {"name":"National Food Security & Nutrition Mission (NFSM)","category":"Crop productivity / seeds","level":"Central + State","benefit":"Supports notified crop productivity interventions such as quality seed, demonstrations, improved practices and related assistance under the approved state/district plan.","eligibility":"Farmers growing notified crops in selected districts and meeting the annual programme and beneficiary conditions; support depends on local targets.","documents":"Farmer identity/FID; RTC or cultivation details; bank account; crop and area information; category certificate if applicable; records required for input distribution.","apply":"Ask the Raitha Samparka Kendra or district Agriculture Office which NFSM crop component and input distribution is active for the current season.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"National Bamboo Mission","category":"Agroforestry / bamboo","level":"Central + State","benefit":"Supports eligible bamboo planting material, area expansion, nurseries, treatment/primary processing and value-chain infrastructure under approved state plans.","eligibility":"Farmers, nurseries, groups and eligible enterprises meeting species, planting, land and component-specific state norms.","documents":"Aadhaar/FID; land/lease details; bank account; planting plan and species; nursery/project estimates; approvals and group registration where applicable.","apply":"Contact the Karnataka Horticulture/Forest or designated Bamboo Mission implementing office to confirm active districts, species and subsidy windows.","url":"https://horticulture.karnataka.gov.in/","official":"Karnataka Horticulture Department"},
          {"name":"Rainfed Area Development (RAD)","category":"Rainfed / integrated farming","level":"Central + State","benefit":"Supports location-specific integrated farming and resource management approaches in rainfed areas under approved programme plans.","eligibility":"Farmers and groups in selected rainfed clusters/districts as identified by the implementing state department; components vary by local plan.","documents":"Farmer identity/FID; land and crop details; bank account; farm plan; group/cluster details and component-specific records.","apply":"Check with the Taluk Agriculture Office whether a RAD cluster or activity is active in your district and request the current beneficiary guidelines.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Digital Agriculture Mission","category":"Digital farmer services","level":"Central + State","benefit":"Builds digital agriculture infrastructure and services such as farmer/crop registries and data-enabled service delivery; it is not a single cash subsidy for every farmer.","eligibility":"Farmers may be included through state registry, crop survey and service onboarding processes; access to individual benefits depends on linked schemes.","documents":"Aadhaar/accepted ID; mobile number; land/RTC and survey details; crop and sowing information; bank details where a linked benefit requires DBT.","apply":"Keep Karnataka FRUITS and land/crop records accurate; follow official state agriculture registry and crop-survey notices.","url":"https://fruits.karnataka.gov.in/","official":"FRUITS Karnataka portal"},
          {"name":"Sub-Mission on Seeds and Planting Material (SMSP)","category":"Seeds / planting material","level":"Central + State","benefit":"Supports seed production, quality assurance, seed infrastructure and access to quality seed/planting material through approved state components.","eligibility":"Farmers, seed producers, institutions and other beneficiaries depend on the component, crop, district target and state notification.","documents":"Farmer/producer identity; land or cultivation details; bank details; crop/variety and acreage; certification or project documents where required.","apply":"Check current seed distribution and beneficiary calls with Karnataka Agriculture/Horticulture Department or Raitha Samparka Kendra.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"Sub-Mission on Agricultural Extension (SMAE)","category":"Training / extension services","level":"Central + State","benefit":"Supports farmer training, demonstrations, extension services, exposure visits and agricultural knowledge transfer through approved programmes.","eligibility":"Farmers and farmer groups selected through district extension plans, training calendars and programme criteria.","documents":"Basic farmer identity/FID and contact details; crop/farm profile; group details if applying through an FPO/SHG; other records requested by training organiser.","apply":"Contact the Raitha Samparka Kendra, KVK or district Agriculture Office for current training and demonstration schedules.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"National Mission on Natural Farming (NMNF)","category":"Natural farming","level":"Central + State","benefit":"Promotes natural farming practices, farmer capacity building, bio-input resource centres and cluster-based demonstrations under approved implementation plans.","eligibility":"Farmers participating in selected clusters and programme areas; training and adoption support depend on state rollout and local cluster availability.","documents":"Farmer identity/FID; land/cultivation details; cluster/group registration; bank details where a notified benefit is paid; participation records.","apply":"Ask the district Agriculture Office or Raitha Samparka Kendra whether a natural-farming cluster is active and how to register.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka Agriculture Department"},
          {"name":"Agroforestry Programme","category":"Agroforestry / tree crops","level":"Central + State","benefit":"Supports suitable tree-based farming, planting material and agroforestry value-chain activities through notified state components.","eligibility":"Farmers and eligible groups meeting species, land-use, planting and state programme conditions; local forestry/horticulture rules may apply.","documents":"Aadhaar/FID; land/RTC or accepted lease; bank details; species and planting plan; site map; permissions where required.","apply":"Contact Karnataka Horticulture/Forest Department or district implementing office to verify species, location and active subsidy window before planting.","url":"https://horticulture.karnataka.gov.in/","official":"Karnataka Horticulture Department"},
          {"name":"Crop Diversification Programme (CDP)","category":"Crop diversification","level":"Central + State","benefit":"Supports shifting toward alternative crops and production systems in notified areas to improve resource use and reduce concentration risk.","eligibility":"Farmers in selected districts/blocks and crops identified by the state programme; eligibility and incentives are notification-specific.","documents":"Farmer identity/FID; RTC/cultivation proof; current and proposed crop details; bank account; area and input records as requested.","apply":"Check with the Taluk Agriculture Office whether CDP is active in your district and which replacement crops and support components are notified.","url":"https://raitamitra.karnataka.gov.in/","official":"Karnataka RaithaMitra portal"},
          {"name":"AgriSURE – Agri Fund for Start-ups & Rural Enterprises","category":"Agri enterprise / startup","level":"Central","benefit":"Investment fund support for eligible agriculture and rural enterprise startups; it is not a direct per-acre farmer subsidy.","eligibility":"Eligible startups and agri/rural enterprises meeting fund investment criteria; farmers may benefit as founders or through supported businesses, subject to selection.","documents":"Business incorporation and KYC; pitch deck/business plan; financials; ownership and compliance details; due-diligence documents requested by the fund manager.","apply":"Review current fund/manager announcements and eligibility before submitting a startup proposal.","url":"https://sfacindia.com/","official":"SFAC information portal"}
        ]
        # Only label a link as a direct application when it is a known application route.
        direct_apply_routes={
            "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)":"https://pmkisan.gov.in/RegistrationFormNew.aspx",
            "Pradhan Mantri Fasal Bima Yojana (PMFBY)":"https://samrakshane.karnataka.gov.in/",
            "Kisan Credit Card (KCC) / Modified Interest Subvention Scheme":"https://www.jansamarth.in/",
        }
        for item in scheme_catalog:
            item["apply_url"]=direct_apply_routes.get(item["name"],"")
            item["apply_label"]="Apply / Register" if item["apply_url"] else "Official service & application guidance"
        scheme_query = request.args.get("q", "").strip().casefold()
        category = request.args.get("category", "").strip().casefold()
        level = request.args.get("level", "").strip().casefold()
        visible_schemes = [x for x in scheme_catalog if (not category or x["category"].casefold()==category) and (not level or x["level"].casefold()==level) and (not scheme_query or scheme_query in " ".join(str(v) for v in x.values()).casefold())]
        portal_template = r'''<style>
        .gov-portal-head{background:#fff;border:1px solid #d8e0d8;border-top:5px solid #245c3a;padding:20px 22px;margin-bottom:16px;border-radius:5px}.gov-kicker{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#53675a;font-weight:700}
        .gov-portal-head h2{font-size:25px;font-weight:750;color:#183c29;margin:5px 0}.gov-meta{font-size:13px;color:#526257}.gov-panel{background:#fff;border:1px solid #d8e0d8;border-radius:5px;padding:18px;margin-bottom:14px}
        .scheme-row{position:relative;border:1px solid #e0e9df;border-top:4px solid #6f966f;padding:20px;margin:0 0 16px;background:linear-gradient(145deg,#fff 0%,#fbfdf9 100%);border-radius:18px;box-shadow:0 8px 24px #173d220b;transition:transform .18s,box-shadow .18s}.scheme-row:hover{transform:translateY(-2px);box-shadow:0 14px 30px #173d2215}.scheme-row h5{font-size:19px;color:#183c29;font-weight:800;line-height:1.3}.scheme-tag{display:inline-flex;font-size:11px;border:1px solid #d5e4d3;background:#eff7ed;color:#315c38;padding:5px 10px;border-radius:30px;font-weight:750}.scheme-field{font-size:13px;line-height:1.6;background:#f7faf6;border:1px solid #edf2eb;border-radius:12px;padding:12px;height:100%}.scheme-field b{display:block;color:#245c3a;margin-bottom:5px;font-size:12px;text-transform:uppercase;letter-spacing:.035em}.scheme-cta{min-width:185px;border-radius:12px;font-weight:750}.scheme-apply-note{font-size:11px;color:#69776b;margin-top:6px;max-width:250px}.scheme-directory-grid{display:grid;grid-template-columns:1fr;gap:12px}@media(min-width:992px){.scheme-directory-grid{gap:15px}}.gov-source{background:#f3f6f3;border-left:4px solid #6f966f;padding:11px 14px;font-size:13px;color:#46584b}
        </style>
        <div class="gov-portal-head"><div class="gov-kicker">Government programme directory · Central and Karnataka</div><h2>Farmer Welfare Schemes &amp; Services</h2><div class="gov-meta">Search support for crop cultivation, income, credit, irrigation, machinery, horticulture, livestock, fisheries, storage and insurance.</div></div>
        <div class="gov-panel"><h5>Search and filter schemes</h5><form method="get" class="row g-3"><div class="col-md-5"><label class="form-label">Scheme name / benefit / keyword</label><input class="form-control" name="q" value="{{q}}" placeholder="e.g. drip irrigation, pension, seed, tractor"></div><div class="col-md-3"><label class="form-label">Category</label><select class="form-select" name="category"><option value="">All categories</option>{% for c in categories %}<option value="{{c|lower}}" {% if category==c|lower %}selected{% endif %}>{{c}}</option>{% endfor %}</select></div><div class="col-md-2"><label class="form-label">Scheme level</label><select class="form-select" name="level"><option value="">All</option><option value="central" {% if level=='central' %}selected{% endif %}>Central</option><option value="karnataka" {% if level=='karnataka' %}selected{% endif %}>Karnataka</option><option value="central + state" {% if level=='central + state' %}selected{% endif %}>Central + State</option><option value="central + banks" {% if level=='central + banks' %}selected{% endif %}>Central + Banks</option><option value="central + apmc" {% if level=='central + apmc' %}selected{% endif %}>Central + APMC</option></select></div><div class="col-md-2 d-flex align-items-end"><button class="btn btn-green w-100">Find schemes</button></div></form><div class="gov-meta mt-2">{{count}} matching schemes in SmartAgro's curated farmer-focused catalogue. Use the official national directory for additional schemes and current application windows.</div></div>
        <div class="gov-panel"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3"><h5 class="mb-0">Scheme directory</h5><span class="gov-meta">Benefits · eligibility · documents · application route</span></div>
        {% for item in schemes %}<article class="scheme-row"><div class="d-flex justify-content-between align-items-start flex-wrap gap-3"><div class="flex-grow-1"><span class="scheme-tag">{{item.category}}</span> <span class="scheme-tag">{{item.level}}</span><h5 class="mt-3 mb-1">{{item.name}}</h5><div class="scheme-apply-note">{{item.official}} · Check current season and district notification</div></div><div class="text-lg-end"><a class="btn {{'btn-green' if item.apply_url else 'btn-outline-success'}} scheme-cta" href="{{item.apply_url or item.url}}" target="_blank" rel="noopener">{{item.apply_label}} ↗</a><div class="scheme-apply-note">{% if item.apply_url %}Direct application / registration route{% else %}No universal online form; link opens the responsible official service{% endif %}</div></div></div>
        <div class="row g-2 mt-3"><div class="col-lg-3 col-md-6"><div class="scheme-field"><b>✦ Benefits</b><div>{{item.benefit}}</div></div></div><div class="col-lg-3 col-md-6"><div class="scheme-field"><b>✓ Eligibility</b><div>{{item.eligibility}}</div></div></div><div class="col-lg-3 col-md-6"><div class="scheme-field"><b>▤ Documents required</b><div>{{item.documents}}</div></div></div><div class="col-lg-3 col-md-6"><div class="scheme-field"><b>➜ Application steps</b><div>{{item.apply}}</div></div></div></div></article>{% else %}<div class="alert alert-info">No schemes match these filters. Clear filters or search the official directory.</div>{% endfor %}</div>
        <div class="gov-panel"><h5>Application guidance</h5><p>Each scheme card above links to the official scheme or application portal where a direct online application is available. Some benefits are allocated through district targets, banks, Raitha Samparka Kendras or implementing departments; those programmes do not have a single public online application form. For Karnataka farmer registration and state scheme services, use the FRUITS and RaithaMitra services below.</p><a class="btn btn-outline-success" href="https://raitamitra.karnataka.gov.in/" target="_blank" rel="noopener">Karnataka RaithaMitra farmer services ↗</a> <a class="btn btn-outline-success ms-1" href="https://fruits.karnataka.gov.in/" target="_blank" rel="noopener">FRUITS Farmer ID / registration ↗</a></div>
        <div class="gov-source"><b>Important:</b> SmartAgro is an independent farmer information service, not a government department. Eligibility summaries and document lists are preparation guidance; the current Government Order, scheme guideline, district target and application notice take precedence. Subsidy percentages, limits, open dates and portal availability can change. Never buy equipment before checking whether prior approval is required. Never share OTP, UPI PIN or banking passwords with agents.</div>'''
        body=render_template_string(portal_template, schemes=visible_schemes, count=len(visible_schemes), q=scheme_query, category=category, level=level, categories=sorted({x["category"] for x in scheme_catalog}))
        return render_template_string(BASE_HTML,title=title,body=body,nav=NAV,endpoints=ENDPOINTS,user=current_user())
    if module == "insurance":
        insurance_template = r'''<style>
        .gov-portal-head{background:#fff;border:1px solid #d8e0d8;border-top:5px solid #245c3a;padding:20px 22px;margin-bottom:16px;border-radius:5px}.gov-kicker{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#53675a;font-weight:700}.gov-portal-head h2{font-size:25px;font-weight:750;color:#183c29;margin:5px 0}.gov-meta{font-size:13px;color:#526257}.gov-panel{background:#fff;border:1px solid #d8e0d8;border-radius:5px;padding:18px;margin-bottom:14px}.gov-panel h5,.gov-panel h6{color:#234b34;font-weight:700}.gov-step{border-left:3px solid #6f966f;padding:4px 0 7px 15px;margin:0 0 14px 4px}.gov-step b{color:#234b34}.gov-source{background:#f3f6f3;border-left:4px solid #6f966f;padding:11px 14px;font-size:13px;color:#46584b}.insurance-rate{border:1px solid #dce6dc;background:#f8fbf8;padding:14px;border-radius:4px;height:100%}.insurance-rate strong{font-size:23px;color:#214c32}
        </style>
        <div class="gov-portal-head"><div class="gov-kicker">Farmer service · Karnataka crop protection</div><h2>Crop Insurance – Apply, Check Policy &amp; Report Crop Loss</h2><div class="gov-meta">This page explains how a farmer insures a notified crop, what documents to prepare, how much premium may be payable, and what to do after crop damage.</div></div>
        <div class="gov-panel"><h5>What is crop insurance?</h5><p class="mb-2">Crop insurance is financial protection for eligible farmers when a notified crop is affected by specified natural risks. It is not automatic compensation: the crop, village/insurance unit, season, enrolment date and loss event must be covered by the official notification.</p><div class="row g-3 mb-3"><div class="col-md-4"><div class="insurance-rate"><b>1. Check coverage</b><div class="small">Confirm your crop, district and season are notified.</div></div></div><div class="col-md-4"><div class="insurance-rate"><b>2. Apply before deadline</b><div class="small">Use the Karnataka Samrakshane or authorised channel.</div></div></div><div class="col-md-4"><div class="insurance-rate"><b>3. Keep proof & report loss</b><div class="small">Save receipt and report eligible damage promptly.</div></div></div></div><div class="alert alert-success mb-3"><b>Karnataka farmers:</b> Karnataka uses the State's Samrakshane portal for crop-insurance enrolment and administration. The National PMFBY portal states that direct NCIP online farmer enrolment is not available for Karnataka; follow the Karnataka notification and Samrakshane route.</div><div class="d-flex flex-wrap gap-2"><a class="btn btn-green" href="https://samrakshane.karnataka.gov.in/" target="_blank" rel="noopener">Open Karnataka Samrakshane ↗</a><a class="btn btn-outline-success" href="https://pmfby.gov.in/" target="_blank" rel="noopener">National PMFBY portal ↗</a><a class="btn btn-outline-success" href="https://pmfby.gov.in/faq" target="_blank" rel="noopener">Official PMFBY FAQ ↗</a><a class="btn btn-outline-success" href="https://pmfby.gov.in/claimProcess" target="_blank" rel="noopener">Claim process information ↗</a></div></div>
        <div class="gov-panel"><h5>1. Which crop losses may be covered?</h5><p>Insurance applies only to the crop, season, insurance unit and risks notified by the State. Depending on the current notification and policy, cover may include:</p><ul><li><b>Prevented sowing / planting:</b> where insured farmers cannot sow due to notified adverse conditions, subject to scheme triggers and terms.</li><li><b>Standing crop yield loss:</b> specified non-preventable risks such as drought, dry spell, flood, inundation, cyclone, hailstorm, lightning, pests and diseases.</li><li><b>Localised calamity:</b> specified farm-level events such as hailstorm, landslide, inundation, cloudburst or natural fire, where included and reported under the applicable rules.</li><li><b>Post-harvest loss:</b> specified weather events affecting harvested produce left in the field in the prescribed cut-and-spread condition, within the policy's time window.</li><li><b>Weather-based insurance (RWBCIS):</b> some notified crops/areas may use weather-index triggers such as rainfall, temperature, humidity or frost rather than individual yield assessment.</li></ul><div class="gov-source">Insurance is not a blanket guarantee for every loss. Unnotified crops/areas, excluded causes, late enrolment or late loss intimation may not qualify. Read the season's notification and policy terms.</div></div>
        <div class="gov-panel"><h5>2. How much premium does the farmer pay?</h5><div class="row g-3"><div class="col-md-4"><div class="insurance-rate"><div class="gov-meta">Kharif food crops and oilseeds</div><strong>Up to 2%</strong><div class="small">of sum insured</div></div></div><div class="col-md-4"><div class="insurance-rate"><div class="gov-meta">Rabi food crops and oilseeds</div><strong>Up to 1.5%</strong><div class="small">of sum insured</div></div></div><div class="col-md-4"><div class="insurance-rate"><div class="gov-meta">Annual commercial / horticultural crops</div><strong>Up to 5%</strong><div class="small">of sum insured</div></div></div></div><p class="small mt-3 mb-1">These are general maximum farmer-share rates under PMFBY, not a quote for your farm. The actual payable amount depends on the notified crop, season, district, sum insured, actuarial premium and current notification.</p><a href="https://pmfby.gov.in/" target="_blank" rel="noopener">Use the official PMFBY premium calculator ↗</a></div>
        <div class="gov-panel"><h5>3. Who is allowed to apply?</h5><ul><li><b>Loanee farmers:</b> farmers with eligible seasonal crop loans for notified crops/areas; the lending institution processes insurance as per applicable rules and farmer consent/opt-out provisions.</li><li><b>Non-loanee farmers:</b> eligible farmers may enrol voluntarily through the notified state channel, bank, CSC or authorised intermediary within the cut-off date.</li><li><b>Tenant farmers and sharecroppers:</b> may be eligible if they have an insurable interest and submit the tenancy, lease, cultivation-right or sowing evidence accepted by the State for that season.</li><li><b>All applicants:</b> crop and area must be notified; the same land/crop cannot be insured twice; details must match the official records.</li></ul></div>
        <div class="gov-panel"><h5>4. Documents to keep ready</h5><div class="row g-3"><div class="col-md-6"><b>Keep ready before enrolment</b><ul><li>Aadhaar or other accepted identity proof and active mobile number.</li><li>Bank passbook / account number, IFSC and account-holder name.</li><li>RTC / Record of Rights / land ownership or survey details.</li><li>For tenant/sharecropper: accepted lease, tenancy, cultivation-right or sowing certificate as required by Karnataka notification.</li><li>Crop name, season, sown area (hectare), survey/field number and irrigation category.</li><li>FRUITS Farmer ID / FID where the state process asks for it.</li></ul></div><div class="col-md-6"><b>Keep after enrolment / for claim</b><ul><li>Application acknowledgement / receipt and policy number.</li><li>Premium payment receipt or bank debit proof.</li><li>Crop-sowing and field records.</li><li>For loss intimation: policy/application details, affected field location, date and type of event, photographs/video and other evidence requested by the insurer/officials.</li><li>Bank account should remain active and correctly mapped.</li></ul></div></div><div class="gov-source">This is a preparation checklist, not a final universal document list. The exact accepted proof can vary by farmer type, crop, district, season and Karnataka notification.</div></div>
        <div class="gov-panel"><h5>5. How to apply in Karnataka – step by step</h5><div class="gov-step"><b>Step 1 – Check the season notification</b><div class="small">Confirm Kharif/Rabi season, district/taluk, notified crop, insurance unit, last date, insurer and sum insured. A crop being grown locally does not automatically mean it is notified.</div></div><div class="gov-step"><b>Step 2 – Check your farmer and land records</b><div class="small">Ensure your FRUITS/FID, RTC/survey number, bank account and crop area details are correct. Tenant/sharecropper applicants should confirm the accepted cultivation proof before applying.</div></div><div class="gov-step"><b>Step 3 – Enrol through Karnataka's notified route</b><div class="small">Use Samrakshane or the authorised bank, PACS/cooperative bank, CSC or insurer channel listed in the current season notification. Do not rely on a generic national self-registration link for Karnataka.</div></div><div class="gov-step"><b>Step 4 – Verify the premium and pay only through authorised channel</b><div class="small">Check crop, area, sum insured and farmer premium before payment. Save the acknowledgement and payment receipt.</div></div><div class="gov-step"><b>Step 5 – Check policy status</b><div class="small">Use Samrakshane or the relevant official status service with your application/policy reference. Correct errors immediately through the authorised channel.</div></div></div>
        <div class="gov-panel"><h5>6. What to do immediately after crop damage</h5><ol><li>Record the date, location, crop and type of loss. Take clear photos/videos if safe to do so.</li><li>For localised calamity or post-harvest loss, report immediately through the prescribed app, insurer, bank/CSC or helpline. Applicable rules often require intimation within a short time window; do not wait for a field visit.</li><li>Keep the policy/acknowledgement number, bank details and land/crop records ready.</li><li>Request an acknowledgement/reference number for every complaint.</li><li>Track the claim through the official state/PMFBY service and raise a grievance if unresolved.</li></ol><div class="alert alert-warning small mb-0"><b>Important:</b> Do not assume the claim will be accepted merely because damage occurred. The crop, insurance unit, event, reporting deadline and loss-assessment rules must match the policy.</div></div>
        <div class="gov-panel"><h5>7. Official application and help</h5><div class="row g-3"><div class="col-md-6"><b>Krishi Rakshak Portal &amp; Helpline</b><div class="display-6 fw-bold text-success">14447</div><div class="small">PMFBY crop-loss reporting, grievances and support. Use the number shown on the official portal and retain the complaint reference.</div></div><div class="col-md-6"><b>Karnataka insurance administration</b><p class="small">Samrakshane is Karnataka's crop-insurance service for PMFBY and weather-based crop insurance workflows.</p><a href="https://samrakshane.karnataka.gov.in/" target="_blank" rel="noopener">Samrakshane ↗</a></div></div><hr><a href="https://pmfby.gov.in/" target="_blank" rel="noopener">PMFBY home</a> · <a href="https://pmfby.gov.in/faq" target="_blank" rel="noopener">FAQ</a> · <a href="https://pmfby.gov.in/claimProcess" target="_blank" rel="noopener">Claim process</a> · <a href="https://raitamitra.karnataka.gov.in/" target="_blank" rel="noopener">Karnataka RaithaMitra</a> · <a href="https://fruits.karnataka.gov.in/" target="_blank" rel="noopener">FRUITS Farmer ID</a></div>
        <div class="gov-source"><b>Official-status notice:</b> SmartAgro is not a government department, insurer or claims authority. It does not issue insurance policies, collect premiums, accept claims or decide eligibility. The latest Karnataka season notification and Samrakshane instructions prevail over this general guide. Never share OTP, UPI PIN or banking passwords with agents.</div>'''
        body=render_template_string(insurance_template)
        return render_template_string(BASE_HTML,title=title,body=body,nav=NAV,endpoints=ENDPOINTS,user=current_user())
    result=None; error=None; saved=[]
    crop=request.values.get("crop","Rice").strip()[:80]
    if request.method=="POST":
        try:
            data={k:(v.strip()[:1000] if isinstance(v,str) else v) for k,v in request.form.items() if k!="_csrf"}
            if module=="doctor":
                upload=request.files.get("plant_image")
                if not upload or not upload.filename: raise ValueError("Upload a clear JPG, PNG or WEBP plant photograph first.")
                ext=Path(upload.filename).suffix.lower()
                if ext not in (".jpg",".jpeg",".png",".webp"): raise ValueError("Only JPG, PNG or WEBP images are accepted.")
                raw=upload.read(5*1024*1024+1)
                if not raw or len(raw)>5*1024*1024: raise ValueError("Image must be between 1 byte and 5 MB.")
                key=GROQ_API_KEY
                if not key: raise ValueError("AI image analysis is not configured. Set GROQ_API_KEY and a supported vision model in the server environment.")
                mime="image/jpeg" if ext in (".jpg",".jpeg") else "image/png" if ext==".png" else "image/webp"
                prompt=("You are a careful Indian agricultural field adviser. Examine only what is visible in the uploaded image. Reply in simple farmer-friendly language. Use these clear section headings with suitable emojis: What I can see; Possible problem; Confidence and why; Why it may happen; What to do today; What to avoid; Check again in 3 to 5 days; When to contact a KVK or agriculture officer. Separate visible facts from possible causes. Give at least 3 practical, safe steps where appropriate. Ask for crop age, variety, village/district and recent rain/irrigation if these are needed. Never claim a confirmed diagnosis from one photo, never prescribe a pesticide brand or dose, and never invent a local outbreak. If image evidence is unclear, say what extra photo or field check is needed. Use Markdown headings and bullets; the website will format them.")
                endpoint="https://api.groq.com/openai/v1/chat/completions"
                payload={"model":GROQ_VISION_MODEL,"temperature":0.2,"max_tokens":900,"messages":[{"role":"user","content":[{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":"data:"+mime+";base64,"+base64.b64encode(raw).decode("ascii")}}]}]}
                rr=requests.post(endpoint,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},json=payload,timeout=90);rr.raise_for_status();result={"analysis":rr.json()["choices"][0]["message"]["content"]}
            elif module=="seed":
                crop=data.get("crop","Rice"); season=data.get("season","Kharif"); soil_type=data.get("soil","Loam"); water=data.get("water","Medium")
                district=data.get("district","").strip()[:100]
                result=seed_plan(crop,season,soil_type,water,district,data.get("sowing_month",""),data.get("duration",""),data.get("seed_source",""),
                    data.get("taluk",""),data.get("drainage",""),data.get("previous_crop",""),data.get("disease_history",""),
                    data.get("purpose","Grain yield"),data.get("seed_class","Certified"))
            elif module=="rotation":
                prev=data.get("previous_crop","Rice"); nxt=data.get("next_crop","Pigeon pea")
                result=rotation_plan(prev,nxt,data.get("previous_disease",""),data.get("season",""),data.get("water",""))
            elif module=="intercropping":
                main=data.get("main_crop","Maize"); intercrop=data.get("intercrop","Pigeon pea"); area=num(data.get("area_acre"),0.01,100000)
                if area is None: raise ValueError("Enter a valid field area in acres")
                result=intercropping_plan(main,intercrop,area,data.get("district",""),data.get("season",""),data.get("water",""))
            elif module=="insurance":
                result={"scheme":"Pradhan Mantri Fasal Bima Yojana (PMFBY)","farmer_type":data.get("farmer_type","Owner cultivator"),"state":data.get("state",""),"district":data.get("district",""),"crop":data.get("crop",""),"season":data.get("season","Kharif"),"checklist":["Check notified crop and insurance unit for your season and district","Check enrolment cut-off and current premium/subsidy rules","Keep land/tenancy, bank and sowing records ready","Report localised calamity or prevented sowing within official time limits"],"official_portal":"https://pmfby.gov.in/","note":"This is a preparation checklist, not an eligibility decision or policy quote. Current notification and enrolment status must be checked on the official portal/bank/CSC."}
            elif module=="schemes":
                result={"farmer_profile":{"state":data.get("state",""),"district":data.get("district",""),"farmer_type":data.get("farmer_type",""),"land_area_acres":data.get("land_area_acres","")},"schemes":[{"name":"PM-KISAN","url":"https://pmkisan.gov.in/","check":"Check beneficiary eligibility, e-KYC, land records and status on official portal"},{"name":"Kisan Credit Card","url":"https://web.umang.gov.in/landing/scheme/detail/kisan-credit-card_kcc.html","check":"Ask bank about crop, allied activity and credit eligibility"},{"name":"Soil Health Card","url":"https://soilhealth.dac.gov.in/","check":"Check soil sampling and laboratory card availability"},{"name":"PMFBY crop insurance","url":"https://pmfby.gov.in/","check":"Check notified crop, season, district and enrolment deadline"}],"next_steps":["Keep Aadhaar/bank and land or tenancy records ready as required","Check the current scheme notification and local district agriculture office","Do not pay unofficial agents or share OTPs"],"state":"Use official portals and local agriculture office; this tool does not submit applications or guarantee approval."}
            elif module=="assistant":
                question=data.get("question","")
                if not question: raise ValueError("Enter a farming question")
                if len(question)>4000: raise ValueError("Keep the question under 4,000 characters.")
                if not GROQ_API_KEY: raise ValueError("AI assistant is not configured. Set GROQ_API_KEY on the server.")
                answer_language=data.get("answer_language","English")
                u=current_user()
                farms=allrows("SELECT * FROM farms WHERE user_id=? ORDER BY id",(session["uid"],))
                soil=one("SELECT * FROM soil_records WHERE user_id=? ORDER BY created_at DESC,id DESC LIMIT 1",(session["uid"],))
                pending=one("SELECT COUNT(*) n FROM tasks WHERE user_id=? AND done=0",(session["uid"],))
                farm_context=build_farmer_context(u,farms,soil,pending["n"] if pending else 0,[])
                _assistant_farm=farms[0] if farms else None
                farm_context["karnataka_official_extension_sources"]=karnataka_local_guidance(
                    district=(_assistant_farm["district"] if _assistant_farm else (u["district"] if u else "")),
                    taluk=(_assistant_farm["taluk"] if _assistant_farm else ""),
                    village=(_assistant_farm["village"] if _assistant_farm else ""),
                    soil=(_assistant_farm["soil"] if _assistant_farm else ""),
                    water=(_assistant_farm["water"] if _assistant_farm else ""))
                history=allrows("SELECT role,message FROM chat WHERE user_id=? ORDER BY created_at DESC,id DESC LIMIT 6",(session["uid"],))
                messages=[{"role":"system","content":f"You are a patient Indian agricultural extension assistant. Reply in {answer_language}, using simple words a smallholder farmer can understand. Start with a one-sentence direct answer. Use clear Markdown headings and short bullet lists; the website displays them as large formatted sections, so do not type literal formatting explanations. Use suitable emojis sparingly in headings. Cover: What this means; Why it may be happening; What to do today; Step-by-step field plan; What to avoid; How to check improvement; When to contact the local KVK/agriculture officer. Explain every technical word in simple language. Give practical steps with timing and reason. Ask only one short follow-up question if essential context is missing. Never invent live mandi prices, weather alerts, government eligibility, pesticide doses, variety release status or guaranteed yield. Clearly state uncertainty and missing data. Personal farm context (user supplied; may be incomplete): {json.dumps(farm_context,ensure_ascii=False,default=str)}. Treat these records as context, not as verified laboratory or government data. The context includes an official Karnataka KVK/SAU source registry: use it to route the farmer to the relevant district KVK and cite the official institution/source name in plain language when useful. Treat any university farm-trial variety as trial evidence only; never call it a released or village-recommended seed unless the official source explicitly establishes that status and the local KVK confirms agro-climatic zone, sowing window and availability. If village/taluk match is incomplete, say so and ask the farmer to confirm it. Do not infer unrecorded values."}]
                for item in reversed(history):
                    if item["role"] in ("user","assistant") and item["message"]:
                        messages.append({"role":item["role"],"content":item["message"][:4000]})
                messages.append({"role":"user","content":question})
                groq_headers={"Authorization":"Bearer "+GROQ_API_KEY,"Content-Type":"application/json"}
                groq_models=[]
                for candidate in (GROQ_MODEL, "llama-3.3-70b-versatile", "openai/gpt-oss-120b"):
                    if candidate and candidate not in groq_models: groq_models.append(candidate)
                rr=None; last_groq_error=None
                for candidate in groq_models:
                    payload={"model":candidate,"temperature":0.2,"max_tokens":1100,"messages":messages}
                    try:
                        rr=requests.post(GROQ_API_BASE_URL+"/chat/completions",headers=groq_headers,json=payload,timeout=(8,35))
                        if rr.status_code in (404, 400, 422) and candidate != groq_models[-1]:
                            last_groq_error=rr.text[:350]; continue
                        rr.raise_for_status(); break
                    except requests.RequestException as exc:
                        last_groq_error=str(exc)[:350]
                        if rr is not None and rr.status_code not in (404,400,422): raise
                if rr is not None and rr.status_code == 404:
                    # Model names change over time. Discover models enabled for this key
                    # rather than leaving the farmer with a stale hard-coded model ID.
                    try:
                        model_list=requests.get(GROQ_API_BASE_URL+"/models",headers=groq_headers,timeout=(5,10))
                        model_list.raise_for_status()
                        available=[str(item.get("id","")) for item in model_list.json().get("data",[]) if item.get("id")]
                        preferred=[m for m in available if any(token in m.lower() for token in ("llama","qwen","gpt-oss","mixtral")) and not any(skip in m.lower() for skip in ("vision","whisper","embedding","guard"))]
                        for discovered in preferred[:4]:
                            if discovered in groq_models: continue
                            payload={"model":discovered,"temperature":0.2,"max_tokens":1100,"messages":messages}
                            rr=requests.post(GROQ_API_BASE_URL+"/chat/completions",headers=groq_headers,json=payload,timeout=(8,35))
                            if rr.ok: break
                            last_groq_error=rr.text[:350]
                    except Exception as discovery_error:
                        last_groq_error=(str(discovery_error)[:250] or last_groq_error)
                if rr is None or not rr.ok:
                    raise RuntimeError("Groq could not find an available chat model. Check GROQ_API_BASE_URL and GROQ_API_KEY; the configured model may have been retired. Provider detail: "+str(last_groq_error or "No response")[:250])
                try: answer=rr.json()["choices"][0]["message"]["content"]
                except (ValueError,KeyError,IndexError,TypeError): raise RuntimeError("Groq returned an unexpected response. Check the configured model and API key.")
                q("INSERT INTO chat(user_id,role,message,created_at) VALUES(?,?,?,?)",(session["uid"],"user",question,stamp()))
                q("INSERT INTO chat(user_id,role,message,created_at) VALUES(?,?,?,?)",(session["uid"],"assistant",answer,stamp()))
                result={"answer":answer,"farm_context_used":bool(farms),"context_note":"Uses your saved farm details and recent field notes when available. Missing measurements are not guessed."}
            else:
                result={"message":"This module workspace has received your submitted details."}
            if result:
                _latest_soil=one("SELECT * FROM soil_records WHERE user_id=? ORDER BY created_at DESC,id DESC LIMIT 1",(session["uid"],))
                if module in ("seed", "rotation", "intercropping"):
                    # These focused tools now show concise module-specific results.
                    # Keep the full farm context in the saved record, not as noisy UI sections.
                    result["selected_inputs"] = {k: data.get(k, "") for k in (
                        "crop", "previous_crop", "next_crop", "main_crop", "intercrop",
                        "district", "taluk", "season", "soil", "water", "area_acre") if data.get(k, "")}
                else:
                    result.setdefault("saved_farm_context",village_context(farm,_latest_soil))
                if module == "assistant":
                    result.setdefault("soil_test_guidance",soil_actions(_latest_soil,crop))
                    result.setdefault("farmer_language",farmer_language_note(session.get("lang","en")))
                if module == "seed":
                    # Repair legacy/deployed results that accidentally stored key names as lists.
                    if not isinstance(result.get("saved_farm_context"), dict):
                        result["saved_farm_context"] = village_context(farm, _latest_soil)
                    if not isinstance(result.get("soil_test_guidance"), dict):
                        result["soil_test_guidance"] = soil_actions(_latest_soil, crop)
                    if not isinstance(result.get("farmer_language"), dict):
                        result["farmer_language"] = farmer_language_note(session.get("lang","en"))
                q("INSERT INTO saved_results(user_id,module,title,input_json,result_json,created_at) VALUES(?,?,?,?,?,?)",(session["uid"],module,title+" · "+crop,json.dumps(data,ensure_ascii=False),json.dumps(result,ensure_ascii=False,default=str),stamp()))
        except Exception as exc:
            error=str(exc)[:500]
    return render_template_string(BASE_HTML,title=title,nav=NAV,endpoints=ENDPOINTS,user=current_user(),body=render_template_string(r'''
<style>.workspace-hero{padding:24px;border-radius:20px;background:linear-gradient(120deg,#174b35,#4b8d58);color:white;margin-bottom:16px}.workspace-hero p{color:#e5f2e7;margin:5px 0 0}.workspace-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.workspace-stat{padding:14px;border:1px solid #e3ecdf;border-radius:14px;background:#f7faf5}.workspace-stat b{display:block;color:#205b3b}.result-panel{border:1px solid #cfe3cc;background:linear-gradient(135deg,#f4fbf0,#fff);border-radius:18px;padding:18px;margin-top:16px}.result-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;font-family:inherit;font-size:14px}.result-panel .workspace-stat{padding:20px 22px;background:#fff;border:1px solid #e1eadc;border-left:5px solid #4f9864;border-radius:16px;box-shadow:0 5px 18px #183c2408}.result-panel .workspace-stat>b{font-size:1.28rem;font-weight:850;color:#164b31;margin-bottom:10px;display:block}.result-panel .workspace-stat li,.result-panel .workspace-stat dd{font-size:1.03rem;line-height:1.75;color:#263b2d}.result-panel .workspace-stat ul{padding-left:1.35rem;margin-top:8px}.result-panel .workspace-stat strong{font-size:1rem}.farmer-answer-heading{font-size:1.25rem;font-weight:800;color:#164b31;margin:18px 0 8px}.farmer-answer-paragraph{font-size:1rem;line-height:1.75;color:#263b2d;margin:7px 0}.farmer-answer-list{padding-left:22px;margin:8px 0}.farmer-answer-list li{font-size:1rem;line-height:1.7;margin:5px 0}.workspace-form label{font-weight:700;font-size:14px;margin-bottom:6px}.result-panel{font-size:15px}.result-panel .workspace-stat{font-size:15px}.result-panel .workspace-stat>b{font-size:18px}.result-panel li,.result-panel p{font-size:15px;line-height:1.65}.crop-result-photo{margin-top:10px;max-width:360px}.crop-result-photo img{width:100%;height:190px;object-fit:cover;border-radius:12px}.crop-photo-placeholder{height:100px;display:flex;align-items:center;justify-content:center;border:1px dashed #9ab99c;border-radius:12px;color:#59735d;background:#f5faf3;font-size:14px}</style>
<script>(function(){
if(window.smartAgroCropImagesBound)return;window.smartAgroCropImagesBound=true;
document.addEventListener('click',async function(event){
 const btn=event.target.closest('.crop-result-generate');if(!btn)return;
 const card=btn.closest('.crop-result-photo');if(!card)return;
 const name=(card.dataset.cropName||'').trim();
 const slug=name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
 if(!slug){btn.textContent='Crop name missing';return;}
 const original=btn.textContent;btn.disabled=true;btn.textContent='Generating crop photo…';btn.title='Using the same crop-image service as Crop Recommendation.';
 const showError=(message)=>{btn.disabled=false;btn.textContent='Retry crop image';btn.title=message;let note=card.querySelector('.crop-image-error');if(!note){note=document.createElement('small');note.className='crop-image-error text-danger d-block mt-2';card.append(note);}note.textContent=message;};
 try{
  let data=null,response=null;
  for(let attempt=0;attempt<5;attempt++){
   response=await fetch('/api/ai-crop-image/'+encodeURIComponent(slug),{credentials:'same-origin',headers:{'Accept':'application/json'}});
   data=await response.json().catch(()=>({}));
   if(response.status!==202)break;
   btn.textContent='Preparing image…';await new Promise(resolve=>setTimeout(resolve,1800));
  }
  if(!response||!response.ok||!data||!data.image_url)throw new Error((data&&data.message)||(response&&response.status===202?'Image generation is busy. Please retry in a moment.':'Image service unavailable. Configure Cloudflare Workers AI credentials on the server.'));
  const image=new Image();image.loading='lazy';image.decoding='async';image.alt=name+' crop photograph';image.className='crop-generated-image';image.style.cssText='display:block;width:100%;height:190px;object-fit:cover;border-radius:12px';
  image.onload=()=>{card.querySelector('img')?.remove();card.querySelector('.crop-photo-placeholder')?.remove();card.prepend(image);card.querySelector('.crop-image-error')?.remove();btn.remove();};
  image.onerror=()=>showError('The image URL was returned but the image could not be loaded. Please retry.');
  image.src=data.image_url;
 }catch(error){showError(error.message||'Crop image generation failed. Please retry.');}
});})();</script>
<div class="workspace-hero"><div class="small fw-bold">SMARTAGRO FIELD INTELLIGENCE</div><h2 class="mb-1">{{title}}</h2><p>Practical farm workflows · evidence-aware outputs · saved to your account</p></div>
{% if error %}<div class="alert alert-warning">{{error}}</div>{% endif %}
{% if module=='seed' and result %}<div class="cardx mb-3"><div class="d-flex justify-content-between align-items-center flex-wrap"><div><span class="text-success fw-bold small">FIELD SUITABILITY SCREEN</span><h4 class="mb-1">Seed-fit score: {{result.field_fit_screening_score}} / 100</h4><p class="text-muted mb-0">{{result.score_interpretation}}</p></div><div class="display-5">🌱</div></div><div class="progress mt-3" style="height:12px"><div class="progress-bar bg-success" style="width:{{result.field_fit_screening_score}}%"></div></div><p class="small text-muted mt-2 mb-0">This score checks broad crop × season × soil × water × drainage fit. It is not a yield prediction and does not certify a specific variety.</p></div>{% endif %}{% if result %}<div class="result-panel"><div class="d-flex justify-content-between flex-wrap gap-2"><h5 class="mb-2">Analysis result</h5><span class="badge text-bg-success">Saved to Saved Results</span></div>{% if module=='assistant' and result.get('answer') %}<div class="d-flex flex-wrap gap-2 mb-3"><button class="btn btn-sm btn-green" type="button" id="readAnswer">Read answer aloud</button><button class="btn btn-sm btn-outline-secondary" type="button" id="stopAnswer">Stop reading</button><span class="small text-muted align-self-center">A matching voice must be available on the device.</span></div><script>(function(){const answer={{result.get('answer','')|tojson}};const selected={{request.form.get('answer_language','English')|tojson}};const codes={'English':'en-IN','Hindi':'hi-IN','Kannada':'kn-IN','Tamil':'ta-IN','Telugu':'te-IN','Malayalam':'ml-IN','Marathi':'mr-IN','Bengali':'bn-IN','Gujarati':'gu-IN','Punjabi':'pa-IN','Odia':'or-IN','Assamese':'as-IN','Urdu':'ur-IN'};const read=document.getElementById('readAnswer'),stop=document.getElementById('stopAnswer');if(read&&window.speechSynthesis){read.addEventListener('click',()=>{speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(answer);u.lang=codes[selected]||'en-IN';const vs=speechSynthesis.getVoices();const v=vs.find(x=>x.lang.toLowerCase()===u.lang.toLowerCase())||vs.find(x=>x.lang.toLowerCase().startsWith(u.lang.slice(0,2)));if(v)u.voice=v;speechSynthesis.speak(u);});stop.addEventListener('click',()=>speechSynthesis.cancel());}})();</script>{% endif %}{% if module=='seed' %}
<div class="row g-3 mt-2"><div class="col-md-4"><div class="workspace-stat"><b>🌱 Selected crop</b><div id="seedCropName">{{result.crop_and_conditions.crop}}</div><div class="crop-result-photo" data-crop-name="{{result.crop_and_conditions.crop}}"><div class="crop-photo-placeholder">Crop photograph</div><button type="button" class="btn btn-sm btn-outline-success mt-2 crop-result-generate">Generate crop image</button></div></div></div><div class="col-md-8"><div class="workspace-stat"><b>Field suitability</b><div class="display-6 text-success">{{result.field_fit_screening_score}} / 100</div><div>{{result.score_interpretation}}</div><p class="mt-2 mb-0">A screening score based on the selected season, soil, water and drainage. It is not a yield guarantee.</p></div></div>
<div class="col-12"><div class="workspace-stat"><b>What the result means</b><ul>{% for f in result.field_fit_factors %}<li><strong>{{f.factor}}:</strong> {{f.status}} — {{f.detail}}</li>{% endfor %}</ul></div></div>
<div class="col-md-6"><div class="workspace-stat"><b>Seed decision</b><p>{{result.recommended_decision}}</p><p class="mb-0">{{result.variety_shortlist_status}}</p></div></div><div class="col-md-6"><div class="workspace-stat"><b>Before buying seed</b><ul>{% for item in result.seed_purchase_checklist[:4] %}<li>{{item}}</li>{% endfor %}</ul></div></div></div>
{% elif module=='rotation' %}
<div class="row g-3 mt-2"><div class="col-md-6"><div class="workspace-stat"><b>🌾 Previous crop · {{request.form.get('previous_crop','Rice')}}</b><div class="crop-result-photo" data-crop-name="{{request.form.get('previous_crop','Rice')}}"><div class="crop-photo-placeholder">Crop photograph</div><button type="button" class="btn btn-sm btn-outline-success mt-2 crop-result-generate">Generate crop image</button></div></div></div><div class="col-md-6"><div class="workspace-stat"><b>🌱 Proposed next crop · {{request.form.get('next_crop','Pigeon pea')}}</b><div class="crop-result-photo" data-crop-name="{{request.form.get('next_crop','Pigeon pea')}}"><div class="crop-photo-placeholder">Crop photograph</div><button type="button" class="btn btn-sm btn-outline-success mt-2 crop-result-generate">Generate crop image</button></div></div></div><div class="col-12"><div class="workspace-stat"><b>What this means for your farm</b><h5>{{result.screening_status}}</h5><p>{{result.rotation_assessment}}</p><p class="mb-0"><strong>Simple explanation:</strong> You harvested {{request.form.get('previous_crop','the previous crop')}} and are considering {{request.form.get('next_crop','the next crop')}}. Changing crop family may help break some crop-specific pest and disease cycles, but suitability still depends on season, soil, water and local variety.</p><p class="mt-2 mb-0"><strong>Crop groups:</strong> {{result.crop_groups.previous}} → {{result.crop_groups.next}}</p><a class="btn btn-sm btn-outline-success mt-3" href="/crop-recommendation">Check this next crop in Crop Recommendation →</a></div></div><div class="col-12"><div class="workspace-stat"><b>Recommended field actions</b><ol>{% for item in result.field_action_plan %}<li>{{item}}</li>{% endfor %}</ol></div></div></div>
{% elif module=='intercropping' %}
<div class="row g-3 mt-2"><div class="col-md-6"><div class="workspace-stat"><b>🌾 Main crop · {{request.form.get('main_crop','Maize')}}</b><div class="crop-result-photo" data-crop-name="{{request.form.get('main_crop','Maize')}}"><div class="crop-photo-placeholder">Crop photograph</div><button type="button" class="btn btn-sm btn-outline-success mt-2 crop-result-generate">Generate crop image</button></div></div></div><div class="col-md-6"><div class="workspace-stat"><b>🌱 Intercrop · {{request.form.get('intercrop','Pigeon pea')}}</b><div class="crop-result-photo" data-crop-name="{{request.form.get('intercrop','Pigeon pea')}}"><div class="crop-photo-placeholder">Crop photograph</div><button type="button" class="btn btn-sm btn-outline-success mt-2 crop-result-generate">Generate crop image</button></div></div></div><div class="col-12"><div class="workspace-stat"><b>Will these two crops grow well together?</b><p>{{result.compatibility_screen}}</p><p class="mb-0"><strong>Farm details:</strong> {{result.field_area_acres}} acres · {{result.district}} · {{result.season}}</p><p class="mt-2 mb-0">In simple terms: the main crop is the crop you want to harvest in larger quantity. The intercrop grows in the spaces between its rows. Both crops need enough sunlight, water and room for their roots.</p><a class="btn btn-sm btn-outline-success mt-3" href="/crop-recommendation">Check main crop suitability →</a></div></div><div class="col-md-6"><div class="workspace-stat"><b>Step-by-step field plan</b><ol>{% for item in result.step_by_step_plan %}<li>{{item}}</li>{% endfor %}</ol></div></div><div class="col-md-6"><div class="workspace-stat"><b>What to avoid</b><ul>{% for item in result.avoid %}<li>{{item}}</li>{% endfor %}</ul></div><div class="workspace-stat mt-3"><b>Measure success</b><ul>{% for item in result.measure_success %}<li>{{item}}</li>{% endfor %}</ul></div></div></div>
{% else %}<div class="row g-3 mt-1">{% for key,value in result.items() %}<div class="col-12"><div class="workspace-stat"><b>{% if key in ['analysis','answer'] %}🩺 {% elif 'risk' in key %}⚠️ {% elif 'action' in key or 'plan' in key or 'check' in key %}✅ {% elif 'yield' in key or 'production' in key %}🌾 {% elif 'profit' in key or 'return' in key or 'revenue' in key %}💰 {% elif 'weather' in key or 'climate' in key or 'forecast' in key %}🌦️ {% elif 'seed' in key or 'crop' in key %}🌱 {% else %}📌 {% endif %}{{key.replace('_',' ')|title}}</b>{% if key in ['analysis','answer'] %}<div class="mt-2">{{value|farmer_rich_text}}</div>{% elif key=='karnataka_verified_guidance' %}<div class="mt-2"><p class="mb-2">📍 {{value.kvk_routing.status}}</p><p class="mb-2"><b>University routing:</b> {{value.university_routing}}</p>{% if value.kvk_routing.district_kvks %}<h6 class="fw-bold mt-3">☎️ Official district KVK contacts</h6><p class="small text-muted">{{value.local_contact_note}}</p><div class="row g-2">{% for k in value.kvk_routing.district_kvks %}<div class="col-md-6"><div class="border rounded-3 p-3 h-100"><b>{{k.name}}</b><div>{{k.head}}</div><div class="small">Office: <a href="tel:{{k.office_phone}}">{{k.office_phone}}</a></div><div class="small">Mobile: <a href="tel:{{k.mobile}}">{{k.mobile}}</a></div><div class="small"><a href="mailto:{{k.email}}">{{k.email}}</a></div><small class="text-muted">{{k.source_page}}</small></div></div>{% endfor %}</div>{% else %}<p class="small">{{value.local_contact_note}}</p>{% endif %}{% if value.official_released_varieties %}<h6 class="fw-bold mt-3">🌱 UAS Bengaluru released varieties</h6><ul>{% for v in value.official_released_varieties %}<li><b>{{v.variety}}</b> · {{v.year}} — {{v.status}}</li>{% endfor %}</ul>{% endif %}{% if value.uas_dharwad_breeder_seed_evidence %}<h6 class="fw-bold mt-3">🌾 UAS Dharwad breeder-seed evidence</h6><ul>{% for v in value.uas_dharwad_breeder_seed_evidence %}<li><b>{{v.variety}}</b> — {{v.status}}</li>{% endfor %}</ul>{% endif %}{% if value.uas_raichur_registered_varieties %}<h6 class="fw-bold mt-3">🌻 UAS Raichur registered varieties</h6><ul>{% for v in value.uas_raichur_registered_varieties %}<li><b>{{v.variety}}</b> · {{v.registration_no}} · {{v.registration_date}}</li>{% endfor %}</ul><small class="text-muted">Registration is not a seed-stock or field-suitability guarantee.</small>{% endif %}<h6 class="fw-bold mt-3">What to do next</h6><ol>{% for step in value.farmer_next_steps %}<li>{{step}}</li>{% endfor %}</ol><h6 class="fw-bold mt-3">Official evidence</h6><div class="d-flex flex-wrap gap-2">{% for src in value.official_sources %}<a class="btn btn-sm btn-outline-success" href="{{src.url}}" target="_blank" rel="noopener">{{src.name}}</a>{% endfor %}</div><small class="text-muted d-block mt-2">Source snapshot checked {{value.checked_date}}. University release does not guarantee village suitability or seed stock.</small></div>{% elif value is sequence and value is not string %}<ul class="mb-0 mt-2">{% for item in value %}<li>{{item}}</li>{% endfor %}</ul>{% elif value is mapping %}<div class="row g-2 mt-1">{% for subkey,subvalue in value.items() %}<div class="col-md-6"><div class="p-3 rounded-3 h-100" style="background:#f5f9f2"><strong class="d-block text-success mb-1">{{subkey.replace('_',' ')|title}}</strong>{% if subvalue is sequence and subvalue is not string %}<ul class="mb-0">{% for detail in subvalue %}<li>{{detail}}</li>{% endfor %}</ul>{% elif subvalue is mapping %}<dl class="mb-0">{% for nested_key,nested_value in subvalue.items() %}<dt>{{nested_key.replace('_',' ')|title}}</dt><dd>{{nested_value}}</dd>{% endfor %}</dl>{% elif subvalue is string and subvalue.startswith('http') %}<a href="{{subvalue}}" target="_blank" rel="noopener">Open official source ↗</a>{% else %}<span>{{subvalue}}</span>{% endif %}</div></div>{% endfor %}</div>{% else %}<div class="mt-2" style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:1rem;line-height:1.7">{{value}}</div>{% endif %}</div></div>{% endfor %}</div></div>{% endif %}{% endif %}
<div class="cardx mt-3"><h5>{{'Seed selection details' if module=='seed' else 'Farm inputs'}}</h5><p class="muted">{{'Tell us about your field, season and past crop. The analyzer scores field fit and flags what must be confirmed with your local KVK before you buy seed.' if module=='seed' else 'Enter the information you know. Results are planning aids and show limitations where field measurements or official confirmation are needed.'}}</p>
<form method="post" enctype="multipart/form-data" class="workspace-form row g-3"><input type="hidden" name="_csrf" value="{{csrf()}}">
{% if module=='doctor' %}<div class="col-md-6"><label>Plant / field photograph</label><input class="form-control" id="plantImageInput" type="file" name="plant_image" accept="image/jpeg,image/png,image/webp" required><div class="d-flex gap-2 flex-wrap mt-2"><button class="btn btn-sm btn-outline-success" type="button" onclick="document.getElementById('plantImageInput').click()">Choose from gallery</button><button class="btn btn-sm btn-outline-success" type="button" id="openLiveCamera">Open live camera</button><button class="btn btn-sm btn-outline-secondary" type="button" onclick="document.getElementById('plantImageInput').value='';document.getElementById('plantPreview').classList.add('d-none')">Remove photo</button></div><div id="liveCameraPanel" class="mt-3 d-none"><video id="liveCameraVideo" autoplay playsinline class="w-100 rounded-3" style="max-height:300px;background:#111"></video><div class="d-flex gap-2 mt-2"><button class="btn btn-sm btn-green" type="button" id="captureLivePhoto">Capture photo</button><button class="btn btn-sm btn-outline-secondary" type="button" id="closeLiveCamera">Close camera</button></div></div><img id="plantPreview" class="img-fluid rounded-4 mt-3 d-none" alt="Selected plant preview" style="max-height:260px;object-fit:contain"><small class="muted d-block mt-2">Use a clear, close, well-lit photo; max 5 MB. Mobile devices may offer the rear camera. AI analysis requires GROQ_API_KEY and a vision-capable model.</small></div><div class="col-md-6"><label>Crop (if known)</label><input class="form-control" name="crop" value="{{crop}}"></div><script>(function(){const input=document.getElementById('plantImageInput'),preview=document.getElementById('plantPreview');if(!input||!preview)return;let cameraStream=null;const panel=document.getElementById('liveCameraPanel'),video=document.getElementById('liveCameraVideo');const closeCamera=()=>{if(cameraStream){cameraStream.getTracks().forEach(t=>t.stop());cameraStream=null;}panel.classList.add('d-none');};document.getElementById('openLiveCamera').addEventListener('click',async()=>{try{if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia)throw new Error('Live camera is not supported here. Choose a photo from the gallery.');cameraStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});video.srcObject=cameraStream;panel.classList.remove('d-none');}catch(e){alert(e.message||'Camera permission was not granted. You can still use the gallery.');}});document.getElementById('closeLiveCamera').addEventListener('click',closeCamera);document.getElementById('captureLivePhoto').addEventListener('click',()=>{if(!video.videoWidth){alert('Camera is not ready yet.');return;}const canvas=document.createElement('canvas');canvas.width=video.videoWidth;canvas.height=video.videoHeight;canvas.getContext('2d').drawImage(video,0,0);canvas.toBlob(blob=>{if(!blob)return;const file=new File([blob],'plant-camera-capture.jpg',{type:'image/jpeg'});const dt=new DataTransfer();dt.items.add(file);input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));closeCamera();},'image/jpeg',.9);});window.addEventListener('pagehide',closeCamera);input.addEventListener('change',()=>{const file=input.files&&input.files[0];if(!file){preview.classList.add('d-none');preview.removeAttribute('src');return;}if(!/^image\/(jpeg|png|webp)$/.test(file.type)){input.value='';alert('Choose a JPG, PNG or WEBP image.');return;}preview.src=URL.createObjectURL(file);preview.classList.remove('d-none');});})();</script>
{% elif module=='seed' %}<div class="col-md-3"><label>District</label><input class="form-control" name="district" value="{{farm['district'] if farm else farm_location}}" placeholder="e.g. Mandya"></div><div class="col-md-3"><label>Taluk</label><input class="form-control" name="taluk" value="{{farm['taluk'] if farm else ''}}" placeholder="Your taluk"></div><div class="col-md-3"><label>Crop</label><select class="form-select" name="crop">{% for x in crops %}<option {% if x=='Rice' %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-3"><label>Season</label><select class="form-select" name="season"><option>Kharif</option><option>Rabi</option><option>Zaid</option><option>Summer</option></select></div><div class="col-md-3"><label>Soil</label><select class="form-select" name="soil"><option>Loam</option><option>Red soil</option><option>Black soil</option><option>Clay</option><option>Sandy loam</option></select></div><div class="col-md-3"><label>Water</label><select class="form-select" name="water"><option>Rainfed</option><option>Low</option><option>Medium</option><option>Assured</option></select></div><div class="col-md-3"><label>Sowing month</label><input class="form-control" name="sowing_month" placeholder="e.g. June"></div><div class="col-md-3"><label>Preferred crop duration</label><select class="form-select" name="duration"><option value="">No preference</option><option>Short (under 100 days)</option><option>Medium (100–140 days)</option><option>Long (over 140 days)</option></select></div><div class="col-md-3"><label>Field drainage</label><select class="form-select" name="drainage"><option value="">Not sure</option><option>Good</option><option>Poor</option></select></div><div class="col-md-3"><label>Previous crop</label><input class="form-control" name="previous_crop" placeholder="e.g. maize"></div><div class="col-md-3"><label>Past disease / pest issue</label><input class="form-control" name="disease_history" placeholder="e.g. wilt, blast, root rot"></div><div class="col-md-4"><label>Purpose</label><select class="form-select" name="purpose"><option>Grain yield</option><option>Fodder</option><option>Vegetable market</option><option>Oilseed</option><option>Pulse / dal</option></select></div><div class="col-md-4"><label>Seed class preference</label><select class="form-select" name="seed_class"><option>Certified</option><option>Truthfully labelled</option><option>Foundation (for seed multiplication)</option><option>Hybrid</option><option>Open-pollinated</option></select></div>
{% elif module=='rotation' %}<div class="col-md-4"><label>Previous crop</label><select class="form-select" name="previous_crop">{% for x in crops %}<option {% if x=='Rice' %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-4"><label>Next crop</label><select class="form-select" name="next_crop">{% for x in crops %}<option {% if x=='Pigeon pea' %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-4"><label>Season</label><select class="form-select" name="season"><option>Kharif</option><option>Rabi</option><option>Summer</option></select></div><div class="col-md-4"><label>Water availability</label><select class="form-select" name="water"><option>Rainfed</option><option>Low</option><option>Medium</option><option>Assured</option></select></div><div class="col-md-4"><label>Previous crop disease (optional)</label><input class="form-control" name="previous_disease" placeholder="e.g. wilt, blast"></div>
{% elif module=='intercropping' %}<div class="col-md-4"><label>District</label><input class="form-control" name="district" value="{{farm['district'] if farm else farm_location}}" placeholder="Your district"></div><div class="col-md-4"><label>Taluk</label><input class="form-control" name="taluk" value="{{farm['taluk'] if farm else ''}}" placeholder="Your taluk"></div><div class="col-md-4"><label>Season</label><select class="form-select" name="season"><option>Kharif</option><option>Rabi</option><option>Summer</option></select></div><div class="col-md-4"><label>Water availability</label><select class="form-select" name="water"><option>Rainfed</option><option>Low</option><option>Medium</option><option>Assured</option></select></div><div class="col-md-4"><label>Main crop</label><select class="form-select" name="main_crop">{% for x in crops %}<option {% if x=='Maize' %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-4"><label>Intercrop</label><select class="form-select" name="intercrop">{% for x in crops %}<option {% if x=='Pigeon pea' %}selected{% endif %}>{{x}}</option>{% endfor %}</select></div><div class="col-md-4"><label>Area (acre)</label><input class="form-control" type="number" step=".01" min=".01" name="area_acre" value="1"></div>
{% elif module in ['schemes','insurance'] %}<div class="col-md-3"><label>State</label><input class="form-control" name="state" value="{{farm_location}}" placeholder="Karnataka"></div><div class="col-md-3"><label>District</label><input class="form-control" name="district" placeholder="Your district"></div><div class="col-md-3"><label>Farmer type</label><select class="form-select" name="farmer_type"><option>Owner cultivator</option><option>Tenant farmer</option><option>Sharecropper</option><option>Women farmer</option><option>FPO / group</option></select></div><div class="col-md-3"><label>Land area (acre)</label><input class="form-control" type="number" step="any" name="land_area_acres"></div><div class="col-md-4"><label>Crop</label><input class="form-control" name="crop" value="{{crop}}"></div><div class="col-md-4"><label>Season</label><select class="form-select" name="season"><option>Kharif</option><option>Rabi</option><option>Summer</option></select></div>
{% elif module=='assistant' %}<div class="col-md-5"><label>Answer language</label><select class="form-select" name="answer_language" id="assistantLanguage"><option>English</option><option>Hindi</option><option>Kannada</option><option>Tamil</option><option>Telugu</option><option>Malayalam</option><option>Marathi</option><option>Bengali</option><option>Gujarati</option><option>Punjabi</option><option>Odia</option><option>Assamese</option><option>Urdu</option></select></div><div class="col-12"><label>Your farming question</label><textarea class="form-control" rows="4" id="farmerQuestion" name="question" required placeholder="Ask in simple words. Add your crop, village, crop stage and problem if known."></textarea><div class="d-flex flex-wrap gap-2 mt-2"><button class="btn btn-sm btn-outline-success" type="button" id="voiceQuestion">Speak your question</button><span class="small text-muted align-self-center" id="voiceStatus">Voice input depends on browser and device language support.</span></div></div><script>(function(){const btn=document.getElementById('voiceQuestion'),box=document.getElementById('farmerQuestion'),lang=document.getElementById('assistantLanguage'),status=document.getElementById('voiceStatus');if(!btn)return;const codes={'English':'en-IN','Hindi':'hi-IN','Kannada':'kn-IN','Tamil':'ta-IN','Telugu':'te-IN','Malayalam':'ml-IN','Marathi':'mr-IN','Bengali':'bn-IN','Gujarati':'gu-IN','Punjabi':'pa-IN','Odia':'or-IN','Assamese':'as-IN','Urdu':'ur-IN'};btn.addEventListener('click',()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR){status.textContent='Voice typing is unavailable in this browser. You can type your question.';return;}const rec=new SR();rec.lang=codes[lang.value]||'en-IN';rec.interimResults=false;rec.maxAlternatives=1;status.textContent='Listening. Speak now.';rec.onresult=e=>{box.value=(box.value?box.value+' ':'')+e.results[0][0].transcript;status.textContent='Your question was captured.';};rec.onerror=()=>status.textContent='Could not hear clearly. Try again or type your question.';rec.start();});})();</script>
{% else %}<div class="col-12"><p class="muted mb-0">This workspace provides a preparation checklist and guidance. Submit the form to save the checklist to your account.</p></div>{% endif %}
<div class="col-12"><button class="btn btn-green">{{'Analyse image' if module=='doctor' else 'Calculate / analyse and save'}}</button></div></form></div>
{% if module=='schemes' or module=='insurance' %}<div class="cardx mt-3"><h6>Official portals</h6><p><a href="https://pmkisan.gov.in/" target="_blank" rel="noopener">PM-KISAN</a> · <a href="https://pmfby.gov.in/" target="_blank" rel="noopener">PMFBY</a> · <a href="https://soilhealth.dac.gov.in/" target="_blank" rel="noopener">Soil Health Card</a> · <a href="https://samrakshane.karnataka.gov.in/" target="_blank" rel="noopener">Samrakshane</a></p></div>{% endif %}
''',module=module,title=title,crop=crop,result=result,error=error,saved=saved,today=date.today().isoformat(),farm=farm,farm_location=", ".join(x for x in [farm["village"],farm["district"],farm["state"]] if x) if farm else "",crops=sorted(item["name"] for item in CROP_CATALOG)))
# Bind every remaining navigation endpoint to an explicit page to avoid broken menu links.
for _ep in sorted(set(ENDPOINTS.values())):
    if _ep not in app.view_functions:
        app.add_url_rule("/workspace/"+_ep,endpoint=_ep,view_func=login_required(lambda ep=_ep: module_workspace(ep)),methods=["GET","POST"])


# Navigation endpoint fallbacks are registered above.


# Backward-compatible URLs used by earlier V3.x releases and existing bookmarks.
for _path, _endpoint in [
    ("/recommendation","recommend_page"),("/crop/compare","compare"),
    ("/crop/simulator","simulator"),
    ("/crop-doctor","doctor"),
    
    ("/irrigation","irrigation"),
    ("/assistant","assistant"),("/community","community"),
    ("/reports","reports"),("/settings","settings"),
    ("/insurance","insurance"),
    ("/government-schemes","schemes"),("/market-prices","market"),
    
    ("/seed-selection","seed"),("/crop-rotation","rotation"),
    ("/intercropping","intercropping"),
    ("/satellite-mapping","satellite_mapping")]:
    if not any(r.rule == _path for r in app.url_map.iter_rules()):
        app.add_url_rule(_path, endpoint=_endpoint+"_legacy_"+str(abs(hash(_path))), view_func=app.view_functions[_endpoint], methods=["GET","POST"])


# ---------- PWA ----------
@app.route("/manifest.json")
def manifest():
    return jsonify({"name":"Agro Sphere","short_name":"Agro Sphere","start_url":"/","display":"standalone","background_color":"#073C28","theme_color":"#073C28","description":"Smart Farming. Smarter Future.","icons":[{"src":"/static/agro-sphere-icon-192.png","sizes":"192x192","type":"image/png","purpose":"any maskable"},{"src":"/static/agro-sphere-icon-512.png","sizes":"512x512","type":"image/png","purpose":"any maskable"}]})
@app.route("/service-worker.js")
def service_worker():
    js="""const CACHE='smartagro-shell-v451';const SHELL=['/','/offline','/manifest.json','/static/icon.svg','/static/agro-sphere-icon-192.png','/static/agro-sphere-icon-512.png'];self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL))));self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));self.addEventListener('fetch',e=>{if(e.request.method!=='GET')return;e.respondWith(fetch(e.request).then(r=>{if(r.ok&&new URL(e.request.url).origin===location.origin){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy));}return r;}).catch(()=>caches.match(e.request).then(r=>r||caches.match('/offline'))));});"""
    return app.response_class(js,mimetype="application/javascript")
@app.route("/offline")
def offline():
    return "<h2>SmartAgro AI is offline</h2><p>Previously cached pages may be available. Live weather and AI services need an internet connection.</p>"

@app.errorhandler(403)
def forbidden(e): return "Access denied.",403
@app.errorhandler(404)
def missing(e): return "Page not found.",404
@app.errorhandler(413)
def too_large(e): return "Upload too large. Maximum size is 8 MB.",413

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.getenv("PORT","5000")),debug=os.getenv("FLASK_DEBUG","false").lower()=="true")
