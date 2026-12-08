"""
churn_pca.py

Combined end-to-end pipeline for the wine club membership / churn project.
This file merges six previously separate scripts into one, organized into
sections that mirror the original files. Each section's logic is wrapped
in functions so it can be run independently or as part of the full
pipeline via main().

Sections
--------
1. preprocessing            
   Load the four raw source tables (customer info, sales, membership,
   orders) from Excel/CSV files.

1b/1c. build cleaned_order_information / merged_memberships_demographics
   Ported directly from 1_order_cleaning.ipynb and 2_merge_memberships.ipynb:
   cleans the raw order-line-item export into `cleaned_order_information`,
   then merges/dedupes raw membership records and joins on contact
   demographics to build `merged_memberships_demographics`. This is what
   the "preprocess" step now runs, producing the CLEANED_ORDERS_PATH and
   MERGED_MEMBERSHIPS_PATH files consumed by every later section.

2. update_membership_activity 
   Recompute "Inactive" status for members whose last order was 6+
   months before the dataset cutoff, and back-fill a synthetic
   cancellation date / Days Active for those members.

3. membership_summary        
   Print descriptive stats about the membership file (status breakdown,
   tenure, cancellation reasons, signups/cancellations by month, etc).

4. order_summary              
   Print descriptive stats about the order/bottle-level file (order
   size, channel mix, delivery method, day-of-week, varietals, etc).

5. plot_cancellation_dates    
   Bar chart of Cancelled/Inactive counts by month.

6. churn_pca_analysis         
   Merge demographics + aggregated order behavior, run PCA to identify
   the factors that most separate Cancelled vs Active members, train a
   classifier, and score every Active member's cancellation risk.

Usage
-----
    # Run the full pipeline end to end (steps 2-6; step 1 is optional
    # raw-file loading, used only if your data still lives in 4 separate
    # source files rather than the already-merged CSV):
    python churn_pca.py --step all

    # Run a single step:
    python churn_pca.py --step update
    python churn_pca.py --step membership_summary --file updated_memberships_demographics.xlsx
    python churn_pca.py --step order_summary --file Cleaned_Order_Information.xlsx
    python churn_pca.py --step plot
    python churn_pca.py --step pca

Each step still expects the same input filenames as the original
scripts (edit the CONFIG constants below if yours live elsewhere).
"""

import argparse
from datetime import date

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from dateutil.relativedelta import relativedelta

from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    precision_recall_fscore_support,
    roc_auc_score,
    confusion_matrix
)


# =====================================================================
# CONFIG (shared across sections)
# =====================================================================

# Raw source files (Section 1 only)
CUSTOMER_INFO_PATH = "CustomerInformation.xlsx"
CUSTOMER_SALES_PATH = "CustomerSales.xlsx"
MEMBERSHIP_INFO_PATH = "MembershipInformation.xlsx"
ORDER_INFO_PATH = "OrderInformation.csv"

# Note: the cleaning/merging logic ported from the notebooks (Sections 1b/1c
# below) is driven entirely by these same 4 raw files:
#   ORDER_INFO_PATH      -> raw order line items (was "order details.xlsx")
#   MEMBERSHIP_INFO_PATH -> raw membership records (was "membership status.xlsx")
#   CUSTOMER_INFO_PATH   -> raw contact/demographic + RFM data (was "contact details.xlsx")
#   CUSTOMER_SALES_PATH  -> not used by the cleaning/merging steps, same as
#                           in the original script; only loaded for the
#                           preprocess preview.

# Merged / working files (Sections 2-6)
MERGED_MEMBERSHIPS_PATH = "merged_memberships_demographics.csv"
CLEANED_ORDERS_PATH = "Cleaned_Order_Information.xlsx"
UPDATED_MEMBERSHIPS_PATH = "updated_memberships_demographics.xlsx"

# Inactivity rule (Section 2)
CUTOFF_DATE = date(2026, 1, 19)
INACTIVITY_THRESHOLD_MONTHS = 6
ACTIVE_CUTOFF = CUTOFF_DATE - relativedelta(months=INACTIVITY_THRESHOLD_MONTHS)

# Churn model config (Section 6)
CATEGORICAL_FEATURES = [
    "Gender",
    "Area Affluence",
    "Age Group",
    "RFM Category",
    "RFM Segment",
    "Email Type",
    "Contact Initial Order Type",
    "Contact Status",
    "Contact State",
]
NUMERIC_FEATURES_BASE = [
    "Days Active",
    "Previous Memberships",
    "Contact Months Since Last Order",
    "Contact Months Since First Order",
    "Lifetime Value",
    "Recency",
    "Frequency",
    "Monetary",
]
LEAKAGE_COLUMNS = ["Last Cancellation Reason", "Final Cancelled Date"]
RANDOM_STATE = 42


# =====================================================================
# SECTION 1: RAW DATA LOADING  (was preprocessing.py)
# =====================================================================

def create_tables_from_separate_files():
    """
    Creates 4 data tables from 4 separate Excel/CSV files.
    Assumes CustomerInformation.xlsx, CustomerSales.xlsx,
    MembershipInformation.xlsx, OrderInformation.csv.
    """

    # Table 1: Contact Demographics & RFM Data
    cust_info_columns = [
        "Contact ID", "Contact State", "Large Metro Area", "Small Metro Area",
        "Contact City", "Contact Zip Code", "Gender", "Area Affluence",
        "Age Group", "Contact Status", "Contact Months Since Last Order",
        "Contact Months Since First Order", "RFM Category", "RFM Score",
        "RFM Segment", "Email Type", "Contact Initial Order Type",
        "Lifetime Value", "Last Signed up Club Membership Status",
    ]
    table1 = pd.read_excel(CUSTOMER_INFO_PATH, usecols=cust_info_columns)

    # Table 2: Sales History (5 years)
    cust_sales_columns = [
        "Contact ID", "Net Sales 5YAGO", "Net Sales 4YAGO", "Net Sales 3YAGO",
        "Net Sales 2YAGO", "Net Sales 1YAGO", "Cases Sold (Excl $0) CP",
        "750ml Bottles Per Order (Excl $0) CP", "AOV (Excl $0) CP",
        "Avg Price Per Bottle (Excl $0) CP", "Discounts % (Excl $0) CP",
    ]
    table2 = pd.read_excel(CUSTOMER_SALES_PATH, usecols=cust_sales_columns)

    # Table 3: Club Membership Details
    membership_columns = [
        "Contact ID", "Membership ID", "Last Cancellation Reason",
        "Club Membership Status", "Final Cancelled Date", "Initial Signed Up Date",
    ]
    table3 = pd.read_excel(MEMBERSHIP_INFO_PATH, usecols=membership_columns)

    # Table 4: Order Line Items
    order_info_columns = [
        "Contact ID", "Order ID", "Order Number", "Channel Type",
        "Order Delivery Method", "Is Linked To Tasting", "Completed Quarter",
        "Completed Year Quarter", "Completed Month", "Completed Week",
        "Completed Day of the Week", "Order As Gift", "$0 Order",
        "Week Day of Month", "Product Type", "Varietal", "Wine Type",
        "Item SKU", "Volume In Ml", "Vintage",
    ]
    table4 = pd.read_csv(ORDER_INFO_PATH, usecols=order_info_columns)

    return table1, table2, table3, table4


