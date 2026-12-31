import json
from pathlib import Path
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import FeatureUnion, make_pipeline

from common import norm

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SYNTHETIC = ROOT / "synthetic_training.csv"
CANDIDATE = ROOT / "model.candidate.joblib"
REPORT = ROOT / "training_report.json"
SEEDS = (0, 1, 2, 3, 42)
N_SPLITS = 5


def text_label_frame(df):
    out = pd.DataFrame()
    text_col = "text" if "text" in df.columns else "message"
    out["text"] = df[text_col].astype(str)
    out["label"] = pd.to_numeric(df["label"], errors="raise").astype(int)
    out["language"] = df["language"].astype(str) if "language" in df.columns else "Unknown"
    if not out["label"].isin((0, 1)).all():
        raise ValueError("Training labels must be 0 or 1.")
    return out


def read_labeled(path, label=None):
    frame = pd.read_csv(path)
    if label is not None:
        frame["label"] = label
    return text_label_frame(frame)


def load_training():
    scam_seed = read_labeled(DATA / "seed_scam.csv", 1)
    safe_seed = read_labeled(DATA / "seed_safe.csv", 0)
    seed = pd.concat((scam_seed, safe_seed), ignore_index=True)
    parts = [seed]
    sources = {"seed": int(len(seed))}

    for name in ("adapted_scam", "adapted_safe"):
        path = DATA / f"{name}.csv"
        if path.exists():
            frame = read_labeled(path)
            parts.append(frame)
            sources[name] = int(len(frame))

    kaggle_path = DATA / "kaggle_train.csv"
    if kaggle_path.exists():
        frame = read_labeled(kaggle_path)
        parts.append(frame)
        sources["kaggle_train"] = int(len(frame))

    raw_path = DATA / "data.json"
    if raw_path.exists():
        raw_text = raw_path.read_text(encoding="utf-8-sig")
        try:
            raw_rows = json.loads(raw_text)
        except json.JSONDecodeError:
            raw_rows = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
        if isinstance(raw_rows, dict):
            raw_rows = raw_rows.get("rows", [])
        raw = pd.DataFrame(raw_rows)
        if {"text", "label"}.issubset(raw.columns):
            raw["label"] = pd.to_numeric(raw["label"], errors="coerce")
            raw = raw[raw["label"] == 1]
            if len(raw):
                frame = text_label_frame(raw)
                parts.append(frame)
                sources["data_json_scam_rows"] = int(len(frame))

    if SYNTHETIC.exists():
        frame = read_labeled(SYNTHETIC)
        parts.append(frame)
        sources["synthetic_scamshield"] = int(len(frame))

    return seed, pd.concat(parts, ignore_index=True), sources


def clean_training(data):
    data = data.dropna(subset=["text", "label"]).copy()
    data["text"] = data["text"].astype(str).str.strip()
    data = data[data["text"].ne("")].copy()
    data["label"] = data["label"].astype(int)
    data["_norm"] = data["text"].map(norm)
    conflicts = data.groupby("_norm")["label"].nunique()
    if (conflicts > 1).any():
        raise ValueError(f"Conflicting labels on {int((conflicts > 1).sum())} duplicate training messages.")
    data = data.drop_duplicates("_norm", keep="first").drop(columns="_norm")
    if data["label"].nunique() != 2:
        raise ValueError("Training data must contain both genuine (0) and scam (1) examples.")
    return data.reset_index(drop=True)


def make_model():
    features = FeatureUnion([
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 3), sublinear_tf=True, min_df=2)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 6), sublinear_tf=True, min_df=2)),
    ])
    return make_pipeline(
        features,
        LogisticRegression(class_weight="balanced", max_iter=3000, C=4.0, solver="lbfgs"),
    )


def threshold_for(y, probabilities):
    candidates = np.unique(np.round(np.concatenate((probabilities, np.linspace(0.05, 0.95, 181))), 4))
    best = (-1.0, 0.5)
    for threshold in candidates:
        predicted = (probabilities >= threshold).astype(int)
        precision, recall, f1, _ = precision_recall_fscore_support(
            y, predicted, average="binary", zero_division=0
        )
        score = float(f1)
        if score > best[0] or (score == best[0] and threshold > best[1]):
            best = (score, float(threshold))
    return best


def choose_threshold(data):
    if len(data) < N_SPLITS * 2 or data["label"].value_counts().min() < N_SPLITS:
        raise ValueError("Not enough examples of both labels for training-only threshold selection.")
    y = data["label"].to_numpy()
    oof_scores = []
    for seed in SEEDS:
        splitter = StratifiedKFold(N_SPLITS, shuffle=True, random_state=seed)
        probabilities = np.zeros(len(data), dtype=float)
        for train_idx, valid_idx in splitter.split(data["text"], y):
            model = make_model()
            model.fit(data["text"].iloc[train_idx], y[train_idx])
            probabilities[valid_idx] = model.predict_proba(data["text"].iloc[valid_idx])[:, 1]
        oof_scores.append(threshold_for(y, probabilities))
    thresholds = [score[1] for score in oof_scores]
    return round(float(np.median(thresholds)), 4), {
        "method": "median threshold maximizing F1 on repeated stratified out-of-fold training predictions",
        "seeds": list(SEEDS),
        "folds_per_seed": N_SPLITS,
        "training_rows": int(len(data)),
        "oof_f1_by_seed": [round(score[0], 4) for score in oof_scores],
        "threshold_by_seed": [round(value, 4) for value in thresholds],
        "threshold": round(float(np.median(thresholds)), 4),
    }


def main():
    seed, full, sources = load_training()
    seed = clean_training(seed)
    full = clean_training(full)
    threshold, selection = choose_threshold(full)

    model = make_model()
    model.fit(full["text"], full["label"])
    bundle = {
        "model": model,
        "threshold": threshold,
        "training_rows": int(len(full)),
        "threshold_selection": selection,
    }
    joblib.dump(bundle, CANDIDATE)
    report = {
        "created_at": datetime.now().isoformat(),
        "candidate_file": CANDIDATE.name,
        "model_config": {
            "classifier": "word and character TF-IDF with class-balanced logistic regression",
            "word_ngrams": [1, 3],
            "character_ngrams": [2, 6],
            "min_document_frequency": 2,
            "C": 4.0,
        },
        "source_rows_before_deduplication": sources,
        "seed_rows_after_deduplication": int(len(seed)),
        "training_rows_after_deduplication": int(len(full)),
        "training_label_counts": {str(int(key)): int(value) for key, value in full["label"].value_counts().items()},
        "training_languages": {str(key): int(value) for key, value in full["language"].value_counts().items()},
        "threshold_selection": selection,
        "holdout_used": False,
    }
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
