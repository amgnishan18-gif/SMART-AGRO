"""
SmartAgro AI — Intelligent Crop Recommendation & Smart Farming Platform
Single-file Flask application. Run: python app.py

Core working modules: authentication, farms, soil records, rule-based crop
recommendations (clearly labelled), crop comparison, what-if simulator,
farm journal/tasks, irrigation estimate, fertilizer advisory, profit calculator,
pest/climate risk estimates, harvest planning, community posts, Groq assistant,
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
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from crop_catalog import CROP_CATALOG, crop_slug

BASE = Path(__file__).resolve().parent
APP_TAGLINE = "Smart Farming. Better Decisions. Sustainable Future."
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
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_REFRESH_EACH_REQUEST=True,
)
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("smartagro")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
MARKET_API_KEY = os.getenv("DATA_GOV_IN_API_KEY", os.getenv("MARKET_API_KEY", ""))
MARKET_RESOURCE_ID = os.getenv("MARKET_RESOURCE_ID", "9ef84268-d588-465a-a308-a864a43d0070").strip()
MARKET_API_BASE_URL = os.getenv("MARKET_API_BASE_URL", "https://api.data.gov.in/resource").rstrip('/')
ALLOWED_IMAGES = {"jpg", "jpeg", "png", "webp"}

# ---------- Translations ----------
T = {
"en": {
"Dashboard":"Dashboard","My Farms":"My Farms","Crop Recommendation":"Crop Recommendation",
"Crop Comparison":"Crop Comparison","What-If Simulator":"What-If Simulator",
"AI Crop Doctor":"AI Crop Doctor","Crop Health Journal":"Crop Health Journal",
"Weather Insights":"Weather Insights","Smart Irrigation":"Smart Irrigation",
"Fertilizer Advisor":"Fertilizer Advisor","Seed Selection":"Seed Selection",
"Crop Rotation":"Crop Rotation","Intercropping":"Intercropping","Pest Risk":"Pest Risk",
"Weed Detection":"Weed Detection","Yield Prediction":"Yield Prediction",
"Profit Calculator":"Profit Calculator","Market Prices":"Market Prices",
"Government Schemes":"Government Schemes","Storage Management":"Storage Management",
"Harvest Planner":"Harvest Planner","Farm Calendar":"Farm Calendar",
"Digital Twin":"Digital Twin","Climate Risk":"Climate Risk","Crop Insurance":"Crop Insurance",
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
"AI Crop Doctor":"AI ಬೆಳೆ ವೈದ್ಯ","Crop Health Journal":"ಬೆಳೆ ಆರೋಗ್ಯ ದಿನಚರಿ",
"Weather Insights":"ಹವಾಮಾನ ಮಾಹಿತಿ","Smart Irrigation":"ಸ್ಮಾರ್ಟ್ ನೀರಾವರಿ",
"Fertilizer Advisor":"ಗೊಬ್ಬರ ಸಲಹೆಗಾರ","Seed Selection":"ಬೀಜ ಆಯ್ಕೆ",
"Crop Rotation":"ಬೆಳೆ ಪರಿವರ್ತನೆ","Intercropping":"ಅಂತರ ಬೆಳೆ","Pest Risk":"ಕೀಟ ಅಪಾಯ",
"Weed Detection":"ಕಳೆ ಪತ್ತೆ","Yield Prediction":"ಇಳುವರಿ ಮುನ್ಸೂಚನೆ",
"Profit Calculator":"ಲಾಭ ಲೆಕ್ಕಾಚಾರ","Market Prices":"ಮಾರುಕಟ್ಟೆ ಬೆಲೆ",
"Government Schemes":"ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು","Storage Management":"ಸಂಗ್ರಹ ನಿರ್ವಹಣೆ",
"Harvest Planner":"ಕೊಯ್ಲು ಯೋಜನೆ","Farm Calendar":"ಕೃಷಿ ಕ್ಯಾಲೆಂಡರ್",
"Digital Twin":"ಡಿಜಿಟಲ್ ಫಾರ್ಮ್","Climate Risk":"ಹವಾಮಾನ ಅಪಾಯ","Crop Insurance":"ಬೆಳೆ ವಿಮೆ",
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
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,title TEXT,kind TEXT,due_date TEXT,done INTEGER DEFAULT 0,notes TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,crop TEXT,activity TEXT,notes TEXT,photo TEXT,activity_date TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,crop TEXT,kind TEXT,amount REAL,expense_date TEXT,notes TEXT);
    CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,content TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY,post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,comment TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER,crop TEXT,quantity REAL,unit TEXT,location TEXT,harvest_date TEXT,notes TEXT);
    CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,role TEXT,message TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS farm_plans(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER REFERENCES farms(id) ON DELETE CASCADE,plan_type TEXT NOT NULL,title TEXT NOT NULL,details TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS farm_plots(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,farm_id INTEGER REFERENCES farms(id) ON DELETE CASCADE,name TEXT NOT NULL,geojson TEXT NOT NULL,area_acres REAL,created_at TEXT);
    CREATE TABLE IF NOT EXISTS service_providers(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,name TEXT NOT NULL,service_type TEXT NOT NULL,phone TEXT NOT NULL,state TEXT,district TEXT,village TEXT,address TEXT,latitude REAL,longitude REAL,capacity TEXT,price TEXT,details TEXT,active INTEGER DEFAULT 1,created_at TEXT);
    CREATE TABLE IF NOT EXISTS service_bookings(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,provider_id INTEGER NOT NULL REFERENCES service_providers(id) ON DELETE CASCADE,service_date TEXT,quantity TEXT,location TEXT,notes TEXT,status TEXT DEFAULT 'Requested',created_at TEXT);
    CREATE TABLE IF NOT EXISTS groundwater_observations(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,latitude REAL NOT NULL,longitude REAL NOT NULL,depth_m REAL NOT NULL,observation_date TEXT,well_name TEXT,source TEXT,created_at TEXT);
    CREATE INDEX IF NOT EXISTS ix_farms_user ON farms(user_id);
    CREATE INDEX IF NOT EXISTS ix_tasks_user_date ON tasks(user_id,due_date);
    CREATE INDEX IF NOT EXISTS ix_journal_user_date ON journal(user_id,activity_date);
    """)
    db().commit()
with app.app_context(): init_db()


# ---------- Location and weather services ----------
def weather_for_location(lat=None, lon=None, city=None):
    """Fetch live conditions from Open-Meteo; no API key is required."""
    try:
        import requests
        if (lat is None or lon is None) and city:
            geo=requests.get("https://geocoding-api.open-meteo.com/v1/search",params={"name":city,"count":1,"language":"en","format":"json"},timeout=12)
            geo.raise_for_status(); places=geo.json().get("results") or []
            if not places: return None, "Location not found. Try a nearby village, town or district."
            lat=float(places[0]["latitude"]); lon=float(places[0]["longitude"]); place=places[0].get("name",city)
        elif lat is not None and lon is not None: place="Your current location"
        else: return None, "Allow location access or choose a saved farm."
        r=requests.get("https://api.open-meteo.com/v1/forecast",params={"latitude":lat,"longitude":lon,"current":"temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code","daily":"temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum","forecast_days":3,"timezone":"auto"},timeout=12); r.raise_for_status(); d=r.json(); cur=d.get("current",{})
        code=int(cur.get("weather_code",0)); desc={0:"clear sky",1:"mainly clear",2:"partly cloudy",3:"overcast",45:"fog",48:"depositing rime fog",51:"light drizzle",61:"slight rain",63:"moderate rain",65:"heavy rain",71:"slight snow",80:"rain showers",95:"thunderstorm"}.get(code,"changing conditions")
        return {"place":place,"temp":round(float(cur.get("temperature_2m",0)),1),"humidity":int(cur.get("relative_humidity_2m",0)),"rain":round(float(cur.get("precipitation",0)),1),"wind":round(float(cur.get("wind_speed_10m",0))/3.6,1),"description":desc,"lat":lat,"lon":lon,"days":d.get('daily',{}).get('time',[])[:3],"max_temps":d.get('daily',{}).get('temperature_2m_max',[])[:3],"min_temps":d.get('daily',{}).get('temperature_2m_min',[])[:3],"rain_probs":d.get('daily',{}).get('precipitation_probability_max',[])[:3]}, None
    except Exception:
        log.exception("Open-Meteo lookup failed"); return None, "Live weather could not be fetched. Check internet connectivity and try again."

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
def num(v,lo=None,hi=None):
    try:
        x=float(v)
        if lo is not None and x<lo: return None
        if hi is not None and x>hi: return None
        return x
    except (ValueError,TypeError): return None

