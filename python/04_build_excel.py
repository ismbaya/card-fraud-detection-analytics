"""04_build_excel.py - formula-driven Excel dashboard on the daily summary: excel/fraud_monitoring_dashboard.xlsx"""
from pathlib import Path
import pandas as pd
from excel_dashboard import Dashboard

ROOT = Path(__file__).resolve().parents[1]
df = pd.read_csv(ROOT / "data" / "clean" / "daily_summary.csv")
df = df[["date", "month", "merchant_category", "merchant_country", "transactions", "fraud_transactions",
         "amount_usd", "fraud_amount_usd", "flagged_by_rules", "flagged_and_fraud"]]

d = Dashboard("Card fraud monitoring | 12 months of transactions",
              f"{df.transactions.sum():,} card transactions summarised to {len(df):,} day x category x country rows. Amounts in US dollars.",
              df, [("Month", "month"), ("Merchant category", "merchant_category"), ("Merchant country", "merchant_country")])
S = lambda col: d.metric("sum", col)
d.kpis([
    ("Transactions", S("transactions"), "#,##0"),
    ("Confirmed fraud", S("fraud_transactions"), "#,##0"),
    ("Fraud rate", d.metric("ratio", "fraud_transactions", column2="transactions"), "0.000%"),
    ("Fraud value (USD)", S("fraud_amount_usd"), "$#,##0"),
    ("Rule alert precision", d.metric("ratio", "flagged_and_fraud", column2="flagged_by_rules"), "0.0%"),
    ("Fraud caught by rules", d.metric("ratio", "flagged_and_fraud", column2="fraud_transactions"), "0.0%"),
])
d.summary("Confirmed fraud per month", "month", sorted(df.month.unique()), [
    ("Fraud cases", "sum", "fraud_transactions", None, None, "#,##0"),
    ("Caught by rules", "sum", "flagged_and_fraud", None, None, "#,##0")], chart="line")
cats = sorted(c for c in df.merchant_category.unique() if c != "transfer")  # transfers are all fraud (money-laundering ring), so they would swamp the chart
d.summary("Fraud rate by merchant category (purchases)", "merchant_category", cats, [
    ("Fraud rate", "ratio", "fraud_transactions", None, "transactions", "0.00%")], chart="bar", horizontal=True, fmt_chart="0.0%")
d.summary("Fraud rate by merchant country", "merchant_country", sorted(df.merchant_country.unique()), [
    ("Fraud rate", "ratio", "fraud_transactions", None, "transactions", "0.000%")], chart="bar", fmt_chart="0.00%")
d.summary("Fraud value by merchant category (USD)", "merchant_category", cats, [
    ("Fraud value", "sum", "fraud_amount_usd", None, None, "$#,##0")], chart="bar", fmt_chart="$#,##0")
d.add_notes([
    ("Source", "Synthetic card transaction dataset, 1,000,000 rows over 12 months (Oct 2024 to Oct 2025), 0.149% labelled fraud."),
    ("Processing", "Python cleaned the file, dropped IP addresses, hashed device IDs, built behaviour features and three rules, "
                   "then aggregated to one row per day, merchant category and country (the Data sheet)."),
    ("Rules", "1) amount under 5 USD on a device new to the customer (card testing); 2) new device and amount at least 1.5x the "
              "customer's median (account takeover); 3) any transfer (money-laundering ring)."),
    ("Rule alert precision", "Share of rule alerts that were confirmed fraud. Fraud caught by rules = recall."),
    ("Merchant coordinates", "Latitude and longitude in the raw file do not match the merchant country in 98% of rows, so no map is built."),
    ("Filters", "Yellow cells on the Dashboard are drop-downs; 'All' removes the filter."),
])
d.save(ROOT / "excel" / "fraud_monitoring_dashboard.xlsx")
print("saved")