def run_preprocessing_preview():
    """Load the 4 raw tables and print a shape/head preview."""
    try:
        t1, t2, t3, t4 = create_tables_from_separate_files()
        print("Tables loaded from separate Excel files")
    except FileNotFoundError:
        print("files not located in directory")
        return None

    print(f"\nTable 1 (Customer Information): {t1.shape[0]} rows, {t1.shape[1]} columns")
    print(f"Table 2 (Customer Sales): {t2.shape[0]} rows, {t2.shape[1]} columns")
    print(f"Table 3 (Membership History): {t3.shape[0]} rows, {t3.shape[1]} columns")
    print(f"Table 4 (Order Information): {t4.shape[0]} rows, {t4.shape[1]} columns")

    print("Customer Information Table (First 5 Rows):")
    print(t1.head())
    print("\nCustomer Sales Table (First 5 Rows):")
    print(t2.head())
    print("\nMembership History Table (First 5 Rows):")
    print(t3.head())
    print("\nOrder Information Table (First 5 Rows):")
    print(t4.head())

    return t1, t2, t3, t4


# =====================================================================
# SECTION 1b: BUILD cleaned_order_information  (was 1_order_cleaning.ipynb)
# =====================================================================

def _read_table(path, **kwargs):
    """Read a .csv/.tsv or .xlsx/.xls file based on its extension, so raw
    paths from CONFIG can point at either format interchangeably."""
    if str(path).lower().endswith(('.csv', '.tsv')):
        return pd.read_csv(path, **kwargs)
    return pd.read_excel(path, **kwargs)


def _get_order_date(year, month, week_day_of_month):
    """Reconstruct an actual calendar date from a 'Completed Year' /
    'Completed Month' / 'Week Day of Month' triple, e.g. '2 TUE' means
    the 2nd Tuesday of that month."""
    target_day_iter = int(week_day_of_month.split(' ')[0][0])
    target_day_name = week_day_of_month.split(' ')[1]

    d_bom = pd.Timestamp(year=year, month=month, day=1)

    i = 0
    for day in range(1, d_bom.days_in_month + 1):
        dom = pd.Timestamp(year=year, month=month, day=day)
        if dom.day_name().upper()[:3] == target_day_name.upper():
            i += 1
            if i == target_day_iter:
                return dom

    return pd.NaT


def create_cleaned_order_information(
    raw_path=ORDER_INFO_PATH,
    output_path=CLEANED_ORDERS_PATH,
):
    """
    Builds the cleaned order-line-item table (cleaned_order_information),
    replicating 1_order_cleaning.ipynb:
      - splits "Completed Year Quarter" / "Completed Month" into plain
        year / month numbers
      - fills blank sentinel (' ') values with sensible defaults
      - casts columns to their proper dtypes
      - derives an actual "Order Date" from year/month/week-day-of-month
      - cleans "Volume In Ml" outliers/placeholders
      - derives "Wine Age in Years" from Vintage and Order Date
      - drops the now-redundant raw date-part columns

    raw_path defaults to ORDER_INFO_PATH (the same raw order file used by
    the original 4-file pipeline), and is read as CSV or Excel based on
    its extension. Writes the result to output_path (xlsx or csv,
    inferred from the extension) and returns the DataFrame.
    """
    order_df_original = _read_table(raw_path)
    order_df = order_df_original.copy()

    # split Year Quarter and retain just Year for order date
    order_df['Completed Year Quarter'] = order_df['Completed Year Quarter'].apply(
        lambda x: x.split('_')[0]
    )
    order_df.rename(columns={'Completed Year Quarter': 'Completed Year'}, inplace=True)

    # split Month and retain month number (ex 1 for January) for order date
    order_df['Completed Month'] = order_df['Completed Month'].apply(lambda x: x.split('_')[0])

    # replace blank (' ') entries for various columns with appropriate value
    order_df['Is Linked To Tasting'] = np.where(
        order_df['Is Linked To Tasting'] == ' ', False, order_df['Is Linked To Tasting']
    )
    order_df['Product Type'] = np.where(
        order_df['Product Type'] == ' ', 'Other', order_df['Product Type']
    )
    order_df['Varietal'] = np.where(order_df['Varietal'] == ' ', 'None', order_df['Varietal'])
    order_df['Wine Type'] = np.where(order_df['Wine Type'] == ' ', 'None', order_df['Wine Type'])
    order_df['Vintage'] = pd.to_numeric(order_df['Vintage'], errors='coerce')

    # 'Completed Week' can arrive as a plain number or a prefixed label
    # like 'W48'; strip any non-digit characters before casting to Int64.
    order_df['Completed Week'] = pd.to_numeric(
        order_df['Completed Week'].astype(str).str.extract(r'(\d+)')[0], errors='coerce'
    )

    # set types of columns
    order_df = order_df.astype({
        'Contact ID': 'str',
        'Order ID': 'str',
        'Order Number': 'int64',
        'Channel Type': 'category',
        'Order Delivery Method': 'category',
        'Is Linked To Tasting': 'category',
        'Completed Quarter': 'category',
        'Completed Year': 'Int64',
        'Completed Month': 'Int64',
        'Completed Week': 'Int64',
        'Completed Day of the Week': 'str',
        'Order As Gift': 'category',
        '$0 Order': 'category',
        'Week Day of Month': 'category',
        'Product Type': 'category',
        'Varietal': 'category',
        'Wine Type': 'category',
        'Item SKU': 'category',
    })

    # derive an actual order date from year / month / week-day-of-month
    order_df['Order Date'] = order_df.apply(
        lambda x: _get_order_date(x['Completed Year'], x['Completed Month'], x['Week Day of Month']),
        axis=1,
    )

    # clean "Volume In Ml": snap near-750 values to 750, fix 0/1 placeholders
    order_df['Volume In Ml'] = pd.to_numeric(order_df['Volume In Ml'], errors='coerce')
    order_df['Volume In Ml'] = np.where(
        (order_df['Volume In Ml'] < 780) & (order_df['Volume In Ml'] > 740),
        750, order_df['Volume In Ml'],
    )
    order_df['Volume In Ml'] = np.where(
        (order_df['Volume In Ml'] <= 1) & (order_df['Product Type'] == 'Wine'),
        750, order_df['Volume In Ml'],
    )
    order_df['Volume In Ml'] = np.where(order_df['Volume In Ml'] <= 1, np.nan, order_df['Volume In Ml'])
    order_df['Volume In Ml'] = pd.to_numeric(order_df['Volume In Ml'], errors='coerce')

    # drop the now-redundant raw date-part columns
    order_df.drop(
        ['Completed Quarter', 'Completed Year', 'Completed Month', 'Completed Week',
         'Completed Day of the Week', 'Week Day of Month'],
        axis=1, inplace=True,
    )

    # derive wine age in years from vintage + order date
    mask = order_df['Vintage'].notna()
    order_df['Wine Age in Years'] = np.nan
    order_df.loc[mask, 'Wine Age in Years'] = (
        order_df.loc[mask, 'Order Date'].dt.year - order_df.loc[mask, 'Vintage']
    )

    if str(output_path).lower().endswith('.csv'):
        order_df.to_csv(output_path, index=False, header=True)
    else:
        order_df.to_excel(output_path, index=False)
    print(f"Done. Output: {output_path}")

    return order_df


