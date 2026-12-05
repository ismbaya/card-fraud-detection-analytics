-- 02_views.sql

CREATE INDEX IF NOT EXISTS idx_txn_card_time ON transactions (card_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_txn_fraud ON transactions (is_fraud);

DROP VIEW IF EXISTS v_fraud_by_category;
CREATE VIEW v_fraud_by_category AS
SELECT merchant_category,
       COUNT(*)                                   AS transactions,
       SUM(is_fraud)                              AS fraud_transactions,
       ROUND(100.0 * SUM(is_fraud) / COUNT(*), 3) AS fraud_rate_pct,
       ROUND(SUM(CASE WHEN is_fraud = 1 THEN amount ELSE 0 END), 2) AS fraud_amount_usd
FROM transactions
GROUP BY merchant_category;

DROP VIEW IF EXISTS v_rule_confusion;
CREATE VIEW v_rule_confusion AS
SELECT SUM(CASE WHEN flagged_by_rules = 'Yes' AND is_fraud = 1 THEN 1 ELSE 0 END) AS true_positives,
       SUM(CASE WHEN flagged_by_rules = 'Yes' AND is_fraud = 0 THEN 1 ELSE 0 END) AS false_positives,
       SUM(CASE WHEN flagged_by_rules = 'No'  AND is_fraud = 1 THEN 1 ELSE 0 END) AS false_negatives,
       SUM(CASE WHEN flagged_by_rules = 'No'  AND is_fraud = 0 THEN 1 ELSE 0 END) AS true_negatives
FROM transactions;
