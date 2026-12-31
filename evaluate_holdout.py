import csv
import json
import logging
import os
import shutil
import tempfile
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parent
HOLDOUT = ROOT / "qa" / "holdout40.csv"
CURRENT = ROOT / "model.joblib"
CANDIDATE = ROOT / "model.candidate.joblib"
REPORT = ROOT / "qa" / "holdout_results.json"


def load_bundle(path):
    value = joblib.load(path)
    if isinstance(value, dict) and "model" in value:
        return value["model"], float(value.get("threshold", 0.5))
    return value, 0.5


def safe_error_summary(error):
    """Return a portable error label without embedding local filesystem paths."""
    return type(error).__name__


def counts(rows, probabilities, threshold):
    predicted = [int(probability >= threshold) for probability in probabilities]
    false_alarms = sum(int(row["label"]) == 0 and pred == 1 for row, pred in zip(rows, predicted))
    missed_scams = sum(int(row["label"]) == 1 and pred == 0 for row, pred in zip(rows, predicted))
    failures = []
    for row, probability, pred in zip(rows, probabilities, predicted):
        actual = int(row["label"])
        if actual != pred:
            failures.append({
                "language": row["language"],
                "category": row["category"],
                "kind": "false_alarm" if actual == 0 else "missed_scam",
                "probability": round(float(probability), 6),
                "message": row["text"],
            })
    by_language = {}
    for language in sorted({row["language"] for row in rows}):
        indices = [i for i, row in enumerate(rows) if row["language"] == language]
        subrows = [rows[i] for i in indices]
        subprob = [probabilities[i] for i in indices]
        subpred = [predicted[i] for i in indices]
        by_language[language] = {
            "messages": len(indices),
            "genuine": sum(int(row["label"]) == 0 for row in subrows),
            "scams": sum(int(row["label"]) == 1 for row in subrows),
            "false_alarms": sum(int(row["label"]) == 0 and pred == 1 for row, pred in zip(subrows, subpred)),
            "missed_scams": sum(int(row["label"]) == 1 and pred == 0 for row, pred in zip(subrows, subpred)),
        }
    return {
        "threshold": threshold,
        "messages": len(rows),
        "false_alarms": false_alarms,
        "missed_scams": missed_scams,
        "by_language": by_language,
        "failures": failures,
    }


def main():
    with HOLDOUT.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    errors = {}
    report = {
        "holdout_file": str(HOLDOUT.relative_to(ROOT)),
        "holdout_messages": len(rows),
        "status": "not_evaluated",
        "promotion_rule": "candidate false alarms must be lower and missed scams must not increase",
    }
    loaded = {}
    for name, path in (("before", CURRENT), ("after", CANDIDATE)):
        try:
            loaded[name] = load_bundle(path)
        except Exception as exc:
            logging.exception("Unable to load %s model bundle from %s", name, path)
            errors[name] = safe_error_summary(exc)
    if errors:
        report["load_errors"] = errors
        report["decision"] = "keep existing model; comparison was not possible"
        report["messages_not_evaluated"] = [row["text"] for row in rows]
    else:
        scores = {}
        for name, (model, threshold) in loaded.items():
            probabilities = [float(value) for value in model.predict_proba([row["text"] for row in rows])[:, 1]]
            scores[name] = counts(rows, probabilities, threshold)
        before, after = scores["before"], scores["after"]
        keep_candidate = after["false_alarms"] < before["false_alarms"] and after["missed_scams"] <= before["missed_scams"]
        report["status"] = "evaluated"
        report["before"] = before
        report["after"] = after
        report["still_failing"] = after["failures"]
        if keep_candidate:
            fd, temporary_name = tempfile.mkstemp(prefix="model.", suffix=".candidate", dir=ROOT)
            os.close(fd)
            try:
                shutil.copy2(CANDIDATE, temporary_name)
                os.replace(temporary_name, CURRENT)
            finally:
                if os.path.exists(temporary_name):
                    os.remove(temporary_name)
            report["decision"] = "candidate promoted: fewer false alarms and no increase in missed scams"
        else:
            report["decision"] = "keep existing model: candidate did not meet the promotion rule"
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=True))
    if errors:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
