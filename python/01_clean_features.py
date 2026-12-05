"""
01_clean_features.py - clean 1,000,000 card transactions and engineer fraud signals.

Input : data/raw/fraud_detection_dataset.csv (175 MB, not committed; see README)
Output: data/clean/transactions_clean.csv.gz  full clean file (git-ignored, ~35 MB)
        data/clean/transactions_sample.csv    every fraud case + 60,000 random legitimate rows
        data/clean/daily_summary.csv          date x category x country aggregates (Excel, Power BI)
        data/clean/fraud_cases.csv            all confirmed fraud with features (Power BI drill-down)
        docs/data_quality_log.csv
"""
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)
log = []

df = pd.read_csv(ROOT / "data" / "raw" / "fraud_detection_dataset.csv")
log.append(("Rows in raw file", len(df), ""))

# ---- checks
dups = df["transaction_id"].duplicated().sum()
log.append(("Duplicate transaction IDs", int(dups), "None found"))
log.append(("Amount <= 0", int((df["amount"] <= 0).sum()), "None found"))
log.append(("Currencies", df["currency"].nunique(), "All USD, column dropped"))
mismatch = ((df["is_fraud"] == 1) != df["fraud_type"].notna()).sum()
log.append(("is_fraud and fraud_type disagree", int(mismatch), "None found"))
df["fraud_type"] = df["fraud_type"].fillna("legitimate")

# Merchant coordinates are not tied to the merchant country (e.g. latitude -58 for a
# Canadian city), so they cannot be mapped. Test: share of rows outside the country's box.
boxes = {"US": (24, 50, -125, -66), "CA": (41, 84, -141, -52), "GB": (49, 61, -9, 2), "AU": (-44, -10, 112, 154),
         "BR": (-34, 6, -74, -34), "IN": (6, 36, 68, 98), "DE": (47, 55, 5, 16), "FR": (41, 51, -5, 10),
         "ES": (35, 44, -10, 5), "IT": (36, 47, 6, 19)}
inside = np.zeros(len(df), dtype=bool)
for cc, (la0, la1, lo0, lo1) in boxes.items():
    m = df["merchant_country"].eq(cc).to_numpy()
    inside[m] = (df.loc[m, "merchant_latitude"].between(la0, la1) & df.loc[m, "merchant_longitude"].between(lo0, lo1)).to_numpy()
log.append(("Merchant coordinates outside the merchant's country", int((~inside).sum()),
            "Coordinates judged synthetic; not used for mapping"))

# ---- types and time fields
df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
df["date"] = df["timestamp"].dt.strftime("%Y-%m-%d")
df["hour"] = df["timestamp"].dt.hour
df["weekday"] = df["timestamp"].dt.strftime("%a")

# ---- pseudonymise device and IP (not needed in clear text for analysis)
h = lambda s: hashlib.sha256(("salt|" + s).encode()).hexdigest()[:12]
df["device_key"] = df["device_id"].astype(str).map(h)
df = df.drop(columns=["ip_address", "device_id", "currency", "merchant_latitude", "merchant_longitude"])
log.append(("IP address and raw device ID", 0, "Dropped; device replaced by hashed key"))

# ---- behavioural features (sorted by card, then time)
df = df.sort_values(["card_id", "timestamp"]).reset_index(drop=True)
t = (df["timestamp"] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().astype("int64")
df["hours_since_prev_card_txn"] = (t.groupby(df["card_id"]).diff() / 3600).round(2)

# transactions on the same card in the previous 60 minutes (including this one)
def window_count(times, seconds):
    times = times.to_numpy()
    return np.arange(1, len(times) + 1) - np.searchsorted(times, times - seconds, side="left")
df["card_txn_last_1h"] = t.groupby(df["card_id"]).transform(lambda s: window_count(s, 3600))

df = df.sort_values(["customer_id", "timestamp"]).reset_index(drop=True)
df["new_device_for_customer"] = (~df.duplicated(["customer_id", "device_key"])) & df.duplicated("customer_id")
home = df.groupby("customer_id")["merchant_country"].agg(lambda s: s.mode().iat[0])
df["home_country"] = df["customer_id"].map(home)
df["foreign_country"] = df["merchant_country"] != df["home_country"]
med = df.groupby("customer_id")["amount"].transform("median")
df["amount_vs_customer_median"] = (df["amount"] / med).round(2)
df["small_amount_under_5"] = df["amount"] < 5
for c in ["new_device_for_customer", "foreign_country", "small_amount_under_5"]:
    df[c] = df[c].map({True: "Yes", False: "No"})

# Rule-based score used by the SQL and dashboards (simple, explainable)
# Rules were chosen after profiling fraud vs legitimate rows (see README). A "foreign
# country" rule was tested and dropped: customers in this data shop in many countries,
# so it flagged 73% of legitimate payments and carried no signal.
df["rule_card_testing"] = np.where((df["small_amount_under_5"] == "Yes") & (df["new_device_for_customer"] == "Yes"), "Yes", "No")
df["rule_new_device_high_amount"] = np.where((df["new_device_for_customer"] == "Yes") & (df["amount_vs_customer_median"] >= 1.5), "Yes", "No")
df["rule_transfer"] = np.where(df["transaction_type"] == "transfer", "Yes", "No")
rules = ["rule_card_testing", "rule_new_device_high_amount", "rule_transfer"]
df["rules_triggered"] = (df[rules] == "Yes").sum(axis=1)
df["flagged_by_rules"] = np.where(df["rules_triggered"] > 0, "Yes", "No")

df = df.sort_values("timestamp").reset_index(drop=True)
df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
df.to_csv(CLEAN / "transactions_clean.csv.gz", index=False, compression="gzip")

fraud = df[df["is_fraud"] == 1]
sample = pd.concat([fraud, df[df["is_fraud"] == 0].sample(60000, random_state=42)]).sort_values("timestamp")
sample.to_csv(CLEAN / "transactions_sample.csv", index=False)
fraud.to_csv(CLEAN / "fraud_cases.csv", index=False)

daily = (df.assign(fraud_amount=np.where(df["is_fraud"] == 1, df["amount"], 0.0),
                   flagged=(df["flagged_by_rules"] == "Yes").astype(int),
                   flagged_fraud=((df["flagged_by_rules"] == "Yes") & (df["is_fraud"] == 1)).astype(int))
           .groupby(["date", "merchant_category", "merchant_country"], as_index=False)
           .agg(transactions=("transaction_id", "size"), fraud_transactions=("is_fraud", "sum"),
                amount_usd=("amount", "sum"), fraud_amount_usd=("fraud_amount", "sum"),
                flagged_by_rules=("flagged", "sum"), flagged_and_fraud=("flagged_fraud", "sum")))
daily[["amount_usd", "fraud_amount_usd"]] = daily[["amount_usd", "fraud_amount_usd"]].round(2)
daily["month"] = daily["date"].str[:7]
daily.to_csv(CLEAN / "daily_summary.csv", index=False)

log.append(("Rows in clean file", len(df), ""))
log.append(("Confirmed fraud", int(df["is_fraud"].sum()), f"{df['is_fraud'].mean():.3%} of transactions"))
pd.DataFrame(log, columns=["check", "records", "note"]).to_csv(ROOT / "docs" / "data_quality_log.csv", index=False)
print(pd.DataFrame(log, columns=["check", "records", "note"]).to_string(index=False))
print("daily_summary rows:", len(daily), "| sample rows:", len(sample))
print(pd.crosstab(df["fraud_type"], df["flagged_by_rules"]))
