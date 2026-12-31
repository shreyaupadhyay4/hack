"""Makes data/test.csv, data/kaggle_train.csv, data/seed_scam.csv and data/seed_safe.csv."""
import glob, json, os
from difflib import SequenceMatcher

import pandas as pd
from sklearn.model_selection import train_test_split

from common import norm, to_label, pick


def real_kaggle():
    k = pd.read_csv("data/kaggle.csv")
    k = k[k[pick(k, ["is_synthetic"])].astype(str).str.lower().isin(["false", "0"])]
    out = pd.DataFrame({
        "text": k[pick(k, ["message", "text", "message_text", "content"])].astype(str),
        "label": k[pick(k, ["label", "is_scam", "is_fraud", "class"])].map(to_label),
    })
    out["language"] = k["language"].astype(str) if "language" in k.columns else "English"
    return out.dropna().drop_duplicates("text")


def build_test(real):
    path = "data/test.csv"
    if os.path.exists(path):
        test = pd.read_csv(path)
        if "message" in test.columns and "text" not in test.columns:
            test = test.rename(columns={"message": "text"})
        if "label" not in test.columns:
            raise SystemExit("data/test.csv needs a label column")
        test["label"] = test["label"].map(to_label)
        if "language" not in test.columns:
            languages = real.assign(_n=real.text.map(norm)).drop_duplicates("_n").set_index("_n")["language"]
            test["language"] = test.text.map(norm).map(languages).fillna("English")
        return test[["text", "label", "language"]].drop_duplicates("text").reset_index(drop=True)
    test, _ = train_test_split(real, test_size=0.4, stratify=real["label"], random_state=42)
    return test.reset_index(drop=True)[["text", "label", "language"]]


def main():
    real = real_kaggle()
    test = build_test(real)
    train_k = real[~real.text.map(norm).isin(set(test.text.map(norm)))].reset_index(drop=True)

    # Harden kaggle_train: remove any row that is a near-duplicate of a held-out test
    # message (SequenceMatcher > 0.9 on normalized text), so training never leaks test
    # signal even at the paraphrase level.
    test_norm_list = [norm(t) for t in test.text.astype(str)]

    def _leaks_vs_test(text):
        n = norm(text)
        return any(
            SequenceMatcher(None, n, known, autojunk=False).ratio() > 0.9
            for known in test_norm_list
        )

    train_k = train_k[~train_k.text.astype(str).map(_leaks_vs_test)].reset_index(drop=True)
    train_k["text"] = train_k["text"].astype(str).str.strip()
    train_k = train_k[train_k["text"].ne("")].reset_index(drop=True)

    test.to_csv("data/test.csv", index=False)
    train_k.to_csv("data/kaggle_train.csv", index=False)
    print("test", len(test), test.label.value_counts().to_dict())
    print("kaggle_train", len(train_k), train_k.label.value_counts().to_dict())

    rows = []
    for f in glob.glob("data/*.json") + glob.glob("data/*.jsonl"):
        if os.path.basename(f) in ("runs.json", "old_runs.json"):
            continue
        raw = open(f, encoding="utf-8-sig").read()
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            obj = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if isinstance(obj, dict):
            rows += obj.get("rows", [])
        elif isinstance(obj, list):
            rows += obj
    if not rows:
        raise SystemExit("Put the Hugging Face JSON file(s) in data/")

    df = pd.DataFrame(rows)[["text", "label"]]
    df["label"] = df["label"].map(to_label)
    df = df.drop_duplicates("text")

    hint = "(?i)[\u0900-\u097F]|\\b(?:aap|aapka|hai|kare|karein|nahi|kal|paise)\\b"
    df["hi"] = df["text"].str.contains(hint)
    parts = []
    for label in (0, 1):
        group = df[df.label == label]
        hindi, other = group[group.hi], group[~group.hi]
        parts.append(pd.concat([hindi, other.sample(min(len(other), max(0, 100 - len(hindi))), random_state=1)]))
    hf = pd.concat(parts)[["text", "label"]]

    kaggle_train = train_k[["text", "label"]].drop_duplicates("text")
    seed = pd.concat([hf, kaggle_train], ignore_index=True).drop_duplicates("text")

    if os.path.exists("data/approved.csv"):
        approved = pd.read_csv("data/approved.csv")[["text", "label"]].copy()
        approved["label"] = approved["label"].map(to_label)
        seed = pd.concat([seed, approved], ignore_index=True)

    tests = [norm(text) for text in test.text]

    def leaks(text):
        normalized = norm(text)
        return any(SequenceMatcher(None, normalized, known, autojunk=False).ratio() > 0.9 for known in tests)

    seed = seed[~seed.text.map(leaks)]

    for label, name in ((1, "scam"), (0, "safe")):
        part = seed[seed.label == label].rename(columns={"text": "message"})[["message"]]
        part.to_csv(f"data/seed_{name}.csv", index=False)
        print(name, len(part))
    print("test", len(test), test.label.value_counts().to_dict())


if __name__ == "__main__":
    main()