# =====================================================================
# SECTION 1c: BUILD merged_memberships_demographics  (was 2_merge_memberships.ipynb)
# =====================================================================

def _merge_contact_memberships(contact_memberships, active_as_of_date):
    """Merge overlapping/continuous memberships for a single Contact ID.
    Retains 'Active' status if any membership in the grouping is active."""
    contact_memberships = contact_memberships.sort_values(
        by=["Initial Signed Up Date", "Final Cancelled Date"],
        na_position="last",
    )

    merged_rows = []
    current = contact_memberships.iloc[0].copy()

    for i in range(1, len(contact_memberships)):
        next_row = contact_memberships.iloc[i]

        current_end = current["Final Cancelled Date"]
        next_start = next_row["Initial Signed Up Date"]
        next_end = next_row["Final Cancelled Date"]

        # overlap if current is active/open-ended OR next starts before/on current end
        if pd.isna(current_end) or next_start <= current_end:

            # extend end date unless current is already active/open-ended
            if pd.isna(current_end):
                current["Final Cancelled Date"] = pd.NaT
            else:
                current["Final Cancelled Date"] = max(current_end, next_end)

            # Active wins
            if (
                current["Club Membership Status"] == "Active"
                or next_row["Club Membership Status"] == "Active"
            ):
                current["Club Membership Status"] = "Active"
                current["Final Cancelled Date"] = active_as_of_date

            # keep latest cancellation reason when next row extends the interval
            if not pd.isna(next_end) and (pd.isna(current_end) or next_end >= current_end):
                current["Last Cancellation Reason"] = next_row["Last Cancellation Reason"]

        else:
            merged_rows.append(current)
            current = next_row.copy()

    merged_rows.append(current)

    return pd.DataFrame(merged_rows)


