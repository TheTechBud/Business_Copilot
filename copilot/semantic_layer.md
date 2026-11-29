# Semantic Layer: Business Intelligence Copilot

This document specifies the exact database schema, join paths, metric definitions, and constraints for analytical queries over the Czech retail banking dataset.

---

## 1. Approved Tables and Columns

Only tables in `analytics.*` and `ml.*` are permitted. Queries referencing `raw.*`, `staging.*`, or system catalogs are strictly forbidden.

### `analytics.fact_transactions`
Contains individual bank transactions (credits, debits, cash withdrawals, fees, interest).
* `trans_id` (INT, PK): Unique transaction identifier.
* `account_id` (INT, FK -> `analytics.dim_account.account_id`): Associated account.
* `date_key` (INT, FK -> `analytics.dim_date.date_key`): Transaction date key (`YYYYMMDD`).
* `category_id` (INT, FK -> `analytics.dim_txn_category.category_id`): Classification of the transaction.
* `type` (VARCHAR): `'credit'` (deposit/inflow) or `'debit'` (withdrawal/outflow).
* `operation` (VARCHAR): Transaction channel (e.g. `'credit_in_cash'`, `'withdrawal_in_cash'`, `'remittance_to_other_bank'`).
* `amount` (NUMERIC(12,2)): Transaction amount in CZK (always positive).
* `balance_after` (NUMERIC(12,2)): Account balance recorded after transaction.
* `is_customer_initiated` (BOOLEAN): `TRUE` if initiated by customer; `FALSE` for automated bank fees/interest.

### `analytics.fact_loans`
Contains all granted loans (682 total).
* `loan_id` (INT, PK): Unique loan identifier.
* `account_id` (INT, FK -> `analytics.dim_account.account_id`): Borrower's account.
* `date_key` (INT, FK -> `analytics.dim_date.date_key`): Date the loan was granted.
* `amount` (NUMERIC(12,2)): Total loan principal granted.
* `duration_months` (INT): Term length (12, 24, 36, 48, or 60 months).
* `monthly_payment` (NUMERIC(12,2)): Monthly installment amount.
* `status_code` (VARCHAR): Loan status code:
  * `'A'`: Contract finished, no problems.
  * `'B'`: Contract finished, loan unpaid / in default (trouble).
  * `'C'`: Running contract, OK so far.
  * `'D'`: Running contract, client in debt / arrears (trouble).
* `is_finished` (BOOLEAN): `TRUE` for `'A'` and `'B'`; `FALSE` for `'C'` and `'D'`.
* `is_trouble` (BOOLEAN): `TRUE` for `'B'` and `'D'`; `FALSE` for `'A'` and `'C'`.

### `analytics.dim_date`
Calendar dimension (1993-01-01 to 1998-12-31, 2,191 days).
* `date_key` (INT, PK): Integer key format `YYYYMMDD`.
* `full_date` (DATE): Calendar date.
* `year` (INT): Calendar year (1993 to 1998).
* `quarter` (INT): Quarter (1 to 4).
* `month` (INT): Month (1 to 12).
* `month_name` (VARCHAR): English month name (e.g. `'January'`, `'December'`).
* `day` (INT): Day of month (1 to 31).
* `is_month_end` (BOOLEAN): `TRUE` if last day of calendar month.

### `analytics.dim_account`
Bank accounts (4,500 total).
* `account_id` (INT, PK): Account identifier.
* `district_id` (INT, FK -> `analytics.dim_district.district_id`): Branch district.
* `district_name` (VARCHAR): Name of the district.
* `region` (VARCHAR): One of 8 regions: `'Prague'`, `'Central Bohemia'`, `'South Bohemia'`, `'West Bohemia'`, `'North Bohemia'`, `'East Bohemia'`, `'South Moravia'`, `'North Moravia'`.
* `create_date_key` (INT, FK -> `analytics.dim_date.date_key`): Account opening date.
* `frequency` (VARCHAR): Statement issuance frequency (`'monthly'`, `'weekly'`, `'after_transaction'`).

