"""
ISM2411 Capstone - Accounts Payable Analysis
Author: Brandon Bache
Date: December 2026

Business Questions:
  1. Which vendors and payment terms have the highest late-payment rates?
  2. Which departments spend the most, and what expense categories drive that spending?
  3. How does monthly accounts-payable spending change across 2025?

AI Disclosure: AI assistance was used to generate and document the cleaning and analysis
code, create charts and the PDF report, and prepare this README. I reviewed the methods,
verified the output against the source data, and am responsible for the submitted work.
"""

import calendar
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer

sns.set_theme(style="whitegrid")
BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "capstone_accounting.csv"
CHART_DIR = BASE_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)


# ── 1. LOAD ───────────────────────────────────────────────────
df = pd.read_csv(DATA_FILE)
print("Raw shape:", df.shape)
print(df.head())
print("\nRaw info:")
df.info()
print("\nMissing values:")
print(df.isna().sum())


# ── 2. CLEAN ──────────────────────────────────────────────────
# Standardize column names so later code is consistent and readable.
df.columns = df.columns.str.lower().str.replace(" ", "_")

# Strip hidden spaces and normalize expense categories to fixed business labels.
df["vendor"] = df["vendor"].str.strip()
df["department"] = df["department"].str.strip()
df["expense_category"] = df["expense_category"].str.strip().str.title()
df["expense_category"] = df["expense_category"].replace({
    "Sofware": "Software",
    "Office Suplies": "Office Supplies",
})

# Parse invoice dates; unreadable labels such as "pending" become missing rather than guessed.
df["invoice_date"] = pd.to_datetime(df["invoice_date"], errors="coerce", format="mixed")

# Convert dollar text, including commas and negative credit-memo notation, to numbers.
df["amount"] = (
    df["amount"]
    .str.replace("$", "", regex=False)
    .str.replace(",", "", regex=False)
    .astype(float)
)

# A value of 9999 is an impossible placeholder, not a real payment duration.
df.loc[df["days_to_pay"] == 9999, "days_to_pay"] = pd.NA

# Missing payment durations are filled with the median for the same payment term.
# This avoids inventing a term-independent payment pattern.
df["days_to_pay"] = df.groupby("payment_terms", dropna=False)["days_to_pay"].transform(
    lambda values: values.fillna(values.median())
)

# Missing departments cannot be attributed to a real department, so label them Unknown.
df["department"] = df["department"].fillna("Unknown")

# Duplicate invoice numbers represent repeated invoice entries in this accounts-payable ledger.
raw_rows = len(df)
df = df.drop_duplicates(subset=["invoice_number"], keep="first")
print(f"\nRemoved {raw_rows - len(df)} duplicate invoice entries.")

# Keep invoice dates that are valid and drop rows with no usable payment duration.
# Reason: the analysis compares invoice timing and payment performance.
df = df.dropna(subset=["invoice_date", "days_to_pay"]).copy()
print("Clean shape:", df.shape)


# ── 3. DERIVED COLUMNS ────────────────────────────────────────
# Late invoices exceed the number of days stated in their payment terms.
allowed_days = df["payment_terms"].str.extract(r"(\d+)")[0].astype(float)
df["allowed_days"] = allowed_days
df["is_late"] = df["days_to_pay"] > df["allowed_days"]
df["days_late"] = (df["days_to_pay"] - df["allowed_days"]).clip(lower=0)
df["month"] = df["invoice_date"].dt.month
df["month_name"] = df["invoice_date"].dt.month_name()
df["quarter"] = df["invoice_date"].dt.quarter
df["year"] = df["invoice_date"].dt.year

# Credit memos are negative and should reduce net spending rather than appear as purchases.
df["net_amount"] = df["amount"]
positive_spend = df[df["amount"] >= 0].copy()


# ── 4. DESCRIPTIVE SUMMARY ────────────────────────────────────
print("\nDescriptive stats (clean):")
print(df[["amount", "days_to_pay", "days_late"]].describe())

vendor_late_rate = (
    df.groupby("vendor", as_index=False)
      .agg(invoices=("invoice_number", "size"),
           late_rate=("is_late", "mean"),
           late_invoices=("is_late", "sum"))
)
vendor_late_rate = vendor_late_rate.sort_values(
    ["late_rate", "late_invoices"], ascending=[False, False]
)

term_late_rate = (
    df.groupby("payment_terms", as_index=False)
      .agg(invoices=("invoice_number", "size"),
           late_rate=("is_late", "mean"),
           late_invoices=("is_late", "sum"))
)


