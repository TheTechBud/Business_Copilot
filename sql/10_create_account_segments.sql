-- =============================================================================
-- 10_create_account_segments.sql
-- RFM Customer Segmentation (Master Plan Section 11)
--
-- Unit of analysis: 4,500 accounts (analytics.dim_account)
-- Reference date: 1998-12-31
-- R: Recency (days since last customer-initiated transaction to 1998-12-31)
-- F: Frequency (number of customer-initiated transactions in calendar year 1998)
-- M: Monetary (total customer-initiated credits/inflows in calendar year 1998)
--
-- Target table: ml.account_segments (schema ml survives staging/analytics rebuilds)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS ml;

CREATE TABLE IF NOT EXISTS ml.account_segments (
    account_id       INTEGER PRIMARY KEY,
    recency_days     INTEGER NOT NULL,
    frequency_1998   INTEGER NOT NULL,
    monetary_1998    NUMERIC(15, 2) NOT NULL,
    f_score          INTEGER NOT NULL CHECK (f_score BETWEEN 1 AND 5),
    m_score          INTEGER NOT NULL CHECK (m_score BETWEEN 1 AND 5),
    segment          TEXT NOT NULL CHECK (segment IN ('dormant', 'champions', 'loyal', 'potential', 'low_engagement')),
    computed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Calculate base RFM metrics per account
WITH raw_rfm AS (
    SELECT
        a.account_id,
        COALESCE(DATE '1998-12-31' - MAX(d.full_date) FILTER (WHERE NOT c.is_bank_generated), 9999) AS recency_days,
        COUNT(f.trans_id) FILTER (WHERE NOT c.is_bank_generated AND d.year = 1998) AS frequency_1998,
        COALESCE(SUM(f.amount) FILTER (WHERE NOT c.is_bank_generated AND d.year = 1998 AND f.direction = 'credit'), 0.00) AS monetary_1998
    FROM analytics.dim_account a
    LEFT JOIN analytics.fact_transactions f ON f.account_id = a.account_id
    LEFT JOIN analytics.dim_date d ON d.date_key = f.date_key
    LEFT JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
    GROUP BY a.account_id
),
cuts AS (
    SELECT
        percentile_cont(0.20) WITHIN GROUP (ORDER BY frequency_1998) AS f_p20,
        percentile_cont(0.40) WITHIN GROUP (ORDER BY frequency_1998) AS f_p40,
        percentile_cont(0.60) WITHIN GROUP (ORDER BY frequency_1998) AS f_p60,
        percentile_cont(0.80) WITHIN GROUP (ORDER BY frequency_1998) AS f_p80,
        percentile_cont(0.20) WITHIN GROUP (ORDER BY monetary_1998)  AS m_p20,
        percentile_cont(0.40) WITHIN GROUP (ORDER BY monetary_1998)  AS m_p40,
        percentile_cont(0.60) WITHIN GROUP (ORDER BY monetary_1998)  AS m_p60,
        percentile_cont(0.80) WITHIN GROUP (ORDER BY monetary_1998)  AS m_p80
    FROM raw_rfm
),
scored AS (
    SELECT
        r.account_id,
        r.recency_days,
        r.frequency_1998,
        r.monetary_1998,
        CASE
            WHEN r.frequency_1998 <= c.f_p20 THEN 1
            WHEN r.frequency_1998 <= c.f_p40 THEN 2
            WHEN r.frequency_1998 <= c.f_p60 THEN 3
            WHEN r.frequency_1998 <= c.f_p80 THEN 4
            ELSE 5
        END AS f_score,
        CASE
            WHEN r.monetary_1998 <= c.m_p20 THEN 1
            WHEN r.monetary_1998 <= c.m_p40 THEN 2
            WHEN r.monetary_1998 <= c.m_p60 THEN 3
            WHEN r.monetary_1998 <= c.m_p80 THEN 4
            ELSE 5
        END AS m_score
    FROM raw_rfm r
    CROSS JOIN cuts c
),
classified AS (
    SELECT
        account_id,
        recency_days,
        frequency_1998,
        monetary_1998,
        f_score,
        m_score,
        CASE
            WHEN recency_days >= 90 THEN 'dormant'
            WHEN f_score >= 4 AND m_score >= 4 THEN 'champions'
            WHEN f_score >= 3 AND m_score >= 3 THEN 'loyal'
            WHEN f_score >= 3 OR m_score >= 3 THEN 'potential'
            ELSE 'low_engagement'
        END AS segment
    FROM scored
)
INSERT INTO ml.account_segments (
    account_id,
    recency_days,
    frequency_1998,
    monetary_1998,
    f_score,
    m_score,
    segment,
    computed_at
)
SELECT
    account_id,
    recency_days,
    frequency_1998,
    monetary_1998,
    f_score,
    m_score,
    segment,
    NOW()
FROM classified
ON CONFLICT (account_id) DO UPDATE SET
    recency_days   = EXCLUDED.recency_days,
    frequency_1998 = EXCLUDED.frequency_1998,
    monetary_1998  = EXCLUDED.monetary_1998,
    f_score        = EXCLUDED.f_score,
    m_score        = EXCLUDED.m_score,
    segment        = EXCLUDED.segment,
    computed_at    = EXCLUDED.computed_at;