def create_merged_memberships_demographics(
    cleaned_order_df=None,
    orders_path=CLEANED_ORDERS_PATH,
    membership_path=MEMBERSHIP_INFO_PATH,
    contact_path=CUSTOMER_INFO_PATH,
    output_path=MERGED_MEMBERSHIPS_PATH,
):
    """
    Builds the merged memberships + demographics table
    (merged_memberships_demographics), replicating 2_merge_memberships.ipynb:
      - determines "active as of" date from the max order date
      - normalizes 'On Hold' -> 'Cancelled' status (per sponsor guidance)
      - drops cancelled memberships with no cancellation date
      - drops duplicate memberships that share a start date with an
        active membership for the same contact
      - collapses remaining exact duplicates
      - merges overlapping/continuous memberships per Contact ID
      - computes Days Active / Months Active / Previous Memberships
      - joins on contact demographics/RFM data and splits out
        Recency/Frequency/Monetary from the RFM Score
      - drops leakage columns before saving

    membership_path / contact_path default to MEMBERSHIP_INFO_PATH /
    CUSTOMER_INFO_PATH (the same raw files used by the original 4-file
    pipeline) and are read as CSV or Excel based on their extension.
    Writes the result to output_path (csv or xlsx, inferred from the
    extension) and returns the DataFrame.
    """
    # get max order date from the cleaned order data (arg takes priority
    # over re-reading orders_path from disk)
    if cleaned_order_df is None:
        cleaned_order_df = _read_table(orders_path)
    active_as_of_date = pd.Timestamp(pd.to_datetime(cleaned_order_df['Order Date']).max())

    # Member Status, cancellations, Reasons
    membership_df = _read_table(membership_path)

    # convert dates to date time
    membership_df['Final Cancelled Date'] = pd.to_datetime(
        membership_df['Final Cancelled Date'], format='%Y-%m-%d %H:%M:%S', errors='coerce'
    )
    membership_df['Initial Signed Up Date'] = pd.to_datetime(
        membership_df['Initial Signed Up Date'], format='%Y-%m-%d %H:%M:%S', errors='coerce'
    )

    # set 'Club Status Date' to max order date for Active members
    membership_df['Club Status Date'] = np.where(
        membership_df['Club Membership Status'] == 'Active',
        active_as_of_date, membership_df['Final Cancelled Date'],
    )

    # convert 'On Hold' statuses to 'Cancelled' per sponsor's guidance
    membership_df['Club Membership Status'] = np.where(
        membership_df['Club Membership Status'].isin(['On Hold', 'Cancelled']),
        'Cancelled', 'Active',
    )

    membership_df['Last Cancellation Reason'] = np.where(
        membership_df['Club Membership Status'] == 'Active',
        'Not Applicable', membership_df['Last Cancellation Reason'],
    )

    membership_df = membership_df.astype({
        'Contact ID': 'str',
        'Membership ID': 'str',
        'Last Cancellation Reason': 'category',
        'Club Membership Status': 'category',
        'Final Cancelled Date': 'datetime64[ns]',
        'Initial Signed Up Date': 'datetime64[ns]',
        'Club Status Date': 'datetime64[ns]',
    })

    # filter out 'Cancelled' memberships with no Club Status Date
    filtered_membership_df = membership_df[
        (membership_df['Club Membership Status'] == 'Active')
        | ((membership_df['Club Membership Status'] == 'Cancelled')
           & (membership_df['Club Status Date'].notna()))
    ].copy()

    # if a contact has an Active and Cancelled membership starting the same
    # day, keep the Active one and drop the Cancelled duplicate
    active_pairs = pd.MultiIndex.from_frame(
        filtered_membership_df.loc[
            filtered_membership_df['Club Membership Status'] == 'Active',
            ['Contact ID', 'Initial Signed Up Date']
        ].drop_duplicates()
    )
    row_pairs = pd.MultiIndex.from_frame(
        filtered_membership_df[['Contact ID', 'Initial Signed Up Date']]
    )
    mask_drop = (
        (filtered_membership_df['Club Membership Status'] == 'Cancelled')
        & (row_pairs.isin(active_pairs))
    )
    cleaned_membership_df = filtered_membership_df.loc[~mask_drop].copy()

    # remove any remaining duplicates based on all columns except Membership ID
    cleaned_membership_df.drop_duplicates(
        subset=['Contact ID', 'Last Cancellation Reason', 'Club Membership Status',
                'Club Status Date', 'Initial Signed Up Date'],
        keep='first', inplace=True,
    )

    # track how many Membership IDs remain per customer
    cleaned_membership_df['Num Appeared'] = (
        cleaned_membership_df.groupby('Contact ID')['Contact ID'].transform('size')
    )

    cleaned_membership_df.sort_values(
        by=['Num Appeared', 'Contact ID', 'Club Membership Status',
            'Initial Signed Up Date', 'Club Status Date'],
        ascending=[False, True, False, True, True], inplace=True,
    )
    cleaned_membership_df.reset_index(drop=True, inplace=True)

    # merge overlapping/continuous memberships per Contact ID
    merged_membership_df = (
        cleaned_membership_df
        .groupby('Contact ID', group_keys=False)
        .apply(lambda g: _merge_contact_memberships(g, active_as_of_date))
        .reset_index(drop=True)
    )
    merged_membership_df.sort_values(
        by=['Contact ID', 'Club Membership Status', 'Initial Signed Up Date', 'Club Status Date'],
        ascending=[True, False, True, True], inplace=True,
    )

    merged_membership_df['Days Active'] = (
        merged_membership_df['Club Status Date'] - merged_membership_df['Initial Signed Up Date']
    ).dt.days
    merged_membership_df['Months Active'] = (
        (merged_membership_df['Club Status Date'].dt.year - merged_membership_df['Initial Signed Up Date'].dt.year) * 12
        + (merged_membership_df['Club Status Date'].dt.month - merged_membership_df['Initial Signed Up Date'].dt.month)
    )

    merged_membership_df.sort_values(by=['Contact ID', 'Initial Signed Up Date'], inplace=True)
    merged_membership_df['Previous Memberships'] = merged_membership_df.groupby('Contact ID').cumcount()
    merged_membership_df.drop(columns=['Num Appeared'], inplace=True)

    # contact demographics / RFM data
    contact_df = _read_table(contact_path)
    contact_df = pd.DataFrame(
        np.where(contact_df == ' ', np.nan, contact_df), columns=contact_df.columns
    )
    contact_df = contact_df.astype({
        'Contact ID': 'str',
        'Contact State': 'category',
        'Large Metro Area': 'category',
        'Small Metro Area': 'category',
        'Contact City': 'category',
        'Contact Zip Code': 'category',
        'Gender': 'category',
        'Area Affluence': 'category',
        'Age Group': 'category',
        'Contact Status': 'category',
        'Contact Months Since Last Order': 'Int64',
        'Contact Months Since First Order': 'Int64',
        'RFM Category': 'category',
        'RFM Score': 'category',
        'RFM Segment': 'category',
        'Contact Initial Order Type': 'category',
        'Lifetime Value': 'Int64',
        'Last Signed up Club Membership Status': 'category',
    })

    # join membership and contact demographics on Contact ID
    membership_joined = merged_membership_df.merge(contact_df, on='Contact ID', how='left')

    membership_joined[['Recency', 'Frequency', 'Monetary']] = (
        membership_joined['RFM Score'].str.split('-', expand=True)
    )
    membership_joined.drop(columns=['RFM Score', 'Last Signed up Club Membership Status'], inplace=True)

    membership_joined.dropna(subset=['Initial Signed Up Date'], inplace=True)

    # Note: 'Last Cancellation Reason' and 'Final Cancelled Date' are kept
    # here even though they're target-leakage for the churn model — Section
    # 2 (update_membership_activity) and Section 3 (summarize_memberships)
    # both need them. They're stripped later, right before modeling, via
    # LEAKAGE_COLUMNS in build_feature_table (Section 6).

    if str(output_path).lower().endswith(('.xlsx', '.xls')):
        membership_joined.to_excel(output_path, index=False)
    else:
        membership_joined.to_csv(output_path, index=False, header=True)
    print(f"Done. Output: {output_path}")

    return membership_joined


