"""Transparent multi-engine crop screening and optional supervised ML inference.

This module deliberately abstains from ML when no validated local model exists.
It never treats missing soil/weather values as zero and never fabricates market data.
"""
from __future__ import annotations
import json, os
from pathlib import Path

FEATURES = ["ph", "n", "p", "k", "rainfall", "temp", "humidity"]
MODEL_PATH = Path(__file__).resolve().parent / "models" / "crop_recommender.joblib"

_FAMILY = {
 "Rice":"cereal","Wheat":"cereal","Maize":"cereal","Ragi":"millet","Pearl millet":"millet","Sorghum":"millet","Jowar":"millet","Barley":"cereal",
 "Chickpea":"pulse","Pigeon pea":"pulse","Green gram":"pulse","Black gram":"pulse","Groundnut":"oilseed-pulse","Soybean":"oilseed-pulse","Mustard":"oilseed","Sunflower":"oilseed","Sesame":"oilseed","Lentil":"pulse","Peas":"pulse","Cowpea":"pulse",
 "Cotton":"fibre","Sugarcane":"industrial","Potato":"tuber","Sweet potato":"tuber","Tomato":"vegetable","Onion":"vegetable","Chilli":"vegetable","Okra":"vegetable","Brinjal":"vegetable","Cabbage":"vegetable","Cauliflower":"vegetable","Carrot":"vegetable","Cucumber":"vegetable","Watermelon":"vegetable","Pumpkin":"vegetable","Banana":"fruit","Papaya":"fruit","Mango":"fruit","Turmeric":"spice","Ginger":"spice","Garlic":"spice","Coriander":"spice"
}
_PESTS = {"Rice":"blast and planthopper pressure","Maize":"fall armyworm and leaf blight pressure","Wheat":"rust and aphid pressure","Cotton":"bollworm and whitefly pressure","Tomato":"early blight and fruit borer pressure","Groundnut":"leaf spot and rust pressure","Chilli":"thrips and fruit rot pressure"}
_model_cache = {"mtime": None, "model": None, "metadata": None}

def _clamp(v, lo=0, hi=100): return max(lo, min(hi, float(v)))
def _num(x, k):
    try:
        v=x.get(k)
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError): return None

def _model():
    if not MODEL_PATH.exists(): return None, None
    mtime=MODEL_PATH.stat().st_mtime
    if _model_cache["mtime"] != mtime:
        try:
            import joblib
            obj=joblib.load(MODEL_PATH)
            if isinstance(obj, dict): model,meta=obj.get("model"),obj.get("metadata",{})
            else: model,meta=obj,{}
            if not hasattr(model,"predict_proba") or not hasattr(model,"classes_"): return None,None
            if not meta.get("source") or not meta.get("license") or meta.get("metrics",{}).get("macro_f1") is None: return None,None
            if meta.get("activation_status") not in ("benchmark_only", "regionally_validated"): return None,None
            if list(meta.get("features", [])) != FEATURES: return None,None
            _model_cache.update(mtime=mtime,model=model,metadata=meta)
        except Exception: return None,None
    return _model_cache["model"], _model_cache["metadata"]

def _normalise_crop_label(label):
    """Map common benchmark dataset labels to SmartAgro crop profile names."""
    key=" ".join(str(label).strip().lower().replace("_", " ").replace("-", " ").split())
    aliases={
        "kidneybeans":"Kidney beans", "kidney bean":"Kidney beans",
        "pigeonpeas":"Pigeon pea", "pigeon peas":"Pigeon pea",
        "mungbean":"Green gram", "mung bean":"Green gram", "moong":"Green gram",
        "blackgram":"Black gram", "black gram":"Black gram", "urad":"Black gram",
        "maize":"Maize", "corn":"Maize", "rice":"Rice", "chickpea":"Chickpea",
        "lentil":"Lentil", "cotton":"Cotton", "banana":"Banana", "mango":"Mango",
        "papaya":"Papaya", "watermelon":"Watermelon", "muskmelon":"Muskmelon",
        "jute":"Jute", "coffee":"Coffee", "coconut":"Coconut", "apple":"Apple",
        "orange":"Orange", "grapes":"Grapes", "pomegranate":"Pomegranate",
    }
    return aliases.get(key, str(label).strip())