# ---------- UI shell ----------
NAV=["Dashboard","My Farms","Satellite Land Mapping","Groundwater Intelligence","Crop Recommendation","Crop Comparison","What-If Simulator","AI Crop Doctor","Crop Health Journal","Weather Insights","Smart Irrigation","Fertilizer Advisor","Seed Selection","Crop Rotation","Intercropping","Pest Risk","Weed Detection","Yield Prediction","Profit Calculator","Market Prices","Government Schemes","Storage Management","Harvest Planner","Farm Calendar","Digital Twin","Climate Risk","Crop Insurance","AI Farming Assistant","Community Hub","Reports","Crop Photo Library","Nearby Services & Bookings","Provider Booking Management","Settings"]
ENDPOINTS={
"Dashboard":"dashboard","My Farms":"farms","Satellite Land Mapping":"satellite_mapping","Groundwater Intelligence":"groundwater","Crop Recommendation":"recommend_page","Crop Comparison":"compare","What-If Simulator":"simulator","AI Crop Doctor":"doctor","Crop Health Journal":"journal","Weather Insights":"weather","Smart Irrigation":"irrigation","Fertilizer Advisor":"fertilizer","Seed Selection":"seed","Crop Rotation":"rotation","Intercropping":"intercropping","Pest Risk":"pest","Weed Detection":"weeds","Yield Prediction":"yield_page","Profit Calculator":"profit","Market Prices":"market","Government Schemes":"schemes","Storage Management":"storage","Harvest Planner":"harvest","Farm Calendar":"calendar","Digital Twin":"digital_twin","Climate Risk":"climate","Crop Insurance":"insurance","AI Farming Assistant":"assistant","Community Hub":"community","Reports":"reports","Crop Photo Library":"crop_library","Nearby Services & Bookings":"services","Provider Booking Management":"provider_bookings","Settings":"settings"
}
BASE_HTML=r"""
<!doctype html><html lang="{{lang}}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#245C3A"><link rel="manifest" href="/manifest.json">
<title>{{title}} · SmartAgro AI</title><link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700;800&family=Nunito:wght@400;500;600;700;800&family=Poppins:wght@400;500;600;700;800&family=Roboto:wght@400;500;700;900&family=Noto+Sans+Kannada:wght@400;600;700&display=swap" rel="stylesheet">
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
.hero-panel:after{content:'';position:absolute;right:-3%;bottom:-38%;width:46%;height:145%;background:radial-gradient(ellipse at center,#9bd78a55,transparent 67%);transform:rotate(-18deg);pointer-events:none}.dashboard-hero-photo{height:190px;border-radius:22px;background:url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=1000&q=88') center/cover;box-shadow:0 18px 42px #061b1240;animation:floatLeaf 7s ease-in-out infinite;border:1px solid #ffffff55}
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

</style></head><body>
<aside class="sidebar"><div class="brand">🌱 SmartAgro AI<small>Smart Farming. Better Decisions.</small></div>
{% set nav_icons = {'Dashboard':'⌂','My Farms':'♧','Satellite Land Mapping':'▧','Groundwater Intelligence':'≋','Crop Recommendation':'❀','Crop Comparison':'⚖','What-If Simulator':'◈','AI Crop Doctor':'✚','Crop Health Journal':'▤','Weather Insights':'☼','Smart Irrigation':'♧','Fertilizer Advisor':'✿','Seed Selection':'❋','Crop Rotation':'⟳','Intercropping':'♣','Pest Risk':'⚑','Weed Detection':'⌁','Yield Prediction':'↗','Profit Calculator':'₹','Market Prices':'▥','Government Schemes':'☆','Storage Management':'▣','Harvest Planner':'⚒','Farm Calendar':'▦','Digital Twin':'◇','Climate Risk':'☁','Crop Insurance':'⬡','AI Farming Assistant':'✧','Community Hub':'♧','Reports':'▤','Nearby Services & Bookings':'⌖','Provider Booking Management':'▣','Settings':'⚙'} %}{% for n in nav %}<a class="navlink {% if title==n %}active{% endif %}" style="--nav-i:{{loop.index0}}" href="{{url_for(endpoints[n])}}"><span style="display:inline-block;width:24px;font-size:17px;color:#d7e99b">{{nav_icons.get(n,'✦')}}</span>{{tr(n)}}</a>{% endfor %}
<hr><a class="navlink" href="{{url_for('logout')}}">↪ {{tr('Logout')}}</a>
</aside><main class="main"><div class="top"><div class="d-flex align-items-center gap-2"><button class="sidebar-toggle" id="sidebarToggle" type="button" title="Collapse navigation">☰</button><div><div class="muted">SMART FARMING INTELLIGENCE</div><h3 class="fw-bold mb-0">{{tr(title)}}</h3></div></div><div class="d-flex gap-2 align-items-center"><a class="btn btn-sm btn-outline-success" href="/language/en">EN</a><a class="btn btn-sm btn-outline-success" href="/language/kn">ಕನ್ನಡ</a><button class="theme-switch" id="themeToggle" type="button" aria-label="Change colour theme">◐ Theme</button><select class="font-switch" id="fontChoice" aria-label="Font style"><option value="Manrope">Manrope</option><option value="Inter">Inter</option><option value="Nunito">Nunito</option><option value="Poppins">Poppins</option><option value="Roboto">Roboto</option></select>{% if user %}<a class="badge text-bg-light text-decoration-none p-2" href="{{url_for('profile')}}">👤 {{user['name']}}</a>{% else %}<span class="badge text-bg-light">Guest</span>{% endif %}</div></div>
{% with msgs=get_flashed_messages(with_categories=true) %}{% for cat,msg in msgs %}<div class="alert alert-{{cat}} alert-dismissible">{{msg}}<button class="btn-close" data-bs-dismiss="alert"></button></div>{% endfor %}{% endwith %}
{% set cover_images = {'Dashboard':'photo-1500382017468-9049fed747ef','My Farms':'photo-1500937386664-56d1dfef3854','Satellite Land Mapping':'photo-1470071459604-3b5ec3a7fe05','Groundwater Intelligence':'photo-1437482078695-73f5ca6c96e2','Crop Recommendation':'photo-1499529112087-3cb3b73d9e6','Crop Comparison':'photo-1500382017468-9049fed747ef','What-If Simulator':'photo-1464226184884-fa280b87c399','AI Crop Doctor':'photo-1518977676601-b53f82aba655','Crop Health Journal':'photo-1464226184884-fa280b87c399','Weather Insights':'photo-1501694200381-6d4cc6ecb9c7','Smart Irrigation':'photo-1466611653911-95081537e5b7','Fertilizer Advisor':'photo-1589923188900-85dae523342b','Seed Selection':'photo-1500382017468-9049fed747ef','Crop Rotation':'photo-1500382017468-9049fed747ef','Intercropping':'photo-1499529112087-3cb3b73d9e6','Pest Risk':'photo-1518977676601-b53f82aba655','Weed Detection':'photo-1470058869958-2a77ade41c02','Yield Prediction':'photo-1500382017468-9049fed747ef','Profit Calculator':'photo-1464226184884-fa280b87c399','Market Prices':'photo-1472396961693-142e6e269027','Government Schemes':'photo-1500382017468-9049fed747ef','Storage Management':'photo-1589923188900-85dae523342b','Harvest Planner':'photo-1500382017468-9049fed747ef','Farm Calendar':'photo-1499529112087-3cb3b73d9e6','Digital Twin':'photo-1470071459604-3b5ec3a7fe05','Climate Risk':'photo-1501694200381-6d4cc6ecb9c7','Crop Insurance':'photo-1500382017468-9049fed747ef','AI Farming Assistant':'photo-1464226184884-fa280b87c399','Community Hub':'photo-1500382017468-9049fed747ef','Reports':'photo-1464226184884-fa280b87c399','Nearby Services & Bookings':'photo-1500382017468-9049fed747ef','Provider Booking Management':'photo-1500382017468-9049fed747ef','Settings':'photo-1499529112087-3cb3b73d9e6'} %}{% if title != 'Dashboard' and title not in ['Login','Register'] %}<section class="module-cover" style="background-image:url('https://images.unsplash.com/{{cover_images.get(title,'photo-1500382017468-9049fed747ef')}}?auto=format&fit=crop&w=1600&q=85')"><div><div class="small text-uppercase fw-bold" style="letter-spacing:.13em;color:#d7f2dc">SMARTAGRO FIELD INTELLIGENCE</div><h2>{{tr(title)}}</h2><p>Practical insights for healthier crops and stronger farm decisions.</p></div></section>{% endif %}{{body|safe}}</main>{% if user %}<nav class="mobilebar">{% for n in ["Dashboard","My Farms","Crop Recommendation","AI Farming Assistant"] %}<a href="{{url_for(endpoints[n])}}">✦<br>{{tr(n)}}</a>{% endfor %}</nav>{% endif %}
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script><script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script><script>
(()=>{const themes=['theme-night','theme-sunrise',''];let ix=0;try{const saved=localStorage.getItem('smartagro-theme')||'';document.body.classList.toggle('theme-night',saved==='theme-night');document.body.classList.toggle('theme-sunrise',saved==='theme-sunrise');ix=Math.max(0,themes.indexOf(saved));}catch(e){}const b=document.getElementById('themeToggle');if(b)b.addEventListener('click',()=>{ix=(ix+1)%themes.length;document.body.classList.remove('theme-night','theme-sunrise');if(themes[ix])document.body.classList.add(themes[ix]);try{localStorage.setItem('smartagro-theme',themes[ix]);}catch(e){};});})();
const st=document.getElementById('sidebarToggle');if(st)st.onclick=()=>{document.body.classList.toggle('sidebar-collapsed');try{localStorage.setItem('smartagro-sidebar',document.body.classList.contains('sidebar-collapsed')?'1':'0')}catch(e){}};try{if(localStorage.getItem('smartagro-sidebar')==='1')document.body.classList.add('sidebar-collapsed');const fs=document.getElementById('fontChoice');const ff=localStorage.getItem('smartagro-font')||'Manrope';if(fs){fs.value=ff;document.documentElement.style.setProperty('--app-font', '"'+ff+'"');document.body.style.fontFamily='"'+ff+'",sans-serif';fs.onchange=()=>{document.documentElement.style.setProperty('--app-font', '"'+fs.value+'"');document.body.style.fontFamily='"'+fs.value+'",sans-serif';localStorage.setItem('smartagro-font',fs.value)}}}catch(e){};if('serviceWorker'in navigator){navigator.serviceWorker.register('/service-worker.js').catch(()=>{});}</script></body></html>
"""
def page(title,body):
    return render_template_string(BASE_HTML,title=title,body=render_template_string(body,**{}),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Public and authentication ----------
# ---------- Curated local crop photo library ----------
CROP_IMAGE_DIR = BASE / "static" / "crop-images"
CROP_IMAGE_EXTENSIONS = (".webp", ".jpg", ".jpeg", ".png")
_CROP_BY_SLUG = {item["slug"]: item for item in CROP_CATALOG}


def crop_image_file(slug):
    """Return an exact-slug local photo only; never substitute another crop."""
    item = _CROP_BY_SLUG.get(slug)
    if not item:
        return None
    for ext in CROP_IMAGE_EXTENSIONS:
        candidate = CROP_IMAGE_DIR / (slug + ext)
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate
    return None


@app.route("/api/crop-image/<slug>")
def crop_image_api(slug):
    # Slugs are matched against the fixed catalogue; arbitrary paths are rejected.
    item = _CROP_BY_SLUG.get(slug)
    if not item:
        return jsonify({"status": "unknown_crop", "slug": slug}), 404
    photo = crop_image_file(slug)
    if not photo:
        return jsonify({"status": "not_found", "slug": slug,
                        "crop": item["name"], "image_url": None}), 200
    return jsonify({"status": "found", "slug": slug, "crop": item["name"],
                    "image_url": url_for("static", filename="crop-images/" + photo.name)})


@app.route("/crop-library")
@login_required
def crop_library():
    entries = []
    for item in CROP_CATALOG:
        photo = crop_image_file(item["slug"])
        entries.append({"name": item["name"], "slug": item["slug"],
                        "image_url": url_for("static", filename="crop-images/" + photo.name) if photo else None,
                        "status": "verified_asset_present" if photo else "photo_needed"})
    ready = sum(x["image_url"] is not None for x in entries)
    body = '''<div class="cardx mb-3"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2"><div><h5 class="mb-1">Crop photo library</h5><p class="muted mb-0">Exact crop photographs only. No field landscapes, Wikimedia, Unsplash or random substitutions.</p></div><span class="badge text-bg-success">{{ready}} / {{total}} local photos</span></div><div class="progress mt-3" style="height:9px"><div class="progress-bar bg-success" style="width:{{(ready / total * 100) if total else 0}}%"></div></div></div><div class="row g-3">{% for crop in entries %}<div class="col-6 col-md-4 col-xl-3"><div class="cardx h-100 p-2">{% if crop.image_url %}<img src="{{crop.image_url}}" alt="{{crop.name}} crop photograph" loading="lazy" style="width:100%;height:130px;object-fit:contain;background:#f5f7f2;border-radius:10px">{% else %}<div class="d-flex align-items-center justify-content-center" style="height:130px;background:#f1f3ef;border-radius:10px;color:#758176">Photo pending</div>{% endif %}<div class="pt-2 fw-bold">{{crop.name}}</div><small class="muted">{{'Local photo installed' if crop.image_url else 'Verified crop photo needed'}}</small></div></div>{% endfor %}</div>'''
    return render_template_string(BASE_HTML, title="Crop Photo Library",
        body=render_template_string(body, entries=entries, ready=ready, total=len(entries)),
        nav=NAV, endpoints=ENDPOINTS, user=current_user())



@app.route("/")
def home():
    if session.get("uid"): return redirect(url_for("dashboard"))
    body="""<div class="row align-items-center g-4"><div class="col-lg-7"><div class="badge rounded-pill text-bg-success mb-3">AGRICULTURE INTELLIGENCE PLATFORM</div><h1 class="display-4 fw-bold">Smart Farming.<br><span style="color:#6FA66A">Better Decisions.</span></h1><p class="lead muted">Soil-aware crop recommendations, farm planning, weather insights and AI-powered agricultural assistance.</p><a class="btn btn-green btn-lg" href="/register">Create farmer account</a> <a class="btn btn-outline-success btn-lg" href="/login">Login</a></div><div class="col-lg-5"><div class="cardx"><div class="crop-photo mb-3" style="height:210px;background-image:url('https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=900&q=85')"><span>Intelligent farming</span></div><h4>SmartAgro AI</h4><p class="muted">A practical digital workspace for modern farming.</p><ul><li>Crop recommendations</li><li>Farm and soil records</li><li>Planning and financial tools</li><li>Kannada and English interface</li></ul></div></div></div>"""
    return render_template_string(BASE_HTML,title="Welcome",body=render_template_string(body),nav=[],endpoints={},user=None)
@app.route("/register",methods=["GET","POST"])
def register():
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
    if request.method=="POST":
        u=one("SELECT * FROM users WHERE email=?",(request.form.get("email","").strip().lower(),))
        if u and check_password_hash(u["password_hash"],request.form.get("password","")):
            session.clear(); session["uid"]=u["id"]; session["lang"]=u["language"] or "en"; session.permanent=True
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.","danger")
    body="""<div class="row justify-content-center"><div class="col-md-5"><div class="cardx"><h4>Farmer login</h4><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Email</label><input class="form-control mb-3" name="email" type="email" required><label>Password</label><input class="form-control mb-3" name="password" type="password" required><button class="btn btn-green w-100">Login</button></form><p class="mt-3 muted">New farmer? <a href="/register">Register here</a></p></div></div></div>"""
    return render_template_string(BASE_HTML,title="Login",body=render_template_string(body,csrf=csrf),nav=[],endpoints={},user=None)
@app.route("/logout")
def logout(): session.clear(); return redirect(url_for("home"))

# ---------- Dashboard and farms ----------
@app.route("/dashboard")
@login_required
def dashboard():
    uid=session["uid"]
    farms=one("SELECT COUNT(*) n FROM farms WHERE user_id=?",(uid,))["n"]
    area=one("SELECT COALESCE(SUM(area),0) n FROM farms WHERE user_id=?",(uid,))["n"]
    tasks=one("SELECT COUNT(*) n FROM tasks WHERE user_id=? AND done=0",(uid,))["n"]
    recs=one("SELECT COUNT(*) n FROM recommendations WHERE user_id=?",(uid,))["n"]
    recent=allrows("SELECT * FROM tasks WHERE user_id=? ORDER BY due_date LIMIT 5",(uid,))
    farm_chart = [farms, tasks, recs, one("SELECT COUNT(*) n FROM journal WHERE user_id=?",(uid,))["n"]]
    body="""<section class="hero-panel mb-4"><div class="row align-items-center g-3"><div class="col-lg-8"><div class="small text-uppercase fw-bold mb-2" style="letter-spacing:2px;color:#c7e7cd"><span class="pulse-dot me-2"></span> Your farm command centre</div><h1>Grow smarter.<br>Farm with confidence.</h1><p class="muted mb-4">Your fields, insights and farming plans — together in one intelligent workspace.</p><a class="btn btn-light fw-semibold me-2" href="/farms">+ Add your farm</a><a class="btn btn-outline-light" href="/recommendation">Explore crop insights</a></div><div class="col-lg-4"><div class="dashboard-hero-photo" role="img" aria-label="Green agricultural fields at sunrise"></div><div class="small text-center mt-2" style="color:#d9ecdc">SMARTAGRO INTELLIGENCE · FIELD TO MARKET</div></div></div></section>
<div class="row g-3 mb-4">{% for label,val,ico in [('Registered farms',farms,'🌾'),('Total land',area,'🗺️'),('Pending activities',tasks,'📅'),('Saved recommendations',recs,'✨')] %}<div class="col-6 col-xl-3"><div class="cardx stat-card"><div class="d-flex justify-content-between"><div class="muted">{{label}}</div><span style="font-size:22px">{{ico}}</span></div><div class="metric mt-2">{{'%.2f'|format(val) if label=='Total land' else val}}</div><div class="muted small">Your farm overview</div></div></div>{% endfor %}</div>
<div class="row g-3 mb-4"><div class="col-lg-8"><div class="cardx h-100"><div class="d-flex justify-content-between align-items-center mb-3"><div><h5 class="mb-1">Your farming toolkit</h5><div class="muted">Quick access to your most-used tools</div></div><span class="badge rounded-pill text-bg-success">Ready to explore</span></div><div class="row g-2"><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/recommendation"><span class="feature-icon">🌱</span><span><b>Crop recommendations</b><small class="muted d-block">Find suitable crops from farm inputs</small></span></a></div><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/weather"><span class="feature-icon">🌤️</span><span><b>Weather insights</b><small class="muted d-block">Check current local conditions</small></span></a></div><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/satellite-mapping"><span class="feature-icon">🛰️</span><span><b>Land mapping</b><small class="muted d-block">Map and measure your plots</small></span></a></div><div class="col-md-6"><a class="feature-tile text-decoration-none text-reset" href="/modules/digital-twin"><span class="feature-icon">🧬</span><span><b>Digital farm twin</b><small class="muted d-block">Explore farm input scenarios</small></span></a></div></div></div></div><div class="col-lg-4"><div class="cardx h-100"><h5>Upcoming activities</h5><p class="muted small">Stay on top of important farm work.</p>{% if recent %}<ul class="list-unstyled mb-3">{% for t in recent %}<li class="py-2 border-bottom"><b>{{t['title']}}</b><div class="muted small">{{t['due_date']}}</div></li>{% endfor %}</ul>{% else %}<div class="text-center py-4"><div style="font-size:36px">🗓️</div><p class="muted small">No upcoming tasks yet.</p></div>{% endif %}<a class="btn btn-outline-success w-100" href="/calendar">Open farm calendar</a></div></div></div>
<div class="dashboard-grid mb-4"><div class="cardx"><div class="d-flex justify-content-between align-items-center mb-3"><div><h5 class="mb-1">Farm activity overview</h5><div class="muted">Your saved farm records and task progress</div></div><span class="insight-chip"><span class="live-pulse"></span> Personal data</span></div><div class="chart-wrap"><canvas id="farmActivityChart" aria-label="Farm activity chart"></canvas></div></div><div class="cardx"><h5 class="mb-1">Your farm at a glance</h5><p class="muted">A quick view of land and activity indicators.</p><div class="row g-2 mt-2"><div class="col-6"><div class="p-3 rounded-3" style="background:var(--surface2)"><div class="muted">Registered farms</div><div class="metric">{{farms}}</div></div></div><div class="col-6"><div class="p-3 rounded-3" style="background:var(--surface2)"><div class="muted">Pending tasks</div><div class="metric">{{tasks}}</div></div></div><div class="col-12"><div class="d-flex justify-content-between small mb-1"><span>Land registered</span><b>{{'%.2f'|format(area)}} acres</b></div><div class="progress" style="height:9px"><div class="progress-bar bg-success" style="width:{{[area*5,100]|min}}%"></div></div><small class="muted">Visual indicator only; scale is capped for display.</small></div></div></div></div>
<div class="row g-3 mb-4"><div class="col-md-4"><div class="crop-photo" style="background-image:url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=900&q=85')"><span>Healthy fields</span></div></div><div class="col-md-4"><div class="crop-photo" style="background-image:url('https://images.unsplash.com/photo-1499529112087-3cb3b73 大香蕉?auto=format&fit=crop&w=900&q=85')"><span>Crop cultivation</span></div></div><div class="col-md-4"><div class="crop-photo" style="background-image:url('https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=900&q=85')"><span>Fresh harvest</span></div></div></div>
<div class="row g-3 mb-4"><div class="col-md-4"><a class="photo-feature text-decoration-none" style="background-image:url(https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=900&q=85)" href="/groundwater"><div><span class="small">WATER INTELLIGENCE</span><h5 class="mb-0 text-white">Groundwater explorer</h5></div></a></div><div class="col-md-4"><a class="photo-feature text-decoration-none" style="background-image:url(https://images.unsplash.com/photo-1501694200381-6d4cc6ecb9c7?auto=format&fit=crop&w=900&q=85)" href="/weather"><div><span class="small">LOCAL CONDITIONS</span><h5 class="mb-0 text-white">Weather centre</h5></div></a></div><div class="col-md-4"><a class="photo-feature text-decoration-none" style="background-image:url(https://images.unsplash.com/photo-1472396961693-142e6e269027?auto=format&fit=crop&w=900&q=85)" href="/market-prices"><div><span class="small">INDIAN MANDI</span><h5 class="mb-0 text-white">Market intelligence</h5></div></a></div></div><div class="d-flex align-items-center justify-content-between mb-3"><div><h5 class="mb-1">Explore SmartAgro</h5><div class="muted small">Tools for better farm decisions</div></div><a href="/reports" class="small text-success">View reports →</a></div><div class="row g-3"><div class="col-6 col-lg-3"><a class="feature-tile text-decoration-none text-reset h-100" href="/modules/climate-risk"><span class="feature-icon">🌦️</span><span><b>Climate risk</b><small class="muted d-block">Weather-based screening</small></span></a></div><div class="col-6 col-lg-3"><a class="feature-tile text-decoration-none text-reset h-100" href="/modules/weeds"><span class="feature-icon">🌿</span><span><b>Weed detection</b><small class="muted d-block">Image model screening</small></span></a></div><div class="col-6 col-lg-3"><a class="feature-tile text-decoration-none text-reset h-100" href="/modules/insurance"><span class="feature-icon">🛡️</span><span><b>Crop insurance</b><small class="muted d-block">Coverage and claim guidance</small></span></a></div><div class="col-6 col-lg-3"><a class="feature-tile text-decoration-none text-reset h-100" href="/market-prices"><span class="feature-icon">📈</span><span><b>Market prices</b><small class="muted d-block">Live mandi observations</small></span></a></div></div>"""
    dashboard_body=render_template_string(body,farms=farms,area=area,tasks=tasks,recs=recs,recent=recent)
    dashboard_body += """<script>document.addEventListener('DOMContentLoaded',()=>{const el=document.getElementById('farmActivityChart');if(el&&window.Chart){new Chart(el,{type:'bar',data:{labels:['Farms','Pending tasks','Recommendations','Journal entries'],datasets:[{label:'Your records',data:__FARM_CHART__,backgroundColor:['#2d8050','#e7ad45','#6e9fd1','#8aaf72'],borderRadius:9,maxBarThickness:42}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true,ticks:{precision:0}},x:{grid:{display:false}}}}});}});</script>""".replace('__FARM_CHART__', json.dumps(farm_chart))
    return render_template_string(BASE_HTML,title="Dashboard",body=dashboard_body,nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/farms",methods=["GET","POST"])
@login_required
def farms():
    if request.method=="POST":
        name=request.form.get("name","").strip(); area=num(request.form.get("area"),0,1e7)
        if not name or area is None: flash("Enter a farm name and valid land area.","danger")
        else:
            q("INSERT INTO farms(user_id,name,state,district,village,area,unit,soil,irrigation,water,previous_crops,current_crops,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (session["uid"],name,request.form.get("state",""),request.form.get("district",""),request.form.get("village",""),area,request.form.get("unit","acre"),request.form.get("soil",""),request.form.get("irrigation",""),request.form.get("water",""),request.form.get("previous",""),request.form.get("current",""),stamp()))
            flash("Farm saved.","success"); return redirect(url_for("farms"))
    rows=allrows("SELECT * FROM farms WHERE user_id=? ORDER BY id DESC",(session["uid"],))
    body="""<div class="row g-3"><div class="col-lg-5"><div class="cardx"><h5>Add a farm</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Farm name</label><input class="form-control mb-2" name="name" required><div class="row"><div class="col"><label>State</label><input class="form-control mb-2" name="state" value="Karnataka"></div><div class="col"><label>District</label><input class="form-control mb-2" name="district"></div></div><label>Village</label><input class="form-control mb-2" name="village"><label>Land area</label><input class="form-control mb-2" name="area" type="number" min="0.01" step="any" required><label>Unit</label><select class="form-select mb-2" name="unit">{% for x in ['acre','hectare','guntha','square meter'] %}<option>{{x}}</option>{% endfor %}</select><label>Soil type</label><select class="form-select mb-2" name="soil">{% for x in ['Alluvial','Black','Red','Laterite','Sandy','Clay','Loamy'] %}<option>{{x}}</option>{% endfor %}</select><label>Irrigation method</label><input class="form-control mb-2" name="irrigation" placeholder="Drip, sprinkler, canal..."><label>Water availability</label><select class="form-select mb-2" name="water"><option>Low</option><option>Moderate</option><option>High</option></select><label>Previous crops</label><input class="form-control mb-2" name="previous"><label>Current crops</label><input class="form-control mb-3" name="current"><button class="btn btn-green w-100">Save farm</button></form></div></div><div class="col-lg-7"><div class="cardx"><h5>Your farms</h5>{% if rows %}<div class="table-responsive"><table class="table"><tr><th>Farm</th><th>Area</th><th>Soil</th><th></th></tr>{% for f in rows %}<tr><td>{{f['name']}}<div class="muted">{{f['district'] or ''}}, {{f['state'] or ''}}</div></td><td>{{f['area']}} {{f['unit']}}</td><td>{{f['soil']}}</td><td><form method="post" action="/farms/{{f['id']}}/delete"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-sm btn-outline-danger" onclick="return confirm('Delete farm?')">Delete</button></form></td></tr>{% endfor %}</table></div>{% else %}<p class="muted">No farms registered yet.</p>{% endif %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="My Farms",body=render_template_string(body,rows=rows,csrf=csrf),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.post("/farms/<int:fid>/delete")
@login_required
def delete_farm(fid):
    if not owned_farm(fid): abort(404)
    q("DELETE FROM farms WHERE id=? AND user_id=?",(fid,session["uid"])); flash("Farm deleted.","success"); return redirect(url_for("farms"))

# ---------- Crop recommendation intelligence (V3.8) ----------
# Agronomic ranges below are broad screening references, not state-specific
# package-of-practices or fertilizer prescriptions. Local extension guidance
# and a current soil test take precedence.
CROP_GUIDE=[
("Rice",["Alluvial","Clay","Loamy"],["Kharif"],"High",120,24,32,1000),
("Maize",["Loamy","Alluvial","Red"],["Kharif","Rabi"],"Moderate",100,18,32,500),
("Ragi",["Red","Laterite","Loamy"],["Kharif"],"Low",110,18,32,400),
("Jowar",["Black","Red","Loamy"],["Kharif","Rabi"],"Low",100,20,34,350),
("Groundnut",["Sandy","Red","Loamy"],["Kharif","Rabi"],"Moderate",110,20,32,500),
("Cotton",["Black","Alluvial"],["Kharif"],"Moderate",160,21,34,600),
("Pigeon pea",["Black","Red","Loamy"],["Kharif"],"Low",150,20,34,600),
("Chickpea",["Black","Loamy"],["Rabi"],"Low",110,15,30,250),
("Millet",["Sandy","Red","Loamy"],["Kharif","Rabi"],"Low",90,20,36,250),
("Sugarcane",["Alluvial","Black","Loamy"],["Year-round"],"High",300,20,34,1200),
("Tomato",["Loamy","Red","Alluvial"],["Rabi","Kharif","Zaid"],"Moderate",100,18,32,450),
("Onion",["Loamy","Black","Alluvial"],["Rabi","Kharif"],"Moderate",120,15,30,350),
]
CROP_INTELLIGENCE = {
"Rice":{"ph":(5.5,7.0),"n":(200,300),"p":(40,80),"k":(40,100),"water_mm":(1200,2000),"irrigation":"Maintain shallow water during establishment where irrigated; use alternate wetting and drying only where locally recommended.","sowing":{"Kharif":"June–July","Rabi":"November–December","Zaid":"January–February"},"nutrients":"Use soil-test-based NPK; split nitrogen around establishment, tillering and panicle initiation. Avoid blanket fertilizer rates.","pests":"Stem borer, leaf folder, planthoppers and blast; scout regularly and use locally approved integrated pest management."},
"Maize":{"ph":(5.5,7.5),"n":(120,200),"p":(40,80),"k":(40,80),"water_mm":(500,800),"irrigation":"Critical moisture at knee-high, tasseling/silking and grain filling; avoid waterlogging.","sowing":{"Kharif":"June–July","Rabi":"October–November","Zaid":"January–February"},"nutrients":"Apply NPK according to soil test; split nitrogen between basal, knee-high and pre-tasseling stages.","pests":"Fall armyworm, stem borer and turcicum leaf blight; monitor whorls and follow local IPM advice."},
"Ragi":{"ph":(5.0,7.5),"n":(40,80),"p":(20,40),"k":(20,40),"water_mm":(350,600),"irrigation":"Mostly rainfed; provide protective irrigation at establishment and flowering during dry spells.","sowing":{"Kharif":"June–July","Rabi":"September–October in suitable regions","Zaid":"January–February with irrigation"},"nutrients":"Use soil-test-guided NPK; split nitrogen where recommended and consider organic matter improvement.","pests":"Shoot fly, finger millet blast and aphids; use clean seed and resistant varieties where available."},
"Jowar":{"ph":(5.5,8.0),"n":(40,100),"p":(20,40),"k":(20,40),"water_mm":(350,650),"irrigation":"Drought tolerant after establishment; protect crop at booting, flowering and grain filling if dry.","sowing":{"Kharif":"June–July","Rabi":"September–October","Zaid":"January–February where irrigated"},"nutrients":"Apply balanced NPK from soil-test results; avoid excess nitrogen in moisture-stressed fields.","pests":"Shoot fly, stem borer, midge and grain mould; timely sowing and field sanitation help."},
"Groundnut":{"ph":(6.0,7.0),"n":(20,40),"p":(40,60),"k":(30,60),"water_mm":(500,700),"irrigation":"Keep soil moist at pegging and pod development; avoid waterlogging near maturity.","sowing":{"Kharif":"June–July","Rabi":"October–November in irrigated zones","Zaid":"January–February in suitable areas"},"nutrients":"Use soil-test-based phosphorus, potassium and calcium; gypsum need depends on soil and local recommendations.","pests":"Leaf miner, tobacco caterpillar, white grub and tikka/leaf spot; rotate crops and scout early."},
"Cotton":{"ph":(5.8,8.0),"n":(80,150),"p":(40,80),"k":(40,80),"water_mm":(700,1200),"irrigation":"Avoid water stress at flowering and boll development; avoid excess irrigation and waterlogging.","sowing":{"Kharif":"May–July depending on region and onset of monsoon","Rabi":"Not generally a standard all-region window","Zaid":"Not generally recommended"},"nutrients":"Base NPK on soil test and regional cotton package; split nitrogen/potassium as locally advised.","pests":"Pink bollworm, whitefly, jassids and sucking pests; follow refuge, scouting and resistance-management guidance."},
"Pigeon pea":{"ph":(6.0,7.5),"n":(20,40),"p":(40,60),"k":(20,40),"water_mm":(500,800),"irrigation":"Generally rainfed; avoid standing water and provide protective irrigation at flowering/pod fill if possible.","sowing":{"Kharif":"June–July","Rabi":"Only in suitable southern/irrigated systems","Zaid":"Not generally recommended"},"nutrients":"Use soil-test-based phosphorus and potassium; starter nitrogen only as advised locally.","pests":"Pod borer, pod fly and wilt; use timely sowing, resistant varieties and integrated pest management."},
"Chickpea":{"ph":(6.0,8.0),"n":(20,40),"p":(40,60),"k":(20,40),"water_mm":(250,450),"irrigation":"Mostly residual-moisture crop; avoid excess irrigation, with critical-stage irrigation at branching/flowering or pod fill if needed.","sowing":{"Kharif":"Not generally suitable","Rabi":"October–November","Zaid":"Not generally suitable"},"nutrients":"Seed inoculation and soil-test-based phosphorus/sulphur may be useful; avoid excessive nitrogen.","pests":"Pod borer, wilt and Ascochyta blight; use clean seed, rotation and field scouting."},
"Millet":{"ph":(5.0,8.0),"n":(30,80),"p":(20,40),"k":(20,40),"water_mm":(250,500),"irrigation":"Low water demand; establish with timely rain and provide protective irrigation only during prolonged dry spells.","sowing":{"Kharif":"June–July","Rabi":"September–October in suitable zones","Zaid":"February–March with irrigation"},"nutrients":"Apply modest, soil-test-based nutrients; maintain organic matter and avoid excess nitrogen.","pests":"Shoot fly, downy mildew and grain mould; use locally recommended resistant cultivars."},
"Sugarcane":{"ph":(6.0,7.5),"n":(150,250),"p":(60,100),"k":(60,120),"water_mm":(1500,2500),"irrigation":"High and sustained water demand; schedule irrigation to soil and climate, and use mulching/drip where feasible.","sowing":{"Kharif":"June–July in some systems","Rabi":"October–November","Zaid":"February–March"},"nutrients":"High nutrient demand; base split N and K applications on soil tests and state sugarcane recommendations.","pests":"Early shoot borer, top borer, pyrilla and red rot; use healthy setts and clean planting material."},
"Tomato":{"ph":(5.5,7.5),"n":(80,150),"p":(40,80),"k":(40,100),"water_mm":(400,700),"irrigation":"Frequent, even moisture is important; avoid wet foliage and waterlogging; drip irrigation is useful.","sowing":{"Kharif":"June–July","Rabi":"September–October","Zaid":"January–February"},"nutrients":"Use soil-test-based NPK; potassium and calcium balance matter for fruit quality; avoid excess nitrogen.","pests":"Fruit borer, whitefly, leaf curl virus and early/late blight; use clean seedlings and IPM."},
"Onion":{"ph":(6.0,7.5),"n":(80,120),"p":(40,60),"k":(40,80),"water_mm":(350,550),"irrigation":"Light, timely irrigation during bulb development; stop irrigation before harvest as advised locally.","sowing":{"Kharif":"May–June in suitable zones","Rabi":"October–November","Zaid":"January–February in selected areas"},"nutrients":"Use soil-test-based NPK and sulphur; avoid late excess nitrogen that can delay maturity and reduce storage.","pests":"Thrips, purple blotch and basal rot; rotate crops and avoid prolonged leaf wetness."}
}

def _band_match(value, band):
    return value is not None and band[0] <= value <= band[1]

def recommend(data, limit=8):
    scored=[]
    for name,soils,seasons,water,duration,tmin,tmax,rain in CROP_GUIDE:
        profile=CROP_INTELLIGENCE[name]
        score=48; reasons=[]
        if data.get("soil") in soils: score+=12; reasons.append("soil texture/type matches")
        else: score-=6; reasons.append("soil type is less preferred; check drainage and amendments")
        if data.get("season") in seasons or "Year-round" in seasons:
            score+=14; reasons.append("sowing season matches")
        else:
            score-=16; reasons.append("season is outside the main reference window")
        if data.get("water") == water:
            score+=8; reasons.append("water availability matches")
        elif data.get("water") == "Low" and water == "High":
            score-=12; reasons.append("crop has high water demand")
        elif data.get("water") == "High" and water == "Low":
            score+=2; reasons.append("available water exceeds the crop's low requirement")
        else:
            score-=3
        ph=data.get("ph")
        if ph is not None:
            if _band_match(ph,profile["ph"]): score+=8; reasons.append("soil pH is within the broad preferred range")
            else: score-=7; reasons.append("soil pH may need local amendment advice")
        for nutrient in ("n","p","k"):
            val=data.get(nutrient)
            if val is not None:
                if _band_match(val,profile[nutrient]): score+=2
                else: reasons.append(f"{nutrient.upper()} is outside the broad reference band; confirm with soil lab")
        temp=data.get("temp")
        if temp is not None:
            if tmin <= temp <= tmax: score+=5; reasons.append("current temperature is within the broad crop range")
            else: score-=4
        humidity=data.get("humidity")
        if humidity is not None and humidity>85: score-=2; reasons.append("high humidity may increase disease pressure")
        rainv=data.get("expected_rainfall")
        if rainv is not None:
            # CROP_GUIDE's final field is a broad seasonal rainfall reference;
            # crop water demand remains a separate irrigation-planning measure.
            rain_low, rain_high = rain * .75, rain * 1.25
            if rain_low <= rainv <= rain_high:
                score+=8; reasons.append("expected seasonal rainfall is within the broad crop rainfall reference")
            elif rain * .5 <= rainv <= rain * 1.5:
                score+=4; reasons.append("expected seasonal rainfall is near the crop reference")
            else:
                score-=6; reasons.append("expected seasonal rainfall differs from the crop reference; irrigation/drainage planning is important")
        score=max(5,min(98,score))
        scored.append({"crop":name,"score":score,"soil":", ".join(soils),"water":water,"duration":duration,
            "reasons":reasons or ["general crop profile match"],"limitations":"Relative screening score only; not a probability, yield guarantee or fertilizer prescription.",
            "ph_range":profile["ph"],"water_mm":profile["water_mm"],"rainfall_reference":rain,"irrigation":profile["irrigation"],
            "sowing_window":profile["sowing"].get(data.get("season"),"Check district-specific sowing calendar"),
            "nutrients":profile["nutrients"],"pests":profile["pests"]})
    return sorted(scored,key=lambda x:(x["score"],x["crop"]),reverse=True)[:max(1,min(8,int(limit or 8)))]

def market_records_for_location(state="",district=""):
    """One state/district-scoped AGMARKNET resource request; no data is fabricated."""
    import requests
    if not MARKET_API_KEY:
        return [], "Live mandi prices are not connected. Configure DATA_GOV_IN_API_KEY and verify MARKET_RESOURCE_ID."
    try:
        params={"api-key":MARKET_API_KEY,"format":"json","limit":500}
        if state: params["filters[state]"]=state
        if district: params["filters[district]"]=district
        response=requests.get(f"{MARKET_API_BASE_URL}/{MARKET_RESOURCE_ID}",params=params,timeout=(8,20),
                              headers={"User-Agent":"SmartAgroAI/3.8 market-lookup"})
        response.raise_for_status()
        payload=response.json()
        if not isinstance(payload,dict): return [],"Mandi provider returned an unexpected response."
        rows=payload.get("records") or []
        return rows, (None if rows else "No mandi records returned for this state/district. Try clearing the district filter.")
    except Exception as exc:
        log.warning("Recommendation mandi lookup unavailable: %s",type(exc).__name__)
        return [],"Live mandi prices could not be fetched. Check API key, resource ID, provider access and network."

def market_summary_for_crop(rows,crop):
    aliases={
        "Rice":["Paddy","Paddy (Dhan)"],
        "Ragi":["Finger millet","Ragi (Finger Millet)"],
        "Jowar":["Sorghum"],
        "Groundnut":["Peanut"],
        "Pigeon pea":["Arhar","Tur","Red gram","Arhar (Tur)"],
        "Chickpea":["Gram","Bengal gram","Chana"],
        "Millet":["Pearl millet","Bajra","Finger millet","Ragi","Foxtail millet","Little millet"],
    }
    names={x.strip().lower() for x in [crop]+aliases.get(crop,[])}
    matched=[r for r in rows if str(r.get("commodity","")).strip().lower() in names]
    def price(row,key):
        try:
            val=float(str(row.get(key,"")).replace(",","").strip())
            return val if val>0 else None
        except (TypeError,ValueError): return None
    usable=[]
    for row in matched:
        lo,hi,modal=(price(row,"min_price"),price(row,"max_price"),price(row,"modal_price"))
        if modal is not None:
            usable.append({"market":row.get("market",""),"district":row.get("district",""),"state":row.get("state",""),
                           "arrival_date":row.get("arrival_date",""),"min_price":lo,"max_price":hi,"modal_price":modal})
    if not usable: return None
    return {"min_price":min((x["min_price"] for x in usable if x["min_price"] is not None),default=None),
            "max_price":max((x["max_price"] for x in usable if x["max_price"] is not None),default=None),
            "modal_price":round(sum(x["modal_price"] for x in usable)/len(usable),2),
            "markets":usable[:4],"record_count":len(usable),"unit":"₹/quintal"}

@app.route("/recommendation",methods=["GET","POST"])
@login_required
def recommend_page():
    result=None; inputs=None; wx=None; wxerr=None; market_error=None
    farms=allrows("SELECT * FROM farms WHERE user_id=?",(session["uid"],))
    if request.method=="POST":
        fid=request.form.get("farm_id") or None
        farm=owned_farm(fid) if fid else user_default_farm(session["uid"])
        lat=num(request.form.get("lat"),-90,90); lon=num(request.form.get("lon"),-180,180)
        if lat is not None and lon is not None:
            wx,wxerr=weather_for_location(lat,lon)
        if not wx:
            place=(request.form.get("weather_location") or "").strip()
            if not place and farm:
                place=", ".join(x for x in [farm["village"],farm["district"],farm["state"]] if x)
            if place: wx,wxerr=weather_for_location(city=place)
        soil=request.form.get("soil") or (farm["soil"] if farm else "Loamy") or "Loamy"
        water=request.form.get("water") or (farm["water"] if farm else "Moderate") or "Moderate"
        inputs={"farm_id":fid or (farm["id"] if farm else None),
            "n":num(request.form.get("n"),0,1000),"p":num(request.form.get("p"),0,1000),
            "k":num(request.form.get("k"),0,1000),"ph":num(request.form.get("ph"),0,14),
            "temp":(wx or {}).get("temp"),"humidity":(wx or {}).get("humidity"),
            "rainfall":(wx or {}).get("rain"),"expected_rainfall":num(request.form.get("expected_rainfall"),0,10000),
            "soil":soil,"season":request.form.get("season","Kharif"),
            "water":water,"weather_location":(wx or {}).get("place") or request.form.get("weather_location","")}
        result=recommend(inputs,8)
        state=(farm["state"] if farm and farm["state"] else current_user()["state"] if current_user() else "") or ""
        district=(farm["district"] if farm and farm["district"] else current_user()["district"] if current_user() else "") or ""
        mandi_rows,market_error=market_records_for_location(state,district)
        for crop in result: crop["market"]=market_summary_for_crop(mandi_rows,crop["crop"])
        q("INSERT INTO recommendations(user_id,farm_id,input_json,result_json,method,created_at) VALUES(?,?,?,?,?,?)",
          (session["uid"],inputs["farm_id"],json.dumps(inputs),json.dumps(result),"Crop intelligence rule-based screening V3.8",stamp()))
    body=r"""<style>
.rec-grid{display:grid;grid-template-columns:minmax(280px,390px) minmax(0,1fr);gap:18px;align-items:start}
.rec-result{border:1px solid #e5eee5;border-radius:16px;padding:17px;margin:12px 0;background:#fff}
.rec-score{font-weight:800;color:#174b35;font-size:20px;white-space:nowrap}
.rec-tag{display:inline-block;background:#edf6ef;border-radius:20px;padding:5px 9px;margin:3px 4px 3px 0;font-size:12px}
.rec-detail{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}
.rec-detail section{background:#f7faf7;border-radius:12px;padding:12px}
@media(max-width:1000px){.rec-grid{grid-template-columns:1fr}}
@media(max-width:600px){.rec-detail{grid-template-columns:1fr}}
</style>
<div class="hero-panel mb-3"><div class="small text-uppercase fw-bold mb-2">SMARTAGRO CROP INTELLIGENCE</div><h1>Find the right crop for your farm.</h1><p class="muted mb-0">Soil • water • season • weather • rainfall • growing guidance • mandi prices</p></div>
<div class="rec-grid"><div class="cardx">
<h5>Farm and soil inputs</h5><p class="muted">Enter soil-lab results where available. N, P and K are soil-test values, not values inferred from weather.</p>
<form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}">
<label class="form-label">Saved farm</label><select class="form-select mb-2" name="farm_id"><option value="">Use manual details / default farm</option>{% for f in farms %}<option value="{{f['id']}}" {% if inputs and inputs['farm_id']==f['id'] %}selected{% endif %}>{{f['name']}} — {{f['district'] or ''}} {{f['state'] or ''}}</option>{% endfor %}</select>
<div class="row g-2"><div class="col-6"><label class="form-label">Nitrogen N (kg/ha)</label><input class="form-control" type="number" step="any" min="0" max="1000" name="n" value="{{inputs.n if inputs and inputs.n is not none else ''}}" placeholder="Soil test"></div><div class="col-6"><label class="form-label">Phosphorus P (kg/ha)</label><input class="form-control" type="number" step="any" min="0" max="1000" name="p" value="{{inputs.p if inputs and inputs.p is not none else ''}}" placeholder="Soil test"></div><div class="col-6"><label class="form-label">Potassium K (kg/ha)</label><input class="form-control" type="number" step="any" min="0" max="1000" name="k" value="{{inputs.k if inputs and inputs.k is not none else ''}}" placeholder="Soil test"></div><div class="col-6"><label class="form-label">Soil pH</label><input class="form-control" type="number" step="0.1" min="0" max="14" name="ph" value="{{inputs.ph if inputs and inputs.ph is not none else ''}}" placeholder="e.g. 6.5"></div></div>
<label class="form-label mt-2">Soil type</label><select class="form-select mb-2" name="soil">{% for s in ['Alluvial','Black','Red','Laterite','Sandy','Clay','Loamy'] %}<option {% if inputs and inputs.soil==s %}selected{% elif not inputs and s=='Loamy' %}selected{% endif %}>{{s}}</option>{% endfor %}</select>
<label class="form-label">Season</label><select class="form-select mb-2" name="season">{% for s,label in [('Kharif','Kharif · monsoon'),('Rabi','Rabi · winter'),('Zaid','Zaid · summer'),('Year-round','Year-round / perennial')] %}<option value="{{s}}" {% if inputs and inputs.season==s %}selected{% elif not inputs and s=='Kharif' %}selected{% endif %}>{{label}}</option>{% endfor %}</select>
<label class="form-label">Water availability</label><select class="form-select mb-2" name="water">{% for w in ['Low','Moderate','High'] %}<option {% if inputs and inputs.water==w %}selected{% elif not inputs and w=='Moderate' %}selected{% endif %}>{{w}}</option>{% endfor %}</select>
<label class="form-label">Expected seasonal rainfall (mm)</label><input class="form-control mb-1" name="expected_rainfall" type="number" min="0" max="10000" step="any" value="{{inputs.expected_rainfall if inputs and inputs.expected_rainfall is not none else ''}}" placeholder="Enter forecast / local seasonal estimate">
<small class="muted">Use a seasonal forecast or local estimate for the selected crop season. Current-day rain is shown separately and is not treated as seasonal rainfall.</small>
<label class="form-label mt-2">Weather location (optional)</label><input class="form-control mb-2" name="weather_location" value="{{inputs.weather_location if inputs else ''}}" placeholder="Village, district, state">
<input type="hidden" name="lat" id="rec-lat"><input type="hidden" name="lon" id="rec-lon">
<button type="button" class="btn btn-outline-success w-100 mb-2" onclick="if(navigator.geolocation){navigator.geolocation.getCurrentPosition(p=>{document.getElementById('rec-lat').value=p.coords.latitude;document.getElementById('rec-lon').value=p.coords.longitude;alert('Location captured. Submit to fetch weather.');},()=>alert('Location permission unavailable. Saved farm address or typed location will be used.'));}else{alert('Geolocation is not supported by this browser.');}">Use my current location for weather</button>
<button class="btn btn-green w-100">Recommend up to 8 crops</button></form>
<div class="small muted mt-3">Recommendation scores are transparent screening indicators, not success probabilities, yield predictions or guarantees. Soil nutrient reference bands are approximate screening ranges; follow your soil laboratory and local agriculture department.</div></div>
<div class="cardx"><div class="d-flex justify-content-between flex-wrap align-items-center gap-2"><div><h5 class="mb-1">Ranked crop recommendations</h5><div class="muted">Crop names only — no crop photographs.</div></div>{% if result %}<span class="badge text-bg-success">{{result|length}} crops ranked</span>{% endif %}</div>
{% if result %}
<div class="alert alert-light border mt-3 mb-3"><b>Farm conditions:</b> {{inputs.soil}} soil · {{inputs.season}} · {{inputs.water}} water availability
{% if inputs.ph is not none %} · pH {{inputs.ph}}{% endif %}
{% if inputs.expected_rainfall is not none %} · Seasonal rainfall {{inputs.expected_rainfall}} mm{% endif %}
{% if inputs.temp is not none %}<br><b>Live weather:</b> {{inputs.weather_location or 'Farm location'}} · {{inputs.temp}} °C · humidity {{inputs.humidity}}% · current precipitation {{inputs.rainfall}} mm{% endif %}
</div>
{% for c in result %}<article class="rec-result"><div class="d-flex justify-content-between align-items-start gap-2"><div><div class="muted small">RANK #{{loop.index}}</div><h5 class="mb-1">{{c.crop}}</h5><span class="rec-tag">Season: {{inputs.season}}</span><span class="rec-tag">Duration: {{c.duration}} days</span><span class="rec-tag">Water: {{c.water}}</span></div><div class="text-end"><div class="rec-score">{{c.score}} / 100</div><div class="muted small">Relative fit</div></div></div>
<div class="progress my-2" style="height:8px"><div class="progress-bar bg-success" style="width:{{c.score}}%"></div></div>
<p class="small mb-2"><b>Why it ranked:</b> {{c.reasons|join('; ')}}.</p>
<div class="rec-detail"><section><b>Soil suitability</b><div class="small mt-1">Suitable reference soils: {{c.soil}}<br>Preferred pH: {{c.ph_range[0]}}–{{c.ph_range[1]}}</div></section>
<section><b>Water & irrigation</b><div class="small mt-1">Indicative crop water need: {{c.water_mm[0]}}–{{c.water_mm[1]}} mm/season<br>{{c.irrigation}}</div></section>
<section><b>Seasonal rainfall reference</b><div class="small mt-1">Broad reference: about {{c.rainfall_reference}} mm for the crop season. Compare with local seasonal forecast; effective rainfall, soil storage and irrigation alter actual water supply.</div></section>
<section><b>Growing calendar</b><div class="small mt-1">Indicative duration: {{c.duration}} days<br>Sowing window: {{c.sowing_window}}</div></section>
<section><b>Nutrient guidance</b><div class="small mt-1">{{c.nutrients}}</div></section>
<section><b>Pest and disease watch</b><div class="small mt-1">{{c.pests}}</div></section>
<section><b>Mandi price lookup</b>{% if c.market %}<div class="small mt-1 mb-2">Overall returned range: Min ₹{{'%.0f'|format(c.market.min_price) if c.market.min_price is not none else '—'}} · Max ₹{{'%.0f'|format(c.market.max_price) if c.market.max_price is not none else '—'}} · Average modal ₹{{'%.0f'|format(c.market.modal_price)}} / quintal</div><div class="table-responsive"><table class="table table-sm mb-1"><thead><tr><th>Market</th><th>District / State</th><th>Min</th><th>Max</th><th>Modal</th><th>Date</th></tr></thead><tbody>{% for m in c.market.markets %}<tr><td>{{m.market or '—'}}</td><td>{{m.district or '—'}}, {{m.state or '—'}}</td><td>{{'%.0f'|format(m.min_price) if m.min_price is not none else '—'}}</td><td>{{'%.0f'|format(m.max_price) if m.max_price is not none else '—'}}</td><td>{{'%.0f'|format(m.modal_price) if m.modal_price is not none else '—'}}</td><td>{{m.arrival_date or '—'}}</td></tr>{% endfor %}</tbody></table></div><span class="muted">Matched {{c.market.record_count}} provider record(s); prices are wholesale observations, not farm-gate offers.</span>{% else %}<div class="small muted mt-1">No matching price record returned for this crop and selected area.</div>{% endif %}</section></div>
</article>{% endfor %}
<div class="small muted">Market source: data.gov.in / AGMARKNET resource configured in the app. Min, max and modal values are shown only when returned by the provider. Check arrival date and market before selling.</div>
{% else %}<div class="text-center py-5"><h5>Ready to analyse your farm</h5><p class="muted">Enter soil, season and water conditions, then select Recommend up to 8 crops.</p></div>{% endif %}
{% if market_error %}<div class="alert alert-warning small mt-3">{{market_error}}</div>{% endif %}
{% if wxerr and not inputs.temp %}<div class="alert alert-secondary small mt-3">Weather unavailable: {{wxerr}}. Crop ranking still works with your entered farm and soil information.</div>{% endif %}
</div></div>"""
    return render_template_string(BASE_HTML,title="Crop Recommendation",body=render_template_string(body,farms=farms,result=result,inputs=inputs,market_error=market_error,wxerr=wxerr),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Comparison and what-if ----------
@app.route("/crop/compare",methods=["GET","POST"])
@login_required
def compare():
    selected=[]; rows=[]
    if request.method=="POST":
        names=request.form.getlist("crops")
        selected=[x for x in names if x in [c[0] for c in CROP_GUIDE]][:6]
        rows=[c for c in CROP_GUIDE if c[0] in selected]
    body="""<div class="cardx"><h5>Compare crop profiles</h5><p class="muted">Choose at least three crops. This compares general reference profiles, not guaranteed local economics.</p><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="row">{% for c in crops %}<div class="col-md-4 col-6"><label class="border rounded p-2 w-100"><input type="checkbox" name="crops" value="{{c[0]}}" {% if c[0] in selected %}checked{% endif %}> {{c[0]}}</label></div>{% endfor %}</div><button class="btn btn-green mt-3">Compare selected crops</button></form>{% if rows %}<div class="row g-3 mt-3">{% for c in rows %}<div class="col-md-6 col-xl-4"><div class="cardx h-100"><div class="crop-photo" style="height:145px;background-image:url('{% if c[0]=='Rice' %}https://images.unsplash.com/photo-1536304993881-ff6e9eefa2a6?auto=format&fit=crop&w=700&q=85{% elif c[0]=='Maize' %}https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=700&q=85{% elif c[0]=='Cotton' %}https://images.unsplash.com/photo-1595273670150-bd0c3c392e46?auto=format&fit=crop&w=700&q=85{% elif c[0]=='Sugarcane' %}https://images.unsplash.com/photo-1499529112087-3cb3b73d9e6?auto=format&fit=crop&w=700&q=85{% else %}https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=700&q=85{% endif %}')"></div><h5 class="mt-3">{{c[0]}}</h5><div class="crop-proof"><span>{{c[3]}} water</span><span>{{c[4]}} days</span></div><p class="small mb-1"><b>Soil:</b> {{', '.join(c[1])}}</p><p class="small mb-1"><b>Season:</b> {{', '.join(c[2])}}</p><p class="small mb-0"><b>Temperature:</b> {{c[5]}}–{{c[6]}}°C · <b>Reference rainfall:</b> {{c[7]}} mm</p></div></div>{% endfor %}</div><div class="alert alert-info mt-3 small">Comparison values are general crop-profile references. Validate with local agricultural extension guidance, current seed variety information and a soil test; these values are not farm-specific yield predictions.</div>{% if rows|length<3 %}<div class="alert alert-warning">Select at least three crops for a meaningful comparison.</div>{% endif %}{% endif %}</div>"""
    return render_template_string(BASE_HTML,title="Crop Comparison",body=render_template_string(body,crops=CROP_GUIDE,rows=rows,selected=selected),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/crop/simulator",methods=["GET","POST"])
@login_required
def simulator():
    result=None
    if request.method=="POST":
        data={"soil":request.form.get("soil","Loamy"),"season":request.form.get("season","Kharif"),"water":request.form.get("water","Moderate"),"temp":num(request.form.get("temp"),-10,60),"rainfall":num(request.form.get("rainfall"),0,5000)}
        result=recommend(data)
    body="""<div class="row g-3"><div class="col-md-5"><div class="cardx"><h5>Change your scenario</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Soil</label><select class="form-select mb-2" name="soil">{% for s in ['Alluvial','Black','Red','Laterite','Sandy','Clay','Loamy'] %}<option>{{s}}</option>{% endfor %}</select><label>Season (Indian crop seasons)</label><select class="form-select mb-2" name="season"><option value="Kharif">Kharif – monsoon crops (usually Jun–Oct)</option><option value="Rabi">Rabi – winter crops (usually Oct–Mar)</option><option value="Zaid">Zaid – summer short-season crops (usually Mar–Jun)</option><option value="Year-round">Year-round / perennial</option></select><label>Water</label><select class="form-select mb-2" name="water"><option>Low</option><option>Moderate</option><option>High</option></select><label>Temperature °C</label><input class="form-control mb-2" name="temp" type="number" step="any" value="27"><label>Rainfall mm</label><input class="form-control mb-3" name="rainfall" type="number" value="600"><button class="btn btn-green">Simulate scenario</button></form></div></div><div class="col-md-7"><div class="cardx"><h5>Scenario results</h5>{% if result %}{% set sim_images={'Rice':'https://images.unsplash.com/photo-1536304993881-ff6e9eefa2a6?auto=format&fit=crop&w=700&q=85','Maize':'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=700&q=85','Cotton':'https://images.unsplash.com/photo-1595273670150-bd0c3c392e46?auto=format&fit=crop&w=700&q=85','Sugarcane':'https://images.unsplash.com/photo-1499529112087-3cb3b73d9e6?auto=format&fit=crop&w=700&q=85','Tomato':'https://images.unsplash.com/photo-1546094096-0df4bcaaa337?auto=format&fit=crop&w=700&q=85'} %}{% for c in result %}<article class="result-crop-card"><img src="{{sim_images.get(c.crop,'/static/smartagro-hero.png')}}" alt="{{c.crop}} crop field" loading="lazy" onerror="this.onerror=null;this.src='/static/smartagro-hero.png'"><div><div class='d-flex justify-content-between'><h5>{{loop.index}}. {{c.crop}}</h5><b>{{c.score}} / 100</b></div><div class='progress mb-2'><div class='progress-bar bg-success' style='width:{{c.score}}%'></div></div><div class='crop-proof'><span>Soil: {{c.soil}}</span><span>Water: {{c.water}}</span><span>{{c.duration}} days</span></div><p class='mb-1 mt-2'><b>Scenario fit:</b> {{c.reasons|join('; ')}}.</p><small class='muted'>{{c.limitations}}</small><p class='small mt-2 mb-0'><b>Decision check:</b> confirm local sowing dates, seed availability, irrigation cost, soil test and market price before committing.</p></div></article>{% endfor %}<small class="muted">Results are indicative rule-based estimates, not yield or profit guarantees.</small>{% else %}<p class="muted">Submit a scenario to see updated crop options.</p>{% endif %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="What-If Simulator",body=render_template_string(body,result=result),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Journal and farm calendar ----------
@app.route("/health-journal",methods=["GET","POST"])
@login_required
def journal():
    if request.method=="POST":
        crop=request.form.get("crop","").strip(); activity=request.form.get("activity","").strip(); notes=request.form.get("notes","")
        if crop and activity:
            q("INSERT INTO journal(user_id,crop,activity,notes,activity_date,created_at) VALUES(?,?,?,?,?,?)",(session["uid"],crop,activity,notes,request.form.get("activity_date") or date.today().isoformat(),stamp())); flash("Journal entry saved.","success")
    rows=allrows("SELECT * FROM journal WHERE user_id=? ORDER BY activity_date DESC",(session["uid"],))
    body="""<div class="row g-3"><div class="col-md-4"><div class="cardx"><h5>Record farm activity</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Crop</label><input class="form-control mb-2" name="crop" required><label>Activity</label><select class="form-select mb-2" name="activity">{% for a in ['Sowing','Watering','Fertilizer application','Pest inspection','Weed management','Transplanting','Harvesting','Observation'] %}<option>{{a}}</option>{% endfor %}</select><label>Date</label><input class="form-control mb-2" type="date" name="activity_date" value="{{today}}"><label>Notes</label><textarea class="form-control mb-3" name="notes"></textarea><button class="btn btn-green">Save entry</button></form></div></div><div class="col-md-8"><div class="cardx"><h5>Activity timeline</h5>{% for r in rows %}<div class="border-bottom py-2"><b>{{r['crop']}} · {{r['activity']}}</b><div class="muted">{{r['activity_date']}}</div>{{r['notes']}}</div>{% else %}<p class="muted">No records yet.</p>{% endfor %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="Crop Health Journal",body=render_template_string(body,rows=rows,today=date.today().isoformat()),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/calendar",methods=["GET","POST"])
@login_required
def calendar():
    if request.method=="POST":
        title=request.form.get("title","").strip(); due=request.form.get("due_date","")
        try: date.fromisoformat(due)
        except: due=""
        if title and due: q("INSERT INTO tasks(user_id,title,kind,due_date,notes,created_at) VALUES(?,?,?,?,?,?)",(session["uid"],title,request.form.get("kind","Farm activity"),due,request.form.get("notes",""),stamp())); flash("Activity added.","success")
        else: flash("Enter a title and valid date.","danger")
    if request.method=="POST" and request.form.get("done"):
        q("UPDATE tasks SET done=1 WHERE id=? AND user_id=?",(request.form.get("done"),session["uid"]))
        return redirect(url_for("calendar"))
    rows=allrows("SELECT * FROM tasks WHERE user_id=? ORDER BY due_date",(session["uid"],))
    body="""<div class="row g-3"><div class="col-md-4"><div class="cardx"><h5>Add activity</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Task</label><input class="form-control mb-2" name="title" required><label>Type</label><select class="form-select mb-2" name="kind"><option>Irrigation</option><option>Sowing</option><option>Fertilizer</option><option>Pest inspection</option><option>Harvest</option><option>Other</option></select><label>Due date</label><input class="form-control mb-2" type="date" name="due_date" required><label>Notes</label><textarea class="form-control mb-3" name="notes"></textarea><button class="btn btn-green">Add task</button></form></div></div><div class="col-md-8"><div class="cardx"><h5>Farm activities</h5>{% for r in rows %}<div class="d-flex justify-content-between border-bottom py-3"><div><b>{{r['title']}}</b> {% if r['done'] %}<span class="badge text-bg-success">Done</span>{% endif %}<div class="muted">{{r['kind']}} · {{r['due_date']}}</div></div>{% if not r['done'] %}<form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="done" value="{{r['id']}}"><button class="btn btn-sm btn-outline-success">Complete</button></form>{% endif %}</div>{% else %}<p class="muted">No activities scheduled.</p>{% endfor %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="Farm Calendar",body=render_template_string(body,rows=rows),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Profit, irrigation, fertilizer, risk and harvest ----------
@app.route("/profit-calculator",methods=["GET","POST"])
@login_required
def profit():
    result=None
    if request.method=="POST":
        keys=["seed","fertilizer","labour","irrigation","machinery","transport","other"]
        vals={k:num(request.form.get(k,0),0,1e12) for k in keys}
        production=num(request.form.get("production"),0,1e12); price=num(request.form.get("price"),0,1e12)
        if None in vals.values() or production is None or price is None: flash("Enter valid non-negative amounts.","danger")
        else:
            investment=sum(vals.values()); revenue=production*price
            result={"costs":vals,"investment":investment,"revenue":revenue,"profit":revenue-investment,"margin":((revenue-investment)/revenue*100 if revenue else 0),"break_even":investment/production if production else 0}
            q("INSERT INTO expenses(user_id,crop,kind,amount,expense_date,notes) VALUES(?,?,?,?,?,?)",(session["uid"],request.form.get("crop",""),"Total estimated investment",investment,date.today().isoformat(),"Calculated in profit planner"))
    body="""<div class="row g-3"><div class="col-md-5"><div class="cardx"><h5>Farm financial inputs</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Crop</label><input class="form-control mb-2" name="crop"><div class="row">{% for k in ['seed','fertilizer','labour','irrigation','machinery','transport','other'] %}<div class="col-6 mb-2"><label>{{k|title}} cost (₹)</label><input class="form-control" type="number" min="0" step="any" name="{{k}}" value="0"></div>{% endfor %}</div><label>Expected production (units)</label><input class="form-control mb-2" name="production" type="number" min="0" step="any" required><label>Selling price per unit (₹)</label><input class="form-control mb-3" name="price" type="number" min="0" step="any" required><button class="btn btn-green">Calculate estimate</button></form></div></div><div class="col-md-7"><div class="cardx"><h5>Financial estimate</h5>{% if result %}<div class="row g-2">{% for label,value in [('Investment',result.investment),('Revenue',result.revenue),('Profit / loss',result.profit),('Profit margin %',result.margin),('Break-even price / unit',result.break_even)] %}<div class="col-6"><div class="p-3 bg-light rounded"><div class="muted">{{label}}</div><h4>₹{{'%.2f'|format(value)}}</h4></div></div>{% endfor %}</div><p class="muted mt-3">All values are estimates based on your inputs, not market forecasts.</p>{% else %}<p class="muted">Enter costs, production and selling price.</p>{% endif %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="Profit Calculator",body=render_template_string(body,result=result),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/irrigation",methods=["GET","POST"])
@login_required
def irrigation():
    result=None
    if request.method=="POST":
        area=num(request.form.get("area"),0,1e7); mm=num(request.form.get("water_mm"),0,500)
        efficiency=num(request.form.get("efficiency"),10,100)
        if None in (area,mm,efficiency): flash("Check the area, water depth and efficiency values.","danger")
        else:
            # 1 mm over 1 acre ~= 4.0469 m3; efficiency adjusts gross water.
            gross=area*4.0469*mm/(efficiency/100)
            result={"net_m3":area*4.0469*mm,"gross_m3":gross,"litres":gross*1000}
    body="""<div class="row g-3"><div class="col-md-5"><div class="cardx"><h5>Water requirement estimator</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Area (acres)</label><input class="form-control mb-2" name="area" type="number" step="any" min="0" required><label>Net water depth (mm)</label><input class="form-control mb-2" name="water_mm" type="number" step="any" min="0" required><label>Irrigation efficiency (%)</label><input class="form-control mb-3" name="efficiency" type="number" value="80" min="10" max="100"><button class="btn btn-green">Estimate water</button></form></div></div><div class="col-md-7"><div class="cardx"><h5>Estimated irrigation volume</h5>{% if result %}<h2>{{'%.1f'|format(result.litres)}} litres</h2><p>Gross volume: {{'%.2f'|format(result.gross_m3)}} m³</p><p>Net crop water: {{'%.2f'|format(result.net_m3)}} m³</p>{% else %}<p class="muted">This calculator uses a simplified water-depth conversion. Crop evapotranspiration and effective rainfall must be considered for an operational irrigation plan.</p>{% endif %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="Smart Irrigation",body=render_template_string(body,result=result),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/fertilizer",methods=["GET","POST"])
@login_required
def fertilizer():
    result=None
    if request.method=="POST":
        vals=[num(request.form.get(k),0,500) for k in ("n","p","k")]
        if None in vals: flash("Enter valid NPK values.","danger")
        else:
            result=["N appears low" if vals[0]<40 else "N is not flagged as low by this simple screening rule","P appears low" if vals[1]<20 else "P is not flagged as low by this simple screening rule","K appears low" if vals[2]<20 else "K is not flagged as low by this simple screening rule"]
    body="""<div class="cardx"><h5>Soil nutrient screening</h5><p class="muted">Enter soil-test values in mg/kg if that is the unit on your laboratory report. Thresholds here are illustrative screening flags only; they are not fertilizer dosage recommendations.</p><form method="post" class="row g-2"><input type="hidden" name="_csrf" value="{{csrf()}}">{% for k in ['n','p','k'] %}<div class="col-md-3"><label>{{k|upper}}</label><input class="form-control" name="{{k}}" type="number" step="any" min="0" required></div>{% endfor %}<div class="col-md-3 align-self-end"><button class="btn btn-green">Review nutrients</button></div></form>{% if result %}<hr><ul>{% for x in result %}<li>{{x}}</li>{% endfor %}</ul><div class="alert alert-warning">Obtain a locally calibrated soil-test recommendation before applying fertilizer. Follow label and extension guidance.</div>{% endif %}</div>"""
    return render_template_string(BASE_HTML,title="Fertilizer Advisor",body=render_template_string(body,result=result),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/pest-risk",methods=["GET","POST"])
@login_required
def pest():
    result=None
    if request.method=="POST":
        temp=num(request.form.get("temp"),-10,60); hum=num(request.form.get("humidity"),0,100); rain=num(request.form.get("rain"),0,5000)
        if None in (temp,hum,rain): flash("Enter valid weather values.","danger")
        else:
            score=(30 if 20<=temp<=32 else 10)+(35 if hum>=75 else 15 if hum>=55 else 0)+(25 if rain>=100 else 10 if rain>=40 else 0)
            result=("High" if score>=70 else "Moderate" if score>=40 else "Low",score)
    body="""<div class="row g-3"><div class="col-md-5"><div class="cardx"><h5>Weather-based pest risk screening</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Crop</label><input class="form-control mb-2" name="crop"><label>Temperature °C</label><input class="form-control mb-2" name="temp" type="number" step="any" required><label>Humidity %</label><input class="form-control mb-2" name="humidity" type="number" step="any" required><label>Recent rainfall mm</label><input class="form-control mb-3" name="rain" type="number" step="any" required><button class="btn btn-green">Assess risk</button></form></div></div><div class="col-md-7"><div class="cardx"><h5>Risk estimate</h5>{% if result %}<h2>{{result[0]}} risk</h2><p>Screening index: {{result[1]}}/90</p><p class="muted">This is a generic weather-based screening heuristic, not a crop- or pest-specific validated forecast. Inspect fields and consult local agricultural extension guidance.</p>{% else %}<p class="muted">Submit weather conditions to estimate a broad risk category.</p>{% endif %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="Pest Risk",body=render_template_string(body,result=result),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/harvest-planner",methods=["GET","POST"])
@login_required
def harvest():
    result=None
    if request.method=="POST":
        try:
            sow=date.fromisoformat(request.form.get("sowing"))
            days=int(request.form.get("days"))
            if days<1 or days>600: raise ValueError()
            harvest_date=sow+timedelta(days=days); result=(harvest_date,(harvest_date-date.today()).days)
        except: flash("Enter a valid sowing date and duration (1–600 days).","danger")
    body="""<div class="cardx"><h5>Harvest window estimator</h5><form method="post" class="row g-2"><input type="hidden" name="_csrf" value="{{csrf()}}"><div class="col-md-4"><label>Sowing date</label><input class="form-control" type="date" name="sowing" required></div><div class="col-md-4"><label>Expected duration (days)</label><input class="form-control" type="number" name="days" min="1" max="600" required></div><div class="col-md-4 align-self-end"><button class="btn btn-green">Estimate harvest</button></div></form>{% if result %}<hr><h3>{{result[0]}}</h3><p>{{result[1]}} days from today (negative means date has passed).</p><p class="muted">Confirm crop variety and maturity using field observations; this is a date estimate only.</p>{% endif %}</div>"""
    return render_template_string(BASE_HTML,title="Harvest Planner",body=render_template_string(body,result=result),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- AI assistant ----------
def generate_response(prompt, language="en", context=""):
    if not GROQ_API_KEY: return "AI assistant is not configured. Add GROQ_API_KEY and GROQ_MODEL in your environment. / AI ಸಹಾಯಕವನ್ನು ಬಳಸಲು GROQ_API_KEY ಹೊಂದಿಸಿ."
    try:
        import requests
        system=("You are a careful agricultural assistant. Do not invent live weather, mandi prices, official scheme eligibility or diagnoses. Explain uncertainty and advise local agricultural experts for serious crop loss. Reply in Kannada." if language=="kn" else "You are a careful agricultural assistant. Do not invent live weather, mandi prices, official scheme eligibility or diagnoses. Explain uncertainty and advise local agricultural experts for serious crop loss. Reply in English.")
        resp=requests.post("https://api.groq.com/openai/v1/chat/completions",headers={"Authorization":f"Bearer {GROQ_API_KEY}","Content-Type":"application/json"},json={"model":GROQ_MODEL,"messages":[{"role":"system","content":system},{"role":"user","content":f"Context: {context}\nQuestion: {prompt}"}],"temperature":0.3},timeout=45)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except Exception as e:
        log.exception("Groq request failed")
        return "AI service is temporarily unavailable. Check API configuration and try again."
@app.route("/assistant",methods=["GET","POST"])
@login_required
def assistant():
    if request.method=="POST":
        msg=request.form.get("message","").strip()
        if not msg or len(msg)>3000: flash("Enter a question under 3000 characters.","warning")
        else:
            q("INSERT INTO chat(user_id,role,message,created_at) VALUES(?,?,?,?)",(session["uid"],"user",msg,stamp()))
            answer=generate_response(msg,session.get("lang","en"))
            q("INSERT INTO chat(user_id,role,message,created_at) VALUES(?,?,?,?)",(session["uid"],"assistant",answer,stamp()))
    if request.args.get("clear"):
        q("DELETE FROM chat WHERE user_id=?",(session["uid"],)); return redirect(url_for("assistant"))
    messages=allrows("SELECT * FROM chat WHERE user_id=? ORDER BY id DESC LIMIT 30",(session["uid"],))
    body="""<div class="cardx"><div class="d-flex justify-content-between"><div><h5>AI Farming Assistant</h5><p class="muted">Ask about crops, soil, irrigation, pests and farm planning.</p></div><a href="/assistant?clear=1" class="btn btn-sm btn-outline-danger">Clear chat</a></div><div style="max-height:55vh;overflow:auto">{% for m in messages|reverse %}<div class="p-3 rounded mb-2 {% if m['role']=='user' %}bg-light{% else %}border{% endif %}"><b>{{'You' if m['role']=='user' else 'SmartAgro AI'}}</b><div style="white-space:pre-wrap">{{m['message']}}</div></div>{% else %}<p class="muted">Start with: “How can I improve soil health before sowing?”</p>{% endfor %}</div><form method="post" class="mt-3"><input type="hidden" name="_csrf" value="{{csrf()}}"><textarea class="form-control mb-2" name="message" rows="3" maxlength="3000" placeholder="Ask your farming question..." required></textarea><button class="btn btn-green">Send question</button></form></div>"""
    return render_template_string(BASE_HTML,title="AI Farming Assistant",body=render_template_string(body,messages=messages),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Weather (optional live API) ----------
@app.route("/weather",methods=["GET","POST"])
@login_required
def weather():
    farm=user_default_farm(session["uid"]); data=None; error=None
    if request.method=="POST":
        lat=num(request.form.get("lat"),-90,90); lon=num(request.form.get("lon"),-180,180); city=request.form.get("city","").strip()
        data,error=weather_for_location(lat,lon,city or None)
    elif farm and (farm["village"] or farm["district"]): data,error=weather_for_location(city=", ".join(x for x in [farm["village"],farm["district"],farm["state"]] if x))
    elif current_user() and (current_user()['district'] or current_user()['state']): data,error=weather_for_location(city=", ".join(x for x in [current_user()['district'],current_user()['state']] if x))
    body="""<div class='cardx mb-3'><h5>Weather for your farm</h5><p class='muted'>Use GPS or search a village, town or district. Weather is fetched from Open-Meteo. Use GPS for your current location or your saved farm location; no API key is required.</p><form method='post' id='weather-form'><input type='hidden' name='_csrf' value='{{csrf()}}'><input type='hidden' name='lat' id='wlat'><input type='hidden' name='lon' id='wlon'><div class='row g-2'><div class='col-md-8'><input class='form-control' name='city' placeholder='Village, district or city'></div><div class='col-md-4'><button class='btn btn-green w-100'>Search weather</button></div></div><button type='button' class='btn btn-outline-success mt-2' onclick="navigator.geolocation.getCurrentPosition(p=>{document.getElementById('wlat').value=p.coords.latitude;document.getElementById('wlon').value=p.coords.longitude;document.getElementById('weather-form').submit()},()=>alert('Please allow location access or search by village.'))">Use current location</button><small class='muted d-block mt-2'>Weather provider: Open-Meteo · no API key required. Browser location permission is required for GPS.</small></form></div>{% if error %}<div class='alert alert-warning'>{{error}}</div>{% endif %}{% if data %}<div class='cardx'><div class='muted'>{{data.place}} · {{data.description}}</div><div class='metric'>{{data.temp}}°C</div><div class='row g-3 mt-2'>{% for k,v in [('Humidity',data.humidity|string+'%'),('Rain (last hour)',data.rain|string+' mm'),('Wind',data.wind|string+' m/s')] %}<div class='col-md-4'><div class='p-3 bg-light rounded'><small>{{k}}</small><h4>{{v}}</h4></div></div>{% endfor %}</div><small class='muted'>Live current conditions from Open-Meteo.</small><hr><h6>3-day local outlook</h6><div class='row g-2'>{% for i in range(data.days|length) %}<div class='col-4'><div class='p-3 rounded-3' style='background:var(--surface2)'><small>{{data.days[i]}}</small><h5 class='mb-1'>{{data.max_temps[i]}}° / {{data.min_temps[i]}}°</h5><small class='muted'>Rain chance {{data.rain_probs[i]}}%</small></div></div>{% endfor %}</div></div>{% else %}<div class='cardx muted'>No weather observation loaded yet. Use the location button or enter your saved farm district. GPS requires browser permission and HTTPS.</div>{% endif %}"""
    body += """{% if not data and not error %}<script>document.addEventListener('DOMContentLoaded',()=>{if(navigator.geolocation){navigator.geolocation.getCurrentPosition(p=>{document.getElementById('wlat').value=p.coords.latitude;document.getElementById('wlon').value=p.coords.longitude;document.getElementById('weather-form').submit()},()=>{}, {enableHighAccuracy:false,timeout:8000,maximumAge:300000});}});</script>{% endif %}"""
    return render_template_string(BASE_HTML,title="Weather Insights",body=render_template_string(body,data=data,error=error),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Crop doctor / weed upload ----------
def save_image(file):
    if not file or not file.filename: raise ValueError("Choose an image.")
    filename=secure_filename(file.filename)
    ext=filename.rsplit(".",1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_IMAGES or not (file.mimetype or "").startswith("image/"): raise ValueError("Only JPG, PNG or WEBP images are accepted.")
    name=f"{session['uid']}_{secrets.token_hex(8)}.{ext}"
    path=UPLOADS/name
    file.save(path)
    # Verify actual image structure when Pillow is installed.
    try:
        from PIL import Image
        with Image.open(path) as im: im.verify()
    except ImportError: pass
    except Exception:
        path.unlink(missing_ok=True); raise ValueError("The uploaded file is not a valid image.")
    return name
def vision_crop_screening(image_path, crop_name=""):
    """Optional image screening through Groq's OpenAI-compatible vision endpoint."""
    if not GROQ_API_KEY:
        return None, "Crop Doctor is waiting for a validated local model or GROQ_API_KEY plus a supported vision model. No diagnosis was generated."
    try:
        import requests
        from PIL import Image
        with Image.open(image_path) as im:
            im=im.convert("RGB"); im.thumbnail((1280,1280))
            buf=io.BytesIO(); im.save(buf,format="JPEG",quality=88)
        encoded=base64.b64encode(buf.getvalue()).decode("ascii")
        prompt=("Act as a cautious crop-health triage assistant. Inspect only visible evidence in this leaf/plant photo. "
                "Return: likely_issue (or uncertain), visible_symptoms, confidence (low/medium/high), alternative_explanations, "
                "safe_next_steps, and what a local agronomist should verify. Do not prescribe pesticide or dosage. "
                "If image is unclear or non-plant, say unable_to_assess. This is not a confirmed diagnosis. Crop supplied by user: " + (crop_name or "not specified"))
        response=requests.post("https://api.groq.com/openai/v1/chat/completions",headers={"Authorization":f"Bearer {GROQ_API_KEY}","Content-Type":"application/json"},json={"model":GROQ_VISION_MODEL,"temperature":0.1,"max_tokens":700,"messages":[{"role":"user","content":[{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+encoded}}]}]},timeout=60)
        response.raise_for_status(); result=response.json()["choices"][0]["message"]["content"]
        return result, None
    except Exception as exc:
        log.exception("Vision crop screening failed")
        return None, "Image screening service is unavailable or the configured model does not support images. Check GROQ_VISION_MODEL and API access; no diagnosis was generated."

@app.route("/crop-doctor",methods=["GET","POST"])
@login_required
def doctor():
    msg=None; image=None; diagnosis=None; crop_name=""
    if request.method=="POST":
        try:
            image=save_image(request.files.get("photo")); crop_name=request.form.get("crop_name","").strip()[:80]
            model_path=MODELS/"disease_model.joblib"
            if model_path.exists():
                try:
                    import joblib, numpy as np
                    from PIL import Image
                    im=Image.open(UPLOADS/image).convert("RGB").resize((224,224))
                    features=np.asarray(im,dtype="float32").reshape(1,-1)/255.0
                    model=joblib.load(model_path); probs=model.predict_proba(features)[0]; idx=int(np.argmax(probs)); confidence=float(probs[idx]); label=str(model.classes_[idx])
                    if confidence>=0.65: diagnosis=f"Validated local classifier output: {label} ({confidence:.1%} confidence). Screening only; not a confirmed diagnosis."
                    else: msg=f"Local classifier abstained: highest confidence {confidence:.1%}, below 65%."
                except Exception:
                    log.exception("Disease model inference failed"); msg="Local disease model is incompatible. Expected a documented scikit-learn joblib classifier with predict_proba and 224×224 RGB flattened input."
            else:
                diagnosis,msg=vision_crop_screening(UPLOADS/image,crop_name)
        except Exception as e: flash(str(e),"danger")
    body="""<div class='row g-3'><div class='col-md-6'><div class='cardx'><h5>Crop image screening</h5><p class='muted'>Upload a clear leaf or whole-plant image. If a compatible validated local model is installed it is used first; otherwise the optional image-capable AI service can provide cautious visual triage.</p><form method='post' enctype='multipart/form-data'><input type='hidden' name='_csrf' value='{{csrf()}}'><label>Crop name (optional)</label><input class='form-control mb-3' name='crop_name' placeholder='e.g. tomato, paddy, cotton'><input class='form-control mb-3' type='file' name='photo' accept='image/jpeg,image/png,image/webp' capture='environment' required><button class='btn btn-green'>Analyze image</button></form>{% if image %}<img class='img-fluid rounded mt-3' src='/uploads/{{image}}' alt='Uploaded crop image'>{% endif %}</div></div><div class='col-md-6'><div class='cardx'><h5>Screening result</h5>{% if diagnosis %}<div class='alert alert-info' style='white-space:pre-wrap'>{{diagnosis}}</div>{% endif %}{% if msg %}<div class='alert alert-warning'>{{msg}}</div>{% endif %}<p class='muted'>AI visual screening can be wrong. Confirm symptoms, crop variety and local conditions with an agronomist. Do not apply pesticide solely from this screen.</p><h6>Configuration</h6><small class='muted'>Set GROQ_API_KEY and GROQ_VISION_MODEL for the optional image model, or install a locally validated models/disease_model.joblib. Check your model provider's current availability and usage terms.</small><h6 class='mt-3'>Expert resources</h6><a href='https://mkisan.gov.in/' target='_blank' rel='noopener'>mKisan advisory ↗</a> · <a href='https://kvk.icar.gov.in/' target='_blank' rel='noopener'>Find an ICAR KVK ↗</a></div></div></div>"""
    return render_template_string(BASE_HTML,title="AI Crop Doctor",body=render_template_string(body,msg=msg,image=image,diagnosis=diagnosis),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/uploads/<path:filename>")
@login_required
def uploaded(filename):
    # Restrict access to files named with the current user's id.
    if not filename.startswith(str(session["uid"])+"_"): abort(404)
    return send_from_directory(UPLOADS,filename)

# ---------- Community ----------
@app.route("/community",methods=["GET","POST"])
@login_required
def community():
    if request.method=="POST":
        content=request.form.get("content","").strip()
        if content and len(content)<=2000: q("INSERT INTO posts(user_id,content,created_at) VALUES(?,?,?)",(session["uid"],content,stamp())); flash("Post published.","success")
    posts=allrows("SELECT posts.*,users.name FROM posts JOIN users ON users.id=posts.user_id ORDER BY posts.id DESC LIMIT 50")
    body="""<div class="row g-3"><div class="col-md-4"><div class="cardx"><h5>Share with farmers</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><textarea class="form-control mb-3" name="content" maxlength="2000" rows="5" placeholder="Ask a question or share a farming experience..." required></textarea><button class="btn btn-green">Publish post</button></form></div></div><div class="col-md-8"><div class="cardx"><h5>Recent discussions</h5>{% for p in posts %}<div class="border-bottom py-3"><b>{{p['name']}}</b><div class="muted">{{p['created_at']}}</div><p class="mb-0">{{p['content']}}</p></div>{% else %}<p class="muted">No community posts yet.</p>{% endfor %}</div></div></div>"""
    return render_template_string(BASE_HTML,title="Community Hub",body=render_template_string(body,posts=posts),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Reports ----------
@app.route("/reports",methods=["GET","POST"])
@login_required
def reports():
    link=None
    if request.method=="POST":
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
            filename=f"farm_summary_{session['uid']}_{secrets.token_hex(4)}.pdf"
            path=REPORTS/filename
            c=canvas.Canvas(str(path),pagesize=A4)
            c.setTitle("SmartAgro AI Farm Summary")
            c.setFont("Helvetica-Bold",18); c.drawString(50,800,"SmartAgro AI")
            c.setFont("Helvetica",10); c.drawString(50,780,"Smart Farming. Better Decisions. Sustainable Future.")
            u=current_user(); c.drawString(50,750,f"Farmer: {u['name']}"); c.drawString(50,735,f"Generated: {stamp()}")
            fs=allrows("SELECT name,area,unit,soil,state,district FROM farms WHERE user_id=?",(session["uid"],))
            y=700; c.setFont("Helvetica-Bold",13); c.drawString(50,y,"Registered farms"); y-=25
            c.setFont("Helvetica",10)
            for f in fs:
                c.drawString(55,y,f"{f['name']} | {f['area']} {f['unit']} | {f['soil'] or 'Soil not entered'}"); y-=18
                if y<70: c.showPage(); y=800
            c.save(); link=filename
        except ImportError: flash("Install ReportLab using pip install reportlab.","danger")
        except Exception: log.exception("PDF generation failed"); flash("Could not generate PDF report.","danger")
    body="""<div class="cardx"><h5>Farm summary report</h5><p class="muted">Generate a PDF containing your profile and registered farm summary. Additional report types can be added as their datasets are populated.</p><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn btn-green">Generate PDF</button></form>{% if link %}<div class="alert alert-success mt-3">Report generated. <a href="/reports/download/{{link}}">Download PDF</a></div>{% endif %}</div>"""
    return render_template_string(BASE_HTML,title="Reports",body=render_template_string(body,link=link),nav=NAV,endpoints=ENDPOINTS,user=current_user())
@app.route("/reports/download/<filename>")
@login_required
def download_report(filename):
    if not filename.startswith(f"farm_summary_{session['uid']}_"): abort(404)
    return send_from_directory(REPORTS,filename,as_attachment=True)

# ---------- Settings and admin ----------
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    u=current_user(); error=None
    if request.method=="POST":
        name=request.form.get("name","").strip()[:100]; mobile=request.form.get("mobile","").strip()[:20]; state=request.form.get("state","").strip()[:60]; district=request.form.get("district","").strip()[:60]
        if not name: error="Please enter your full name."
        elif "@" in district or "@" in state: error="Enter a state and district name, not an email address."
        else:
            q("UPDATE users SET name=?,mobile=?,state=?,district=? WHERE id=?",(name,mobile,state,district,session["uid"]))
            flash("Your farmer profile has been saved.","success"); return redirect(url_for("profile"))
    u=current_user()
    body="""<div class='row g-3'><div class='col-lg-4'><div class='cardx text-center'><div style='width:92px;height:92px;border-radius:50%;margin:0 auto 14px;background:linear-gradient(135deg,#174b35,#7fbd79);display:grid;place-items:center;color:white;font-size:36px;font-weight:800'>{{(u['name'] or 'F')[0]|upper}}</div><h4 class='fw-bold'>{{u['name']}}</h4><div class='muted'>{{u['role']|title}} account</div><hr><div class='muted'>Member since {{u['created_at'][:10] if u['created_at'] else '—'}}</div></div></div><div class='col-lg-8'><div class='cardx'><h5>Farmer profile</h5><p class='muted'>Your profile details are saved to your SmartAgro account and used to prefill relevant farm tools.</p>{% if error %}<div class='alert alert-warning'>{{error}}</div>{% endif %}<form method='post'><input type='hidden' name='_csrf' value='{{csrf()}}'><label>Full name</label><input class='form-control mb-3' name='name' value='{{u["name"] or ""}}' required><label>Email (account ID)</label><input class='form-control mb-3' value='{{u["email"]}}' disabled><label>Mobile number</label><input class='form-control mb-3' name='mobile' value='{{u["mobile"] or ""}}' placeholder='10-digit mobile number'><div class='row'><div class='col-md-6'><label>State</label><input class='form-control mb-3' name='state' value='{{u["state"] or ""}}' placeholder='e.g. Karnataka'></div><div class='col-md-6'><label>District</label><input class='form-control mb-3' name='district' value='{{u["district"] or ""}}' placeholder='e.g. Bengaluru Rural'></div></div><button class='btn btn-green'>Save profile</button></form></div></div></div>"""
    return render_template_string(BASE_HTML,title="Profile",body=render_template_string(body,u=u,error=error),nav=NAV,endpoints=ENDPOINTS,user=u)

@app.route("/settings")
@login_required
def settings():
    u=current_user()
    body="""<div class="cardx"><h5>Account settings</h5><p><b>Name:</b> {{u['name']}}</p><p><b>Email:</b> {{u['email']}}</p><p><b>Role:</b> {{u['role']}}</p><p><b>Language:</b> {{u['language']}}</p><p class="muted">Change the interface language using the EN / ಕನ್ನಡ controls in the top bar.</p><a class="btn btn-green" href="/profile">Edit farmer profile</a></div>"""
    return render_template_string(BASE_HTML,title="Settings",body=render_template_string(body,u=u),nav=NAV,endpoints=ENDPOINTS,user=u)
@app.route("/admin")
@admin_required
def admin():
    stats={k:one(sql)["n"] for k,sql in {"Users":"SELECT COUNT(*) n FROM users","Farms":"SELECT COUNT(*) n FROM farms","Recommendations":"SELECT COUNT(*) n FROM recommendations","Community posts":"SELECT COUNT(*) n FROM posts"}.items()}
    body="""<div class="row g-3">{% for k,v in stats.items() %}<div class="col-md-3"><div class="cardx"><div class="muted">{{k}}</div><div class="metric">{{v}}</div></div></div>{% endfor %}</div><div class="alert alert-info mt-3">Administrator access is available only to accounts explicitly promoted by an administrator through a controlled database operation. No default admin password is created.</div>"""
    return render_template_string(BASE_HTML,title="Dashboard",body=render_template_string(body,stats=stats),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Extended planning and inventory modules ----------
MODULES = {
    "seed": "Seed Selection", "rotation": "Crop Rotation", "intercropping": "Intercropping",
    "weeds": "Weed Detection", "yield-prediction": "Yield Prediction", "market-prices": "Market Prices",
    "government-schemes": "Government Schemes", "storage": "Storage Management",
    "digital-twin": "Digital Twin", "climate-risk": "Climate Risk", "insurance": "Crop Insurance"
}

@app.route("/modules/<module>", methods=["GET", "POST"])
@login_required
def module_workspace(module):
    if module not in MODULES: abort(404)
    title = MODULES[module]
    uid = session["uid"]
    farms = allrows("SELECT id,name FROM farms WHERE user_id=? ORDER BY name", (uid,))
    result = None
    if module == "government-schemes":
        schemes=[("PM-KISAN Samman Nidhi","Central","Income support for eligible farmer families; exclusions and land records apply.","https://pmkisan.gov.in/"),("Pradhan Mantri Fasal Bima Yojana","Central","Crop insurance; notified crops, areas and enrolment windows vary by season.","https://pmfby.gov.in/"),("Kisan Credit Card","Central","Agricultural credit through participating banks, subject to bank assessment.","https://www.myscheme.gov.in/"),("Soil Health Card","Central","Soil testing and nutrient-management recommendations.","https://soilhealth.dac.gov.in/"),("Per Drop More Crop","Central / State","Micro-irrigation support through state implementation and current guidelines.","https://pmksy.gov.in/"),("Karnataka agriculture services","State – Karnataka","Check state agriculture and horticulture schemes and current notifications.","https://raitamitra.karnataka.gov.in/")]
        state=request.args.get("state","Karnataka")[:60]; category=request.args.get("category","Small / marginal farmer")[:60]; land=request.args.get("land","")
        body="""<div class='hero-panel mb-3'><span class='small' style='color:#c7e7cd'>FARMER SUPPORT DIRECTORY</span><h2 class='mt-2'>Discover support for your farm.</h2><p class='muted mb-0'>Browse official scheme starting points and prepare the details you may need before applying.</p></div><div class='cardx mb-3'><h5>Scheme discovery profile</h5><form class='row g-2'><div class='col-md-4'><label>State</label><input class='form-control' name='state' value='{{state}}'></div><div class='col-md-4'><label>Farmer category</label><select class='form-select' name='category'><option {% if category=='Small / marginal farmer' %}selected{% endif %}>Small / marginal farmer</option><option {% if category=='Other cultivator' %}selected{% endif %}>Other cultivator</option><option {% if category=='Tenant / sharecropper' %}selected{% endif %}>Tenant / sharecropper</option></select></div><div class='col-md-2'><label>Land (acres)</label><input class='form-control' name='land' type='number' min='0' step='any' value='{{land}}'></div><div class='col-md-2 d-flex align-items-end'><button class='btn btn-green w-100'>Update profile</button></div></form><p class='muted small mt-2 mb-0'>This profile helps organise your search; it does not determine eligibility. Each scheme has separate official rules and verification.</p></div><div class='cardx'><div class='d-flex justify-content-between align-items-center mb-3'><div><h5 class='mb-1'>Official scheme directory</h5><span class='muted small'>Check current rules, deadlines and documents with the department.</span></div><span class='badge text-bg-success'>India</span></div><div class='row g-2 mb-3'><div class='col-md-4'><label>Search scheme</label><input id='ss' class='form-control' placeholder='Scheme or benefit'></div><div class='col-md-4'><label>Eligibility group</label><select id='eligFilter' class='form-select'><option value='all'>All farmer groups</option><option value='small'>Small / marginal</option><option value='land'>Landholding farmer</option><option value='tenant'>Tenant / sharecropper</option><option value='crop'>Crop cultivator / insured</option></select></div><div class='col-md-4'><label>Scheme level</label><select id='levelFilter' class='form-select'><option value='all'>Central and state</option><option value='central'>Central</option><option value='state'>State</option></select></div></div><div class='row g-3'>{% for n,l,d,u in schemes %}<div class='col-md-6 sc' data-level='{{"state" if "State" in l else "central"}}' data-elig='{{"crop land tenant" if "Bima" in n else "small land" if "PM-KISAN" in n else "land small tenant"}}'><div class='feature-tile h-100'><div class='feature-icon'>🏛️</div><div><span class='badge bg-success'>{{l}}</span><h5 class='mt-2'>{{n}}</h5><p class='muted'>{{d}}</p><details><summary class='text-success fw-bold'>Eligibility & documents overview</summary><p class='small mt-2 mb-1'>{{"For eligible landholding farmer families; statutory exclusions and land-record verification apply." if "PM-KISAN" in n else "For notified crops/areas and eligible cultivators; enrolment window and local notification must be checked." if "Bima" in n else "Eligibility depends on current central/state guidelines, land or tenancy status and implementing authority."}}</p><p class='small muted mb-0'>Keep Aadhaar/identity, bank details, land or tenancy records and crop details ready where applicable. This is a guidance summary, not an official eligibility approval.</p></details></div></div></div>{% endfor %}</div><p class='muted small mt-3 mb-0'>Scheme summaries are shown in SmartAgro. Government rules and application windows can change; the app does not submit applications or certify eligibility.</p></div><script>const applySchemeFilters=()=>{const q=document.getElementById('ss').value.toLowerCase(),e=document.getElementById('eligFilter').value,l=document.getElementById('levelFilter').value;document.querySelectorAll('.sc').forEach(x=>{const text=x.innerText.toLowerCase(),okText=text.includes(q),okLevel=l==='all'||x.dataset.level===l,okElig=e==='all'||x.dataset.elig.includes(e);x.hidden=!(okText&&okLevel&&okElig);});};['ss','eligFilter','levelFilter'].forEach(id=>document.getElementById(id).addEventListener(id==='ss'?'input':'change',applySchemeFilters));</script>"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,schemes=schemes,state=state,category=category,land=land),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "market-prices":
        rows=[]; error=None; profile=one('SELECT state,district FROM users WHERE id=?',(uid,)); commodity=request.args.get('commodity','')[:60]; state=request.args.get('state',(profile['state'] if profile and profile['state'] else 'Karnataka'))[:60]; district=request.args.get('district',(profile['district'] if profile and profile['district'] else ''))[:60]; market=request.args.get('market','')[:60]; variety=request.args.get('variety','')[:60]; arrival_from=request.args.get('arrival_from','')[:10]; arrival_to=request.args.get('arrival_to','')[:10]; limit=max(10,min(500,int(request.args.get('limit',100) or 100)))
        if '@' in district:
            district=''; error='Your saved profile district contained an email address. Update it in Profile; district filter has been cleared.'
        if MARKET_API_KEY:
            try:
                import requests
                from requests.adapters import HTTPAdapter
                from urllib3.util.retry import Retry
                params={'api-key':MARKET_API_KEY,'format':'json','limit':limit}
                if state: params['filters[state]']=state
                if commodity: params['filters[commodity]']=commodity
                if district: params['filters[district]']=district
                if market: params['filters[market]']=market
                if variety: params['filters[variety]']=variety
                client=requests.Session()
                retry=Retry(total=2, connect=2, read=1, backoff_factor=.6, status_forcelist=(429,500,502,503,504), allowed_methods=frozenset(['GET']))
                client.mount('https://',HTTPAdapter(max_retries=retry))
                endpoint=f'{MARKET_API_BASE_URL}/{MARKET_RESOURCE_ID}'
                rr=client.get(endpoint,params=params,timeout=(8,25),headers={'User-Agent':'SmartAgroAI/3.6 (+market-data)'}); rr.raise_for_status()
                payload=rr.json()
                if not isinstance(payload,dict): raise RuntimeError('Provider returned an unexpected response format.')
                if payload.get('error') or (payload.get('message') and not payload.get('records')): raise RuntimeError(str(payload.get('error') or payload.get('message'))[:240])
                rows=payload.get('records',[]) or []
                if arrival_from: rows=[r for r in rows if str(r.get('arrival_date',''))>=arrival_from]
                if arrival_to: rows=[r for r in rows if str(r.get('arrival_date',''))<=arrival_to]
                if not rows and not error: error='No records returned for these filters. Try clearing market, variety or date filters.'
            except Exception as ex:
                log.exception('Mandi API failure'); status=getattr(getattr(ex,'response',None),'status_code',None); detail=type(ex).__name__; cause=(str(ex)[:180] if isinstance(ex,RuntimeError) else (str(getattr(ex,'args',[''])[0])[:180] if getattr(ex,'args',None) else detail)); cause=cause.replace(MARKET_API_KEY,'[API key hidden]') if MARKET_API_KEY else cause; error=f'Live mandi data could not be loaded ({"HTTP "+str(status) if status else detail}). {cause}. Check DATA_GOV_IN_API_KEY, MARKET_RESOURCE_ID, dataset permissions and Render outbound HTTPS/DNS.'
        else: error='Live mandi data is not connected yet. Add DATA_GOV_IN_API_KEY and confirm MARKET_RESOURCE_ID in your hosting Environment settings. Prices will appear in this page; no external portal is required.'
        chart_rows=[]
        for r in rows:
            try:
                price=float(str(r.get('modal_price','')).replace(',','').strip())
                if price>0: chart_rows.append((str(r.get('commodity',''))[:24]+' · '+str(r.get('market',''))[:20],price))
            except (TypeError,ValueError): pass
        states=['Andhra Pradesh','Arunachal Pradesh','Assam','Bihar','Chhattisgarh','Goa','Gujarat','Haryana','Himachal Pradesh','Jharkhand','Karnataka','Kerala','Madhya Pradesh','Maharashtra','Manipur','Meghalaya','Mizoram','Nagaland','Odisha','Punjab','Rajasthan','Sikkim','Tamil Nadu','Telangana','Tripura','Uttar Pradesh','Uttarakhand','West Bengal']
        districts=['Bagalkot','Ballari','Belagavi','Bengaluru Rural','Bengaluru Urban','Bidar','Chamarajanagar','Chikkaballapur','Chikkamagaluru','Chitradurga','Dakshina Kannada','Davanagere','Dharwad','Gadag','Hassan','Haveri','Kalaburagi','Kodagu','Kolar','Koppal','Mandya','Mysuru','Raichur','Ramanagara','Shivamogga','Tumakuru','Udupi','Uttara Kannada','Vijayanagara','Vijayapura','Yadgir']
        body="""<div class='photo-banner' style=\"background-image:url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=1500&q=85')\"><div><span class='small text-uppercase'>INDIAN AGRICULTURE MARKETS</span><h2 class='mt-2 mb-1'>Mandi prices, right here.</h2><p>Search market arrivals and modal prices without leaving SmartAgro.</p></div></div><div class='cardx mb-3'><h5>Live mandi prices · Government of India data</h5><p class='muted'>Filter live arrivals and modal prices inside SmartAgro. Defaults to your saved district. If the provider cannot be reached, the message below distinguishes connection, access and filter issues.</p><form class='row g-3 market-filter'><div class='col-md-4 col-lg-3'><label>Commodity</label><select class='form-select' name='commodity'><option value=''>All commodities</option>{% for c in ['Arecanut','Bajra','Banana','Beans','Black gram','Chilli','Coconut','Cotton','Groundnut','Maize','Onion','Paddy','Potato','Ragi','Red gram','Rice','Soybean','Sugarcane','Tomato','Turmeric','Wheat'] %}<option value='{{c}}' {% if commodity|lower==c|lower %}selected{% endif %}>{{c}}</option>{% endfor %}</select></div><div class='col-md-4 col-lg-3'><label>State</label><select class='form-select' name='state' id='marketState' required>{% for st in states %}<option value='{{st}}' {% if state|lower==st|lower %}selected{% endif %}>{{st}}</option>{% endfor %}</select></div><div class='col-md-4 col-lg-3'><label>District</label><input class='form-control' name='district' id='marketDistrict' list='districtSuggestions' value='{{district}}' placeholder='All districts or type district'><datalist id='districtSuggestions'>{% for d in districts %}<option value='{{d}}'>{% endfor %}</datalist></div><div class='col-md-4 col-lg-3'><label>Market / APMC</label><input class='form-control' name='market' value='{{market}}' placeholder='Market name'></div><div class='col-md-4 col-lg-3'><label>Variety</label><input class='form-control' name='variety' value='{{variety}}' placeholder='Optional variety'></div><div class='col-md-4 col-lg-3'><label>Arrival from</label><input class='form-control' type='date' name='arrival_from' value='{{arrival_from}}'></div><div class='col-md-4 col-lg-3'><label>Arrival to</label><input class='form-control' type='date' name='arrival_to' value='{{arrival_to}}'></div><div class='col-md-4 col-lg-3'><label>Records per search</label><select class='form-select' name='limit'><option value='50' {% if limit==50 %}selected{% endif %}>50</option><option value='100' {% if limit==100 %}selected{% endif %}>100</option><option value='250' {% if limit==250 %}selected{% endif %}>250</option><option value='500' {% if limit==500 %}selected{% endif %}>500</option></select></div><div class='col-12 d-flex gap-2'><button class='btn btn-green'>🔎 Search mandi prices</button><a class='btn btn-outline-secondary' href='/market-prices'>Reset filters</a></div></form><small class='muted'>Provider-reported observations; check market and arrival date before trading.</small></div>{% if error %}<div class='alert alert-warning'>{{error}}</div>{% endif %}{% if rows %}<div class='cardx table-responsive'><table class='table'><tr><th>Market</th><th>Commodity</th><th>Min ₹/qtl</th><th>Max ₹/qtl</th><th>Modal ₹/qtl</th><th>Date</th></tr>{% for r in rows %}<tr><td>{{r.get('market','')}}</td><td>{{r.get('commodity','')}} / {{r.get('variety','')}}</td><td>{{r.get('min_price','')}}</td><td>{{r.get('max_price','')}}</td><td>{{r.get('modal_price','')}}</td><td>{{r.get('arrival_date','')}}</td></tr>{% endfor %}</table></div>{% elif not error %}<div class='cardx text-center py-5'><h5>No mandi observations found</h5><p class='muted'>Try removing the commodity or district filter.</p></div>{% endif %}{% if rows %}<div class='cardx mt-3'><div class='d-flex justify-content-between align-items-center mb-2'><div><h5 class='mb-1'>Modal price comparison</h5><small class='muted'>Only provider-returned observations are charted · ₹ per quintal</small></div><span class='insight-chip'><span class='live-pulse'></span> Provider data</span></div><div class='market-chart'><canvas id='mandiChart' aria-label='Mandi modal price chart'></canvas></div></div><script>document.addEventListener('DOMContentLoaded',()=>{const el=document.getElementById('mandiChart');if(el&&window.Chart){new Chart(el,{type:'bar',data:{labels:{{chart_labels|tojson}},datasets:[{label:'Modal price ₹/quintal',data:{{chart_values|tojson}},backgroundColor:'#4c9a68',borderRadius:7}]},options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{beginAtZero:true,title:{display:true,text:'₹ per quintal'}},y:{grid:{display:false}}}}});}});</script>{% endif %}"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,rows=rows,error=error,commodity=commodity,state=state,district=district,states=states,districts=districts,market=market,variety=variety,arrival_from=arrival_from,arrival_to=arrival_to,limit=limit,chart_labels=[x[0] for x in chart_rows],chart_values=[x[1] for x in chart_rows]),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "yield-prediction":
        estimate=None; method='';
        if request.method=='POST':
            a=num(request.form.get('area'),.01,100000); b=num(request.form.get('baseline'),.01,100000); w=num(request.form.get('weather'),.3,1.3); sf=num(request.form.get('soil'),.3,1.2)
            if None not in (a,b,w,sf):
                modelpath=MODELS/'yield_model.joblib'
                try:
                    if modelpath.exists():
                        import joblib; estimate=float(joblib.load(modelpath).predict([[a,b,w,sf]])[0]); method='Installed local model; expected output unit is quintals.'
                    else: estimate=a*b*w*sf; method='Scenario estimate only: area × baseline yield × weather factor × soil factor. Not an ML prediction.'
                except Exception: flash('Installed yield model failed. Confirm its feature order and training target.','danger')
        body="""<div class='row g-3'><div class='col-lg-5'><div class='cardx'><h5>Yield estimate</h5><p class='muted'>Use local historic baseline yield. If models/yield_model.joblib exists, the compatible model is used; otherwise a transparent scenario calculation is shown.</p><form method='post'><input type='hidden' name='_csrf' value='{{csrf()}}'><label>Area (acres)</label><input class='form-control mb-2' name='area' type='number' min='.01' step='any' required><label>Baseline yield per acre (quintals)</label><input class='form-control mb-2' name='baseline' type='number' min='.01' step='any' required><label>Weather factor (0.3–1.3)</label><input class='form-control mb-2' name='weather' type='number' min='.3' max='1.3' step='.01' value='1'><label>Soil factor (0.3–1.2)</label><input class='form-control mb-3' name='soil' type='number' min='.3' max='1.2' step='.01' value='1'><button class='btn btn-green'>Estimate</button></form></div></div><div class='col-lg-7'><div class='cardx'><h5>Result</h5>{% if estimate is not none %}<h2 class='text-success'>{{'%.2f'|format(estimate)}} quintals</h2><p>{{method}}</p>{% else %}<p class='muted'>Enter farm values to calculate.</p>{% endif %}<hr><small>For real ML forecasts, train and validate a regional model with multi-season crop yield records. Expected feature order: area_acres, baseline_yield_per_acre, weather_factor, soil_factor.</small></div></div></div>"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,estimate=estimate,method=method),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "weeds":
        msg=None; image=None; diagnosis=None
        if request.method=="POST":
            try:
                image=save_image(request.files.get("photo"))
                model_path=MODELS/"weed_model.joblib"
                if model_path.exists():
                    import joblib, numpy as np
                    from PIL import Image
                    im=Image.open(UPLOADS/image).convert("RGB").resize((224,224))
                    model=joblib.load(model_path)
                    features=np.asarray(im,dtype="float32").reshape(1,-1)/255.0
                    if not hasattr(model,"predict_proba"): raise ValueError("Weed model must expose predict_proba.")
                    probs=model.predict_proba(features)[0]; idx=int(np.argmax(probs)); confidence=float(probs[idx]); label=str(model.classes_[idx])
                    if confidence>=0.65: diagnosis=f"Model screening: {label} ({confidence:.1%} confidence). Confirm species and growth stage with a local agronomist."
                    else: msg=f"Model abstained: confidence {confidence:.1%} is below the 65% threshold."
                else:
                    msg="Image uploaded successfully. The validated weed classifier is not installed yet (models/weed_model.joblib). Install a model trained with scripts/train_weed_model.py and a matching labelled dataset to enable species predictions. No species prediction has been fabricated."
            except Exception as exc: flash(str(exc),"danger")
        body="""<div class='row g-3'><div class='col-lg-5'><div class='cardx'><span class='badge text-bg-success mb-2'>IMAGE SCREENING</span><h5>Weed image assessment</h5><p class='muted'>Upload a clear image of the weed or affected crop area. A compatible, locally validated classifier is required for species-level output.</p><form method='post' enctype='multipart/form-data'><input type='hidden' name='_csrf' value='{{csrf()}}'><input class='form-control mb-3' type='file' name='photo' accept='image/*' capture='environment' required><button class='btn btn-green'>Assess image</button></form>{% if image %}<img class='img-fluid rounded mt-3' src='/uploads/{{image}}' alt='Uploaded weed image'>{% endif %}</div></div><div class='col-lg-7'><div class='cardx'><h5>Assessment</h5>{% if diagnosis %}<div class='alert alert-info'>{{diagnosis}}</div>{% elif msg %}<div class='alert alert-warning'>{{msg}}</div>{% else %}<p class='muted'>Your image assessment will appear here.</p>{% endif %}<hr><small class='muted'>Model contract: models/weed_model.joblib, predict_proba(), 224×224 RGB flattened input and class labels. Do not apply herbicide solely from an image classification.</small></div></div></div>"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,msg=msg,image=image,diagnosis=diagnosis),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "digital-twin":
        twin=None
        if request.method=="POST":
            area=num(request.form.get("area"),.01,100000); temp=num(request.form.get("temp"),-5,60); water=num(request.form.get("water"),0,100); soil=num(request.form.get("soil"),0,100); nutrient=num(request.form.get("nutrient"),0,100)
            if None not in (area,temp,water,soil,nutrient):
                # Transparent scenario index, not a calibrated crop-yield model.
                heat=max(0,min(1,(temp-28)/20)); water_gap=max(0,(70-water)/70); soil_gap=max(0,(65-soil)/65); nutrient_gap=max(0,(60-nutrient)/60)
                score=max(0,min(100,100-(heat*22+water_gap*32+soil_gap*24+nutrient_gap*22)*100/100))
                twin={"area":area,"score":round(score),"water_gap":round(water_gap*100),"heat":round(heat*100),"soil_gap":round(soil_gap*100),"nutrient_gap":round(nutrient_gap*100)}
            else: flash("Enter valid values for every field.","danger")
        body="""<div class='hero-panel mb-3'><span class='small text-uppercase' style='color:#c7e7cd'>SCENARIO LAB</span><h2 class='mt-2'>Your farm, in a digital workspace.</h2><p class='muted mb-0'>Adjust field assumptions and see a transparent management-screening score. Connect sensors and validate crop coefficients before treating it as a true digital twin.</p></div><div class='row g-3'><div class='col-lg-5'><div class='cardx'><h5>Farm scenario inputs</h5><form method='post'><input type='hidden' name='_csrf' value='{{csrf()}}'><label>Farm area (acres)</label><input class='form-control mb-2' name='area' type='number' min='.01' step='any' required><label>Average temperature (°C)</label><input class='form-control mb-2' name='temp' type='number' min='-5' max='60' step='any' value='27' required><label>Water availability (%)</label><input class='form-control mb-2' name='water' type='number' min='0' max='100' value='70' required><label>Soil condition (%)</label><input class='form-control mb-2' name='soil' type='number' min='0' max='100' value='65' required><label>Nutrient sufficiency (%)</label><input class='form-control mb-3' name='nutrient' type='number' min='0' max='100' value='60' required><button class='btn btn-green w-100'>Run farm scenario</button></form></div></div><div class='col-lg-7'><div class='cardx'><h5>Scenario dashboard</h5>{% if twin %}<div class='display-4 fw-bold text-success'>{{twin.score}}<small class='fs-6'> / 100</small></div><p class='muted'>Input-based farm condition screening score — not a measured sensor index or yield forecast.</p><div class='progress mb-3' style='height:12px'><div class='progress-bar bg-success' style='width:{{twin.score}}%'></div></div><div class='row g-2'>{% for label,val in [('Water gap',twin.water_gap),('Heat pressure',twin.heat),('Soil gap',twin.soil_gap),('Nutrient gap',twin.nutrient_gap)] %}<div class='col-6'><div class='p-3 rounded-3' style='background:#f1f7f1'><small class='muted'>{{label}}</small><h4>{{val}}%</h4></div></div>{% endfor %}</div>{% else %}<p class='muted py-5'>Enter your farm assumptions to explore a scenario.</p>{% endif %}<small class='muted d-block mt-3'>For calibrated simulation, connect field sensors and validated crop/soil coefficients.</small></div></div></div>"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,twin=twin),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "climate-risk":
        weather=None; error=None; farm=user_default_farm(uid); prof=one('SELECT district,state FROM users WHERE id=?',(uid,)); default_city=', '.join(x for x in (([farm['village'],farm['district'],farm['state']] if farm else [prof['district'],prof['state']]) if (farm or prof) else []) if x)
        if request.method=="POST":
            city=request.form.get("city","India").strip()[:80]; crop=request.form.get("crop","").strip()[:60]; stage=request.form.get("stage","").strip()[:60]
            try:
                import requests
                lat=num(request.form.get("lat"),-90,90); lon=num(request.form.get("lon"),-180,180)
                if lat is not None and lon is not None: place={"name":"Your current location","admin1":"GPS"}
                else:
                    geo=requests.get("https://geocoding-api.open-meteo.com/v1/search",params={"name":city,"count":1,"language":"en","format":"json"},timeout=15); geo.raise_for_status()
                    places=geo.json().get("results") or []
                    if not places: raise ValueError("Location not found. Try a nearby town or district name.")
                    place=places[0]; lat,lon=float(place["latitude"]),float(place["longitude"])
                fr=requests.get("https://api.open-meteo.com/v1/forecast",params={"latitude":lat,"longitude":lon,"current":"temperature_2m,relative_humidity_2m,precipitation,rain,showers,wind_speed_10m","daily":"temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max","forecast_days":3,"timezone":"auto"},timeout=15); fr.raise_for_status(); payload=fr.json()
                cur=payload.get("current",{}); daily=payload.get("daily",{}); temp=float(cur.get("temperature_2m",0)); humidity=float(cur.get("relative_humidity_2m",0)); wind=float(cur.get("wind_speed_10m",0))/3.6; rain=float(cur.get("precipitation",0)); probs=daily.get("precipitation_probability_max",[]) or [0]; max_t=daily.get("temperature_2m_max",[]) or [temp]; min_t=daily.get("temperature_2m_min",[]) or [temp]
                peak=max([float(x) for x in max_t if x is not None] or [temp]); wet=max([float(x) for x in probs if x is not None] or [0]); flags=[]; score=0
                if peak>=38: flags.append("Severe heat watch: protect sensitive crops, check irrigation timing and avoid heat-stress operations."); score+=3
                elif peak>=35: flags.append("High-temperature watch: monitor wilting and soil moisture."); score+=2
                if humidity>=85: flags.append("High humidity: scout for fungal symptoms and improve field ventilation where practical."); score+=2
                if wet>=70: flags.append("High rain probability in the forecast: check drainage and postpone spraying when conditions are unsuitable."); score+=2
                if wind>=8: flags.append("Strong wind watch: avoid drift-prone spraying and secure lightweight structures."); score+=1
                if rain>=20: flags.append("Recent/current heavy precipitation: inspect low areas for waterlogging."); score+=2
                if not flags: flags.append("No major threshold trigger in the current observation and short forecast. Continue routine field scouting.")
                level="High" if score>=5 else "Moderate" if score>=2 else "Low"
                weather={"city":place.get("name",city),"region":place.get("admin1",""),"crop":crop,"stage":stage,"temp":round(temp,1),"humidity":round(humidity),"wind":round(wind,1),"rain":round(rain,1),"peak":round(peak,1),"rainchance":round(wet),"flags":flags,"level":level,"days":daily.get("time",[])[:3],"max_temps":[round(float(x),1) for x in (daily.get("temperature_2m_max",[]) or [])[:3] if x is not None],"min_temps":[round(float(x),1) for x in (daily.get("temperature_2m_min",[]) or [])[:3] if x is not None],"rain_probs":[round(float(x)) for x in (daily.get("precipitation_probability_max",[]) or [])[:3] if x is not None],"lat":lat,"lon":lon,"description":"Open-Meteo current conditions + 3-day outlook"}
            except ValueError as ex: error=str(ex)
            except Exception: log.exception("Climate forecast lookup failed"); error="Weather service could not be reached. Check the location spelling and internet access, then retry."
        body="""<link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'><div class='photo-banner' style=\"background-image:url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=1500&q=85')\"><div><span class='small text-uppercase'>WEATHER INTELLIGENCE · 3-DAY OUTLOOK</span><h2 class='mt-2 mb-1'>Climate risk, before it reaches your crop.</h2><p>Location-based weather screening with no paid weather API key required.</p></div></div><div class='row g-3'><div class='col-lg-5'><div class='cardx'><h5>Assess your farm</h5><p class='muted'>Uses Open-Meteo current conditions and a short forecast. Risk is a transparent weather-threshold screen, not a seasonal forecast or disease diagnosis.</p><form method='post' action='/climate-risk' id='climateForm'><input type='hidden' name='_csrf' value='{{csrf()}}'><input type='hidden' name='lat' id='clat'><input type='hidden' name='lon' id='clon'><label>Farm village / district</label><input class='form-control mb-2' name='city' value='{{default_city}}' placeholder='e.g. Mysuru (or use GPS)'><label>Crop</label><input class='form-control mb-2' name='crop' placeholder='e.g. tomato'><label>Crop stage</label><select class='form-select mb-3' name='stage'><option>Vegetative</option><option>Flowering</option><option>Fruiting</option><option>Harvest</option></select><button class='btn btn-outline-success w-100 mb-2' type='button' id='climateGPS'>Use current location</button><button class='btn btn-green w-100'>Assess climate risk</button></form></div></div><div class='col-lg-7'><div class='cardx'><h5>Climate watch</h5>{% if error %}<div class='alert alert-warning'>{{error}}</div>{% endif %}{% if weather %}<div class='d-flex justify-content-between align-items-start'><div><div class='muted'>{{weather.city}}{% if weather.region %}, {{weather.region}}{% endif %} · {{weather.description}}</div><div class='metric'>{{weather.temp}}°C</div><div class='muted'>3-day high {{weather.peak}}°C · rain probability {{weather.rainchance}}%</div></div><div class='text-end'><span class='badge text-bg-{{"danger" if weather.level=="High" else "warning" if weather.level=="Moderate" else "success"}}'>{{weather.level}} weather risk</span><div class='mt-2 fw-bold'>{{weather.crop or 'Crop not specified'}}</div><div class='muted'>{{weather.stage}}</div></div></div><div class='row g-2 my-3'><div class='col-4'><div class='p-3 rounded-3 bg-light'><small>Humidity</small><h5>{{weather.humidity}}%</h5></div></div><div class='col-4'><div class='p-3 rounded-3 bg-light'><small>Wind</small><h5>{{weather.wind}} m/s</h5></div></div><div class='col-4'><div class='p-3 rounded-3 bg-light'><small>Rain now</small><h5>{{weather.rain}} mm</h5></div></div></div><div class='row g-3 mt-1'><div class='col-md-6'><h6>3-day temperature outlook</h6><div style='height:210px'><canvas id='climateForecastChart' aria-label='Three day temperature forecast'></canvas></div></div><div class='col-md-6'><h6>Farm location map</h6><div id='climateMap' class='weather-map'></div><small class='muted'>Map marker uses the weather provider's geocoded location.</small></div></div>{% for flag in weather.flags %}<div class='alert alert-info py-2 mt-2'>{{flag}}</div>{% endfor %}<div class='small muted'>Forecast days: {{weather.days|join(' · ')}}</div><script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script><script>document.addEventListener('DOMContentLoaded',()=>{const gps=document.getElementById('climateGPS');if(gps)gps.onclick=()=>navigator.geolocation.getCurrentPosition(p=>{document.getElementById('clat').value=p.coords.latitude;document.getElementById('clon').value=p.coords.longitude;document.querySelector('#climateForm [name=city]').value='GPS location';document.getElementById('climateForm').submit()},()=>alert('Allow location access or enter your district.'));const w={{weather|tojson}};const c=document.getElementById('climateForecastChart');if(c&&window.Chart){new Chart(c,{type:'line',data:{labels:w.days,datasets:[{label:'Max °C',data:w.max_temps,borderColor:'#e49b3e',backgroundColor:'#e49b3e22',fill:true,tension:.35},{label:'Min °C',data:w.min_temps,borderColor:'#4d8eb8',backgroundColor:'#4d8eb822',fill:true,tension:.35}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'bottom'}},scales:{y:{title:{display:true,text:'°C'}}}}});}const m=document.getElementById('climateMap');if(m&&window.L){const map=L.map(m).setView([w.lat,w.lon],10);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© OpenStreetMap'}).addTo(map);L.marker([w.lat,w.lon]).addTo(map).bindPopup(w.city+' · '+w.region).openPopup();}});</script>{% else %}<p class='muted py-5'>Enter your farm location to retrieve current conditions and a 3-day outlook.</p>{% endif %}<small class='muted d-block mt-3'>Weather screening only. Validate crop-specific actions with local KVK/agricultural extension advice.</small></div></div></div>"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,weather=weather,error=error,default_city=default_city),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "insurance":
        screening=None
        if request.method=="POST":
            state=request.form.get("state","").strip(); crop=request.form.get("crop","").strip(); season=request.form.get("season","").strip(); land=num(request.form.get("land"),.01,100000); farmer=request.form.get("farmer_type","")
            if state and crop and season and land is not None:
                screening={"state":state,"crop":crop,"season":season,"land":land,"farmer":farmer}
            else: flash("Complete the required fields with a valid land area.","warning")
        body="""<div class='row g-3'><div class='col-lg-5'><div class='cardx'><h5>Crop insurance readiness check</h5><p class='muted'>Organise details before checking the current notified crop, area, enrolment dates and premium with the official scheme portal.</p><form method='post'><input type='hidden' name='_csrf' value='{{csrf()}}'><label>State</label><input class='form-control mb-2' name='state' value='Karnataka' required><label>Crop</label><input class='form-control mb-2' name='crop' required><label>Season</label><select class='form-select mb-2' name='season'><option>Kharif</option><option>Rabi</option><option>Summer</option></select><label>Land area (acres)</label><input class='form-control mb-2' name='land' type='number' min='.01' step='any' required><label>Farmer category</label><select class='form-select mb-3' name='farmer_type'><option>Owner cultivator</option><option>Tenant / sharecropper</option><option>Other</option></select><button class='btn btn-green w-100'>Prepare my checklist</button></form></div></div><div class='col-lg-7'><div class='cardx'><h5>Application checklist</h5>{% if screening %}<div class='alert alert-success'>Details prepared for {{screening.crop}}, {{screening.season}} · {{screening.state}}.</div>{% endif %}<ul class='list-group list-group-flush'><li class='list-group-item'>Confirm crop and area are notified for your district and season.</li><li class='list-group-item'>Check enrolment window and premium on the official portal.</li><li class='list-group-item'>Keep land records / tenancy documents, bank details and identity documents ready as applicable.</li><li class='list-group-item'>For crop loss, notify the insurer / designated channel within the applicable deadline.</li></ul><a class='btn btn-green mt-3' href='https://pmfby.gov.in/' target='_blank' rel='noopener'>Open PMFBY official portal ↗</a><p class='muted small mt-3'>This is a preparation checklist, not an eligibility decision, policy quote or claim approval.</p></div></div></div>"""
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,screening=screening),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module == "storage":
        if request.method == "POST":
            action = request.form.get("action", "add")
            if action == "delete":
                q("DELETE FROM stock WHERE id=? AND user_id=?", (request.form.get("stock_id"), uid))
                flash("Stock record deleted.", "success")
                return redirect(url_for("storage"))
            crop = request.form.get("crop", "").strip()
            qty = num(request.form.get("quantity"), 0.0001, 1e9)
            farm_id = request.form.get("farm_id") or None
            if farm_id and not owned_farm(farm_id): abort(404)
            if not crop or qty is None:
                flash("Enter a crop name and a positive quantity.", "danger")
            else:
                q("INSERT INTO stock(user_id,farm_id,crop,quantity,unit,location,harvest_date,notes) VALUES(?,?,?,?,?,?,?,?)",
                  (uid, farm_id, crop, qty, request.form.get("unit", "kg"), request.form.get("location", "").strip(), request.form.get("harvest_date") or None, request.form.get("notes", "").strip()))
                flash("Harvest stock saved.", "success")
                return redirect(url_for("storage"))
        records = allrows("SELECT stock.*,farms.name farm_name FROM stock LEFT JOIN farms ON farms.id=stock.farm_id WHERE stock.user_id=? ORDER BY stock.id DESC", (uid,))
        body = '''<div class="row g-3"><div class="col-lg-5"><div class="cardx"><h5>Add harvest stock</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Crop / commodity</label><input class="form-control mb-2" name="crop" required maxlength="100"><label>Quantity</label><input class="form-control mb-2" type="number" min="0.0001" step="any" name="quantity" required><label>Unit</label><select class="form-select mb-2" name="unit"><option>kg</option><option>quintal</option><option>tonne</option><option>bags</option><option>litre</option></select><label>Farm</label><select class="form-select mb-2" name="farm_id"><option value="">Not linked</option>{% for f in farms %}<option value="{{f.id}}">{{f.name}}</option>{% endfor %}</select><label>Storage location</label><input class="form-control mb-2" name="location"><label>Harvest date</label><input class="form-control mb-2" type="date" name="harvest_date"><label>Notes</label><textarea class="form-control mb-3" name="notes" rows="2"></textarea><button class="btn btn-green">Save stock</button></form></div></div><div class="col-lg-7"><div class="cardx"><h5>My stored produce</h5>{% if records %}<div class="table-responsive"><table class="table"><thead><tr><th>Crop</th><th>Quantity</th><th>Farm / location</th><th></th></tr></thead><tbody>{% for r in records %}<tr><td>{{r.crop}}<div class="muted">{{r.harvest_date or ''}}</div></td><td>{{r.quantity}} {{r.unit}}</td><td>{{r.farm_name or '—'}}<div class="muted">{{r.location or ''}}</div></td><td><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="action" value="delete"><input type="hidden" name="stock_id" value="{{r.id}}"><button class="btn btn-sm btn-outline-danger">Delete</button></form></td></tr>{% endfor %}</tbody></table></div>{% else %}<p class="muted">No stock recorded yet.</p>{% endif %}</div></div></div><p class="muted mt-3">Record keeping only: storage-loss alerts, grading and warehouse sensor integrations are not connected.</p>'''
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,farms=farms,records=records),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    if module in ("seed", "rotation", "intercropping"):
        rotation_advice=[]
        if module=='rotation' and request.method=='POST' and request.form.get('action')=='generate':
            prev=request.form.get('previous_crop','').strip().lower(); season=request.form.get('season','Kharif'); water=request.form.get('water','Moderate'); district=request.form.get('region','').strip(); weather_note='Forecast not available; shortlist uses season, water and previous crop.'; rain7=None; max7=None
            if not district:
                prof=one('SELECT district,state FROM users WHERE id=?',(uid,)); district=', '.join(x for x in ([prof['district'],prof['state']] if prof else []) if x)
            try:
                import requests
                if district:
                    gg=requests.get('https://geocoding-api.open-meteo.com/v1/search',params={'name':district,'count':1,'language':'en','format':'json'},timeout=10); gg.raise_for_status(); pp=(gg.json().get('results') or [])
                    if pp:
                        ff=requests.get('https://api.open-meteo.com/v1/forecast',params={'latitude':pp[0]['latitude'],'longitude':pp[0]['longitude'],'daily':'precipitation_sum,temperature_2m_max','forecast_days':7,'timezone':'auto'},timeout=10); ff.raise_for_status(); dd=ff.json().get('daily',{}); rain7=round(sum(float(x or 0) for x in dd.get('precipitation_sum',[])),1); temps=[float(x) for x in dd.get('temperature_2m_max',[]) if x is not None]; max7=round(max(temps),1) if temps else None; weather_note=f"7-day Open-Meteo outlook for {pp[0].get('name',district)}: {rain7} mm forecast rain; maximum temperature {max7 if max7 is not None else 'not available'}°C."
            except Exception:
                log.exception('Crop rotation forecast lookup failed')
            family={'rice':'cereal','maize':'cereal','sorghum':'cereal','ragi':'cereal','wheat':'cereal','tomato':'solanaceae','potato':'solanaceae','chilli':'solanaceae','brinjal':'solanaceae','groundnut':'legume','soybean':'legume','green gram':'legume','black gram':'legume','pigeon pea':'legume','cotton':'fiber','sugarcane':'perennial'}
            prevfam=family.get(prev,'unknown')
            candidates=[('Green gram','legume','Kharif / Rabi','Low to moderate'),('Black gram','legume','Kharif / Rabi','Low to moderate'),('Maize','cereal','Kharif / Rabi','Moderate'),('Ragi','cereal','Kharif / Rabi','Moderate'),('Sorghum','cereal','Kharif / Rabi','Low to moderate'),('Sunflower','oilseed','Rabi / Summer','Moderate'),('Sesame','oilseed','Kharif / Summer','Low'),('Cowpea','legume','Kharif / Summer','Low')]
            rotation_advice=[{'crop':c,'why':('Different crop family from previous crop' if fam!=prevfam else 'Consider another family to reduce repeated-family pressure') + (f'; forecast context: {rain7} mm rain / 7 days' if rain7 is not None else ''),'water':w,'season':ss} for c,fam,ss,w in candidates if fam!=prevfam and (season.lower() in ss.lower() or season=='Year-round') and (water!='Low' or 'Low' in w)][:5]
            if not rotation_advice: rotation_advice=[{'crop':'Green gram','why':'Legume option for rotation consideration; verify local sowing window','water':'Low to moderate','season':'Kharif / Rabi'}]
        if request.method == "POST" and request.form.get('action')!='generate':
            farm_id = request.form.get("farm_id") or None
            if farm_id and not owned_farm(farm_id): abort(404)
            crop = request.form.get("crop", "").strip()
            if not crop:
                flash("Enter a crop name to save this plan.", "danger")
            else:
                details = {k: request.form.get(k, "").strip() for k in ("season", "previous_crop", "next_crop", "companion", "region", "notes")}
                q("INSERT INTO farm_plans(user_id,farm_id,plan_type,title,details,created_at) VALUES(?,?,?,?,?,?)",
                  (uid, farm_id, module, crop, json.dumps(details, ensure_ascii=False), stamp()))
                flash("Farm plan saved.", "success")
                return redirect(url_for({"seed":"seed","rotation":"rotation","intercropping":"intercropping"}[module]))
        plans = allrows("SELECT farm_plans.*,farms.name farm_name FROM farm_plans LEFT JOIN farms ON farms.id=farm_plans.farm_id WHERE farm_plans.user_id=? AND farm_plans.plan_type=? ORDER BY farm_plans.id DESC", (uid,module))
        if module == "seed":
            heading="Seed planning record"; intro="Record crop, season and local variety research. Use certified seed sources and verify variety suitability with KVK or the state agriculture department; this app does not rank unverified brands or varieties."
            fields='''<label>Season</label><select class="form-select mb-2" name="season"><option>Kharif</option><option>Rabi</option><option>Summer</option><option>Perennial</option></select><label>Region / district</label><input class="form-control mb-2" name="region"><label>Variety research notes</label><textarea class="form-control mb-2" name="notes"></textarea>'''
        elif module == "rotation":
            heading="Smart crop rotation planner"; intro="Generate a transparent rotation shortlist using previous crop family, current season, farm water availability and a 7-day Open-Meteo rainfall/temperature outlook when location lookup succeeds. Validate local sowing windows with KVK before planting."
            fields='''<label>Previous crop</label><input class="form-control mb-2" name="previous_crop"><label>Planned next crop</label><input class="form-control mb-2" name="next_crop"><label>Season</label><select class="form-select mb-2" name="season"><option>Kharif</option><option>Rabi</option><option>Summer</option></select><label>Water availability</label><select class="form-select mb-2" name="water"><option>Low</option><option selected>Moderate</option><option>High</option></select><label>District / location</label><input class="form-control mb-2" name="region"><label>Notes</label><textarea class="form-control mb-2" name="notes"></textarea>''' 
        else:
            heading="Intercropping plan"; intro="Record a proposed companion crop and discuss row spacing, maturity, water and nutrient competition with local extension guidance before planting."
            fields='''<label>Companion crop</label><input class="form-control mb-2" name="companion"><label>Season</label><input class="form-control mb-2" name="season"><label>Planting / spacing notes</label><textarea class="form-control mb-2" name="notes"></textarea>'''
        body='''{% if heading.startswith('Smart crop') %}<div class="cardx mb-3"><h5>Generate next-crop shortlist</h5><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="action" value="generate"><div class="row g-2"><div class="col-md-3"><label>Previous crop</label><input class="form-control" name="previous_crop" required placeholder="e.g. rice"></div><div class="col-md-3"><label>Coming season</label><select class="form-select" name="season"><option>Kharif</option><option>Rabi</option><option>Summer</option></select></div><div class="col-md-3"><label>Water</label><select class="form-select" name="water"><option>Low</option><option selected>Moderate</option><option>High</option></select></div><div class="col-md-3"><label>District</label><input class="form-control" name="region" placeholder="Your district"></div></div><button class="btn btn-green mt-3">Generate crop rotation</button></form>{% if rotation_advice %}<hr><h6>Suggested next crops</h6><p class='muted small'>{{weather_note}}</p><div class="row g-2">{% for a in rotation_advice %}<div class="col-md-6 col-xl-4"><div class="cardx h-100 p-2 crop-suggestion"><img class="w-100 rounded-3 mb-2" style="height:130px;object-fit:cover" src="{{ {'Green gram':'https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=700&q=80','Black gram':'https://images.unsplash.com/photo-1499529112087-3cb3b73d9e6?auto=format&fit=crop&w=700&q=80','Maize':'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=700&q=80','Ragi':'https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=700&q=80','Sorghum':'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=700&q=80','Sunflower':'https://images.unsplash.com/photo-1470252649378-9c29740c9fa8?auto=format&fit=crop&w=700&q=80','Sesame':'https://images.unsplash.com/photo-1499529112087-3cb3b73d9e6?auto=format&fit=crop&w=700&q=80','Cowpea':'https://images.unsplash.com/photo-1499529112087-3cb3b73d9e6?auto=format&fit=crop&w=700&q=80'}.get(a.crop,'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=700&q=80')}}" alt="{{a.crop}} crop photograph"><div class="p-2"><b>{{a.crop}}</b><div class="muted small">{{a.why}}</div><div class="muted small">Season: {{a.season}} · Water: {{a.water}}</div></div></div></div>{% endfor %}</div><small class="muted">Rule-based shortlist, not a weather forecast or yield guarantee. Verify local sowing windows with KVK.</small>{% endif %}</div>{% endif %}<div class="row g-3"><div class="col-lg-5"><div class="cardx"><h5>{{heading}}</h5><p class="muted">{{intro}}</p><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Primary crop</label><input class="form-control mb-2" name="crop" required><label>Farm</label><select class="form-select mb-2" name="farm_id"><option value="">Not linked</option>{% for f in farms %}<option value="{{f.id}}">{{f.name}}</option>{% endfor %}</select>{{fields|safe}}<button class="btn btn-green">Save plan</button></form></div></div><div class="col-lg-7"><div class="cardx"><h5>Saved plans</h5>{% for p in plans %}<div class="border-bottom py-2"><b>{{p.title}}</b><div class="muted">{{p.farm_name or 'No farm linked'}} · {{p.created_at}}</div><pre class="small text-wrap mb-1">{{p.details}}</pre></div>{% else %}<p class="muted">No plans saved yet.</p>{% endfor %}</div></div></div>'''
        return render_template_string(BASE_HTML,title=title,body=render_template_string(body,heading=heading,intro=intro,fields=fields,farms=farms,plans=plans,rotation_advice=rotation_advice,weather_note=locals().get('weather_note',''),csrf=csrf),nav=NAV,endpoints=ENDPOINTS,user=current_user())

    # Models, public market feeds and official catalogues are intentionally not faked.
    descriptions = {
      "weeds":("Weed detection model status","No validated weed classifier is installed. Add models/weed_model.joblib trained with scripts/train_weed_model.py and a labelled local dataset. Image upload alone cannot identify weed species safely; no herbicide advice will be generated without a validated model."),
      "yield-prediction":("Yield prediction model status","No validated local yield dataset or trained regression model is installed. Numerical yield forecasts are therefore disabled."),
      "market-prices":("Live mandi data status","Live prices require a supported provider, market mapping and API credentials. No sample values are displayed as current prices."),
      "government-schemes":("Official scheme information","Scheme eligibility and deadlines change. Verify details on official government portals; this application does not determine eligibility."),
      "digital-twin":("Digital farm simulation","A calibrated digital twin requires plot geometry, sensor data and validated crop coefficients. This workspace does not fabricate measurements."),
      "climate-risk":("Climate risk status","Location-specific risk requires reliable forecast data and crop-stage models. Configure weather data before using a forecast-based workflow."),
      "insurance":("Crop insurance information","This is an educational information page. Premiums, enrolment windows, eligibility and claims are decided by the applicable insurer and scheme."),
    }
    heading, description = descriptions[module]
    body='''<div class="cardx"><h5>{{heading}}</h5><p>{{description}}</p><div class="alert alert-warning mb-0">Status: external data or validated model not configured. The application will not display invented predictions or live values.</div></div>'''
    return render_template_string(BASE_HTML,title=title,body=render_template_string(body,heading=heading,description=description),nav=NAV,endpoints=ENDPOINTS,user=current_user())


@app.route('/satellite-mapping', methods=['GET','POST'])
@login_required
def satellite_mapping():
    uid=session['uid']; farms=allrows('SELECT id,name FROM farms WHERE user_id=?',(uid,)); saved=allrows('SELECT farm_plots.*,farms.name farm_name FROM farm_plots LEFT JOIN farms ON farms.id=farm_plots.farm_id WHERE farm_plots.user_id=? ORDER BY farm_plots.id DESC',(uid,))
    if request.method=='POST':
        try:
            fid=request.form.get('farm_id') or None
            if fid and not owned_farm(fid): abort(404)
            geo=json.loads(request.form['geojson']); pts=geo['coordinates'][0]
            if geo.get('type')!='Polygon' or len(pts)<4 or len(pts)>1000: raise ValueError()
            import math
            rad=6378137; total=sum(math.radians(pts[i+1][0]-pts[i][0])*(2+math.sin(math.radians(pts[i][1]))+math.sin(math.radians(pts[i+1][1]))) for i in range(len(pts)-1)); acres=abs(total)*rad*rad/2/4046.8564224
            if not 0<acres<100000: raise ValueError()
            q('INSERT INTO farm_plots(user_id,farm_id,name,geojson,area_acres,created_at) VALUES(?,?,?,?,?,?)',(uid,fid,request.form.get('name','Mapped plot')[:100],json.dumps(geo),acres,stamp())); flash(f'Boundary saved; calculated area {acres:.3f} acres. Verify against official survey records.','success'); return redirect(url_for('satellite_mapping'))
        except Exception: flash('Invalid boundary. Draw a closed polygon and retry.','danger')
    body="""<div class='cardx mb-3'><h5>Satellite land mapping</h5><p class='muted'>Switch between satellite imagery and street map, then draw your farm boundary. This is user-drawn mapping, not automatic cadastral parcel detection or a legal survey.</p><div class='row g-2'><div class='col-md-4'><label>Plot name</label><input id='pn' class='form-control' value='My plot'></div><div class='col-md-4'><label>Farm</label><select id='fid' class='form-select'><option value=''>Not linked</option>{% for f in farms %}<option value='{{f.id}}'>{{f.name}}</option>{% endfor %}</select></div><div class='col-md-4 d-flex align-items-end'><button id='save' class='btn btn-green w-100'>Save boundary</button></div></div><div class='row g-2 mt-2'><div class='col-md-8'><input id='mapsearch' class='form-control' placeholder='Search village, town or any address'></div><div class='col-md-2'><button type='button' id='findplace' class='btn btn-outline-success w-100'>Search</button></div><div class='col-md-2'><button type='button' id='myloc' class='btn btn-outline-success w-100'>My location</button></div></div><div id='map' style='height:470px;border-radius:12px;margin-top:14px'></div><p class='mt-2'>Area: <b id='area'>Draw a polygon</b></p><form id='f' method='post'><input type='hidden' name='_csrf' value='{{csrf()}}'><input type='hidden' name='name' id='n'><input type='hidden' name='farm_id' id='fi'><input type='hidden' name='geojson' id='gj'></form></div><div class='cardx'><h5>Saved boundaries</h5>{% for p in saved %}<p class='border-bottom pb-2'><b>{{p.name}}</b> · {{'%.3f'|format(p.area_acres)}} acres · {{p.farm_name or 'Unlinked farm'}}</p>{% else %}<p class='muted'>No boundaries saved.</p>{% endfor %}</div><link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'><link rel='stylesheet' href='https://cdnjs.cloudflare.com/ajax/libs/leaflet.draw/1.0.4/leaflet.draw.css'><script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script><script src='https://cdnjs.cloudflare.com/ajax/libs/leaflet.draw/1.0.4/leaflet.draw.js'></script><script>(function(){let m=L.map('map').setView([15.3,75.7],7),s=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{attribution:'Tiles © Esri'}),o=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'});s.addTo(m);L.control.layers({'Satellite':s,'Street':o}).addTo(m);let g=new L.FeatureGroup().addTo(m);m.addControl(new L.Control.Draw({draw:{polygon:{allowIntersection:false},rectangle:false,circle:false,circlemarker:false,marker:false,polyline:false},edit:{featureGroup:g}}));m.on(L.Draw.Event.CREATED,e=>{g.clearLayers();g.addLayer(e.layer);let a=e.layer.getLatLngs()[0],v=0,R=6378137;for(let i=0;i<a.length;i++){let p=a[i],n=a[(i+1)%a.length];v+=(n.lng-p.lng)*Math.PI/180*(2+Math.sin(p.lat*Math.PI/180)+Math.sin(n.lat*Math.PI/180));}document.getElementById('area').textContent=(Math.abs(v)*R*R/2/4046.8564).toFixed(3)+' acres';});document.getElementById('findplace').onclick=async()=>{let q=document.getElementById('mapsearch').value.trim();if(!q)return;try{let r=await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&q='+encodeURIComponent(q));let a=await r.json();if(!a.length){alert('Address not found. Try a village or district name.');return;}m.setView([+a[0].lat,+a[0].lon],16);L.marker([+a[0].lat,+a[0].lon]).addTo(m).bindPopup(a[0].display_name).openPopup();}catch(e){alert('Address search is temporarily unavailable.');}};document.getElementById('myloc').onclick=()=>navigator.geolocation.getCurrentPosition(p=>m.setView([p.coords.latitude,p.coords.longitude],17),()=>alert('Allow location access in your browser.'));document.getElementById('save').onclick=()=>{let l=g.getLayers()[0];if(!l){alert('Draw a boundary first');return;}document.getElementById('n').value=document.getElementById('pn').value;document.getElementById('fi').value=document.getElementById('fid').value;document.getElementById('gj').value=JSON.stringify(l.toGeoJSON().geometry);document.getElementById('f').submit();};})();</script>"""
    return render_template_string(BASE_HTML,title='Satellite Land Mapping',body=render_template_string(body,farms=farms,saved=saved),nav=NAV,endpoints=ENDPOINTS,user=current_user())

# ---------- Location-based climate history and seasonal outlook ----------
_GW_CLIMATE_CACHE = {}
_GW_CLIMATE_CACHE_TTL = 60 * 30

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
                gr=requests.get('https://nominatim.openstreetmap.org/search',params={'q':place,'format':'jsonv2','limit':1},headers={'User-Agent':'SmartAgroAI/3.7 (location climate dashboard)'},timeout=12)
                gr.raise_for_status(); found=gr.json()
                if found: lat=float(found[0]['lat']); lon=float(found[0]['lon']); place=found[0].get('display_name',place)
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
        archive=requests.get('https://archive-api.open-meteo.com/v1/archive',params={
            'latitude':lat,'longitude':lon,'start_date':hist_start.isoformat(),'end_date':hist_end.isoformat(),
            'hourly':'precipitation,relative_humidity_2m','timezone':'auto','models':'best_match'
        },timeout=35)
        archive.raise_for_status()
        historical=_monthly_from_hourly(archive.json(),hist_start.strftime('%Y-%m'),hist_end.strftime('%Y-%m'))
        # ECMWF EC46/SEAS5 seasonal outlook. It is a model-based regional
        # outlook, not a deterministic local weather prediction.
        seasonal=requests.get('https://seasonal-api.open-meteo.com/v1/seasonal',params={
            'latitude':lat,'longitude':lon,'hourly':'precipitation,relative_humidity_2m',
            'forecast_days':183,'timezone':'auto','models':'ecmwf_seasonal_seamless','cell_selection':'land'
        },timeout=45)
        seasonal.raise_for_status()
        forecast=_monthly_from_hourly(seasonal.json())
        # Keep the six forecast months after the current month when present.
        next_month=_month_shift(this_month,1).strftime('%Y-%m')
        forecast=[x for x in forecast if x['month']>=next_month][:6]
        data={"location":{"name":place or f'{lat:.4f}, {lon:.4f}','latitude':lat,'longitude':lon},
            "historical":historical,"forecast":forecast,
            "sources":[{"name":"Open-Meteo Historical Weather API (ERA5/ERA5-Land reanalysis)","url":"https://open-meteo.com/en/docs/historical-weather-api","type":"historical_reanalysis"},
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
        return jsonify({"error":"Climate data provider is temporarily unavailable. Please retry later.","detail":str(exc)[:240]}),502
    except Exception:
        log.exception('Groundwater climate aggregation failed')
        return jsonify({"error":"Climate data could not be processed for this location."}),500


@app.route('/groundwater', methods=['GET','POST'])
@login_required
def groundwater():
    farm=user_default_farm(session["uid"]); observations=allrows("SELECT * FROM groundwater_observations WHERE user_id=? ORDER BY observation_date DESC,id DESC LIMIT 500",(session["uid"],)); loc=""; search_lat=num(request.values.get('lat'),-90,90); search_lon=num(request.values.get('lon'),-180,180)
    if request.method in ('POST','GET'):
        lat=search_lat; lon=search_lon; loc=request.values.get('place','').strip()
        if lat is not None and lon is not None: loc=f"{lat:.5f}, {lon:.5f}"
        elif not loc and farm: loc=", ".join(x for x in [farm['village'],farm['district'],farm['state']] if x)
        if not loc: flash("Share your location or enter a village / district.","warning")
    body="""<div class='cardx mb-3'><h5>Groundwater intelligence · mapped well observations</h5><p class='muted'>Search a place or use GPS. The map can show location and imported well measurements. Optical satellite imagery cannot directly measure groundwater depth; depth requires CGWB/well monitoring or geophysical survey data. Potential-zone layers are screening only.</p><form method='get' id='gwform'><input type='hidden' name='lat' id='glat'><input type='hidden' name='lon' id='glon'><div class='row g-2'><div class='col-md-8'><input class='form-control' name='place' placeholder='Village, address or district' value='{{loc}}'></div><div class='col-md-4'><button class='btn btn-green w-100'>Search location</button></div></div><button type='button' class='btn btn-outline-success mt-2' onclick="navigator.geolocation.getCurrentPosition(p=>{document.getElementById('glat').value=p.coords.latitude;document.getElementById('glon').value=p.coords.longitude;document.getElementById('gwform').submit()},()=>alert('Allow location access or search by address.'))">Use my current location</button></form></div>
<div class='cardx mb-3'><h5>Import groundwater monitoring CSV</h5><p class='muted small'>Required columns: latitude, longitude, depth_m. Optional: observation_date, well_name, source. Use real readings from a government monitoring dataset or a documented field survey.</p><form method='post' action='/groundwater/import' enctype='multipart/form-data'><input type='hidden' name='_csrf' value='{{csrf()}}'><input type='file' class='form-control mb-2' name='observations' accept='.csv,text/csv' required><button class='btn btn-outline-success'>Import readings</button></form></div>
<div class='cardx mb-3'><div class='d-flex flex-wrap justify-content-between align-items-center gap-2'><div><h5>Groundwater & satellite explorer</h5><p class='muted mb-0'>Explore terrain context and overlay verified monitoring-well readings. Satellite imagery does not directly measure groundwater depth.</p></div><a class='btn btn-outline-success btn-sm' href='https://bhuvan-app1.nrsc.gov.in' target='_blank' rel='noopener'>Open ISRO–NRSC Bhuvan layers ↗</a></div><div id='gwmap' style='height:420px;border-radius:12px;margin-top:14px'></div><small class='muted'>Satellite layer is for surface/terrain context. Actual groundwater depth must come from CGWB/state monitoring wells or field surveys.</small><details class='mt-3'><summary class='fw-bold text-success'>Bhuvan NRSC groundwater / thematic map portal</summary><p class='muted small mt-2'>The national Bhuvan portal may restrict embedding in third-party websites. If the map does not load below, use the Open Bhuvan button above.</p><iframe title='ISRO NRSC Bhuvan portal' src='https://bhuvan-app1.nrsc.gov.in' loading='lazy' referrerpolicy='strict-origin-when-cross-origin' style='width:100%;height:480px;border:1px solid var(--line);border-radius:14px' sandbox='allow-scripts allow-same-origin allow-forms allow-popups'></iframe></details></div>{% if observations %}<div class='cardx'><h5>Available well readings ({{observations|length}})</h5><div class='table-responsive mt-3'><table class='table table-sm'><thead><tr><th>Well</th><th>Depth below ground</th><th>Observation date</th><th>Source</th></tr></thead><tbody>{% for o in observations %}<tr><td>{{o.well_name or 'Monitoring point'}}</td><td>{{'%.2f'|format(o.depth_m)}} m</td><td>{{o.observation_date or 'Not provided'}}</td><td>{{o.source or 'User supplied'}}</td></tr>{% endfor %}</tbody></table></div><small class='muted'>Depths are shown as supplied in the CSV. Compare dates, measurement methods and well identifiers before making irrigation decisions.</small></div><link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'><script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script><script>const mm=L.map('gwmap').setView([15.3,75.7],6);const osm=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'});const sat=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{attribution:'Tiles © Esri'});osm.addTo(mm);L.control.layers({'Street map':osm,'Satellite imagery':sat}).addTo(mm);const searchLat={{search_lat|tojson}};const searchLon={{search_lon|tojson}};if(searchLat!==null&&searchLon!==null){mm.setView([searchLat,searchLon],13);L.marker([searchLat,searchLon]).addTo(mm).bindPopup('Selected location · no measured depth').openPopup();}const wells={{ observations|map(attribute='latitude')|list|tojson }};const pts={{ observations|map(attribute='longitude')|list|tojson }};const depths={{ observations|map(attribute='depth_m')|list|tojson }};const names={{ observations|map(attribute='well_name')|list|tojson }};const dates={{ observations|map(attribute='observation_date')|list|tojson }};let bounds=[];for(let i=0;i<wells.length;i++){let pt=[wells[i],pts[i]];bounds.push(pt);L.marker(pt).addTo(mm).bindPopup((names[i]||'Monitoring point')+' · '+depths[i]+' m · '+(dates[i]||'date not supplied'));}if(bounds.length)mm.fitBounds(bounds,{padding:[25,25]});const gf=document.getElementById('gwform');gf.addEventListener('submit',async e=>{const place=gf.querySelector('[name=place]').value.trim();if(!place)return;e.preventDefault();try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=json&q='+encodeURIComponent(place));const a=await r.json();if(a.length){mm.setView([+a[0].lat,+a[0].lon],12);L.marker([+a[0].lat,+a[0].lon]).addTo(mm).bindPopup(a[0].display_name).openPopup();}else alert('Location not found.');}catch(err){alert('Map search unavailable.');}});</script>{% else %}<div class='cardx muted'>No measured groundwater observations are available for this account yet. The map above remains available for GPS/address exploration. Import CGWB or verified field measurements to see actual depth values; no depth will be guessed.</div><link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'><script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script><script>document.addEventListener('DOMContentLoaded',()=>{const m=L.map('gwmap').setView([15.3,75.7],6);const osm=L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'});const sat=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{attribution:'Tiles © Esri'});osm.addTo(m);L.control.layers({'Street map':osm,'Satellite imagery':sat}).addTo(m);const slat={{search_lat|tojson}};const slon={{search_lon|tojson}};if(slat!==null&&slon!==null){m.setView([slat,slon],13);L.marker([slat,slon]).addTo(m).bindPopup('Selected location · no measured depth').openPopup();}const form=document.getElementById('gwform');form.addEventListener('submit',async e=>{const place=form.querySelector('[name=place]').value.trim();if(!place)return;e.preventDefault();try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=json&q='+encodeURIComponent(place));const a=await r.json();if(a.length){m.setView([+a[0].lat,+a[0].lon],12);L.marker([+a[0].lat,+a[0].lon]).addTo(m).bindPopup(a[0].display_name).openPopup();}else alert('Location not found.');}catch(err){alert('Map search unavailable.');}});});</script>{% endif %}"""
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
    cursor=date.today().replace(day=1)
    for _ in range(6):
        month_keys.insert(0,cursor.strftime('%b %Y'))
        cursor=(cursor.replace(day=1)-timedelta(days=1)).replace(day=1)
    month_values=[round(sum(monthly[k])/len(monthly[k]),2) if monthly.get(k) else None for k in month_keys]
    body += """<section class='cardx mt-3'><div class='d-flex flex-wrap justify-content-between align-items-center gap-2'><div><h5>Six-month groundwater intelligence</h5><p class='muted mb-0'>Monthly depth trend for the selected account's imported well observations.</p></div><span class='insight-chip'>Measured records only</span></div><div class='gw-chart mt-3'><canvas id='gwMonthlyChart' aria-label='Monthly groundwater depth chart'></canvas></div><div class='row g-2 mt-2'><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>Groundwater depth</small><b id='gwLatestDepth'>—</b><small>latest measured value</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>Rainfall history</small><b>Not connected</b><small>needs location climate data</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>Humidity history</small><b>Not connected</b><small>needs location climate data</small></div></div><div class='col-6 col-lg-3'><div class='gw-stat'><small class='muted'>6-month forecast</small><b>Unavailable</b><small>no verified forecast source configured</small></div></div></div><div class='alert alert-warning small mt-3 mb-0'>Only imported, dated well readings are plotted as measured groundwater depth. Missing months remain blank. Rainfall, humidity and future groundwater depth are not fabricated; connect a documented climate/seasonal forecast and local monitoring source to enable those monthly layers.</div></section><script>document.addEventListener('DOMContentLoaded',()=>{const labels={{month_keys|tojson}};const vals={{month_values|tojson}};const cv=document.getElementById('gwMonthlyChart');if(cv&&window.Chart){new Chart(cv,{type:'line',data:{labels,datasets:[{label:'Average depth below ground (m)',data:vals,borderColor:'#16834d',backgroundColor:'#79c68b33',fill:true,tension:.3,spanGaps:false,pointRadius:5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:true}},scales:{y:{reverse:true,title:{display:true,text:'Depth (m below ground level)'}},x:{grid:{display:false}}}}});}const v=vals.filter(x=>x!==null);if(v.length)document.getElementById('gwLatestDepth').textContent=v[v.length-1]+' m';});</script>"""
    return render_template_string(BASE_HTML,title='Groundwater Intelligence',body=render_template_string(body,observations=observations,loc=loc,search_lat=search_lat,search_lon=search_lon,month_keys=month_keys,month_values=month_values),nav=NAV,endpoints=ENDPOINTS,user=current_user())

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
@app.route('/services', methods=['GET','POST'])
@login_required
def services():
    uid=session['uid']; mine=allrows("SELECT * FROM service_providers WHERE user_id=? ORDER BY id DESC",(uid,))
    if request.method=='POST' and request.form.get('action')=='provider':
        name=request.form.get('name','').strip(); phone=request.form.get('phone','').strip(); typ=request.form.get('service_type','cold-storage')
        if not name or not phone: flash('Provider name and phone are required.','danger')
        else:
            q("INSERT INTO service_providers(user_id,name,service_type,phone,state,district,village,address,capacity,price,details,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(uid,name,typ,phone,request.form.get('state',''),request.form.get('district',''),request.form.get('village',''),request.form.get('address',''),request.form.get('capacity',''),request.form.get('price',''),request.form.get('details',''),stamp())); flash('Your service listing is published. Farmers can now send booking requests.','success'); return redirect(url_for('services'))
    typ=request.args.get('type','all'); district=request.args.get('district',(user_default_farm(uid)['district'] if user_default_farm(uid) else ''))[:80]
    sql="SELECT * FROM service_providers WHERE active=1"; args=[]
    if typ in ('cold-storage','harvester','tractor','other'): sql+=' AND service_type=?'; args.append(typ)
    if district: sql+=' AND lower(district) LIKE ?'; args.append('%'+district.lower()+'%')
    providers=allrows(sql+' ORDER BY id DESC',args); bookings=allrows("SELECT b.*,p.name provider,p.service_type FROM service_bookings b JOIN service_providers p ON p.id=b.provider_id WHERE b.user_id=? ORDER BY b.id DESC",(uid,))
    body="""<div class='cardx mb-3'><h5>Find cold storage and harvest machinery</h5><form class='row g-2'><div class='col-md-4'><select class='form-select' name='type'><option value='all'>All services</option><option value='cold-storage'>Cold storage</option><option value='harvester'>Harvester / combine</option><option value='tractor'>Tractor / equipment</option></select></div><div class='col-md-5'><input class='form-control' name='district' placeholder='District' value='{{district}}'></div><div class='col-md-3'><button class='btn btn-green w-100'>Search providers</button></div></form><p class='muted small mt-2'>Listings are supplied by registered operators. Availability and prices must be confirmed by the provider.</p></div><div class='row g-3'>{% for p in providers %}<div class='col-md-6'><div class='cardx h-100'><span class='badge text-bg-success'>{{p.service_type.replace('-',' ').title()}}</span><h5 class='mt-2'>{{p.name}}</h5><p>{{p.address or p.village or ''}} · {{p.district or ''}}, {{p.state or ''}}</p><p class='muted'>Capacity: {{p.capacity or 'Not provided'}} · Price: {{p.price or 'Contact provider'}}</p><p>Contact: {{p.phone}}</p><p>{{p.details or ''}}</p><form method='post' action='/services/book/{{p.id}}'><input type='hidden' name='_csrf' value='{{csrf()}}'><label>Required date</label><input class='form-control mb-2' type='date' name='service_date' required><label>Quantity / area</label><input class='form-control mb-2' name='quantity' placeholder='e.g. 3 acres / 10 tonnes'><label>Farm location</label><input class='form-control mb-2' name='location' placeholder='Village, address'><label>Notes</label><input class='form-control mb-2' name='notes' placeholder='Crop, time, other requirements'><button class='btn btn-green w-100'>Request booking in SmartAgro</button></form></div></div>{% else %}<div class='col-12'><div class='cardx muted'>No providers listed yet for this search. Invite local cold-storage owners and machinery operators to register below.</div></div>{% endfor %}</div><div class='cardx mt-4'><h5>Register as a service provider</h5><form method='post' class='row g-2'><input type='hidden' name='_csrf' value='{{csrf()}}'><input type='hidden' name='action' value='provider'><div class='col-md-6'><input class='form-control' name='name' placeholder='Business / operator name' required></div><div class='col-md-6'><input class='form-control' name='phone' placeholder='Contact phone' required></div><div class='col-md-4'><select class='form-select' name='service_type'><option value='cold-storage'>Cold storage</option><option value='harvester'>Harvester / combine</option><option value='tractor'>Tractor / equipment</option><option value='other'>Other</option></select></div><div class='col-md-4'><input class='form-control' name='state' placeholder='State'></div><div class='col-md-4'><input class='form-control' name='district' placeholder='District'></div><div class='col-md-4'><input class='form-control' name='village' placeholder='Village'></div><div class='col-md-8'><input class='form-control' name='address' placeholder='Full address'></div><div class='col-md-4'><input class='form-control' name='capacity' placeholder='Capacity / machine'></div><div class='col-md-4'><input class='form-control' name='price' placeholder='Price / rate'></div><div class='col-md-4'><input class='form-control' name='details' placeholder='Availability and details'></div><div class='col-12'><button class='btn btn-outline-success'>Publish provider listing</button></div></form></div><div class='cardx mt-3'><h5>My booking requests</h5>{% for b in bookings %}<p class='border-bottom pb-2'><b>{{b.provider}}</b> · {{b.service_type}} · {{b.service_date}} · {{b.status}}<br><small>{{b.location}} · {{b.quantity}}</small></p>{% else %}<p class='muted'>No booking requests yet.</p>{% endfor %}</div>"""
    return render_template_string(BASE_HTML,title='Nearby Services & Bookings',body=render_template_string(body,providers=providers,bookings=bookings,district=district),nav=NAV,endpoints=ENDPOINTS,user=current_user())

@app.post('/services/book/<int:provider_id>')
@login_required
def service_book(provider_id):
    provider=one('SELECT id FROM service_providers WHERE id=? AND active=1',(provider_id,))
    if not provider: abort(404)
    q("INSERT INTO service_bookings(user_id,provider_id,service_date,quantity,location,notes,created_at) VALUES(?,?,?,?,?,?,?)",(session['uid'],provider_id,request.form.get('service_date'),request.form.get('quantity','')[:100],request.form.get('location','')[:250],request.form.get('notes','')[:500],stamp()))
    flash('Booking request sent inside SmartAgro. The provider must confirm availability.','success'); return redirect(url_for('services'))

@app.route('/provider/bookings')
@login_required
def provider_bookings():
    rows=allrows("SELECT b.*,p.name provider FROM service_bookings b JOIN service_providers p ON p.id=b.provider_id WHERE p.user_id=? ORDER BY b.id DESC",(session['uid'],))
    body="""<div class='cardx'><h5>Requests for my services</h5>{% for b in rows %}<div class='border-bottom py-3'><b>{{b.provider}}</b> · {{b.service_date}} · {{b.status}}<p class='mb-1'>{{b.location}} · {{b.quantity}}</p><small>{{b.notes}}</small><form method='post' action='/provider/bookings/{{b.id}}' class='d-flex gap-2 mt-2'><input type='hidden' name='_csrf' value='{{csrf()}}'><select class='form-select' name='status'><option>Requested</option><option>Accepted</option><option>Declined</option><option>Completed</option></select><button class='btn btn-outline-success'>Update</button></form></div>{% else %}<p class='muted'>No requests received.</p>{% endfor %}</div>"""
    return render_template_string(BASE_HTML,title='Provider Booking Management',body=render_template_string(body,rows=rows),nav=NAV,endpoints=ENDPOINTS,user=current_user())

@app.post('/provider/bookings/<int:booking_id>')
@login_required
def provider_booking_update(booking_id):
    status=request.form.get('status','Requested')
    if status not in ('Requested','Accepted','Declined','Completed'): abort(400)
    q("UPDATE service_bookings SET status=? WHERE id=? AND provider_id IN (SELECT id FROM service_providers WHERE user_id=?)",(status,booking_id,session['uid']))
    flash('Booking status updated.','success'); return redirect(url_for('provider_bookings'))

# Named endpoint aliases used by the navigation and friendly URLs.
for route, endpoint, module in [
    ("/seed-selection","seed","seed"),("/crop-rotation","rotation","rotation"),
    ("/intercropping","intercropping","intercropping"),("/weed-detection","weeds","weeds"),
    ("/yield-prediction","yield_page","yield-prediction"),("/market-prices","market","market-prices"),
    ("/government-schemes","schemes","government-schemes"),("/storage","storage","storage"),
    ("/digital-twin","digital_twin","digital-twin"),("/climate-risk","climate","climate-risk"),
    ("/insurance","insurance","insurance")]:
    app.add_url_rule(route, endpoint=endpoint, view_func=login_required(lambda module=module: module_workspace(module)), methods=["GET", "POST"])

@app.route('/nearby-services')
@login_required
def nearby_services(): return redirect(url_for('services'))

# ---------- PWA ----------
@app.route("/manifest.json")
def manifest():
    return jsonify({"name":"SmartAgro AI","short_name":"SmartAgro","start_url":"/","display":"standalone","background_color":"#F5F8F1","theme_color":"#245C3A","description":APP_TAGLINE,"icons":[{"src":"/static/icon.svg","sizes":"any","type":"image/svg+xml","purpose":"any maskable"}]})
@app.route("/service-worker.js")
def service_worker():
    js="""const CACHE='smartagro-shell-v1';const SHELL=['/','/offline','/manifest.json','/static/icon.svg'];self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL))));self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));self.addEventListener('fetch',e=>{if(e.request.method!=='GET')return;e.respondWith(fetch(e.request).then(r=>{if(r.ok&&new URL(e.request.url).origin===location.origin){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy));}return r;}).catch(()=>caches.match(e.request).then(r=>r||caches.match('/offline'))));});"""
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