### `analytics.dim_district`
Czech demographic data by district (77 districts).
* `district_id` (INT, PK): District code.
* `district_name` (VARCHAR): District name.
* `region` (VARCHAR): Geographic region.
* `inhabitants` (INT): Population count.
* `avg_salary` (NUMERIC(10,2)): Average gross salary in CZK.
* `unemployment_rate` (NUMERIC(5,2)): Unemployment rate (%).

### `analytics.dim_txn_category`
Transaction category lookup.
* `category_id` (INT, PK): Category key.
* `k_symbol` (VARCHAR): Czech k_symbol code (e.g. `'POPLATEK'`, `'UROK'`, `'SANKC. UROK'`).
* `category_name` (VARCHAR): Standardized category name (`'statement_fee'`, `'interest_credited'`, `'penalty_interest'`, `'household'`, `'pension'`, `'insurance'`, `'loan_payment'`, `'other'`).
* `is_bank_generated` (BOOLEAN): `TRUE` for fees/interest generated automatically by the bank.

### `ml.loan_risk_scores`
Machine learning loan risk scores (682 loans).
* `loan_id` (INT, PK): Loan identifier.
* `account_id` (INT): Account identifier.
* `risk_score` (NUMERIC(5,4)): Random Forest probability score (0.0000 to 1.0000). **Note: This is an ordinal rank score, not a calibrated default probability.**
* `risk_rank` (INT): Ordinal rank from 1 (highest risk) to 682 (lowest risk).
* `risk_band` (VARCHAR): Percentile band:
  * `'high'`: Top 20% riskiest (ranks 1–136).
  * `'medium'`: Next 30% (ranks 137–341).
  * `'low'`: Bottom 50% safest (ranks 342–682).
* `top_factors` (JSONB): Top feature contributions associated with the risk score.

### `ml.account_segments`
Customer RFM segmentation (4,500 accounts).
* `account_id` (INT, PK): Account identifier.
* `recency_days` (INT): Days since last customer-initiated transaction as of 1998-12-31.
* `frequency_txns` (INT): Count of customer-initiated transactions in 1998.
* `monetary_total` (NUMERIC(12,2)): Total customer-initiated volume in 1998.
* `segment` (VARCHAR): RFM segment:
  * `'champions'` (1,034 accounts, 23.0%): $F \ge 4, M \ge 4$.
  * `'loyal'` (968 accounts, 21.5%): $F \ge 3, M \ge 3$.
  * `'potential'` (1,333 accounts, 29.6%): $F \ge 3$ or $M \ge 3$.
  * `'low_engagement'` (1,144 accounts, 25.4%): Lower frequency and monetary.
  * `'dormant'` (21 accounts, 0.5%): Recency $\ge 90$ days.

---

## 2. Join Paths

Always join using foreign keys:
```sql
-- Transactions to date and account
FROM analytics.fact_transactions t
JOIN analytics.dim_date d ON t.date_key = d.date_key
JOIN analytics.dim_account a ON t.account_id = a.account_id
JOIN analytics.dim_txn_category c ON t.category_id = c.category_id

-- Loans to date, account, and ML risk scores
FROM analytics.fact_loans l
JOIN analytics.dim_date d ON l.date_key = d.date_key
JOIN analytics.dim_account a ON l.account_id = a.account_id
LEFT JOIN ml.loan_risk_scores r ON l.loan_id = r.loan_id

-- Accounts to district and RFM segments
FROM analytics.dim_account a
JOIN analytics.dim_district dist ON a.district_id = dist.district_id
LEFT JOIN ml.account_segments s ON a.account_id = s.account_id
```

---

## 3. Canonical Metric Definitions

1. **Customer-Initiated Transactions:**
   Only transactions where `c.is_bank_generated = FALSE` (excludes statement fees, credit interest, and penalty interest).
   * Total All-Time: **715,797** transactions.
   * Year 1998: **219,524** transactions.