# ── 5. BUSINESS QUESTION 1 ────────────────────────────────────
# Question: Which vendors and payment terms have the highest late-payment rates?
top_vendors = vendor_late_rate.head(10).sort_values("late_rate")
term_late_rate = term_late_rate.sort_values("late_rate")

fig, (ax1, ax2) = plt.subplots(
    1, 2, figsize=(12, 5.5), gridspec_kw={"width_ratios": [2.2, 1]}
)
ax1.barh(top_vendors["vendor"], top_vendors["late_rate"] * 100, color="#C75B39")
ax1.set_title("Late Payment Rate by Vendor")
ax1.set_xlabel("Late invoices (%)")
ax1.set_ylabel("Vendor")
ax1.xaxis.set_major_formatter(lambda x, pos: f"{x:.0f}%")
for y, rate in enumerate(top_vendors["late_rate"]):
    ax1.text(rate * 100 + 0.8, y, f"{rate * 100:.1f}%", va="center", fontsize=9)

ax2.barh(term_late_rate["payment_terms"], term_late_rate["late_rate"] * 100,
         color="#4C78A8")
ax2.set_title("Late Payment Rate by Terms")
ax2.set_xlabel("Late invoices (%)")
ax2.set_ylabel("Payment terms")
ax2.xaxis.set_major_formatter(lambda x, pos: f"{x:.0f}%")
for y, rate in enumerate(term_late_rate["late_rate"]):
    ax2.text(rate * 100 + 0.8, y, f"{rate * 100:.1f}%", va="center", fontsize=9)

fig.suptitle("Accounts Payable: Payment Timing Performance", fontsize=14, fontweight="bold")
plt.tight_layout()
plt.savefig(CHART_DIR / "question1_late_payment_rates.png", dpi=180, bbox_inches="tight")
plt.close(fig)

highest_vendor = vendor_late_rate.iloc[0]
highest_term = term_late_rate.iloc[-1]
finding1 = (
    f"{highest_vendor['vendor']} has the highest late-payment rate at "
    f"{highest_vendor['late_rate']:.1%} ({int(highest_vendor['late_invoices'])} of "
    f"{int(highest_vendor['invoices'])} invoices); "
    f"{highest_term['payment_terms']} has the highest late rate by payment term at "
    f"{highest_term['late_rate']:.1%}."
)
print("\nFinding 1:", finding1)


# ── 6. BUSINESS QUESTION 2 ────────────────────────────────────
# Question: Which departments spend the most, and what expense categories drive that spending?
department_spend = (
    positive_spend.groupby("department")["amount"].sum()
    .sort_values(ascending=False)
)
top_department = department_spend.index[0]
department_category = (
    positive_spend.groupby(["department", "expense_category"])["amount"].sum()
    .reset_index()
)

top_categories_for_top_department = (
    department_category[department_category["department"] == top_department]
    .sort_values("amount", ascending=False)
)

fig, ax = plt.subplots(figsize=(10, 6))
department_spend.plot(kind="bar", ax=ax, color="#4C78A8")
ax.set_title("Positive Invoice Spend by Department")
ax.set_xlabel("Department")
ax.set_ylabel("Total invoice amount ($)")
ax.yaxis.set_major_formatter(lambda y, pos: f"${y / 1_000_000:.1f}M")
ax.tick_params(axis="x", rotation=35)
for container in ax.containers:
    ax.bar_label(container, labels=[f"${v / 1_000_000:.2f}M" for v in container.datavalues],
                 padding=3, fontsize=9)
plt.tight_layout()
plt.savefig(CHART_DIR / "question2_department_spend.png", dpi=180, bbox_inches="tight")
plt.close(fig)

top_category = top_categories_for_top_department.iloc[0]
top_department_share = department_spend.iloc[0] / department_spend.sum()
finding2 = (
    f"{top_department} has the largest positive invoice spend at "
    f"${department_spend.iloc[0]:,.0f}, or {top_department_share:.1%} of department spending; "
    f"its largest category is {top_category['expense_category']} at "
    f"${top_category['amount']:,.0f}."
)
print("\nFinding 2:", finding2)