# =====================================================================
# SECTION 2: UPDATE MEMBERSHIP ACTIVITY STATUS
# =====================================================================

def _resolve_status(row):
    if row["Club Membership Status"] == "Cancelled":
        return row["Club Membership Status"]
    if pd.isna(row["Last Order Date"]):
        return "Inactive"
    if row["Last Order Date"].date() < ACTIVE_CUTOFF:
        return "Inactive"
    return row["Club Membership Status"]


def _resolve_cancelled_date(row):
    if row["Club Membership Status"] == "Inactive" and pd.notna(row["Last Order Date"]):
        return row["Last Order Date"] + relativedelta(months=3)
    return pd.to_datetime(row["Final Cancelled Date"], errors="coerce")


def _resolve_days_active(row):
    if (
        row["Club Membership Status"] == "Inactive"
        and pd.notna(row["_new_cancelled_date"])
        and pd.notna(row["Initial Signed Up Date"])
    ):
        return (row["_new_cancelled_date"] - row["Initial Signed Up Date"]).days
    return row["Days Active"]


def update_membership_activity(
    memberships_path=MERGED_MEMBERSHIPS_PATH,
    orders_path=CLEANED_ORDERS_PATH,
    output_path=UPDATED_MEMBERSHIPS_PATH,
):
    """
    Updates Club Membership Status to "Inactive" for members whose last
    order was INACTIVITY_THRESHOLD_MONTHS+ before CUTOFF_DATE, and
    back-fills a synthetic Final Cancelled Date / Days Active for those
    newly-inactive members. Writes the result to output_path.
    """
    memberships = pd.read_csv(memberships_path, dtype={"Contact ID": str})
    orders = pd.read_excel(orders_path, dtype={"Contact ID": str})

    # Reconstruct an order date from Completed Month / Completed Year Quarter,
    # since the orders file has no explicit date column.
    if "Completed Month" in orders.columns and "Completed Year Quarter" in orders.columns:
        orders["_year"] = orders["Completed Year Quarter"].str.split("_").str[0].astype(int)
        orders["_month"] = orders["Completed Month"].str.split("_").str[0].astype(int)
        orders["_order_date"] = pd.to_datetime(
            orders["_year"].astype(str) + "-" + orders["_month"].astype(str) + "-01"
        )
    else:
        date_col = next((c for c in orders.columns if "date" in c.lower()), None)
        if date_col is None:
            raise ValueError("Cannot find a date column in Cleaned_Order_Information.xlsx")
        orders["_order_date"] = pd.to_datetime(orders[date_col])

    last_order = (
        orders.groupby("Contact ID")["_order_date"]
        .max()
        .reset_index()
        .rename(columns={"_order_date": "Last Order Date"})
    )

    memberships = memberships.merge(last_order, on="Contact ID", how="left")
    memberships["Club Membership Status"] = memberships.apply(_resolve_status, axis=1)
    memberships["Initial Signed Up Date"] = pd.to_datetime(memberships["Initial Signed Up Date"])

    memberships["_new_cancelled_date"] = memberships.apply(_resolve_cancelled_date, axis=1)
    memberships["Days Active"] = memberships.apply(_resolve_days_active, axis=1)
    memberships["Final Cancelled Date"] = memberships["_new_cancelled_date"].combine_first(
        pd.to_datetime(memberships["Final Cancelled Date"], errors="coerce")
    ).dt.strftime("%-m/%-d/%Y")

    memberships.drop(columns=["Last Order Date", "_new_cancelled_date"], inplace=True)

    memberships.to_excel(output_path, index=False)
    print(f"Done. Output: {output_path}")
    return memberships


# =====================================================================
# SECTION 3: MEMBERSHIP SUMMARY
# =====================================================================

