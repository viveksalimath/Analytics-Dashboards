import os
import pandas as pd
import streamlit as st
import plotly.express as px

st.set_page_config(page_title="Analytics Dashboard", layout="wide")

st.title("Analytics Dashboard")
st.caption("Loads your Excel dataset, performs basic cleaning, then shows KPIs and interactive charts.")

# --------- Paths ---------
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(PROJECT_ROOT, "..", "Allegations-of-Harassment-or-Bullying.xlsx")

@st.cache_data(show_spinner=True)
def load_data(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Dataset not found: {path}")
    # This dataset has a header row not at the top in many exports.
    df = pd.read_excel(path, sheet_name="Total", header=1, engine="openpyxl")

    # If the header row is still not correct, drop completely empty rows.
    df = df.dropna(how="all")
    return df


df = load_data(DATA_PATH)

# --------- Basic Cleaning ---------
# Drop completely empty rows/columns
if df.shape[0] > 0:
    df = df.dropna(how="all").copy()
    df = df.dropna(axis=1, how="all").copy()

# Drop Excel metadata / unnamed columns when present
unnamed_cols = [c for c in df.columns if str(c).lower().startswith("unnamed")]
if unnamed_cols:
    df = df.drop(columns=unnamed_cols)


# Try to parse obvious date-like columns
for col in df.columns:
    if df[col].dtype == "object":
        # Heuristic: only attempt conversion if a reasonable fraction looks like dates
        sample = df[col].dropna().astype(str).head(20)
        if any(s and ("/" in s or "-" in s) for s in sample):
            parsed = pd.to_datetime(df[col], errors="coerce")
            # Keep conversion if at least some values parsed
            if parsed.notna().sum() >= max(3, int(0.2 * len(sample))):
                df[col] = parsed

st.subheader("Dataset Preview")
st.dataframe(df.head(50), use_container_width=True)

# --------- Column Classification ---------
# Try to infer a more meaningful numeric/value column if the Excel export comes as
# a single text column where numbers are embedded.
if df.shape[1] == 1:
    only_col = df.columns[0]
    # Extract numbers from strings like "123" or "123.0"; leave NaN if no number.
    extracted = df[only_col].astype(str).str.extract(r"([-+]?\d*\.?\d+)")[0]
    df["__value"] = pd.to_numeric(extracted, errors="coerce")

num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
cat_cols = [c for c in df.columns if c not in num_cols]


st.sidebar.header("Filters")

# If the dataset ended up as a single column after cleaning, we can't slice.
# Show everything by default.
if df.shape[1] == 1:
    slice_col = df.columns[0]
    dff = df.copy()
else:
    # Pick a categorical column for slicing (prefer columns with fewer unique values)
    candidate_cat = []
    for c in cat_cols:
        nunique = df[c].nunique(dropna=True)
        if nunique <= 50:
            candidate_cat.append(c)

    slice_col = st.sidebar.selectbox(
        "Slice by (categorical column)",
        options=candidate_cat if candidate_cat else (cat_cols if cat_cols else df.columns.tolist()),
    )

    if slice_col in df.columns:
        values = sorted(df[slice_col].dropna().unique().tolist())
        if len(values) > 0:
            selected = st.sidebar.multiselect("Select values", options=values, default=values)
            dff = df[df[slice_col].isin(selected)].copy()
        else:
            dff = df.copy()
    else:
        dff = df.copy()


# --------- KPI Metrics ---------
st.subheader("KPIs")

kpi_col_sales = None
# For generic datasets: choose first numeric column as "total" metric
if num_cols:
    kpi_col_sales = num_cols[0]

col1, col2, col3 = st.columns(3)

with col1:
    st.metric("Rows", f"{dff.shape[0]:,}")
with col2:
    st.metric("Unique Entities", f"{dff[slice_col].nunique(dropna=True):,}" if slice_col in dff.columns else "-")
with col3:
    if kpi_col_sales:
        total_val = pd.to_numeric(dff[kpi_col_sales], errors="coerce").sum()
        st.metric(f"Total {kpi_col_sales}", f"{total_val:,.2f}")
    else:
        st.metric("Total Metric", "-")

# --------- Charts ---------
st.subheader("Interactive Charts")

# Bar: sum of first numeric by slice_col
if num_cols and slice_col in dff.columns:
    ycol = num_cols[0]
    agg = dff.groupby(slice_col, dropna=False)[ycol].sum().reset_index()
    fig_bar = px.bar(agg, x=slice_col, y=ycol, color=slice_col, title=f"{ycol} by {slice_col}")
    fig_bar.update_layout(showlegend=False)
    st.plotly_chart(fig_bar, use_container_width=True)

# Line: if a datetime column exists, show trend of numeric metric
date_cols = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
if date_cols and num_cols:
    date_col = date_cols[0]
    metric_col = num_cols[0]
    tmp = dff.copy()
    tmp = tmp.dropna(subset=[date_col])
    if not tmp.empty:
        tmp["__month"] = tmp[date_col].dt.to_period("M").astype(str)
        trend = tmp.groupby("__month")[metric_col].sum().reset_index().sort_values("__month")
        fig_line = px.line(trend, x="__month", y=metric_col, markers=True, title=f"Monthly Trend of {metric_col}")
        st.plotly_chart(fig_line, use_container_width=True)

# Histogram for numeric columns (up to 3)
if num_cols:
    st.markdown("### Distribution")
    for c in num_cols[:3]:
        fig_hist = px.histogram(dff, x=c, nbins=30, title=f"Distribution of {c}")
        st.plotly_chart(fig_hist, use_container_width=True)

# --------- Download ---------
st.subheader("Download")

# Let user download filtered data
csv = dff.to_csv(index=False).encode("utf-8")
st.download_button(
    label="Download filtered data (CSV)",
    data=csv,
    file_name="filtered_data.csv",
    mime="text/csv",
)