# ── 7. BUSINESS QUESTION 3 ────────────────────────────────────
# Question: How does monthly accounts-payable spending change across 2025?
monthly_spend = (
    positive_spend.groupby(["month", "month_name"])["amount"].sum()
    .reset_index()
)
monthly_spend["month_name"] = pd.Categorical(
    monthly_spend["month_name"],
    categories=[calendar.month_name[i] for i in range(1, 13)],
    ordered=True,
)
monthly_spend = monthly_spend.sort_values("month")

fig, ax = plt.subplots(figsize=(11, 6))
ax.plot(monthly_spend["month_name"], monthly_spend["amount"],
        marker="o", linewidth=2.5, color="#59A14F")
ax.fill_between(
    range(len(monthly_spend)),
    monthly_spend["amount"],
    0,
    alpha=0.12,
    color="#59A14F",
)
ax.set_title("Monthly Positive Invoice Spend in 2025")
ax.set_xlabel("Month")
ax.set_ylabel("Total invoice amount ($)")
ax.yaxis.set_major_formatter(lambda y, pos: f"${y / 1_000_000:.1f}M")
ax.tick_params(axis="x", rotation=45)
for x, value in enumerate(monthly_spend["amount"]):
    ax.annotate(f"${value / 1_000_000:.2f}M", (x, value),
                textcoords="offset points", xytext=(0, 8),
                ha="center", fontsize=8)
plt.tight_layout()
plt.savefig(CHART_DIR / "question3_monthly_spend.png", dpi=180, bbox_inches="tight")
plt.close(fig)

peak_month = monthly_spend.loc[monthly_spend["amount"].idxmax()]
trough_month = monthly_spend.loc[monthly_spend["amount"].idxmin()]
monthly_difference = peak_month["amount"] - trough_month["amount"]
finding3 = (
    f"{peak_month['month_name']} is the highest-spend month at "
    f"${peak_month['amount']:,.0f}, while {trough_month['month_name']} is lowest at "
    f"${trough_month['amount']:,.0f}; the gap is ${monthly_difference:,.0f}."
)
print("\nFinding 3:", finding3)


# ── 8. SAVE CLEAN DATA ─────────────────────────────────────────
clean_file = BASE_DIR / "data" / "clean_data.csv"
df.to_csv(clean_file, index=False)
print(f"\nCapstone complete. Clean data saved to {clean_file}")


# Generate a 1-2 page PDF report with the required questions, findings, charts, and recommendation.
report_file = BASE_DIR / "brandon_bache_capstone_report.pdf"
styles = getSampleStyleSheet()
document = SimpleDocTemplate(
    str(report_file),
    pagesize=letter,
    rightMargin=0.55 * inch,
    leftMargin=0.55 * inch,
    topMargin=0.45 * inch,
    bottomMargin=0.45 * inch,
)
story = [
    Paragraph("Accounts Payable: 2025 Spending and Payment Performance", styles["Title"]),
    Spacer(1, 0.08 * inch),
    Paragraph("<b>Author:</b> Brandon Bache", styles["Normal"]),
    Spacer(1, 0.12 * inch),
    Paragraph("<b>Business questions</b>", styles["Heading2"]),
    Paragraph("1. Which vendors and payment terms have the highest late-payment rates?", styles["Normal"]),
    Paragraph("2. Which departments spend the most, and what expense categories drive that spending?", styles["Normal"]),
    Paragraph("3. How does monthly accounts-payable spending change across 2025?", styles["Normal"]),
    Spacer(1, 0.10 * inch),
    Paragraph("<b>Finding 1.</b> " + finding1, styles["Normal"]),
    Image(str(CHART_DIR / "question1_late_payment_rates.png"), width=7.2 * inch, height=3.25 * inch),
    Spacer(1, 0.10 * inch),
    Paragraph("<b>Finding 2.</b> " + finding2, styles["Normal"]),
    Image(str(CHART_DIR / "question2_department_spend.png"), width=7.2 * inch, height=3.9 * inch),
]

story.extend([
    Spacer(1, 0.10 * inch),
    Paragraph("<b>Finding 3.</b> " + finding3, styles["Normal"]),
    Image(str(CHART_DIR / "question3_monthly_spend.png"), width=7.2 * inch, height=3.7 * inch),
    Spacer(1, 0.10 * inch),
    Paragraph(
        "<b>Recommendation:</b> Accounts Payable should first review the highest-risk vendor and "
        "payment-term patterns, then set monthly department budgets and flag unusually high-spend "
        "months before invoices are approved. Priority review should go to the leading department "
        "and its largest expense category.",
        styles["Normal"],
    ),
])
document.build(story)
print(f"PDF report saved to {report_file}")
