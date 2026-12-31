"""python adapt.py --test   (10 rows per class)    python adapt.py   (full)
Safe to run again after a network error: progress is kept in data/runs.json."""
import io, json, os, sys, time
import pandas as pd
from dotenv import load_dotenv
from adaption import Adaption, APIConnectionError

load_dotenv()
client = Adaption(timeout=300, max_retries=5)
TEST = "--test" in sys.argv
STATE = "data/runs.json"
runs = json.load(open(STATE)) if os.path.exists(STATE) else {}

def save():
    json.dump(runs, open(STATE, "w"), indent=2)

def status_of(ds):
    while True:
        try:
            return client.datasets.get_status(ds)
        except APIConnectionError:
            print("Network problem, retrying in 20 seconds...")
            time.sleep(20)

for name, label in (("scam", 1), ("safe", 0)):
    key = f"{'test' if TEST else 'full'}_{name}"
    if key not in runs:
        ds = client.datasets.upload_file(f"data/seed_{name}.csv").dataset_id
        runs[key] = {"id": ds, "started": False}
        save()
    ds = runs[key]["id"]

    s = status_of(ds)
    while s.status != "failed" and s.row_count is None:
        time.sleep(5)
        s = status_of(ds)
    if s.status == "running":
        runs[key]["started"] = True
        save()

    if not runs[key]["started"]:
        cfg = dict(
            column_mapping={"prompt": "message"},
            recipe_specification={"recipes": {"deduplication": True,
                                  "prompt_rephrase": False, "reasoning_traces": False}},
            brand_controls={"length": "minimal"},
            translate={"languages": ["hi", "pa"], "sample_rate": 1.0 if TEST else 0.5},
        )
        if TEST:
            cfg["job_specification"] = {"max_rows": 10}
        est = client.datasets.adapt(ds, estimate=True, **cfg)
        print(f"{name}: about {est.estimated_credits_consumed} credits")
        if input("Run it? (yes/no) ").strip().lower() != "yes":
            raise SystemExit("Stopped")
        run = client.datasets.adapt(ds, **cfg)
        print("Started run", run.run_id)
        runs[key]["started"] = True
        save()
        time.sleep(30)

    waited = 0
    while True:
        s = status_of(ds)
        print(f"{name}: {s.status}")
        if s.status == "succeeded":
            break
        if s.status == "failed":
            raise SystemExit(f"Run failed: {s.error_data}")
        if s.status == "awaiting_input" and waited >= 300:
            runs[key]["started"] = False
            save()
            raise SystemExit("The run did not start. Check this dataset on the website.")
        time.sleep(20)
        waited += 20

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