def load_membership_data(path, sheet=None):
    if sheet:
        df = pd.read_csv(path, sheet_name=sheet)
    else:
        df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]

    for col in ("Final Cancelled Date", "Initial Signed Up Date"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    return df


def pct_breakdown(series):
    counts = series.value_counts(dropna=False)
    pct = (counts / counts.sum() * 100).round(1)
    return pd.DataFrame({"Count": counts, "Percent": pct})


def print_section(title):
    print("\n" + "=" * len(title))
    print(title)
    print("=" * len(title))


def summarize_memberships(df):
    print_section("Overview")
    print(f"Total memberships: {len(df)}")
    print(f"Unique contacts: {df['Contact ID'].nunique()}")

    if "Club Membership Status" in df.columns:
        print_section("Membership Status (%)")
        print(pct_breakdown(df["Club Membership Status"]))

    if "Days Active" in df.columns:
        print_section("Days Active - Overall Stats")
        print(df["Days Active"].describe())

        if "Club Membership Status" in df.columns:
            print_section("Average Days Active by Status")
            print(df.groupby("Club Membership Status")["Days Active"].agg(["mean", "median", "count"]).round(1))

    if "Last Cancellation Reason" in df.columns:
        cancelled = df[df["Club Membership Status"] == "Cancelled"] if "Club Membership Status" in df.columns else df
        print_section("Cancellation Reasons (% of cancelled memberships)")
        reasons = cancelled["Last Cancellation Reason"]
        reasons_clean = reasons[reasons != "Not Applicable"]
        if not reasons_clean.empty:
            print(pct_breakdown(reasons_clean))
        else:
            print("No cancellation reasons found (all 'Not Applicable').")

    if "Initial Signed Up Date" in df.columns:
        print_section("Signups by Year")
        signups = df["Initial Signed Up Date"].dt.year.value_counts().sort_index()
        print(signups)

        print_section("Signups by Month (all years combined)")
        print(pct_breakdown(df["Initial Signed Up Date"].dt.month_name()))

    if "Final Cancelled Date" in df.columns and "Club Membership Status" in df.columns:
        cancelled = df[df["Club Membership Status"] == "Cancelled"]
        if not cancelled.empty:
            print_section("Cancellations by Year")
            print(cancelled["Final Cancelled Date"].dt.year.value_counts().sort_index())

            print_section("Cancellations by Month (all years combined, %)")
            print(pct_breakdown(cancelled["Final Cancelled Date"].dt.month_name()))

    if "Num Appeared" in df.columns:
        print_section("Num Appeared - Stats")
        print(df["Num Appeared"].describe())

    if "Initial Signed Up Date" in df.columns and "Club Membership Status" in df.columns:
        print_section("Retention by Signup Year")
        df["Signup Year"] = df["Initial Signed Up Date"].dt.year
        retention = (
            df.groupby("Signup Year")["Club Membership Status"]
            .value_counts(normalize=True)
            .mul(100)
            .round(1)
            .unstack(fill_value=0)
        )
        print(retention)


# =====================================================================
# SECTION 4: ORDER SUMMARY
# =====================================================================

def load_order_data(path, sheet=None):
    if sheet:
        df = pd.read_excel(path, sheet_name=sheet)
    else:
        df = pd.read_excel(path)
    df.columns = [c.strip() for c in df.columns]
    return df


def order_level(df):
    """Collapse to one row per Order ID, keeping order-level fields
    and counting bottles per order."""
    bottle_counts = df.groupby("Order ID").size().rename("Bottle Count")

    order_cols = [
        "Order ID", "Order Number", "Channel Type", "Order Delivery Method",
        "Completed Quarter", "Completed Year Quarter", "Completed Month",
        "Completed Week", "Completed Day of the Week", "Order As Gift",
        "$0 Order", "Week Day of Month",
    ]
    order_cols = [c for c in order_cols if c in df.columns]

    orders = df.drop_duplicates(subset="Order ID")[order_cols].set_index("Order ID")
    orders = orders.join(bottle_counts)
    return orders


def extract_day_of_month(week_day_of_month):
    """Extract the numeric day-of-month if present, e.g. '1st Tue of Dec' -> 1."""
    s = week_day_of_month.dropna().astype(str)
    nums = s.str.extract(r"^(\d+)")[0]
    return pd.to_numeric(nums, errors="coerce").dropna()


def summarize_orders(df):
    orders = order_level(df)

    print_section("Overview")
    print(f"Total line items (bottles): {len(df)}")
    print(f"Total orders: {len(orders)}")
    print(f"Unique contacts: {df['Contact ID'].nunique()}")

    print_section("Average Order Size")
    avg_size = orders["Bottle Count"].mean()
    print(f"Average bottles per order: {avg_size:.2f}")
    print(f"Median bottles per order: {orders['Bottle Count'].median():.1f}")
    print(f"Min / Max bottles per order: {orders['Bottle Count'].min()} / {orders['Bottle Count'].max()}")

    if "Completed Day of the Week" in orders.columns:
        print_section("Orders by Day of Week")
        print(pct_breakdown(orders["Completed Day of the Week"]))

    if "Week Day of Month" in orders.columns:
        print_section("Most Common Day of Month to Order")
        dom = extract_day_of_month(orders["Week Day of Month"])
        if not dom.empty:
            print(dom.value_counts().sort_index())
            top_day = dom.mode().iloc[0]
            print(f"\nMost common day-of-month occurrence: {int(top_day)}")
        else:
            print("Could not parse day-of-month info from 'Week Day of Month'.")

    if "Channel Type" in orders.columns:
        print_section("Orders by Channel Type (%)")
        print(pct_breakdown(orders["Channel Type"]))

    if "Order Delivery Method" in orders.columns:
        print_section("Orders by Delivery Method (%)")
        print(pct_breakdown(orders["Order Delivery Method"]))

    if "Completed Month" in orders.columns:
        print_section("Orders by Month (%)")
        print(pct_breakdown(orders["Completed Month"]))

    if "Completed Quarter" in orders.columns:
        print_section("Orders by Quarter (%)")
        print(pct_breakdown(orders["Completed Quarter"]))

    if "Wine Type" in df.columns:
        print_section("Bottles by Wine Type (%)")
        print(pct_breakdown(df["Wine Type"]))

    if "Varietal" in df.columns:
        print_section("Bottles by Varietal (%)")
        print(pct_breakdown(df["Varietal"]))

    return orders


# =====================================================================
# SECTION 5: PLOT CANCELLATION DATES
# =====================================================================

def plot_cancellation_dates(
    memberships_path=UPDATED_MEMBERSHIPS_PATH,
    output_path="cancellation_dates_chart.png",
):
    """Bar chart of cancellation/inactivation dates (by month) for
    Cancelled and Inactive members."""
    df = pd.read_excel(memberships_path)

    subset = df[df["Club Membership Status"].isin(["Cancelled", "Inactive"])].copy()
    subset["Final Cancelled Date"] = pd.to_datetime(subset["Final Cancelled Date"], errors="coerce")
    subset = subset.dropna(subset=["Final Cancelled Date"])

    subset["Year-Month"] = subset["Final Cancelled Date"].dt.to_period("M").astype(str)

    counts = (
        subset.groupby(["Year-Month", "Club Membership Status"])
        .size()
        .unstack(fill_value=0)
        .sort_index()
    )

    fig, ax = plt.subplots(figsize=(16, 6))

    colors = {"Cancelled": "#C0392B", "Inactive": "#E59866"}
    x = range(len(counts))
    bar_width = 0.4
    offset = {"Cancelled": -0.2, "Inactive": 0.2}

    for status in ["Cancelled", "Inactive"]:
        if status in counts.columns:
            positions = [i + offset[status] for i in x]
            ax.bar(positions, counts[status], width=bar_width, label=status, color=colors[status], alpha=0.9)

    ax.set_xticks(list(x))
    ax.set_xticklabels(counts.index, rotation=60, ha="right", fontsize=7)
    ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.set_xlabel("Month", fontsize=11)
    ax.set_ylabel("Number of Members", fontsize=11)
    ax.set_title("Cancellations & Inactivations by Month", fontsize=13, fontweight="bold")
    ax.legend(title="Status")
    ax.spines[["top", "right"]].set_visible(False)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Done. Output: {output_path}")


# =====================================================================
# SECTION 6: CHURN PCA ANALYSIS
# =====================================================================

def load_churn_data(
    demographics_path=UPDATED_MEMBERSHIPS_PATH,
    orders_path=CLEANED_ORDERS_PATH,
):
    demo = pd.read_excel(demographics_path)
    orders = pd.read_excel(orders_path)
    return demo, orders


def aggregate_orders(orders: pd.DataFrame) -> pd.DataFrame:
    df = orders.copy()

    df["is_gift_order"] = df["Order As Gift"].astype(str).str.lower().eq("likely").astype(int)
    df["is_zero_dollar"] = df["$0 Order"].astype(str).str.upper().eq("TRUE").astype(int)
    df["is_pickup"] = df["Order Delivery Method"].astype(str).str.lower().eq("pickup").astype(int)

    agg = df.groupby("Contact ID").agg(
        total_orders=("Order ID", "nunique"),
        unique_varietals=("Varietal", "nunique"),
        unique_wine_types=("Wine Type", "nunique"),
        unique_product_types=("Product Type", "nunique"),
        unique_channels=("Channel Type", "nunique"),
        avg_volume_ml=("Volume In Ml", "mean"),
        avg_vintage=("Vintage", "mean"),
        gift_order_rate=("is_gift_order", "mean"),
        zero_dollar_rate=("is_zero_dollar", "mean"),
        pickup_rate=("is_pickup", "mean"),
    ).reset_index()

    return agg


def build_feature_table(demo: pd.DataFrame, order_agg: pd.DataFrame) -> pd.DataFrame:
    df = demo.merge(order_agg, on="Contact ID", how="left")

    order_cols = [c for c in order_agg.columns if c != "Contact ID"]
    df[order_cols] = df[order_cols].fillna(0)

    df["Initial Signed Up Date"] = pd.to_datetime(df["Initial Signed Up Date"], errors="coerce")
    df["tenure_days"] = (pd.Timestamp.today() - df["Initial Signed Up Date"]).dt.days

    df = df[df["Club Membership Status"].isin(["Active", "Cancelled"])].copy()
    df["target_cancelled"] = (df["Club Membership Status"] == "Cancelled").astype(int)

    drop_cols = LEAKAGE_COLUMNS + [
        "Membership ID",
        "Initial Signed Up Date",
        "Contact City",
        "Contact Zip Code",
        "Large Metro Area",
        "Small Metro Area",
        "Club Membership Status",
    ]
    df = df.drop(columns=[c for c in drop_cols if c in df.columns])

    return df


def make_preprocessor(numeric_features, categorical_features):
    numeric_pipeline = Pipeline(
        steps=[
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("impute", SimpleImputer(strategy="most_frequent")),
            ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipeline, numeric_features),
            ("cat", categorical_pipeline, categorical_features),
        ]
    )


