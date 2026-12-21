# Power BI dashboard specification (build this in Power BI Desktop)

Power BI Desktop runs on Windows, which you have. I cannot create the .pbix file for you; this is the exact recipe.

**Cost check.** Power BI Desktop is free to download. Its PostgreSQL connector has included the Npgsql provider since
December 2019, so no driver install is needed (older blog posts that say otherwise are outdated). Publishing a report to
the Power BI online service or sharing it with others may need a license; I have not verified the current terms, so plan to
export screenshots and a PDF for your portfolio instead.

## 1. Load the data (Import mode)

1. Home > Get data > PostgreSQL database. Server `localhost`, database `business_analytics_copilot`. Choose **Import**
   (about a million rows fits easily). Use "Database" credentials with your `postgres` user. Do not save the file
   with credentials anywhere public; later we add a read-only database user.
2. Tick: `analytics.dim_date`, `dim_district`, `dim_account`, `dim_txn_category`, `fact_transactions`, `fact_loans`,
   and `ml.loan_risk_scores`. Click Load. Rename the tables to the names without the schema (`dim_date`, ...).
3. Do NOT load `raw` or `staging`: the dashboard reads only the finished layers.

## 2. Model (Model view)

| From (many) | To (one) | Notes |
|---|---|---|
| fact_transactions[date_key] | dim_date[date_key] | single direction |
| fact_transactions[account_id] | dim_account[account_id] | single direction |
| fact_transactions[txn_category] | dim_txn_category[txn_category] | single direction |
| dim_account[district_id] | dim_district[district_id] | single direction |
| fact_loans[date_key] | dim_date[date_key] | single direction |
| fact_loans[account_id] | dim_account[account_id] | single direction |
| loan_risk_scores[loan_id] | fact_loans[loan_id] | one-to-one, both directions |

Check that Power BI created exactly these and no others (delete any automatic extras).
Then: right-click `dim_date` > Mark as date table > `full_date`. Sort `month_name` by `month`. Hide the key columns
(`date_key`, `account_id`, ...) in report view. Add the measures from `dashboard/measures.dax`.

## 3. Verify BEFORE you design anything (cards with no slicers)

| Measure | Expected |
|---|---|
| Total Transactions | 1,056,320 |
| Customer Transactions | 715,797 |
| Accounts Open | 4,500 |
| Credits / Debits | 3,227,472,424.50 / 3,030,321,135.80 |
| Net Flow | 197,151,288.70 |
| Fee Income | 2,724,081.50 |
| Interest Paid to Customers | 27,470,689.50 |
| Loans / Loan Amount Issued | 682 / 103,261,740 |
| Loans in Trouble / Loan Trouble Rate | 76 / 11.1% |
| Loan Amount in Trouble | 15,580,152 (15.1% of issued) |
| High-Risk Loans | 136 |

With the year slicer on **1998**: Customer Transactions 219,524; Active Accounts 4,492; Txns per Active Account 48.9;
Net Flow 27,145,207.10; Fee Income 842,820.40. If any number differs, fix the model or measure first.

## 4. Pages

Style: one accent colour, grey for everything else, a short title that states the takeaway, no 3-D, no pies.
On every page add a small text box naming the type of each number: **Fact** (counted from the data), **Model score**
(a prediction), **Recommendation** (a suggestion for people to check). Keep the three apart.

**Page 1: Executive overview.** Slicers: year, region. Cards: Accounts Open, Customer Transactions, Net Flow, Fee Income,
Loan Amount Issued, Loan Trouble Rate. Visuals: line of Customer Transactions by `year_month` with Active Accounts on a second
axis; column of Net Flow by year; bar of Customer Transactions by region; bar of value by `txn_category` (shows value, not
count: cash dominates the money). Takeaway to write yourself: how much of the growth is more accounts versus more activity?

**Page 2: Customer intelligence.** Slicers: region, owner gender, Owner Age Band. Visuals: accounts by age band; Txns per
Active Account by region (expect them to look alike); table of the top 10 accounts by Customer Transactions; clustered
column of accounts with and without a card or loan. An RFM segmentation panel will be added when that step is built.

**Page 3: Risk (model scores).** Visuals: cards High-Risk Loans and Running High-Risk Loan Amount; clustered column of
Loan Trouble Rate by `risk_band` (Fact: how often each band actually ended in trouble); bar of Loans by region split by
band; histogram-style column of Loans by risk score range; table of the 20 highest `risk_rank` loans with amount,
date, score, band. Optional: parse `top_factors` (Power Query > Add column > Parse > JSON) to show the main reasons.
Add this note: "Scores rank loans; they are not probabilities and do not prove cause."

**Page 4: Recommendations.** Cards: Loan Amount in Trouble, Loan Amount in Trouble %, Running High-Risk Loan Amount.
Bar: Loan Amount in Trouble by region (Fact; remember north Bohemia has 1 trouble loan out of 61, so avoid conclusions).
Table: running loans in the high band sorted by score (Recommendation: review these first). Three text boxes of
investigation areas, each tagged Fact / Model score / Recommendation. Mention the limits from `README.md` and `reports/ml/metrics.json` (detailed notes kept locally in git-ignored `Dont_upload/docs/`).

## 5. Done when

All section 3 numbers match, every page has a labelled takeaway, and you can explain each measure aloud (what it counts,
what it excludes, why). Export each page as an image and the report as PDF (File > Export) into `dashboard/screenshots/`.
Do not commit the .pbix if you are unsure what it contains: it embeds a full copy of the imported data.
