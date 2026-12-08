# 🎓 Student Debt & Parental Income: Impact on Financial Independence

**Georgia Institute of Technology — M.S. in Analytics (ISYE 6414: Regression Analysis)**  
**Broader Research Study:** *Student Debt, Social Infrastructure, and Inequality in Higher Education Outcomes*  
**Lead Author (Impact on Independence Section):** Omar Benavente Jr.  
**Collaborators (Complementary Sections):** Shreya Sunny, Santosha Spickard, Timothy Powell

---

## 📋 Table of Contents
- [Executive Summary](#executive-summary)
- [Data Sources & Variables](#data-sources--variables)
- [Methodology & Model Diagnostics](#methodology--model-diagnostics)
- [Model Comparison & Results](#model-comparison--results)
- [Key Findings & Socioeconomic Insights](#key-findings--socioeconomic-insights)
- [Limitations & Future Work](#limitations--future-work)
- [Repository Structure](#repository-structure)

---

<a id="executive-summary"></a>
## 🎯 Executive Summary

As U.S. tuition costs outpace grant-based aid, student loans have become the primary mechanism for financing higher education—directly affecting post-graduation financial independence and wealth accumulation. As part of a broader four-part statistical study on higher education inequality, this analysis investigates **how parental income and federal financial aid mitigate student loan debt** for dependent students.

Using institutional-level panel data merged from the **U.S. Department of Education College Scorecard**, **IPEDS**, and the **Bureau of Labor Statistics (BLS)** (*n* > 7,000 institutional observations), I built a progression of **nested Ordinary Least Squares (OLS) and Lasso regression models**. The final model explains **84.8% of the variance** (*R*² = 0.848, *p* < 2.2 × 10⁻¹⁶) in dependent student loan debt and demonstrates how intergenerational financial support and grant aid buffer rising tuition costs.

---

<a id="data-sources--variables"></a>
## 🗄️ Data Sources & Variables

All data used in this project are publicly available government datasets merged at the institution and state-year levels:

* **College Scorecard (U.S. Department of Education):**
  * **Response Variable:** Median student loan debt for dependent students.
  * **Institutional & Demographic Predictors:** Main campus indicator (`MAIN`), highest degree awarded (`HIGHDEG`), net tuition per FTE (`TUITFTE`), average age at entry (`AGE_ENTRY`), independent student share (`DEP_STAT_PCT_IND`), student debt counts (`DEBT_N`, `LO_INC_DEBT_N`, `MD_INC_DEBT_N`), median family/parent income (`MD_FAMINC`), and dependent family income brackets:
    * `DEP_INC_PCT_M1`: $30,000 – $48,000
    * `DEP_INC_PCT_M2`: $48,001 – $75,000
    * `DEP_INC_PCT_H1`: $75,001 – $110,000
    * `DEP_INC_PCT_H2`: $110,000+
* **IPEDS (National Center for Education Statistics):**
  * Student Financial Aid (SFA) metrics: average federal grant amount, percentage and count of students receiving federal grants, and in-state vs. out-of-state undergraduate aid distributions.
* **Bureau of Labor Statistics (BLS):**
  * Annual state-level unemployment rates (`Unemployment_rate`) to control for macroeconomic labor conditions.

---

<a id="methodology--model-diagnostics"></a>
## 🔬 Methodology & Model Diagnostics

To isolate the incremental effect of parental resources and financial aid on student borrowing, I constructed **three nested linear regression models**:

1. **Model 1a (Baseline Institutional & Macroeconomic Model):** Includes College Scorecard institutional/student variables and state unemployment rates, *excluding* parental income and IPEDS financial aid.
2. **Model 2a (+ Parental Income):** Adds institutional median family income (`MD_FAMINC`) to test whether parental financial capacity alters borrowing sensitivity to tuition.
3. **Model 3 (+ Financial Aid & Lasso Feature Selection):** Incorporates all predictors alongside IPEDS Student Financial Aid (SFA) data.

### Statistical Diagnostics
* **Goodness-of-Fit (GOF) & Transformations:** Residual diagnostics on Models 1a and 2a indicated skewness, leading to a **log-transformation** of the median dependent debt response variable to satisfy OLS normality and homoscedasticity assumptions.
* **Multicollinearity Control:** Evaluated predictors using **Variance Inflation Factors (VIF)** and applied **Lasso regression** on the full feature set (Model 3) to prune 4 collinear/redundant predictors while retaining 25 statistically significant variables.

---

<a id="model-comparison--results"></a>
## 📊 Model Comparison & Results

| Model | Scope | Target Scale | Multiple *R*² | Adjusted *R*² | Residual Std. Error | *F*-Statistic (*p*-value) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **Model 1a** | Baseline (College Scorecard + BLS) | Log-Transformed | 0.8081 | 0.8076 | 0.2612 (7,089 DF) | 1,865 (*p* < 2.2 × 10⁻¹⁶) |
| **Model 2a** | Model 1a + Parental Income (`MD_FAMINC`) | Log-Transformed | 0.8163 | 0.8158 | 0.2555 (7,088 DF) | 1,853 (*p* < 2.2 × 10⁻¹⁶) |
| **Model 3 (Lasso)** | Full Model + IPEDS Financial Aid | Untransformed ($) | **0.8480** | **0.8475** | $1,693 (7,080 DF) | 1,580 (*p* < 2.2 × 10⁻¹⁶) |

---

<a id="key-findings--socioeconomic-insights"></a>
## 💡 Key Findings & Socioeconomic Insights

1. **Parental Income Buffers Tuition Sensitivity:** Introducing median family income (`MD_FAMINC`) in Model 2a improved explanatory power (*R*² rose from 0.8081 to 0.8163) and reduced the magnitude of the tuition fee (`TUITFTE`) coefficient, showing that parental financial support partially absorbs rising tuition costs.
2. **The Middle-Income Borrowing Squeeze:** Once parental income is controlled, both high-income brackets (`DEP_INC_PCT_H1`, `DEP_INC_PCT_H2`) and low-income aid-eligible cohorts (`DEP_INC_PCT_M1`, `LO_INC_DEBT_N`) exhibit negative associations with loan debt. In contrast, middle-income students (`DEP_INC_PCT_M2`, $48k–$75k) show a strong positive association with debt—frequently earning too much to qualify for maximum need-based grants, yet not enough to pay tuition out of pocket.
3. **Financial Aid Significantly Expands Explanatory Power:** Adding IPEDS Student Financial Aid data in the Lasso-selected Model 3 lifted *R*² to **0.848** and further dampened the tuition-to-debt relationship, confirming that grant-based aid directly mitigates borrowing burdens.
4. **Degree Level & Entry Age Drive Higher Debt:** Older entry age (`AGE_ENTRY`) and advanced/specialized credentials—particularly **Graduate** and **Certified** degree programs—are strongly associated with higher student loan balances.

---

<a id="limitations--future-work"></a>
## ⚠️ Limitations & Future Work

* **Institutional vs. Student-Level Granularity:** Because College Scorecard and IPEDS aggregate metrics at the institution level (medians, means, counts), individual within-school variation cannot be directly observed.
* **Missing Parental Demographics:** Publicly available data only capture institutional median parental income, omitting parental educational attainment and household structure.
* **Restricted Microdata:** Accessing restricted longitudinal datasets such as the **National Postsecondary Student Aid Study (NPSAS)** would allow future work to model individual-level intergenerational wealth transfers and causal repayment trajectories.

---

<a id="repository-structure"></a>
## 📁 Repository Structure

```text
├── data/
│   └── CollegeScorecard_Merged.csv        # Links & documentation for public College Scorecard, IPEDS, and BLS datasets
|   └── institution(IPEDS).csv
|   └── Unemployment_Rate.csv
|   └── Student_Financial_Aid(IPEDS).csv
├── scripts/
│   ├── Collecting and Wrangling Data(Python).ipynb    # Obtaining the raw data using sqlite from the helper function (helper_functions.py)
│   ├── helper_functions.py      # Uses the sqlite functions
│   └── Predict Student Dependency on Parent's income (R).ipynb    # Runs the overall Exploratory Data Analysis, models, and Lasso Regression
├── reports/
│   └── ISYE_6414_Final_Report.pdf  # Full Georgia Tech ISYE 6414 Regression Analysis Report
└── README.md
