"""
05_build_powerbi.py - generate powerbi/FraudMonitoring.pbip.
Model: daily_summary (fact, all 1M transactions aggregated) + fraud_cases (every confirmed fraud,
row level) + dim_date. Set DataFolder to this repo's data/clean/ folder and Refresh.
"""
from pathlib import Path
import pandas as pd
import pbip_builder as pb

ROOT = Path(__file__).resolve().parents[1]
dates = pd.DataFrame({"date": pd.date_range("2024-10-01", "2025-10-31", freq="D")})
dates["year"] = dates.date.dt.year
dates["month_number"] = dates.date.dt.month
dates["year_month"] = dates.date.dt.strftime("%Y-%m")
dates["weekday"] = dates.date.dt.strftime("%a")
dates["weekday_number"] = dates.date.dt.weekday + 1
dates["date"] = dates.date.dt.strftime("%Y-%m-%d")
dates.to_csv(ROOT / "data" / "clean" / "dim_date.csv", index=False)

F, C = "daily_summary", "fraud_cases"
daily_cols = [("date", "dateTime"), ("month", "string"), ("merchant_category", "string"), ("merchant_country", "string"),
              ("transactions", "int64"), ("fraud_transactions", "int64"), ("amount_usd", "double"),
              ("fraud_amount_usd", "double"), ("flagged_by_rules", "int64"), ("flagged_and_fraud", "int64")]
case_cols = [("transaction_id", "string"), ("date", "dateTime"), ("hour", "int64"), ("customer_id", "string"),
             ("merchant_category", "string"), ("merchant_country", "string"), ("transaction_type", "string"),
             ("amount", "double"), ("fraud_type", "string"), ("new_device_for_customer", "string"),
             ("amount_vs_customer_median", "double"), ("hours_since_prev_card_txn", "double"),
             ("rule_card_testing", "string"), ("rule_new_device_high_amount", "string"), ("rule_transfer", "string"),
             ("flagged_by_rules", "string")]
date_cols = [("date", "dateTime"), ("year", "int64"), ("month_number", "int64"), ("year_month", "string"),
             ("weekday", "string"), ("weekday_number", "int64")]