def _ml_scores(x):
    model,meta=_model()
    if model is None: return {}, "Not active: no validated crop model installed"
    try:
        import pandas as pd
        cols=meta.get("features", FEATURES)
        known=sum(_num(x,k) is not None for k in cols)
        if known < len(cols): return {}, "Abstained: ML requires all seven measured features; agronomic fallback remains active"
        frame=pd.DataFrame([[float(x[k]) if _num(x,k) is not None else float("nan") for k in cols]],columns=cols)
        probs=model.predict_proba(frame)[0]
        return {_normalise_crop_label(c): round(float(p)*100,1) for c,p in zip(model.classes_,probs)}, "Benchmark ML classifier loaded; predictions are dataset-label matches, not farm-success probabilities"
    except Exception:
        return {}, "Abstained: model input/schema mismatch"

def enrich_crop(row, profile, x, market_prices=None, ml_scores=None):
    """Add nine independently inspectable intelligence signals to a legacy crop row."""
    name,soil,phlo,phhi,nlo,nhi,plo,phi,klo,rlo,rhi,tlo,thi,duration,season,water=profile
    signals={}; notes={}
    # 1. Agronomic fit: retain the existing transparent pH/NPK/texture profile score.
    agronomic_evidence=any(_num(x,k) is not None for k in ("ph","n","p","k")) or bool(x.get("soil"))
    signals["agronomic"] = float(row["score"]) if agronomic_evidence else None
    notes["agronomic"] = "Profile ranges for pH, N-P-K and soil texture" if agronomic_evidence else "No soil test or soil texture supplied; not scored"
    # 2. Climate fit: temperature, rainfall and humidity where observed.
    climate=[]
    temp=_num(x,"temp"); rain=_num(x,"rainfall"); humidity=_num(x,"humidity")
    if temp is not None: climate.append(100 if tlo<=temp<=thi else _clamp(100-abs(temp-(tlo if temp<tlo else thi))*4))
    if rain is not None: climate.append(100 if rlo<=rain<=rhi else _clamp(100-min(70,abs(rain-(rlo if rain<rlo else rhi))/max(rhi,1)*65)))
    if humidity is not None: climate.append(100 if 35<=humidity<=85 else _clamp(100-abs(humidity-(35 if humidity<35 else 85))*1.5))
    signals["climate"] = round(sum(climate)/len(climate),1) if climate else None
    notes["climate"]="Observed temperature, seasonal rainfall and humidity" if climate else "Insufficient local climate inputs"
    # 3. Seasonal fit.
    requested=(x.get("season") or "").lower(); allowed=season.lower().replace(" ","")
    if not requested:
        from datetime import date
        month=date.today().month
        requested="kharif" if 6<=month<=9 else ("rabi" if month in (10,11,12,1,2,3) else "zaid")
        seasonal_source="Current Indian seasonal calendar estimate"
    else: seasonal_source="Farmer-selected growing season"
    signals["seasonal"] = 100 if requested in ("any","all") or "year-round" in allowed or requested in allowed else 35
    notes["seasonal"]=f"{seasonal_source}: {requested.title()} compatibility; local sowing windows vary by district"
    # 4. Water fit.
    availability=(x.get("water") or "").lower(); demand=water.lower()
    if not availability: wscore=None
    elif availability in ("low","limited","rainfed") and demand=="high": wscore=35
    elif availability in ("low","limited","rainfed") and demand=="medium": wscore=60
    elif availability in ("high","assured","good") and demand in ("low",): wscore=90
    else: wscore=85
    signals["water"] = wscore; notes["water"]="Water availability compared with crop demand"
    # 5. Rotation fit (previous crop is optional; same-family repetition is discouraged).
    prev=(x.get("previous_crop") or "").strip(); fam=_FAMILY.get(name,"other"); prevfam=_FAMILY.get(prev,"other")
    signals["rotation"] = (55 if fam==prevfam and fam not in ("other","fruit","industrial") else 95) if prev else None
    notes["rotation"]="Family-level rotation screening; confirm local disease and nutrient history"
    # 6. Climate-linked pest pressure (risk indicator, not a diagnosis).
    if humidity is None and rain is None: disease=None
    else:
        risk=0
        if humidity is not None and humidity>=80: risk+=35
        if rain is not None and rain>=rhi: risk+=35
        if temp is not None and 20<=temp<=30: risk+=15
        disease=_clamp(100-risk)
    signals["disease"] = disease; notes["disease"]="Inverse weather-linked pressure proxy (higher = lower estimated pressure); not a disease forecast"
    # 7. Market signal: only actual mandi observations; missing values stay neutral/unknown.
    market=(market_prices or {}).get(_market_key(name))
    signals["market"] = 70 if market else None
    notes["market"]="Live mandi observation available" if market else "No matching live mandi observation; not scored"
    # 8. Economics: calculate only when user supplies both expected yield and cost.
    yld=_num(x,"expected_yield_qtl_acre"); cost=_num(x,"cost_per_acre")
    if yld is not None and cost is not None and market and cost>=0 and yld>=0:
        gross=yld*float(market["price"]); margin=gross-cost
        econ=_clamp(50 + (margin/max(cost,1))*25)
        signals["economic"] = round(econ,1)
        row["economics"]={"estimated_gross":round(gross,2),"estimated_margin":round(margin,2),"yield_qtl_acre":yld,"cost_per_acre":cost,"price_per_quintal":market["price"]}
    else: signals["economic"]=None
    notes["economic"]="User yield/cost scenario × observed mandi price; not a guaranteed return" 
    # 9. ML fit. Use only an installed model trained on a documented, real labelled dataset.
    signals["ml"]=(ml_scores or {}).get(name)
    notes["ml"]="Benchmark classifier confidence for matching the supplied dataset labels; not probability of farm success or a locally validated recommendation" if signals["ml"] is not None else "Unavailable or abstained; transparent agronomic fallback remains active"
    # Weighted mean over available evidence. Never penalise absent optional inputs as zero.
    weights={"agronomic":.28,"climate":.18,"seasonal":.10,"water":.10,"rotation":.08,"disease":.07,"market":.06,"economic":.05,"ml":.08}
    available=[(k,v) for k,v in signals.items() if v is not None]
    total=sum(weights[k] for k,_ in available)
    combined=sum(float(v)*weights[k] for k,v in available)/total if total else 50
    coverage=round(total,3)
    # Sparse evidence pulls the result toward a neutral midpoint instead of producing a false 100.
    calibrated=50 + (combined-50)*coverage
    if signals["ml"] is not None:
        row["method"]="ML + transparent agronomic ensemble"
    else: row["method"]="Transparent agronomic fallback (ML model not installed)"
    row["score"]=round(_clamp(calibrated)); row["evidence_coverage"]=coverage
    row["confidence"]="Low" if coverage<.30 else ("Moderate" if coverage<.60 else "Higher")
    row["intelligence"]=signals; row["intelligence_notes"]=notes
    row["pest_focus"]=_PESTS.get(name,"Scout locally prevalent pests and diseases")
    row["family"]=fam
    return row

def _market_key(name):
    aliases={"Pigeon pea":"arhar tur","Green gram":"moong","Black gram":"urad","Pearl millet":"bajra","Sorghum":"jowar","Jowar":"jowar","Ragi":"ragi","Chilli":"green chilli"}
    return aliases.get(name,name.lower())

def rank(profiles, scorer, x, names=None, market_prices=None):
    ml,ml_status=_ml_scores(x)
    rows=[]
    for p in profiles:
        if names and p[0] not in names: continue
        base=scorer(p,x)
        rows.append(enrich_crop(base,p,x,market_prices,ml))
    rows.sort(key=lambda a:(-a["score"],a["name"]))
    for r in rows: r["ml_status"]=ml_status
    return rows
