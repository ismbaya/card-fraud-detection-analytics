# Card fraud detection and monitoring

One million synthetic card transactions over twelve months, 0.149% of them confirmed fraud. The project profiles the four fraud types, builds simple explainable rules, tests them against a machine learning model on held-out months, and reports the results in SQL, Excel and Power BI.

![Precision and recall](docs/images/precision_recall.png)

## What the data says

- 1,490 fraud cases worth $37,144 among 1,000,000 transactions worth $38.2 million.
- **Card testing** (800 cases) is tiny amounts, $1.76 on average, and 89% came from a device the customer had never used before.
- **Account takeover** (210 cases) is larger amounts, $90 on average, and 93% on a new device.
- **Money-laundering ring** (80 cases) is every transfer in the data.
- **Geo-anomaly** (400 cases) cannot be told apart from normal spending with the fields provided. Customers here shop across many countries, so a "foreign country" rule flagged 73% of legitimate payments. I tested it and dropped it.
- Fraud rates barely move by hour, country or merchant category, so behaviour on the account matters more than where the payment happens.

## Rules against a model

Three rules, written to be explained to an operations team:

1. Amount under $5 on a device new to the customer (card testing)
2. New device and amount at least 1.5 times the customer's median (account takeover)
3. Any transfer (laundering ring)

Over the full year the rules catch 61% of fraud and 2.6% of alerts are fraud, 17 times better than random review.

On the last three months, held out from training:

| Method | Precision | Recall | Alerts |
|---|---|---|---|
| Three rules | 11.5% | 68.8% | 2,217 |
| Gradient boosting model, same alert volume | 10.4% | 62.6% | 2,217 |
| Gradient boosting model, set for 70% recall | 5.4% | 70.2% | 4,765 |

The model (PR-AUC 0.50) does not beat the rules here, because almost all the signal sits in two features, new device and amount. That is a useful result: simple rules are cheaper to run and easier to defend.

## Data quality

`docs/data_quality_log.csv` records the checks. No duplicate IDs, no zero or negative amounts, one currency, and fraud labels agree with fraud types. The merchant latitude and longitude do not match the merchant country in 98% of rows, so the coordinates are synthetic and no map is built from them. IP addresses are dropped and device IDs are hashed.

## Power BI dashboard

The report is in [`powerbi/FraudMonitoring.pbix`](powerbi/FraudMonitoring.pbix) (also saved as a Power BI project, `.pbip`, in the same folder).

**Fraud overview**

![Fraud overview](powerbi/screens/page1-fraud-overview.png)

**Fraud cases and rules**

![Fraud cases and rules](powerbi/screens/page2-fraud-cases-and-rules.png)

To refresh, open the .pbix, go to Transform data > Edit parameters, and set DataFolder to the data\clean folder wherever you cloned this repo, ending with a backslash. It ships set to `C:\PortfolioData\card-fraud-detection-analytics\data\clean\`.

## Excel dashboard

![Excel dashboard](docs/images/excel_dashboard.png)

## How it is built

| Step | Tool | Files |
|---|---|---|
| Clean and engineer features | Python (pandas, numpy) | `python/01_clean_features.py` |
| Query | SQL (SQLite, PostgreSQL-compatible) on all 1M rows | `sql/01_schema.sql`, `sql/02_views.sql`, `sql/03_analysis_queries.sql` |
| Model | Python (scikit-learn) | `python/03_model.py` |
| Visualise | Excel | `excel/fraud_monitoring_dashboard.xlsx` |
| Visualise | Power BI | `powerbi/FraudMonitoring.pbip` |

SQL includes fraud rates by type, category, country and hour, a confusion matrix for the rules, a running total of fraud by month, a merchant risk ranking with `DENSE_RANK`, and a velocity test using a `RANGE` window over epoch seconds (it showed no burst pattern, which is why the rules use device and amount).

Excel works from a daily summary (36,673 rows, one per day, category and country) with month, category and country filters. Power BI has the daily summary, every fraud case at row level and a date table, with 15 DAX measures including month-on-month change and rule precision and recall. The merchant category chart shows purchases only: all 80 transfers are fraud (the laundering ring), and their 100% rate would flatten every other bar. Note that the fraud-type visuals on page one respond to the month slicer but not to the category and country slicers, because they come from the case table.

To open the Power BI project: open the `.pbip` file in Power BI Desktop, set the `DataFolder` parameter to your local `data\clean\` folder ending with a backslash, then Refresh.

## Run it yourself

The raw file (175 MB) and the full clean file are too large for the repo. `data/clean/` holds the daily summary, every fraud case and a 61,490-row sample.

1. Download the dataset (see Data source below), unzip it and save the CSV as `data/raw/fraud_detection_dataset.csv`.
2. Then:

```bash
pip install -r requirements.txt
python run_all.py
```

## Data source and licence

- Dataset: Rashid, M. (2025). *Synthetic Banking Transaction Dataset with Multi-Pattern Fraud Labels for Machine Learning Research*, version 2. Mendeley Data. [doi:10.17632/ktbthg777x.2](https://doi.org/10.17632/ktbthg777x.2). Licence: CC BY 4.0.
- The data is synthetic: one million generated transactions with four planted fraud patterns. No real cardholder data is involved.
- The 175 MB raw file is not committed. The cleaned extracts in `data/clean/` are derived from it and shared under the same CC BY 4.0 terms.
- Code in this repo is MIT licensed (see `LICENSE`).

## How AI was used

I used Claude to draft parts of the Python and SQL. I tested every rule against the labels, checked the dashboard totals against the SQL results, and wrote the conclusions myself. No real cardholder data is involved.

## Author

Simon Mbaya James, MEAL and data analyst. [LinkedIn](https://www.linkedin.com/in/ismbaya) | [Portfolio](https://simonmbaya.com) | [GitHub](https://github.com/ismbaya)
