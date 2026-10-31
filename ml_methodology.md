# Machine learning methodology: loan trouble (question P1)

All numbers below were measured on the Berka data (682 loans) with scikit-learn 1.8, 5-fold stratified cross-validation
repeated 5 times. Re-running `python src\train_loan_risk.py` regenerates them; small differences (about 0.01) between
library versions are normal. The model is a decision-support score for a student project. It is **not production ready**.

## 1. The problem and the label

- Unit: one loan. Question: given what the bank knew **on the day the loan started**, which loans end in trouble?
- Label: `is_trouble = 1` when loan status is **B** (finished, not paid) or **D** (running, client in debt).
  76 of 682 loans (11.1%) are in trouble.
- Why not churn: this bank's accounts almost never go silent (0.1-0.7% for 90 days), so churn has too few positive cases.

## 2. Preventing leakage (the most important part)

| Rule | How it is enforced |
|---|---|
| Only information from before the loan date | Transactions count only if `trans_date < loan_date` (same day excluded: there is no time of day) |
| Nothing from the outcome or the future | No loan status, no later transactions, no cards issued after the loan, no `has_loan` / `card_count` from `dim_account` |
| Tested, not just promised | `tests/test_features.py` changes the future (later and same-day transactions, later cards, the loan status) and asserts every feature stays identical |
| Honest evaluation | Cross-validation scores are out-of-fold; a second check trains on earlier loans and tests on 1997 loans |

Known leak-adjacent limitation: the district statistics are 1995/1996 figures, so for 1993-1994 loans they were published
after the loan. They describe a slow-moving local economy and carry little weight in the model.

## 3. Features (22)

Loan terms (amount, duration, monthly payment); borrower (age at loan, gender, account age, card before loan);
district (average salary, unemployment 1995, urban %, entrepreneurs per 1000); behaviour before the loan
(transaction counts, money in and out in the last 90 days, average / lowest balance in the last 180 days, balance on the
last active day, overdraft penalty events, monthly payment relative to average monthly income).
Missing values (8 loans lack the 1995 unemployment rate) are filled with the median inside each model pipeline, so the
fill value is learned only from training data.

## 4. Results

| Model | ROC-AUC (mean, std) | PR-AUC (mean, std) | Recall in riskiest 20% |
|---|---|---|---|
| Baseline: always the base rate | 0.500 | 0.111 | 0.197 |
| Baseline: logistic regression, loan terms only | 0.656 (0.069) | 0.248 (0.084) | 0.395 |
| Logistic regression | 0.843 (0.059) | 0.558 (0.109) | 0.632 |
| Decision tree (depth 3) | 0.809 (0.049) | 0.361 (0.067) | 0.711 |
| Random forest | 0.887 (0.048) | 0.657 (0.101) | 0.711 |
| **Gradient boosting (selected)** | 0.874 (0.050) | 0.658 (0.090) | 0.684 |

- **Selection rule:** highest mean PR-AUC (it suits rare positives). Random forest is within one standard deviation, so the
  choice is a near-tie. The simpler logistic regression is clearly worse here.
- **Why the extra features matter:** loan terms alone give AUC 0.66; adding borrower, district and pre-loan behaviour gives 0.87.
- **Time-based check:** trained on 328 loans before 1997 (46 in trouble), tested on 196 loans from 1997 (26 in trouble):
  AUC 0.902 (loan terms only: 0.710).
- **Business rule "review the riskiest 20%" (136 loans):** catches 52 of 76 trouble loans (recall 68%), precision 38%, lift 3.4x.
  Confusion matrix: 52 true positives, 84 false positives, 24 false negatives, 522 true negatives.
  Why recall and precision both matter: missing a bad loan (false negative) costs money; flagging a good loan (false positive)
  costs analyst time and may lose a good customer.
- **Risk deciles:** the riskiest tenth of loans had a 60% observed trouble rate (41 of 68); deciles 6-10 together had about 1.5%.

## 5. What drives the score (permutation importance, drop in AUC when shuffled)

Lowest balance in the 180 days before the loan (0.067) > overdraft penalty events before the loan (0.044) > customer
transactions in the 90 days before (0.032) > monthly payment (0.018). In plain words: borrowers who were already short of
money, overdrawn or barely active before the loan were far more likely to end in trouble.
**This is association, not causation.** The model does not show that raising someone's balance would prevent trouble.

## 6. Per-loan explanations

For each loan we show the up-to-3 features that push its score up, using a what-if: replace one feature with the typical
(median) value and see how much the score falls. It is simple and model-agnostic, but it treats features one at a time
(SHAP would separate interactions). Loans with no positive-effect feature get an empty list.

## 7. What the model cannot tell us

- **Small sample:** 76 trouble loans. Fold-to-fold AUC varies by about 0.05, so treat every number as approximate.
- **Right-censored labels:** status C ("running, OK") loans can still go bad after 1998, so some "false positives" may be future
  trouble. 1998 loans are mostly too young to show trouble at all.
- **Scores are not probabilities.** The models use class weights or boosting, so a score of 0.9 does not mean a 90% chance.
  Use the rank and the observed rate per decile (section 4) instead.
- **One bank, one country, 1993-1998:** no claim about other banks or today.
- **No hyperparameter search and no external validation set.** Fixed, modest settings were used on purpose.
- **No intraday order:** features use only whole days before the loan.
- The secondary problem (P2, activity decline) is not built. The spec asks for depth over the number of models.