M = [
    ("Total Transactions", f"SUM({F}[transactions])", "#,0", "Volume", F),
    ("Transaction Value", f"SUM({F}[amount_usd])", "$#,0", "Volume", F),
    ("Fraud Cases", f"SUM({F}[fraud_transactions])", "#,0", "Fraud", F),
    ("Fraud Value", f"SUM({F}[fraud_amount_usd])", "$#,0", "Fraud", F),
    ("Fraud Rate", "DIVIDE([Fraud Cases], [Total Transactions])", "0.000%", "Fraud", F),
    ("Fraud Rate (bps)", "[Fraud Rate] * 10000", "0.0", "Fraud", F),
    ("Rule Alerts", f"SUM({F}[flagged_by_rules])", "#,0", "Rules", F),
    ("Rule Precision", f"DIVIDE(SUM({F}[flagged_and_fraud]), [Rule Alerts])", "0.0%", "Rules", F),
    ("Rule Recall", f"DIVIDE(SUM({F}[flagged_and_fraud]), [Fraud Cases])", "0.0%", "Rules", F),
    ("Fraud Cases Prev Month", "CALCULATE([Fraud Cases], DATEADD(dim_date[date], -1, MONTH))", "#,0", "Fraud", F),
    ("Fraud Cases MoM %", "DIVIDE([Fraud Cases] - [Fraud Cases Prev Month], [Fraud Cases Prev Month])", "0.0%", "Fraud", F),
    ("Case Count", f"COUNTROWS({C})", "#,0", "Cases", C),
    ("Avg Fraud Amount", f"AVERAGE({C}[amount])", "$#,0.00", "Cases", C),
    ("New Device Share", f'DIVIDE(CALCULATE([Case Count], {C}[new_device_for_customer] = "Yes"), [Case Count])', "0.0%", "Cases", C),
    ("Missed By Rules", f'CALCULATE([Case Count], {C}[flagged_by_rules] = "No")', "#,0", "Cases", C),
]
measures = [{"name": n, "dax": d, "format": f, "folder": g, "table": t} for n, d, f, g, t in M]
c = lambda col, t=F: ("column", t, col)
m = lambda name, t=F: ("measure", name, t)
slicers = [
    {"type": "slicer", "pos": (20, 10, 400, 70), "title": "Month", "fields": {"Values": [c("year_month", "dim_date")]}},
    {"type": "slicer", "pos": (430, 10, 410, 70), "title": "Merchant category", "fields": {"Values": [c("merchant_category")]}},
    {"type": "slicer", "pos": (850, 10, 410, 70), "title": "Merchant country", "fields": {"Values": [c("merchant_country")]}},
]
pages = [
    {"name": "Fraud overview", "visuals": slicers + [
        dict(v, fields={"Values": [("measure", v["fields"]["Values"][0][1], F)]}) for v in pb.kpi_row(
            ["Total Transactions", "Fraud Cases", "Fraud Rate", "Fraud Value", "Rule Precision", "Rule Recall"], y=90)] + [
        {"type": "lineChart", "pos": (20, 215, 820, 245), "title": "Fraud cases per month",
         "fields": {"Category": [c("year_month", "dim_date")], "Y": [m("Fraud Cases")]}},
        {"type": "donutChart", "pos": (850, 215, 410, 245), "title": "Fraud cases by type",
         "fields": {"Category": [c("fraud_type", C)], "Y": [m("Case Count", C)]}},
        {"type": "clusteredBarChart", "pos": (20, 470, 620, 240), "title": "Fraud rate by merchant category, purchases only (basis points)",
         "fields": {"Category": [c("merchant_category")], "Y": [m("Fraud Rate (bps)")]}, "sort": m("Fraud Rate (bps)"),
         # the 80 transfers are all fraud (laundering ring): 10,000 bps would flatten every other bar
         "exclude": ("daily_summary", "merchant_category", ["transfer"])},
        {"type": "clusteredColumnChart", "pos": (650, 470, 610, 240), "title": "Fraud rate by merchant country (basis points)",
         "fields": {"Category": [c("merchant_country")], "Y": [m("Fraud Rate (bps)")]}, "sort": m("Fraud Rate (bps)")},
    ]},
    {"name": "Fraud cases and rules", "visuals": [
        {"type": "slicer", "pos": (20, 10, 400, 70), "title": "Fraud type", "fields": {"Values": [c("fraud_type", C)]}},
        {"type": "slicer", "pos": (430, 10, 410, 70), "title": "Flagged by rules", "fields": {"Values": [c("flagged_by_rules", C)]}},
    ] + [dict(v, fields={"Values": [("measure", v["fields"]["Values"][0][1], C)]}) for v in pb.kpi_row(
            ["Case Count", "Avg Fraud Amount", "New Device Share", "Missed By Rules"], y=90)] + [
        {"type": "clusteredColumnChart", "pos": (20, 215, 620, 260), "title": "Cases caught and missed by the rules, by fraud type",
         "fields": {"Category": [c("fraud_type", C)], "Series": [c("flagged_by_rules", C)], "Y": [m("Case Count", C)]}},
        {"type": "clusteredColumnChart", "pos": (650, 215, 610, 260), "title": "Fraud cases by hour of day (UTC)",
         "fields": {"Category": [c("hour", C)], "Y": [m("Case Count", C)]}},
        {"type": "tableEx", "pos": (20, 485, 1240, 225), "title": "Confirmed fraud cases",
         "fields": {"Values": [c("transaction_id", C), c("date", C), c("customer_id", C), c("merchant_category", C),
                               c("amount", C), c("fraud_type", C), c("new_device_for_customer", C), c("flagged_by_rules", C)]}},
    ]},
]
tables = [
    {"name": F, "csv": "daily_summary.csv", "columns": daily_cols},
    {"name": C, "csv": "fraud_cases.csv", "columns": case_cols},
    {"name": "dim_date", "csv": "dim_date.csv", "columns": date_cols, "date_key": "date", "sort_by": {"weekday": "weekday_number"}},
]
pb.build(ROOT / "powerbi", "FraudMonitoring", tables, measures, pages,
         relationships=[(F, "date", "dim_date", "date"), (C, "date", "dim_date", "date")],
         data_folder=r"C:\PortfolioData\card-fraud-detection-analytics\data\clean" + "\\")
print("Power BI project written")
