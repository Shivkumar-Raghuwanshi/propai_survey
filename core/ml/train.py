"""
core/ml/train.py
Train LightGBM crop classifier on labeled MP field data.

Data CSV format:
    khasra_id, parcel_no, season, ndvi_mean, evi_mean, lswi_mean,
    ndwi_mean, savi_mean, ndre_mean, ndvi_p10, ndvi_p50, ndvi_p90,
    sar_vv_mean, sar_vh_mean, crop_label

Usage:
    # Generate synthetic data for testing:
    python -m core.ml.train --synthetic --n-samples 5000

    # Train on real data:
    python -m core.ml.train --data data/training_samples.csv

    # Full options:
    python -m core.ml.train --data data/training.csv --output data/models/ --folds 5
"""

import argparse
import json
import logging
import random
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import joblib
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.metrics import classification_report
import lightgbm as lgb

log = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)

FEATURE_COLS = [
    "ndvi_mean", "evi_mean", "lswi_mean", "ndwi_mean", "savi_mean", "ndre_mean",
    "nir_red_ratio", "swir_nir_ratio", "ndvi_range",
    "sar_vv_mean", "sar_vh_mean", "sar_vv_vh_ratio",
    "is_kharif", "is_rabi",
]


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    eps = 1e-6
    ndvi = df["ndvi_mean"].clip(lower=eps)
    evi  = df["evi_mean"].clip(lower=eps)
    lswi = df["lswi_mean"]

    nir  = ((ndvi + 1) / 2 * 0.4).clip(lower=eps)
    red  = (nir - ndvi * nir).clip(lower=eps)
    swir = (nir - lswi * 2 * nir).clip(lower=eps)

    df["nir_red_ratio"]   = nir / red
    df["swir_nir_ratio"]  = swir / nir
    df["ndvi_range"]      = df["ndvi_p90"].fillna(ndvi) - df["ndvi_p10"].fillna(ndvi)
    df["sar_vv_vh_ratio"] = df["sar_vv_mean"].fillna(-15) - df["sar_vh_mean"].fillna(-20)
    df["is_kharif"] = (df["season"] == "kharif").astype(int)
    df["is_rabi"]   = (df["season"] == "rabi").astype(int)
    return df


def train(data_path: str, output_dir: str = "data/models", n_folds: int = 5):
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    log.info(f"Loading data from {data_path}")
    df = pd.read_csv(data_path)
    log.info(f"Samples: {len(df):,} | Classes: {df['crop_label'].nunique()}")
    log.info(f"\n{df['crop_label'].value_counts().to_string()}")

    df = engineer_features(df)
    X  = df[FEATURE_COLS].fillna(0).values
    y  = df["crop_label"].values

    le     = LabelEncoder()
    y_enc  = le.fit_transform(y)
    scaler = StandardScaler()
    X_sc   = scaler.fit_transform(X)

    params = {
        "objective":        "multiclass",
        "num_class":        len(le.classes_),
        "metric":           "multi_logloss",
        "num_leaves":       63,
        "learning_rate":    0.05,
        "n_estimators":     500,
        "min_child_samples":10,
        "subsample":        0.8,
        "colsample_bytree": 0.8,
        "reg_alpha":        0.1,
        "reg_lambda":       0.1,
        "class_weight":     "balanced",
        "random_state":     42,
        "n_jobs":           -1,
        "verbose":          -1,
    }
    model = lgb.LGBMClassifier(**params)

    log.info(f"Running {n_folds}-fold cross-validation...")
    cv    = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42)
    scores= cross_val_score(model, X_sc, y_enc, cv=cv, scoring="f1_macro")
    log.info(f"CV F1 (macro): {scores.mean():.4f} ± {scores.std():.4f}")

    log.info("Training final model...")
    model.fit(
        X_sc, y_enc,
        eval_set=[(X_sc, y_enc)],
        callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(100)],
    )

    y_pred = model.predict(X_sc)
    log.info(f"\n{classification_report(y_enc, y_pred, target_names=le.classes_)}")

    model_path = output_path / "lgbm_mp_v1.pkl"
    bundle = {
        "model":         model,
        "label_encoder": le,
        "scaler":        scaler,
        "feature_cols":  FEATURE_COLS,
        "classes":       list(le.classes_),
        "cv_f1_mean":    float(scores.mean()),
        "cv_f1_std":     float(scores.std()),
        "trained_at":    datetime.now().isoformat(),
        "n_samples":     len(df),
    }
    joblib.dump(bundle, model_path)
    log.info(f"✅ Model saved: {model_path}")

    meta_path = output_path / "model_metadata.json"
    with open(meta_path, "w") as f:
        json.dump({k: v for k, v in bundle.items()
                   if k not in ("model", "label_encoder", "scaler")}, f, indent=2)

    return str(model_path)


def generate_synthetic_data(output_path: str, n: int = 5000):
    """Generate synthetic labeled samples for pipeline testing."""
    from core.ml.classifier import CROP_SIGNATURES, SEASON_CROPS

    records = []
    rng     = random.Random(42)

    for i in range(n):
        season   = rng.choice(["kharif", "rabi"])
        crops    = SEASON_CROPS[season] + ["fallow"]
        crop     = rng.choice(crops)

        if crop == "fallow":
            ndvi = rng.uniform(0.05, 0.18)
            evi  = ndvi * rng.uniform(0.6, 0.8)
        elif crop in CROP_SIGNATURES:
            lo_n, hi_n, lo_e, hi_e = CROP_SIGNATURES[crop]
            ndvi = rng.uniform(lo_n, hi_n) + rng.gauss(0, 0.03)
            evi  = rng.uniform(lo_e, hi_e) + rng.gauss(0, 0.02)
        else:
            ndvi = rng.uniform(0.30, 0.70)
            evi  = ndvi * 0.80

        ndvi = float(np.clip(ndvi, 0.0, 1.0))
        evi  = float(np.clip(evi,  0.0, 1.0))

        records.append({
            "khasra_id":   i,
            "parcel_no":   f"{i}",
            "season":      season,
            "ndvi_mean":   round(ndvi, 4),
            "evi_mean":    round(evi,  4),
            "lswi_mean":   round(rng.uniform(0.05, 0.45), 4),
            "ndwi_mean":   round(rng.uniform(-0.40, 0.20), 4),
            "savi_mean":   round(ndvi * rng.uniform(0.85, 0.95), 4),
            "ndre_mean":   round(rng.uniform(0.08, 0.42), 4),
            "ndvi_p10":    round(ndvi - rng.uniform(0.05, 0.20), 4),
            "ndvi_p50":    round(ndvi, 4),
            "ndvi_p90":    round(ndvi + rng.uniform(0.05, 0.15), 4),
            "sar_vv_mean": round(rng.uniform(-18, -8), 2),
            "sar_vh_mean": round(rng.uniform(-24, -12), 2),
            "crop_label":  crop,
        })

    df = pd.DataFrame(records)
    df.to_csv(output_path, index=False)
    log.info(f"✅ Synthetic data saved: {output_path} ({n:,} samples)")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data",      default="data/training_samples.csv")
    parser.add_argument("--output",    default="data/models")
    parser.add_argument("--folds",     type=int, default=5)
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--n-samples", type=int, default=5000)
    args = parser.parse_args()

    Path("data").mkdir(exist_ok=True)
    if args.synthetic:
        generate_synthetic_data(args.data, args.n_samples)

    train(args.data, args.output, args.folds)