2. **Net Cash Flow (CZK):**
   Difference between total credits (deposits) and total debits (withdrawals).
   `SUM(CASE WHEN t.type = 'credit' THEN t.amount ELSE -t.amount END)`
   * Total All-Time: **197,151,288.70 CZK**.
   * Year 1998: **27,145,207.10 CZK**.

3. **Fee Income (CZK):**
   Sum of statement fees and penalty interest charged by the bank.
   `SUM(t.amount)` where `c.category_name IN ('statement_fee', 'penalty_interest')`.
   * Total All-Time: **2,724,081.50 CZK** (statement fees 2,683,184.00 + penalty interest 40,897.50).
   * Year 1998: **842,820.40 CZK** (statement fees 835,322.00 + penalty interest 7,498.40).
   * Year 1997: **750,537.20 CZK** (statement fees 743,714.00 + penalty interest 6,823.20).

4. **Loan Portfolio & Trouble Loans:**
   Total loans: **682**.
   Trouble loans: Loans with `status_code IN ('B', 'D')`. Total: **76** (11.14%).
   * Status `'A'`: 203 finished OK.
   * Status `'B'`: 31 finished in default / trouble.
   * Status `'C'`: 403 running OK.
   * Status `'D'`: 45 running in arrears / trouble.

5. **Active Accounts:**
   Accounts with at least one customer-initiated transaction in a given year.
   * 1998: **4,492** active accounts out of 4,500 total (99.8%).
   * 1998 Txns per active account: **48.9**.

6. **Temporal Coverage:**
   Data strictly spans **1993-01-01 to 1998-12-31**.
   Phrases such as *"latest month"*, *"last month"*, or *"recently"* refer to **December 1998**, never today.

---

## 4. What Does NOT Exist (Negative Knowledge)

* **No Revenue column:** Banking revenue is multifaceted. Do not hallucinate a `revenue` column. Answer questions about revenue by explaining that fee income is the closest proxy and reporting fee income alongside net flow.
* **No Churn label:** Only 21 accounts (0.5%) are dormant. The bank periodically posted interest to accounts even if the client was inactive. Do not attempt churn prediction; offer loan trouble risk instead.
* **No Latest Balance:** Intra-day transactions lack time-of-day timestamps. Calculating a single "closing balance" for a specific second introduces false certainty.
* **No Causal Explanations:** The data provides descriptive facts and statistical associations. Never claim a feature or event *caused* loan default.

---

## 5. Worked SQL Examples

### Example 1: Net Flow and Transactions for 1998
```sql
SELECT 
    COUNT(*) AS customer_transactions,
    SUM(CASE WHEN t.type = 'credit' THEN t.amount ELSE -t.amount END) AS net_flow
FROM analytics.fact_transactions t
JOIN analytics.dim_date d ON t.date_key = d.date_key
JOIN analytics.dim_txn_category c ON t.category_id = c.category_id
WHERE d.year = 1998 AND c.is_bank_generated = FALSE;
```

### Example 2: Trouble Loans by Region
```sql
SELECT 
    a.region,
    COUNT(l.loan_id) AS total_loans,
    COUNT(CASE WHEN l.status_code IN ('B', 'D') THEN 1 END) AS trouble_loans,
    ROUND(COUNT(CASE WHEN l.status_code IN ('B', 'D') THEN 1 END)::NUMERIC / COUNT(l.loan_id)::NUMERIC, 4) AS trouble_rate
FROM analytics.fact_loans l
JOIN analytics.dim_account a ON l.account_id = a.account_id
GROUP BY a.region
ORDER BY trouble_loans DESC;
```

### Example 3: Top 5 Highest Risk Running Loans
```sql
SELECT 
    l.loan_id,
    l.account_id,
    l.amount,
    l.monthly_payment,
    r.risk_score,
    r.risk_band,
    r.risk_rank
FROM analytics.fact_loans l
JOIN ml.loan_risk_scores r ON l.loan_id = r.loan_id
WHERE l.is_finished = FALSE
ORDER BY r.risk_rank ASC
LIMIT 5;
```
