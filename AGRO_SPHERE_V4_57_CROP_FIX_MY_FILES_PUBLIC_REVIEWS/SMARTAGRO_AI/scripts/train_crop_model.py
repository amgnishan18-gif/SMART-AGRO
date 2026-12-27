#!/usr/bin/env python3
"""Train and evaluate the SmartAgro crop classifier from a provenance-documented CSV.

Required columns: ph,n,p,k,rainfall,temp,humidity,crop
Optional group column: farm_id / site_id / district_id for group-held-out evaluation.
The resulting classifier is marked benchmark_only until independently validated on
local, farm-level, multi-season observations. It is not a probability of crop success.
"""
from __future__ import annotations
import argparse, json, hashlib, platform
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix, balanced_accuracy_score
import joblib

FEATURES = ["ph", "n", "p", "k", "rainfall", "temp", "humidity"]
RANGES = {"ph": (0, 14), "n": (0, 1000), "p": (0, 1000), "k": (0, 1500),
          "rainfall": (0, 10000), "temp": (-10, 60), "humidity": (0, 100)}

def build_pipeline(kind: str, seed: int):
    if kind == "extra_trees":
        clf = ExtraTreesClassifier(n_estimators=500, min_samples_leaf=2, max_features="sqrt",
                                   class_weight="balanced", random_state=seed, n_jobs=-1)
    else:
        clf = RandomForestClassifier(n_estimators=500, min_samples_leaf=2, max_features="sqrt",
                                     class_weight="balanced_subsample", random_state=seed, n_jobs=-1)
    return Pipeline([("imputer", SimpleImputer(strategy="median", add_indicator=True)), ("classifier", clf)])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--source", required=True, help="Publisher, DOI or exact dataset URL")
    ap.add_argument("--license", required=True, help="Exact license and version/terms")
    ap.add_argument("--region", default="unspecified", help="Dataset collection region")
    ap.add_argument("--group-column", default=None, help="Optional farm/site/district ID for grouped holdout")
    ap.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1]/"models"/"crop_recommender.joblib")
    ap.add_argument("--report", type=Path, default=Path(__file__).resolve().parents[1]/"reports"/"crop_model_evaluation.json")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--min-macro-f1", type=float, default=0.60, help="Minimum holdout macro-F1 to create an installable benchmark artifact")
    args=ap.parse_args()
    if not args.csv.is_file(): raise SystemExit(f"Dataset not found: {args.csv}")
    raw=args.csv.read_bytes(); digest=hashlib.sha256(raw).hexdigest()
    df=pd.read_csv(args.csv)
    # Normalize common public-dataset headers (e.g. Kaggle N/P/K/temperature/label).
    aliases={"n":"n","nitrogen":"n","p":"p","phosphorus":"p","k":"k","potassium":"k",
             "ph":"ph","p_h":"ph","rainfall":"rainfall","rain":"rainfall",
             "temp":"temp","temperature":"temp","humidity":"humidity","relative_humidity":"humidity",
             "crop":"crop","label":"crop","crop_name":"crop"}
    rename={}
    for col in df.columns:
        key=" ".join(str(col).strip().lower().replace("-","_").split())
        key=key.replace(" ","_")
        if key in aliases: rename[col]=aliases[key]
    df=df.rename(columns=rename)
    required=FEATURES+["crop"]
    missing=[c for c in required if c not in df.columns]
    if missing: raise SystemExit("Missing required columns: "+", ".join(missing))
    if args.group_column and args.group_column not in df.columns: raise SystemExit(f"Group column not found: {args.group_column}")
    keep=required+([args.group_column] if args.group_column else [])
    df=df[keep].copy()
    for c in FEATURES: df[c]=pd.to_numeric(df[c], errors="coerce")
    df["crop"]=df["crop"].astype(str).str.strip()
    df=df[df.crop.ne("") & df.crop.ne("nan")]
    before=len(df); df=df.drop_duplicates(subset=FEATURES+["crop"]); duplicate_rows=before-len(df)
    # Exclude impossible values rather than silently clipping them.
    valid=np.ones(len(df), dtype=bool)
    for c,(lo,hi) in RANGES.items():
        valid &= df[c].isna() | df[c].between(lo,hi)
    invalid_rows=int((~valid).sum()); df=df.loc[valid].copy()
    df=df.loc[df[FEATURES].notna().any(axis=1)].copy()
    counts=df.crop.value_counts()
    if len(df)<100 or df.crop.nunique()<2: raise SystemExit("Need at least 100 usable labelled rows and two crop classes.")
    if counts.min()<5: raise SystemExit("Every crop class needs at least five usable rows for evaluation.")
    X=df[FEATURES]; y=df.crop
    if args.group_column:
        groups=df[args.group_column].astype(str)
        splitter=GroupShuffleSplit(n_splits=30, test_size=.2, random_state=args.seed)
        chosen=None
        for tr,te in splitter.split(X,y,groups):
            if set(y.iloc[tr].unique())==set(y.unique()) and set(y.iloc[te].unique())==set(y.unique()):
                chosen=(tr,te); break
        if chosen is None: raise SystemExit("Could not create a group holdout containing every crop class; collect more sites per crop.")
        tr,te=chosen; split_method=f"GroupShuffleSplit by {args.group_column}"
    else:
        tr,te=train_test_split(np.arange(len(df)),test_size=.2,random_state=args.seed,stratify=y)
        split_method="stratified random holdout (not independent geographic validation)"
    Xtr,Xte=X.iloc[tr],X.iloc[te]; ytr,yte=y.iloc[tr],y.iloc[te]
    cv=StratifiedKFold(n_splits=min(5,int(ytr.value_counts().min())),shuffle=True,random_state=args.seed)
    candidates={}
    for kind in ("random_forest","extra_trees"):
        model=build_pipeline(kind,args.seed)
        scores=cross_val_score(model,Xtr,ytr,cv=cv,scoring="f1_macro",n_jobs=1)
        candidates[kind]={"cv_macro_f1_mean":float(scores.mean()),"cv_macro_f1_std":float(scores.std())}
    winner=max(candidates,key=lambda k:candidates[k]["cv_macro_f1_mean"])
    model=build_pipeline(winner,args.seed); model.fit(Xtr,ytr); pred=model.predict(Xte)
    report=classification_report(yte,pred,output_dict=True,zero_division=0)
    metrics={"accuracy":round(float(accuracy_score(yte,pred)),4),
             "balanced_accuracy":round(float(balanced_accuracy_score(yte,pred)),4),
             "macro_f1":round(float(f1_score(yte,pred,average="macro")),4),
             "per_class":report,
             "confusion_matrix":{"labels":list(model.classes_),"values":confusion_matrix(yte,pred,labels=model.classes_).tolist()},
             "holdout_rows":len(te),"training_rows":len(tr),"split_method":split_method,
             "candidate_cv":candidates,"selected_model":winner}
    metadata={"schema_version":2,"features":FEATURES,"source":args.source,"license":args.license,
              "region":args.region,"dataset_sha256":digest,"dataset_file":args.csv.name,
              "rows_after_cleaning":len(df),"duplicate_rows_removed":duplicate_rows,
              "invalid_range_rows_removed":invalid_rows,"class_counts":counts.to_dict(),
              "metrics":metrics,"model_type":winner,"trained_at":datetime.now(timezone.utc).isoformat(),
              "python_version":platform.python_version(),"sklearn_version":sklearn.__version__,
              "activation_status":"benchmark_only",
              "limitations":["Benchmark classifier learns labels in the supplied dataset, not crop success or yield.",
                              "Random row split does not prove geographic or seasonal generalization." if not args.group_column else "Grouped holdout is not a substitute for independent district/season validation.",
                              "Do not use as a sole basis for planting or financial decisions."]}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps({"metadata":metadata},indent=2,default=str),encoding="utf-8")
    if metrics["macro_f1"] < args.min_macro_f1:
        raise SystemExit(f"Model rejected: holdout macro-F1 {metrics['macro_f1']:.3f} is below threshold {args.min_macro_f1:.3f}. Evaluation report: {args.report}")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    joblib.dump({"model":model,"metadata":metadata},args.output)
    print(json.dumps({"saved":str(args.output),"evaluation_report":str(args.report),"metadata":metadata},indent=2,default=str))

if __name__=="__main__": main()
