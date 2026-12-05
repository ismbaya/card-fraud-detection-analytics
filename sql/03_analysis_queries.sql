-- 03_analysis_queries.sql  (named queries -> outputs/sql_results/)

-- name: headline_kpis
SELECT COUNT(*) AS transactions,
       COUNT(DISTINCT customer_id) AS customers,
       ROUND(SUM(amount), 0) AS amount_usd,
       SUM(is_fraud) AS fraud_transactions,
       ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3) AS fraud_rate_pct,
       ROUND(SUM(CASE WHEN is_fraud = 1 THEN amount ELSE 0 END), 0) AS fraud_amount_usd
FROM transactions;

-- name: fraud_by_type
SELECT fraud_type, COUNT(*) AS cases,
       ROUND(AVG(amount), 2) AS avg_amount,
       ROUND(100.0 * SUM(CASE WHEN new_device_for_customer = 'Yes' THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_new_device,
       ROUND(100.0 * SUM(CASE WHEN amount < 5 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_under_5_usd
FROM transactions
GROUP BY fraud_type
ORDER BY cases DESC;

-- name: fraud_by_category
SELECT * FROM v_fraud_by_category ORDER BY fraud_rate_pct DESC;

-- name: fraud_by_country
SELECT merchant_country, COUNT(*) AS transactions, SUM(is_fraud) AS fraud_transactions,
       ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3) AS fraud_rate_pct
FROM transactions
GROUP BY merchant_country
ORDER BY fraud_rate_pct DESC;

-- name: fraud_by_hour
SELECT hour, COUNT(*) AS transactions, SUM(is_fraud) AS fraud_transactions,
       ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3) AS fraud_rate_pct
FROM transactions
GROUP BY hour
ORDER BY hour;

-- name: monthly_trend
SELECT substr(date, 1, 7) AS month, COUNT(*) AS transactions, SUM(is_fraud) AS fraud_transactions,
       ROUND(SUM(CASE WHEN is_fraud = 1 THEN amount ELSE 0 END), 2) AS fraud_amount_usd,
       SUM(SUM(is_fraud)) OVER (ORDER BY substr(date, 1, 7)) AS cumulative_fraud
FROM transactions
GROUP BY substr(date, 1, 7)
ORDER BY month;

-- name: rule_performance
SELECT true_positives, false_positives, false_negatives,
       ROUND(100.0 * true_positives / (true_positives + false_positives), 2) AS precision_pct,
       ROUND(100.0 * true_positives / (true_positives + false_negatives), 1) AS recall_pct
FROM v_rule_confusion;

-- name: rule_hits_by_fraud_type
SELECT fraud_type,
       SUM(CASE WHEN rule_card_testing = 'Yes' THEN 1 ELSE 0 END)           AS card_testing_rule,
       SUM(CASE WHEN rule_new_device_high_amount = 'Yes' THEN 1 ELSE 0 END) AS new_device_rule,
       SUM(CASE WHEN rule_transfer = 'Yes' THEN 1 ELSE 0 END)               AS transfer_rule,
       COUNT(*)                                                             AS transactions
FROM transactions
GROUP BY fraud_type;

-- name: customer_velocity_test
-- Velocity tested in SQL: transactions by the same customer in the hour up to each one, using a
-- RANGE window over epoch seconds. Result: fraud is not concentrated in bursts in this data,
-- which is why the rules lean on device and amount signals instead.
-- strftime('%s') is SQLite; in PostgreSQL use EXTRACT(EPOCH FROM timestamp).
WITH t AS (
    SELECT customer_id, is_fraud, amount, CAST(strftime('%s', timestamp) AS INTEGER) AS epoch
    FROM transactions
), v AS (
    SELECT customer_id, is_fraud, amount,
           COUNT(*) OVER (PARTITION BY customer_id ORDER BY epoch RANGE BETWEEN 3600 PRECEDING AND CURRENT ROW) AS txn_1h
    FROM t
)
SELECT CASE WHEN txn_1h >= 3 THEN '3+ in 1 hour' WHEN txn_1h = 2 THEN '2 in 1 hour' ELSE '1 in 1 hour' END AS burst,
       COUNT(*) AS transactions, SUM(is_fraud) AS fraud,
       ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3) AS fraud_rate_pct
FROM v
GROUP BY 1
ORDER BY 1;

-- name: top_risk_merchants
-- Merchants with at least 3 fraud cases, ranked by fraud rate.
SELECT merchant_id, merchant_category, COUNT(*) AS transactions, SUM(is_fraud) AS fraud,
       ROUND(100.0 * SUM(is_fraud) / COUNT(*), 2) AS fraud_rate_pct,
       DENSE_RANK() OVER (ORDER BY 1.0 * SUM(is_fraud) / COUNT(*) DESC) AS risk_rank
FROM transactions
GROUP BY merchant_id, merchant_category
HAVING SUM(is_fraud) >= 3
ORDER BY risk_rank
LIMIT 25;
