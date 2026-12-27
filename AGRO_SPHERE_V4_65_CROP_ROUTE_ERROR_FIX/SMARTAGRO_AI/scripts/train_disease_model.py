"""Train the demo image classifier contract from labelled crop image folders.
Directory layout: dataset/<class_name>/*.(jpg|jpeg|png|webp).
Use only expert-labelled, licensed images; split by farm/source before training
for a credible field evaluation. Output: models/disease_model.joblib.
"""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
import joblib

EXTS={".jpg",".jpeg",".png",".webp"}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("dataset"); ap.add_argument("--output",default="models/disease_model.joblib"); args=ap.parse_args()
    root=Path(args.dataset); X=[]; y=[]
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        for path in folder.rglob("*"):
            if path.suffix.lower() not in EXTS: continue
            try:
                im=Image.open(path).convert("RGB").resize((224,224)); X.append(np.asarray(im,dtype="float32").reshape(-1)/255.0); y.append(folder.name)
            except Exception: continue
    if len(X)<40 or len(set(y))<2: raise SystemExit("Need at least 40 valid images across two or more labelled classes; preferably hundreds per class.")
    X=np.asarray(X,dtype="float32"); y=np.asarray(y)
    Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=.2,random_state=42,stratify=y)
    model=RandomForestClassifier(n_estimators=300,min_samples_leaf=2,class_weight="balanced",n_jobs=-1,random_state=42)
    model.fit(Xtr,ytr); print(classification_report(yte,model.predict(Xte),zero_division=0))
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True); joblib.dump(model,out); print("Saved",out)
if __name__=="__main__": main()
