"""Splits the real Kaggle rows into training and test parts. Run once."""
import os, re, shutil
import pandas as pd

if os.path.exists("data/test_all.csv"):
    raise SystemExit("Already split. Don't run this twice.")
shutil.copy("data/test.csv", "data/test_all.csv")

d = pd.read_csv("data/test_all.csv")
# Messages that differ only in numbers count as the same message
key = d.text.map(lambda t: re.sub(r"\W+", " ", re.sub(r"\d+", "0", str(t).lower())).strip())
d = d[~key.duplicated()]
train = d.groupby("label", group_keys=False).sample(frac=0.6, random_state=42)
test = d.drop(train.index)
test.to_csv("data/test.csv", index=False)

for name, label in (("scam", 1), ("safe", 0)):
    path = f"data/seed_{name}.csv"
    shutil.copy(path, f"data/old_seed_{name}.csv")
    old = pd.read_csv(path)
    new = train[train.label == label].rename(columns={"text": "message"})[["message"]]
    pd.concat([old, new]).drop_duplicates().to_csv(path, index=False)
    print(name, "training rows:", len(old), "+", len(new))

# Move old Adaption results aside so a new run is made
for f in ("runs.json", "adapted_scam.csv", "adapted_safe.csv"):
    if os.path.exists(f"data/{f}"):
        os.replace(f"data/{f}", f"data/old_{f}")
print("test messages:", len(test))