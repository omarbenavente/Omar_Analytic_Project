# 🍷 Predicting Churn: Direct-to-Consumer (DTC) Wine Memberships

**Georgia Institute of Technology — M.S. in Analytics (MGT 6748: Applied Practicum)**  
**Industry Sponsor:** ArchetypeID  
**Authors:** Caleb Becker, Omar Benavente, and Alex Stamps  
**Completed:** July 2026

---

## 📋 Table of Contents
- [Executive Summary](#executive-summary)
- [Dataset & Entity Resolution](#dataset--entity-resolution)
- [Iterative Modeling Framework](#iterative-modeling-framework)
  - [Phase 1: Unsupervised Driver Discovery & Inactive Reclassification](#phase-1-unsupervised-driver-discovery--inactive-reclassification)
  - [Phase 2: RFM & Demographic Baseline Classification](#phase-2-rfm--demographic-baseline-classification)
  - [Phase 3: Proactive Lead-Time Forecasting (Production Model)](#phase-3-proactive-lead-time-forecasting-production-model)
- [Model Evaluation & Validation](#model-evaluation--validation)
- [Key Churn Drivers & Business Insights](#key-churn-drivers--business-insights)
- [Deployment & Risk Stratification Strategy](#deployment--risk-stratification-strategy)
- [Repository Structure](#repository-structure)

---

<a id="executive-summary"></a>
## 🎯 Executive Summary

Direct-to-consumer (DTC) wineries typically rely on lagging attrition metrics—identifying cancellations only after recurring club revenue has been lost. In partnership with **ArchetypeID**, this project shifts wineries from reactive tracking to **proactive churn intervention** by forecasting membership cancellations **1, 2, and 3 months before they occur**.

Using over **590,000 order line items** across **133,719 orders** spanning 2006–2026, we engineered seasonality-adjusted rolling purchase ratios and lifetime behavioral features. Our final **Histogram-Based Gradient Boosting** pipeline achieved **98.11% – 98.78% test accuracy** across 1- to 3-month prediction horizons, verified for stability via 100-iteration Monte Carlo Cross-Validation, and paired with a three-tier (**Low / Medium / High**) risk stratification system to guide targeted retention outreach.

---

<a id="dataset--entity-resolution"></a>
## 🗄️ Dataset & Entity Resolution

The raw data aggregated four relational tables linked via unique `Contact ID` keys:
* **Memberships:** 6,890 unique memberships across 5,605 contacts (status, signup date, cancellation date, cancellation reason).
* **Contacts:** 7,770 unique contacts (demographics, affluence, RFM scores/segments, lifetime value).
* **Orders:** 590,000+ item-level records across 133,719 unique orders (Nov 22, 2006 – Jan 12, 2026), capturing channel, delivery method, tasting room attribution, gift flags, `$0` orders, product types, varietals, bottle volume, and vintage.
* **Net Sales:** Contact-level annual spend (1–5 years prior), cases sold, average order value (AOV), price per bottle, and discount rates.

### Chronological Membership Merging
Because 367 contacts held multiple memberships (up to 6 per contact) while orders were logged at the contact level rather than membership level, overlapping or zero-day-gap memberships were chronologically merged. If an `Active` membership was contiguous with a prior `Cancelled` record, the unified timeline was consolidated into a single continuous `Active` membership from the earliest signup date.

---

<a id="iterative-modeling-framework"></a>
## 🔬 Iterative Modeling Framework

An early audit revealed that **66.7% of nominally "Active" members had placed zero orders in the 90 days prior to the data cutoff (Jan 12, 2026)**. To resolve this ambiguity and build a forward-looking forecasting system, we executed three iterative Courses of Action (COAs):

<a id="phase-1-unsupervised-driver-discovery--inactive-reclassification"></a>
### Phase 1: Unsupervised Driver Discovery & Inactive Reclassification (COA 1)
* **Dormancy Thresholding:** Evaluated 3-month vs. 6-month non-ordering cutoffs to separate silent dormancy from active status. A 3-month cutoff caused an artificial spike in late 2025, whereas a **6-month cutoff** aligned with historical attrition patterns—yielding **3,715 Cancelled (62.9%)**, **1,964 Active (33.3%)**, and **224 Inactive (3.8%)** memberships (*n* = 5,903).
* **Principal Component Analysis (PCA):** Compressed the collinear demographic, RFM, and order feature space into **19 orthogonal components** capturing **90% of total variance** (PC1: 23.3%, PC2: 14.8%, PC3: 12.9%). Logistic regression on PCA components achieved **96.20% validation accuracy** and **0.989 ROC-AUC**, confirming that churn is multi-dimensional rather than driven by a single threshold.

<a id="phase-2-rfm--demographic-baseline-classification"></a>
### Phase 2: RFM & Demographic Baseline Classification (COA 2)
* Aggregated order and net sales metrics across 7,579 customers (54 one-hot encoded and standardized features) with Lasso cross-validation for feature selection.
* Benchmarked **Logistic Regression**, **Random Forest**, **Gradient Boosting**, and **XGBoost** using 5-fold cross-validation on a 70% / 15% / 15% split.
* **Gradient Boosting** achieved **97.48% test accuracy** (97.32% ROC-AUC). However, because COA 1 and COA 2 relied on static end-of-record snapshots, they classified *current* status rather than forecasting *upcoming* cancellations.

<a id="phase-3-proactive-lead-time-forecasting-production-model"></a>
### Phase 3: Proactive Lead-Time Forecasting — Production Model (COA 3)
To predict whether an active member will churn in the next **1, 2, or 3 months**, every membership was anchored to a dynamic **Order Reference Date** set to the end of the month *n* months prior to cancellation (or prior to Jan 12, 2026 for active members):

| Prediction Horizon | Reference Date (Active Cohort) | Reference Date (Example Cancelled: `10-20-2020`) |
| :--- | :--- | :--- |
| **1-Month Lead Time** | `12-31-2025` | `09-30-2020` |
| **2-Month Lead Time** | `11-30-2025` | `08-31-2020` |
| **3-Month Lead Time** | `10-31-2025` | `07-31-2020` |

* **Seasonality-Adjusted Rolling Ratios:** Because winery orders peak in Jan–May and Aug–Sep while dipping in Oct–Dec, raw 3-month order counts introduced seasonal bias. We engineered **8 three-month historical lookback bins** (covering 1–24 months prior to the reference date) normalized as ratios against the cohort average during the exact same calendar window (`Bin_0_Rel_Orders` through `Bin_7_Rel_Orders`, plus relative volume and product counts). Bins predating a member's signup were preserved as `NaN` so tree-based models would not confuse new tenure with inactivity.
* **Hyperparameter Tuning & Stability Testing:** Evaluated Decision Tree, Random Forest, and Histogram-Based Gradient Boosting on an **80% / 10% / 10%** split using **50-iteration Random Search CV** (optimizing F1), followed by **100-iteration Monte Carlo Cross-Validation (MCCV)**.

---

<a id="model-evaluation--validation"></a>
## 📊 Model Evaluation & Validation

### 1-Month Lead-Time Test Set Comparison
| Model | Test Accuracy | Precision | Recall | F1-Score | MCCV F1 Mean (SD) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Histogram-Based Gradient Boosting** | **98.11%** | **98.37%** | **98.63%** | **98.50%** | **~0.985 (0.0035)** |
| **Random Forest** | 96.40% | 95.76% | 98.63% | 97.17% | ~0.971 (0.0047) |

### Performance Across Prediction Horizons (Histogram-Based Gradient Boosting)
| Prediction Lead Time | Test Accuracy | Precision | Recall | F1-Score |
| :--- | :---: | :---: | :---: | :---: |
| **1-Month Lead Time** | 98.11% | 98.37% | 98.63% | 98.50% |
| **2-Month Lead Time** | **98.78%** | 98.36% | **99.72%** | **99.04%** |
| **3-Month Lead Time** | 97.87% | 97.77% | 98.87% | 98.32% |

> **Feature Ablation Verification:** Paired *t*-tests across the 100 MCCV runs confirmed that retaining product-type counts and proportions (such as `Collateral` and `Other` SKUs) produced statistically significant improvements (*p* < 0.001) in Accuracy, Precision, and F1 across all three lead times compared to models excluding product-type features.

---

<a id="key-churn-drivers--business-insights"></a>
## 💡 Key Churn Drivers & Business Insights

1. **In-Person Engagement Anchors Retention:** Retained members exhibit substantially higher proportions of **Carry Out** orders, **Tasting Room** visits, and **Collateral / General Merchandise** purchases (membership upgrades, event items, tote bags), whereas churned members rely heavily on remote **Pickup** and transactional wine-only shipments.
2. **Relative Order Velocity Drops Before Cancellation:** Across all eight 3-month lookback windows, active members consistently maintain higher order-count ratios relative to seasonal peers than members approaching cancellation.
3. **Varietal & Wine Type Signals:** Active members purchase a higher share of **White wines** (particularly **Sauvignon Blanc**) alongside **Syrah**, whereas cancelled members show higher concentrations in **Cabernet Franc, Chardonnay, and Merlot**.
4. **RFM & Age Segmentation:** Members aged **50–59** account for the highest volume of cancellations, and RFM segments labeled *Loyal Customers at Risk* (71.8% churn) and *Customers to Watch* (47.8% churn) represent the highest-leverage intervention cohorts.

---

<a id="deployment--risk-stratification-strategy"></a>
## 🚀 Deployment & Risk Stratification Strategy

Models are designed to run on the **1st day of each month** against currently active memberships, bucketing predicted churn probabilities into three actionable tiers:

* 🟢 **Low Risk (P < 50%):** Standard club communications and scheduled shipments.
* 🟡 **Medium Risk (50% ≤ P < 80%):** Soft engagement nudges (complimentary tasting passes, varietal recommendations, sommelier check-ins).
* 🔴 **High Risk (P ≥ 80%):** High-touch outreach, customizable shipment swaps, or targeted loyalty incentives.

**Operational Tradeoff:** While **Histogram-Based Gradient Boosting** delivers the highest overall accuracy and lowest MCCV variance, its predicted probabilities are polarized near `0` and `1` (flagging almost all at-risk members as *High Risk*). Larger wineries can deploy Gradient Boosting for maximum recall, whereas boutique wineries with smaller hospitality teams can deploy **Random Forest**, which produces a broader distribution across the *Medium Risk* tier to prioritize limited staff bandwidth.

---

<a id="repository-structure"></a>
## 📁 Repository Structure

```text
├── data/
│   └── README.md                      # Schema documentation (raw client data excluded under NDA)
├── notebooks/
│   ├── 01_membership_merging_and_eda.ipynb
│   ├── 02_coa1_pca_and_dormancy_analysis.ipynb
│   ├── 03_coa2_rfm_classification.ipynb
│   └── 04_coa3_lead_time_forecasting_and_mccv.ipynb
├── src/
│   ├── preprocessing.py               # Chronological membership merging & order cleaning
│   ├── feature_engineering.py         # Reference-date anchoring & seasonal ratio bins
│   └── train_evaluate.py              # RandomSearchCV, MCCV stability & risk tiering
├── reports/
│   └── Team_2_Final_Report.pdf        # Full Georgia Tech MGT 6748 Practicum Report
└── README.md
