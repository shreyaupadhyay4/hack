import io, sys
import pandas as pd
from dotenv import load_dotenv
from adaption import Adaption

load_dotenv()
client = Adaption(timeout=300, max_retries=5)
name, ds = sys.argv[1], sys.argv[2]
label = {"scam": 1, "safe": 0}[name]

status = client.datasets.get_status(ds)
print("Status:", status.status)
if status.status != "succeeded":
    raise SystemExit("Not finished yet. Try again later.")

raw = client.datasets.download(ds, file_format="csv").text()
open(f"data/raw_{name}.csv", "w", encoding="utf-8").write(raw)
df = pd.read_csv(io.StringIO(raw))
print("Output columns:", list(df.columns))
cols = [c for c in ("enhanced_prompt", "prompt", "message") if c in df.columns]
if not cols:
    raise SystemExit("Send me the output columns line.")
text = df[cols].bfill(axis=1).iloc[:, 0]
out = pd.DataFrame({"text": text, "label": label}).dropna()
out.to_csv(f"data/adapted_{name}.csv", index=False)
hindi = out.text.str.contains("[\u0900-\u097F]").sum()
punjabi = out.text.str.contains("[\u0A00-\u0A7F]").sum()
print(f"{name}: {len(out)} rows | Hindi: {hindi} | Punjabi: {punjabi}")