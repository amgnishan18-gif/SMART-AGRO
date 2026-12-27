"""Train the SmartAgro yield estimator from a user-provided, licensed CSV.
Required columns: area_acres, baseline_yield_per_acre, weather_factor,
soil_factor, yield_quintals. Output: models/yield_model.joblib.
"""
import argparse
from pathlib import Path
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
import joblib

FEATURES = ["area_acres", "baseline_yield_per_acre", "weather_factor", "soil_factor"]
TARGET = "yield_quintals"

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--output",default="models/yield_model.joblib"); args=ap.parse_args()
    df=pd.read_csv(args.csv); missing=[c for c in FEATURES+[TARGET] if c not in df]
    if missing: raise SystemExit("Missing columns: "+", ".join(missing))
    df=df[FEATURES+[TARGET]].apply(pd.to_numeric,errors="coerce").dropna()
    if len(df)<30: raise SystemExit("At least 30 clean observations are required; substantially more regional data is recommended.")
    X_train,X_test,y_train,y_test=train_test_split(df[FEATURES],df[TARGET],test_size=.2,random_state=42)
    model=make_pipeline(SimpleImputer(strategy="median"),StandardScaler(),RandomForestRegressor(n_estimators=400,min_samples_leaf=2,random_state=42,n_jobs=-1))
    model.fit(X_train,y_train); pred=model.predict(X_test)
    print({"holdout_rows":len(y_test),"MAE_quintals":round(mean_absolute_error(y_test,pred),3),"R2":round(r2_score(y_test,pred),3)})
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True); joblib.dump(model,out); print("Saved",out)
if __name__=="__main__": main()
