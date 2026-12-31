import re
import pandas as pd

YES = {"1", "scam", "fraud", "spam", "true", "yes"}
NO = {"0", "safe", "legit", "legitimate", "ham", "benign", "genuine", "false", "no", "not scam"}

def norm(t):
    return re.sub(r"\W+", " ", str(t).lower()).strip()

def to_label(v):
    s = str(v).strip().lower().removesuffix(".0")
    if s in YES: return 1
    if s in NO: return 0
    raise SystemExit(f"Unknown label '{v}'. Add it to YES or NO in common.py")

def pick(df, names):
    for n in names:
        if n in df.columns: return n
    raise SystemExit(f"None of {names} found. Columns are: {list(df.columns)}")
