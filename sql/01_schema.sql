-- 01_schema.sql
-- Clean card transactions with engineered fraud signals (python/01_clean_features.py).
-- SQLite and PostgreSQL. In PostgreSQL use TIMESTAMP for timestamp and NUMERIC(12,2) for amount.

DROP TABLE IF EXISTS transactions;

CREATE TABLE transactions (
    transaction_id              VARCHAR(16) PRIMARY KEY,
    timestamp                   TEXT NOT NULL,          -- UTC, yyyy-mm-dd hh:mm:ss
    customer_id                 VARCHAR(12) NOT NULL,
    card_id                     VARCHAR(16) NOT NULL,
    merchant_id                 VARCHAR(10),
    merchant_category           VARCHAR(25),
    merchant_country            CHAR(2),
    merchant_city               VARCHAR(40),
    transaction_type            VARCHAR(10),
    amount                      REAL CHECK (amount > 0),
    is_fraud                    INTEGER CHECK (is_fraud IN (0, 1)),
    fraud_type                  VARCHAR(25),
    date                        TEXT,
    hour                        INTEGER,
    weekday                     VARCHAR(3),
    device_key                  VARCHAR(12),
    hours_since_prev_card_txn    REAL,
    card_txn_last_1h            INTEGER,
    new_device_for_customer     VARCHAR(3),
    home_country                CHAR(2),
    foreign_country             VARCHAR(3),
    amount_vs_customer_median   REAL,
    small_amount_under_5        VARCHAR(3),
    rule_card_testing           VARCHAR(3),
    rule_new_device_high_amount VARCHAR(3),
    rule_transfer               VARCHAR(3),
    rules_triggered             INTEGER,
    flagged_by_rules            VARCHAR(3)
);