def get_feature_names(preprocessor, numeric_features):
    cat_encoder = preprocessor.named_transformers_["cat"].named_steps["encode"]
    cat_names = cat_encoder.get_feature_names_out()
    return list(numeric_features) + list(cat_names)


def run_pca(X_scaled: np.ndarray, feature_names: list, n_components: float = 0.90):
    """n_components as a float <1 keeps enough PCs to explain that % of variance."""
    pca = PCA(n_components=n_components, random_state=RANDOM_STATE)
    components = pca.fit_transform(X_scaled)

    explained = pd.DataFrame(
        {
            "component": [f"PC{i+1}" for i in range(pca.n_components_)],
            "explained_variance_ratio": pca.explained_variance_ratio_,
            "cumulative_variance": np.cumsum(pca.explained_variance_ratio_),
        }
    )

    loadings = pd.DataFrame(
        pca.components_.T,
        index=feature_names,
        columns=[f"PC{i+1}" for i in range(pca.n_components_)],
    )

    weighted_importance = (loadings.abs() * pca.explained_variance_ratio_.reshape(1, -1)).sum(axis=1)
    importance_ranked = weighted_importance.sort_values(ascending=False).rename("pca_importance_score")

    return pca, components, explained, loadings, importance_ranked

def _weighted_metrics(y_true, y_pred):
    """Accuracy/Precision/Recall/F1 (weighted avg across classes) — same
    convention used in the Tree/Forest/Boosting comparison table."""
    accuracy = accuracy_score(y_true, y_pred)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="weighted", zero_division=0
    )
    return {"Accuracy": accuracy, "Precision": precision, "Recall": recall, "F1": f1}


def train_classifier(components: np.ndarray, y: np.ndarray, model_label: str = "PCA + LogReg"):
    """Train/validation split (75/25, stratified) so results can be reported
    in the same Train/Validation format as the Tree/Forest/Boosting models."""
    X_train, X_val, y_train, y_val = train_test_split(
        components, y, test_size=0.25, stratify=y, random_state=RANDOM_STATE
    )
 
    clf = LogisticRegression(max_iter=2000, class_weight="balanced", random_state=RANDOM_STATE)
    clf.fit(X_train, y_train)
 
    y_train_pred = clf.predict(X_train)
    y_val_pred = clf.predict(X_val)
    y_val_proba = clf.predict_proba(X_val)[:, 1]
 
    train_metrics = _weighted_metrics(y_train, y_train_pred)
    val_metrics = _weighted_metrics(y_val, y_val_pred)
    val_roc_auc = roc_auc_score(y_val, y_val_proba)
 
    results_table = pd.DataFrame(
        [
            {"Model": model_label, "Split": "Train", **train_metrics},
            {"Model": model_label, "Split": "Validation", **val_metrics},
        ]
    )
    results_table[["Accuracy", "Precision", "Recall", "F1"]] = results_table[
        ["Accuracy", "Precision", "Recall", "F1"]
    ].round(5)
 
    print("=== Model Performance (Train vs. Validation) ===")
    print(results_table.to_string(index=False))
    print(f"\nValidation ROC-AUC: {val_roc_auc:.3f}")
 
    print("\n=== Validation Classification Report (by class) ===")
    print(classification_report(y_val, y_val_pred, target_names=["Active", "Cancelled"]))
 
    # ---- Confusion matrix (validation set) ----
    cm = confusion_matrix(y_val, y_val_pred, labels=[0, 1])
    cm_df = pd.DataFrame(
        cm,
        index=["Actual: Active", "Actual: Cancelled"],
        columns=["Predicted: Active", "Predicted: Cancelled"],
    )
    print("\n=== Validation Confusion Matrix ===")
    print(cm_df.to_string())
 
    return clf, results_table, val_roc_auc, cm_df






