"""Train a SmartAgro weed image classifier from expert-labelled folders.

Dataset layout:
  dataset/weeds/<class_name>/*.jpg (or png/webp)

The inference contract matches app.py: RGB 224x224 images flattened to [0,1],
a classifier exposing predict_proba(), and classes_. Use balanced, licensed,
expert-labelled images; split by farm/source to avoid leakage.
"""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
import joblib

EXTS = {".jpg", ".jpeg", ".png", ".webp"}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", help="Folder containing one subfolder per weed class")
    parser.add_argument("--output", default="models/weed_model.joblib")
    args = parser.parse_args()
    root = Path(args.dataset)
    if not root.is_dir():
        raise SystemExit(f"Dataset folder not found: {root}")
    features, labels = [], []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        for path in folder.rglob("*"):
            if path.suffix.lower() not in EXTS:
                continue
            try:
                with Image.open(path) as image:
                    image = image.convert("RGB").resize((224, 224))
                    features.append(np.asarray(image, dtype="float32").reshape(-1) / 255.0)
                    labels.append(folder.name)
            except Exception:
                continue
    if len(features) < 60 or len(set(labels)) < 2:
        raise SystemExit("Need at least 60 valid images across two or more expert-labelled classes.")
    X = np.asarray(features, dtype="float32")
    y = np.asarray(labels)
    counts = {label: int((y == label).sum()) for label in set(labels)}
    if min(counts.values()) < 10:
        raise SystemExit("Each class needs at least 10 images; hundreds per class are strongly recommended.")
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    model = RandomForestClassifier(
        n_estimators=250, min_samples_leaf=2, class_weight="balanced",
        n_jobs=-1, random_state=42
    )
    model.fit(X_train, y_train)
    print(classification_report(y_test, model.predict(X_test), zero_division=0))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, output)
    print(f"Saved compatible weed classifier: {output}")

if __name__ == "__main__":
    main()
