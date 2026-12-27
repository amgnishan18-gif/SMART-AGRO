#!/usr/bin/env python3
"""Train a separate district-level crop-yield benchmark from Karnataka APY CSV.

This is NOT the farm-level crop suitability classifier. It predicts historical
district crop yield (kg/ha) from crop, district, season, fiscal year and area.
A chronological holdout is used where enough years exist. Treat outputs as
district planning context, never a guaranteed farm yield.
"""
from __future__ import annotations
import argparse, json, hashlib
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor, ExtraTreesRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import joblib

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv", type=Path, help="Karnataka district APY CSV")
    ap.add_argument("--output", type=Path, default=Path("models/karnataka_district_yield.joblib"))
    ap.add_argument("--report", type=Path, default=Path("reports/karnataka_yield_evaluation.json"))
    args=ap.parse_args()
    if not args.csv.is_file(): raise SystemExit(f"Missing CSV: {args.csv}")
    raw=args.csv.read_bytes()
    df=pd.read_csv(args.csv)
    aliases={c.lower().strip():c for c in df.columns}
    def col(*names):
        for n in names:
            if n in aliases: return aliases[n]
        return None
    crop=col("crop"); district=col("district_as_per_lgd","district_as_per_source","district")
    season=col("season"); year=col("fiscal_year","year"); area=col("area"); target=col("crop_yield","yield","yield_kg_ha")
    required={"crop":crop,"district":district,"season":season,"year":year,"area":area,"yield":target}
    missing=[k for k,v in required.items() if v is None]
    if missing: raise SystemExit("Missing APY columns: "+", ".join(missing))
    data=pd.DataFrame({
        "crop":df[crop].astype(str).str.strip(),
        "district":df[district].astype(str).str.strip(),
        "season":df[season].astype(str).str.strip(),
        "year":df[year].astype(str).str.extract(r"(\d{4})")[0],
        "area":pd.to_numeric(df[area],errors="coerce"),
        "yield_kg_ha":pd.to_numeric(df[target],errors="coerce")
    })
    data["year"]=pd.to_numeric(data["year"],errors="coerce")
    data=data.replace([np.inf,-np.inf],np.nan).dropna()
    data=data[(data.area>0)&(data.yield_kg_ha>0)&(data.year>=1990)]
    data=data[~data.district.str.lower().isin(["state total","nan",""])]
    if len(data)<100 or data.year.nunique()<5: raise SystemExit("Need >=100 valid district records spanning >=5 years.")
    # Strict chronological split: latest observed year held out.
    holdout_year=int(data.year.max())
    train=data[data.year<holdout_year]; test=data[data.year==holdout_year]
    if len(test)<10 or train.crop.nunique()<2: raise SystemExit("Insufficient latest-year holdout records; no model saved.")
    cat=["crop","district","season"]; num=["year","area"]
    prep=ColumnTransformer([
        ("cat",Pipeline([("imputer",SimpleImputer(strategy="most_frequent")),("onehot",OneHotEncoder(handle_unknown="ignore"))]),cat),
        ("num",Pipeline([("imputer",SimpleImputer(strategy="median")),("scale",StandardScaler())]),num)
    ])
    candidates={
        "random_forest":RandomForestRegressor(n_estimators=500,min_samples_leaf=2,random_state=42,n_jobs=-1),
        "extra_trees":ExtraTreesRegressor(n_estimators=500,min_samples_leaf=2,random_state=42,n_jobs=-1)
    }
    fitted={}
    for name,est in candidates.items():
        model=Pipeline([("prep",prep),("regressor",est)])
        model.fit(train[cat+num],train.yield_kg_ha)
        pred=model.predict(test[cat+num])
        fitted[name]=(model,{"mae_kg_ha":float(mean_absolute_error(test.yield_kg_ha,pred)),
                             "rmse_kg_ha":float(mean_squared_error(test.yield_kg_ha,pred)**0.5),
                             "r2":float(r2_score(test.yield_kg_ha,pred))})
    winner=min(fitted,key=lambda k:fitted[k][1]["mae_kg_ha"])
    model,metrics=fitted[winner]
    # Do not auto-activate; this is district aggregate and only a benchmark.
    meta={"source":"Karnataka district, season and crop-wise Area, Production and Yield statistics",
          "catalogue":"https://dataful.in/datasets/4561/",
          "observation_years":[int(data.year.min()),int(data.year.max())],
          "latest_holdout_year":holdout_year,"train_rows":len(train),"test_rows":len(test),
          "features":cat+num,"target":"crop_yield kg/ha","model":winner,"metrics":metrics,
          "dataset_sha256":hashlib.sha256(raw).hexdigest(),
          "activation_status":"district_benchmark_only",
          "limitations":["District aggregate data is not farm-level evidence.",
                         "Not a crop recommendation success probability.",
                         "Latest year may contain incomplete reporting; inspect source notes.",
                         "Do not use as guaranteed farm yield or profit estimate."]}
    args.output.parent.mkdir(parents=True,exist_ok=True); args.report.parent.mkdir(parents=True,exist_ok=True)
    joblib.dump({"model":model,"metadata":meta},args.output)
    args.report.write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(json.dumps({"model":str(args.output),"report":str(args.report),"metadata":meta},indent=2))
if __name__=="__main__": main()