def run_churn_pca_analysis():
    demo, orders = load_churn_data()
    order_agg = aggregate_orders(orders)
    df = build_feature_table(demo, order_agg)
 
    numeric_features = NUMERIC_FEATURES_BASE + [
        "total_orders", "unique_varietals", "unique_wine_types", "unique_product_types",
        "unique_channels", "avg_volume_ml", "avg_vintage", "gift_order_rate",
        "zero_dollar_rate", "pickup_rate", "tenure_days",
    ]
    categorical_features = [c for c in CATEGORICAL_FEATURES if c in df.columns]
 
    y = df["target_cancelled"].values
    X_raw = df[numeric_features + categorical_features]
 
    preprocessor = make_preprocessor(numeric_features, categorical_features)
    X_scaled = preprocessor.fit_transform(X_raw)
    feature_names = get_feature_names(preprocessor, numeric_features)
 
    # ---- PCA: most important factors ----
    pca, components, explained, loadings, importance_ranked = run_pca(X_scaled, feature_names)
    print("=== PCA Explained Variance ===")
    print(explained.to_string(index=False))
    print("\n=== Top 15 Most Important Factors (PCA-weighted) ===")
    print(importance_ranked.head(15).to_string())
 
    explained.to_csv("pca_explained_variance.csv", index=False)
    loadings.to_csv("pca_loadings.csv")
    importance_ranked.to_csv("feature_importance_ranked.csv", header=True)
 
    # ---- Classifier: likelihood of cancellation ----
    clf, results_table, val_roc_auc, cm_df = train_classifier(components, y)
    results_table.to_csv("pca_logreg_train_val_metrics.csv", index=False)
    cm_df.to_csv("pca_logreg_confusion_matrix.csv")
 
    # ---- Confusion matrix heatmap (validation set) ----
    fig, ax = plt.subplots(figsize=(5, 4.5))
    im = ax.imshow(cm_df.values, cmap="Blues")
    ax.set_xticks(range(len(cm_df.columns)))
    ax.set_xticklabels(cm_df.columns, rotation=20, ha="right")
    ax.set_yticks(range(len(cm_df.index)))
    ax.set_yticklabels(cm_df.index)
    ax.set_title("PCA + LogReg — Validation Confusion Matrix", fontsize=11, fontweight="bold")
    for i in range(cm_df.shape[0]):
        for j in range(cm_df.shape[1]):
            value = cm_df.values[i, j]
            text_color = "white" if value > cm_df.values.max() / 2 else "black"
            ax.text(j, i, str(value), ha="center", va="center", color=text_color, fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    plt.tight_layout()
    plt.savefig("pca_logreg_confusion_matrix.png", dpi=150)
    plt.close(fig)
 
    # Score EVERY active customer using the full pipeline (transform, not fit)
    active_mask = df["target_cancelled"] == 0
    active_df = df.loc[active_mask].copy()
    X_active_scaled = preprocessor.transform(active_df[numeric_features + categorical_features])
    components_active = pca.transform(X_active_scaled)
    active_df["cancellation_probability"] = clf.predict_proba(components_active)[:, 1]
 
    risk_report = active_df[["Contact ID", "cancellation_probability"]].sort_values(
        "cancellation_probability", ascending=False
    )
    risk_report.to_csv("active_customer_cancellation_risk.csv", index=False)
 
    print("\n=== Top 10 Active Customers Most Likely to Cancel ===")
    print(risk_report.head(10).to_string(index=False))
 
    print("\nFiles written:")
    print(" - pca_explained_variance.csv")
    print(" - pca_loadings.csv")
    print(" - feature_importance_ranked.csv")
    print(" - pca_logreg_train_val_metrics.csv")
    print(" - pca_logreg_confusion_matrix.csv")
    print(" - pca_logreg_confusion_matrix.png")
    print(" - active_customer_cancellation_risk.csv")
 




# =====================================================================
# MAIN — run one step or the full pipeline
# =====================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Combined membership/order/churn pipeline (all-in-one)."
    )
    parser.add_argument(
        "--step",
        choices=["preprocess", "update", "membership_summary", "order_summary", "plot", "pca", "all"],
        default="all",
        help="Which stage of the pipeline to run.",
    )
    parser.add_argument(
        "--file",
        default=None,
        help="Override input file for membership_summary / order_summary steps.",
    )
    parser.add_argument("--sheet", default=None, help="Optional sheet name.")
    args = parser.parse_args()
 
    if args.step in ("preprocess", "all"):
        cleaned_orders = create_cleaned_order_information()
        create_merged_memberships_demographics(cleaned_order_df=cleaned_orders)
 
    if args.step in ("update", "all"):
        update_membership_activity()
 
    if args.step in ("membership_summary", "all"):
        path = args.file or UPDATED_MEMBERSHIPS_PATH
        # membership_summary originally reads CSV; fall back to Excel if the
        # updated file (produced by step 2) is being used.
        if path.lower().endswith((".xlsx", ".xls")):
            df = pd.read_excel(path, sheet_name=args.sheet) if args.sheet else pd.read_excel(path)
            df.columns = [c.strip() for c in df.columns]
            for col in ("Final Cancelled Date", "Initial Signed Up Date"):
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], errors="coerce")
        else:
            df = load_membership_data(path, args.sheet)
        summarize_memberships(df)
 
    if args.step in ("order_summary", "all"):
        path = args.file or CLEANED_ORDERS_PATH
        df = load_order_data(path, args.sheet)
        summarize_orders(df)
 
    if args.step in ("plot", "all"):
        plot_cancellation_dates()
 
    if args.step in ("pca", "all"):
        run_churn_pca_analysis()
 
 
if __name__ == "__main__":
    main()
