"""
Multi-Source Job Analytics Dashboard
Run: streamlit run main.py
Requires: jobs_combined.json (run scraper.py first)
          OR jobs.json (existing DevKG data)
"""

import json
import re
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Global Jobs Analytics",
    page_icon="🌏",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&family=Clash+Display:wght@400;600;700&family=DM+Sans:wght@300;400;500;600&display=swap');

html, body, [class*="css"]    { font-family: 'DM Sans', sans-serif; }
.stApp                         { background: #070b14; color: #dde4f0; }
h1,h2,h3                       { font-family: 'Clash Display', 'DM Sans', sans-serif !important; }

/* Top gradient bar */
.stApp::before {
    content: '';
    position: fixed; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #00d4ff, #7b2ff7, #ff6b35, #00d4ff);
    background-size: 200% 100%;
    animation: shimmer 4s linear infinite;
    z-index: 9999;
}
@keyframes shimmer { 0%{background-position:0% 0%} 100%{background-position:200% 0%} }

.metric-card {
    background: linear-gradient(135deg, #0f1520 0%, #0a0f1a 100%);
    border: 1px solid #1a2235;
    border-radius: 14px;
    padding: 22px 26px;
    margin-bottom: 14px;
    position: relative;
    overflow: hidden;
    transition: border-color 0.2s;
}
.metric-card:hover { border-color: #00d4ff44; }
.metric-card::before {
    content: '';
    position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #00d4ff, #7b2ff7);
}
.metric-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 2.1rem;
    font-weight: 700;
    color: #00d4ff;
    line-height: 1;
}
.metric-label {
    font-size: .78rem;
    color: #4a5568;
    text-transform: uppercase;
    letter-spacing: .12em;
    margin-top: 8px;
    font-weight: 500;
}
.metric-sub {
    font-size: .82rem;
    color: #718096;
    margin-top: 4px;
}
.tag {
    display: inline-block;
    background: #0f1a2e;
    border: 1px solid #1e3050;
    border-radius: 6px;
    padding: 3px 10px;
    font-size: .76rem;
    font-family: 'JetBrains Mono', monospace;
    color: #00d4ff;
    margin: 2px;
}
.tag.category { color: #b085f5; border-color: #3d2080; background: #150d2e; }
.tag.level    { color: #48e5a0; border-color: #1a4a35; background: #0a1f17; }
.tag.country  { color: #ffa857; border-color: #4a2e10; background: #1f1208; }
.job-row {
    background: #0b1220;
    border: 1px solid #151e30;
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 10px;
    transition: border-color 0.15s, background 0.15s;
}
.job-row:hover { border-color: #00d4ff33; background: #0d1526; }
.section-title {
    font-size: 1rem;
    font-weight: 700;
    color: #7b8fa8;
    text-transform: uppercase;
    letter-spacing: .1em;
    border-bottom: 1px solid #111926;
    padding-bottom: 10px;
    margin-bottom: 18px;
}
.source-badge {
    display: inline-block;
    font-size: .7rem;
    font-family: 'JetBrains Mono', monospace;
    background: #0f1a2e;
    border: 1px solid #1e3050;
    border-radius: 4px;
    padding: 2px 8px;
    color: #4a6080;
    margin-left: 8px;
}
.header-hero {
    background: linear-gradient(135deg, #070b14 0%, #0d1626 50%, #070b14 100%);
    border: 1px solid #111926;
    border-radius: 16px;
    padding: 28px 32px;
    margin-bottom: 24px;
    position: relative;
    overflow: hidden;
}
.header-hero::after {
    content: '';
    position: absolute;
    top: -50%; right: -20%;
    width: 400px; height: 400px;
    background: radial-gradient(circle, #00d4ff08 0%, transparent 70%);
    border-radius: 50%;
}
div[data-testid="stDataFrame"] { background: #0b1220 !important; }
.stSidebar { background: #08111e !important; }
</style>
""", unsafe_allow_html=True)

# ── FX rates (same as scraper) ────────────────────────────────────────────────
FX_TO_USD = {"USD": 1.0, "KGS": 1/87, "RUB": 1/92, "KZT": 1/450, "EUR": 1.09, "GBP": 1.27}
USD_TO_KGS = 87

SOURCE_FLAGS = {
    "devkg.com": "🇰🇬",
    "hh.kg": "🇰🇬",
    "hh.ru": "🇷🇺",
    "remotive.com": "🌐",
    "weworkremotely.com": "🌐",
    "wellfound.com": "🌐",
    "workingnomads.com": "🌐",
    "nodesk.co": "🌐",
    "remote.co": "🌐",
}

COUNTRY_FLAGS = {
    "Kyrgyzstan": "🇰🇬", "Russia": "🇷🇺", "USA": "🇺🇸", "UK": "🇬🇧",
    "Germany": "🇩🇪", "Poland": "🇵🇱", "Kazakhstan": "🇰🇿", "Ukraine": "🇺🇦",
    "Worldwide": "🌐", "Remote/Worldwide": "🌐",
}

# ── Load data ─────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def load_data() -> pd.DataFrame:
    # Try combined first, fallback to original jobs.json
    for fname in ("jobs_combined.json", "jobs.json"):
        path = Path(__file__).parent / fname
        if path.exists():
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            st.session_state["data_file"] = fname
            break
    else:
        st.error("❌ No data file found. Run `python scraper.py` first!")
        st.stop()

    df = pd.DataFrame(raw)

    # ── Migrate from old jobs.json schema ─────────────────────────────────────
    if "source" not in df.columns:
        df["source"] = "devkg.com"
    if "salary_usd_month" not in df.columns:
        # Compute from salary_from/to/currency
        def compute_usd(row):
            sf = pd.to_numeric(row.get("salary_from"), errors="coerce")
            st_ = pd.to_numeric(row.get("salary_to"), errors="coerce")
            curr = str(row.get("currency", "KGS")).upper()
            if pd.isna(sf):
                return None
            hi = st_ if pd.notna(st_) else sf
            mid = (sf + hi) / 2
            rate = FX_TO_USD.get(curr, None)
            return round(mid * rate, 2) if rate else None

        df["salary_usd_month"] = df.apply(compute_usd, axis=1)
        df["salary_period"] = "month"

    if "country" not in df.columns:
        city_col = df.get("city", pd.Series("Bishkek", index=df.index))
        df["country"] = city_col.apply(lambda c: "Kyrgyzstan" if str(c).lower() in
            ("бишкек", "bishkek", "remote", "ош", "osh", "") else str(c).title())

    if "level" not in df.columns:
        from scraper import detect_level, detect_category
        df["level"] = df["position"].apply(detect_level)
        df["category"] = df["position"].apply(detect_category)

    if "job_type" not in df.columns and "type" in df.columns:
        df["job_type"] = df["type"]
    elif "job_type" not in df.columns:
        df["job_type"] = "remote"

    if "location_raw" not in df.columns:
        df["location_raw"] = df.get("city", "Unknown")

    if "tags" not in df.columns:
        df["tags"] = [[] for _ in range(len(df))]

    # ── Normalize numeric columns ──────────────────────────────────────────────
    for col in ["salary_from", "salary_to", "salary_usd_month"]:
        df[col] = pd.to_numeric(df.get(col), errors="coerce")

    df["salary_period"] = df.get("salary_period", "month").fillna("month")
    df["currency"] = df.get("currency", "KGS").fillna("USD").str.upper().str.strip()
    df["job_type"] = df.get("job_type", "remote").fillna("remote")
    df["company"] = df.get("company", "—").fillna("—")
    df["position"] = df.get("position", "").fillna("")
    df["country"] = df.get("country", "Unknown").fillna("Unknown")
    df["level"] = df.get("level", "Unspecified").fillna("Unspecified")
    df["category"] = df.get("category", "Other").fillna("Other")
    df["source"] = df.get("source", "devkg.com").fillna("devkg.com")

    # Salary in KGS (for display when filtering local jobs)
    df["salary_kgs_month"] = (df["salary_usd_month"] * USD_TO_KGS).round(0)

    return df


df = load_data()
data_file = st.session_state.get("data_file", "jobs.json")

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🎛️ Filters")

    # Sources
    all_sources = sorted(df["source"].unique().tolist())
    sel_sources = st.multiselect(
        "📡 Data Source",
        options=all_sources,
        default=all_sources,
        format_func=lambda s: f"{SOURCE_FLAGS.get(s, '🔗')} {s}",
    )

    # Countries
    all_countries = sorted(df["country"].unique().tolist())
    sel_countries = st.multiselect(
        "🌍 Country / Region",
        options=all_countries,
        default=all_countries,
        format_func=lambda c: f"{COUNTRY_FLAGS.get(c, '📍')} {c}",
    )

    # Categories
    all_cats = sorted(df["category"].unique().tolist())
    sel_cats = st.multiselect("💼 Category / Role", options=all_cats, default=[])

    # Level
    all_levels = sorted(df["level"].unique().tolist())
    sel_levels = st.multiselect("📊 Seniority Level", options=all_levels, default=[])

    # Work type
    all_types = sorted(df["job_type"].unique().tolist())
    sel_types = st.multiselect(
        "🏠 Work Type",
        options=all_types,
        default=all_types,
        format_func=lambda x: {"remote": "🏠 Remote", "office": "🏢 Office", "hybrid": "🔀 Hybrid"}.get(x, x),
    )

    # Salary range (USD/month)
    has_salary = df["salary_usd_month"].notna()
    if has_salary.any():
        sal_min = max(0, int(df.loc[has_salary, "salary_usd_month"].min()))
        sal_max = int(df.loc[has_salary, "salary_usd_month"].max())
        sal_range = st.slider(
            "💰 Salary (USD/month)",
            min_value=0, max_value=max(sal_max, 1),
            value=(0, sal_max), step=100,
            format="$%d",
        )
    else:
        sal_range = (0, 999999)

    # Display currency
    currency_view = st.radio("🪙 Display Currency", ["USD", "KGS"], horizontal=True)

    st.markdown("---")

    show_desc = st.checkbox("Show job description", value=False)

    if st.button("🔄 Refresh data"):
        st.cache_data.clear()
        st.rerun()

    st.markdown(
        f'<div style="color:#374151;font-size:.72rem;line-height:1.8">'
        f'Data: <b>{data_file}</b><br>'
        f'1 USD ≈ {USD_TO_KGS} KGS<br>'
        f'1 EUR ≈ 1.09 USD<br>'
        f'1 RUB ≈ 0.011 USD</div>',
        unsafe_allow_html=True,
    )

# ── Apply filters ─────────────────────────────────────────────────────────────
mask = df["source"].isin(sel_sources)
mask &= df["country"].isin(sel_countries)
mask &= df["job_type"].isin(sel_types)
mask &= (
    df["salary_usd_month"].between(sal_range[0], sal_range[1], inclusive="both") |
    df["salary_usd_month"].isna()
)
if sel_cats:
    mask &= df["category"].isin(sel_cats)
if sel_levels:
    mask &= df["level"].isin(sel_levels)

df_f = df[mask].copy()

# Display column
sal_col = "salary_usd_month" if currency_view == "USD" else "salary_kgs_month"
sal_label = "USD / month" if currency_view == "USD" else "KGS / month"
fmt_sal = (lambda v: f"${v:,.0f}") if currency_view == "USD" else (lambda v: f"{v:,.0f} KGS")

# ── Color palette ─────────────────────────────────────────────────────────────
DARK   = "#070b14"
BG_C   = "#0b1220"
CYAN   = "#00d4ff"
PURPLE = "#7b2ff7"
VIOLET = "#b085f5"
ORANGE = "#ff6b35"
GREEN  = "#48e5a0"
GRID   = "#111926"
TEXT   = "#dde4f0"

def base_layout(**kw):
    return dict(
        paper_bgcolor=DARK, plot_bgcolor=DARK,
        font=dict(color=TEXT, family="DM Sans"),
        margin=dict(l=8, r=8, t=30, b=8),
        **kw,
    )

# ══════════════════════════════════════════════════════════════════════════════
# HEADER
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("""
<div class="header-hero">
  <h1 style="font-size:1.9rem;margin:0 0 6px 0;background:linear-gradient(90deg,#00d4ff,#b085f5);
             -webkit-background-clip:text;-webkit-text-fill-color:transparent;font-weight:700">
    🌏 Global Job Market Analytics
  </h1>
  <p style="margin:0;color:#4a6080;font-size:.9rem">
    Multi-source job aggregator · DevKG · HH.KG · HH.RU · Remotive · WeWorkRemotely · Wellfound · WorkingNomads · Nodesk · Remote.co
  </p>
</div>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# KPI CARDS
# ══════════════════════════════════════════════════════════════════════════════
df_sal = df_f[df_f["salary_usd_month"].notna()]
med_usd = df_sal["salary_usd_month"].median() if not df_sal.empty else 0
avg_usd = df_sal["salary_usd_month"].mean() if not df_sal.empty else 0
max_usd = df_sal["salary_usd_month"].max() if not df_sal.empty else 0
top_cat = df_f["category"].value_counts().index[0] if not df_f.empty else "—"
top_country = df_f["country"].value_counts().index[0] if not df_f.empty else "—"
pct_remote = round(100 * (df_f["job_type"] == "remote").sum() / max(len(df_f), 1))
pct_with_sal = round(100 * df_f["salary_usd_month"].notna().sum() / max(len(df_f), 1))
n_sources = df_f["source"].nunique()

def kpi(col, val, label, sub=""):
    col.markdown(f"""
    <div class="metric-card">
      <div class="metric-value">{val}</div>
      <div class="metric-label">{label}</div>
      {"<div class='metric-sub'>"+sub+"</div>" if sub else ""}
    </div>
    """, unsafe_allow_html=True)

c1, c2, c3, c4, c5, c6, c7, c8 = st.columns(8)
kpi(c1, f"{len(df_f):,}", "Total Jobs", f"from {n_sources} sources")
kpi(c2, f"{df_f['country'].nunique()}", "Countries", top_country)
kpi(c3, f"{pct_remote}%", "Remote", f"{pct_with_sal}% have salary")
kpi(c4, f"${med_usd:,.0f}", "Median USD/mo", "salary")
kpi(c5, f"${avg_usd:,.0f}", "Avg USD/mo", "salary")
kpi(c6, f"${max_usd:,.0f}", "Max USD/mo", "salary")
kpi(c7, top_cat, "Top Category", "most vacancies")
kpi(c8, f"{df_f['company'].nunique():,}", "Companies", "unique employers")

st.markdown("<br>", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# TABS
# ══════════════════════════════════════════════════════════════════════════════
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 Overview", "🌍 By Country", "💼 By Category", "📋 All Vacancies", "📈 Salary Analysis"
])

# ────────────────────────────────────────────────────────────────────────────
# TAB 1: OVERVIEW
# ────────────────────────────────────────────────────────────────────────────
with tab1:
    r1l, r1r = st.columns([1.4, 0.6])

    with r1l:
        st.markdown('<div class="section-title">📡 Jobs by Source</div>', unsafe_allow_html=True)
        src_cnt = df_f["source"].value_counts().reset_index()
        src_cnt.columns = ["Source", "Count"]
        src_cnt["Flag"] = src_cnt["Source"].map(lambda s: SOURCE_FLAGS.get(s, "🔗"))
        src_cnt["Label"] = src_cnt["Flag"] + " " + src_cnt["Source"]

        fig = px.bar(
            src_cnt.sort_values("Count"), x="Count", y="Label", orientation="h",
            color="Count", color_continuous_scale=[[0, "#0f1a2e"], [0.5, PURPLE], [1, CYAN]],
            template="plotly_dark",
        )
        fig.update_traces(hovertemplate="<b>%{y}</b>: %{x} jobs<extra></extra>")
        fig.update_layout(**base_layout(
            coloraxis_showscale=False, height=380,
            xaxis=dict(gridcolor=GRID, title=""),
            yaxis=dict(gridcolor="rgba(0,0,0,0)"),
        ))
        st.plotly_chart(fig, use_container_width=True)

    with r1r:
        st.markdown('<div class="section-title">🏠 Work Type</div>', unsafe_allow_html=True)
        tc = df_f["job_type"].value_counts()
        lmap = {"office": "Office", "remote": "Remote", "hybrid": "Hybrid"}
        fig2 = go.Figure(go.Pie(
            labels=[lmap.get(x, x) for x in tc.index],
            values=tc.values, hole=0.60,
            marker_colors=[CYAN, PURPLE, ORANGE],
            textfont=dict(family="JetBrains Mono", size=12),
        ))
        fig2.update_layout(**base_layout(
            height=380,
            legend=dict(font=dict(color="#9ca3af")),
            annotations=[dict(
                text=f"<b>{len(df_f):,}</b><br>jobs",
                x=0.5, y=0.5,
                font=dict(size=14, color=TEXT, family="DM Sans"),
                showarrow=False,
            )],
        ))
        st.plotly_chart(fig2, use_container_width=True)

    # Level distribution
    r2l, r2r = st.columns(2)
    with r2l:
        st.markdown('<div class="section-title">📊 Seniority Level Distribution</div>', unsafe_allow_html=True)
        lvl_order = ["Intern", "Junior", "Middle", "Senior", "Lead/Head", "Unspecified"]
        lvl_cnt = df_f["level"].value_counts().reindex(lvl_order, fill_value=0).reset_index()
        lvl_cnt.columns = ["Level", "Count"]
        colors_lvl = [CYAN, GREEN, VIOLET, ORANGE, "#ff4499", GRID]
        fig3 = px.bar(lvl_cnt, x="Level", y="Count",
            color="Level", color_discrete_sequence=colors_lvl,
            template="plotly_dark")
        fig3.update_traces(hovertemplate="<b>%{x}</b>: %{y} jobs<extra></extra>")
        fig3.update_layout(**base_layout(
            showlegend=False, height=320,
            xaxis=dict(gridcolor=GRID),
            yaxis=dict(gridcolor=GRID),
        ))
        st.plotly_chart(fig3, use_container_width=True)

    with r2r:
        st.markdown('<div class="section-title">🏢 Top Employers</div>', unsafe_allow_html=True)
        top_co = df_f["company"].value_counts().head(15).reset_index()
        top_co.columns = ["Company", "Count"]
        fig4 = px.bar(
            top_co.sort_values("Count"), x="Count", y="Company", orientation="h",
            color="Count", color_continuous_scale=[[0, BG_C], [1, GREEN]],
            template="plotly_dark",
        )
        fig4.update_traces(hovertemplate="<b>%{y}</b>: %{x} jobs<extra></extra>")
        fig4.update_layout(**base_layout(
            coloraxis_showscale=False, height=320,
            xaxis=dict(gridcolor=GRID, title=""),
            yaxis=dict(gridcolor="rgba(0,0,0,0)"),
        ))
        st.plotly_chart(fig4, use_container_width=True)


# ────────────────────────────────────────────────────────────────────────────
# TAB 2: BY COUNTRY
# ────────────────────────────────────────────────────────────────────────────
with tab2:
    st.markdown('<div class="section-title">🌍 Jobs by Country</div>', unsafe_allow_html=True)
    country_stats = df_f.groupby("country").agg(
        total_jobs=("position", "count"),
        median_usd=("salary_usd_month", "median"),
        avg_usd=("salary_usd_month", "mean"),
        max_usd=("salary_usd_month", "max"),
        pct_remote=("job_type", lambda x: round(100 * (x == "remote").sum() / max(len(x), 1))),
        n_companies=("company", "nunique"),
        n_with_salary=("salary_usd_month", lambda x: x.notna().sum()),
    ).reset_index().sort_values("total_jobs", ascending=False)

    country_stats["Flag"] = country_stats["country"].map(lambda c: COUNTRY_FLAGS.get(c, "📍"))
    country_stats["median_usd_disp"] = country_stats["median_usd"].apply(
        lambda v: f"${v:,.0f}" if pd.notna(v) else "—"
    )

    # Bar chart: jobs by country
    top_countries = country_stats.head(20)
    fig_c1 = px.bar(
        top_countries.sort_values("total_jobs"),
        x="total_jobs", y="country", orientation="h",
        color="median_usd", color_continuous_scale=[[0, PURPLE], [0.5, CYAN], [1, GREEN]],
        template="plotly_dark",
        custom_data=["median_usd_disp", "pct_remote", "n_companies"],
    )
    fig_c1.update_traces(hovertemplate=(
        "<b>%{y}</b><br>"
        "Jobs: %{x}<br>"
        "Median salary: %{customdata[0]}/mo<br>"
        "Remote: %{customdata[1]}%<br>"
        "Companies: %{customdata[2]}<extra></extra>"
    ))
    fig_c1.update_layout(**base_layout(
        height=480,
        coloraxis_colorbar=dict(title="Median USD/mo", tickfont=dict(color=TEXT)),
        xaxis=dict(gridcolor=GRID, title="Number of Jobs"),
        yaxis=dict(gridcolor="rgba(0,0,0,0)"),
    ))
    st.plotly_chart(fig_c1, use_container_width=True)

    # Country salary comparison
    sal_by_country = df_f[df_f["salary_usd_month"].notna()].groupby("country")["salary_usd_month"]
    countries_with_sal = sal_by_country.count()[sal_by_country.count() >= 3].index.tolist()

    if countries_with_sal:
        st.markdown('<div class="section-title">💰 Salary Distribution by Country</div>', unsafe_allow_html=True)
        df_sal_country = df_f[df_f["country"].isin(countries_with_sal) & df_f["salary_usd_month"].notna()]
        fig_c2 = px.box(
            df_sal_country, x="country", y="salary_usd_month",
            color="country",
            color_discrete_sequence=px.colors.qualitative.Vivid,
            template="plotly_dark", points="outliers",
        )
        fig_c2.update_traces(hovertemplate="%{y:,.0f} USD/mo<extra></extra>")
        fig_c2.update_layout(**base_layout(
            height=380, showlegend=False,
            xaxis=dict(gridcolor=GRID, tickangle=-30),
            yaxis=dict(gridcolor=GRID, title="USD / month"),
        ))
        st.plotly_chart(fig_c2, use_container_width=True)

    # Country stats table
    st.markdown('<div class="section-title">📊 Country Statistics Table</div>', unsafe_allow_html=True)
    display_cols = country_stats[["Flag", "country", "total_jobs", "median_usd_disp",
                                   "pct_remote", "n_companies", "n_with_salary"]].copy()
    display_cols.columns = ["", "Country", "Jobs", "Median USD/mo", "% Remote", "Companies", "Jobs w/ Salary"]
    st.dataframe(display_cols, use_container_width=True, hide_index=True)


# ────────────────────────────────────────────────────────────────────────────
# TAB 3: BY CATEGORY
# ────────────────────────────────────────────────────────────────────────────
with tab3:
    r3l, r3r = st.columns([1.3, 0.7])

    with r3l:
        st.markdown('<div class="section-title">💼 Jobs by Category</div>', unsafe_allow_html=True)
        cat_cnt = df_f["category"].value_counts().reset_index()
        cat_cnt.columns = ["Category", "Count"]
        fig_cat1 = px.bar(
            cat_cnt.sort_values("Count"), x="Count", y="Category", orientation="h",
            color="Count", color_continuous_scale=[[0, "#0f1a2e"], [0.5, PURPLE], [1, VIOLET]],
            template="plotly_dark",
        )
        fig_cat1.update_traces(hovertemplate="<b>%{y}</b>: %{x} jobs<extra></extra>")
        fig_cat1.update_layout(**base_layout(
            coloraxis_showscale=False, height=500,
            xaxis=dict(gridcolor=GRID), yaxis=dict(gridcolor="rgba(0,0,0,0)"),
        ))
        st.plotly_chart(fig_cat1, use_container_width=True)

    with r3r:
        st.markdown('<div class="section-title">🎯 Category Salary (Median USD/mo)</div>', unsafe_allow_html=True)
        cat_sal = (
            df_f[df_f["salary_usd_month"].notna()]
            .groupby("category")["salary_usd_month"]
            .agg(median="median", count="count")
            .query("count >= 2")
            .sort_values("median", ascending=False)
            .head(20)
            .reset_index()
        )
        if not cat_sal.empty:
            fig_cat2 = px.bar(
                cat_sal.sort_values("median"), x="median", y="category", orientation="h",
                color="median", color_continuous_scale=[[0, "#0f1a2e"], [0.5, CYAN], [1, GREEN]],
                template="plotly_dark",
            )
            fig_cat2.update_traces(hovertemplate="<b>%{y}</b>: $%{x:,.0f}/mo<extra></extra>")
            fig_cat2.update_layout(**base_layout(
                coloraxis_showscale=False, height=500,
                xaxis=dict(gridcolor=GRID, title="USD / month"),
                yaxis=dict(gridcolor="rgba(0,0,0,0)"),
            ))
            st.plotly_chart(fig_cat2, use_container_width=True)
        else:
            st.info("Not enough salary data for category comparison.")

    # Level × Category heatmap
    if len(df_f) > 10:
        st.markdown('<div class="section-title">🔥 Seniority × Category Heatmap</div>', unsafe_allow_html=True)
        pivot = pd.crosstab(df_f["level"], df_f["category"])
        lvl_order = ["Intern", "Junior", "Middle", "Senior", "Lead/Head", "Unspecified"]
        pivot = pivot.reindex([l for l in lvl_order if l in pivot.index])
        # Keep top 15 categories
        top_cats_idx = pivot.sum().sort_values(ascending=False).head(15).index
        pivot = pivot[top_cats_idx]

        fig_heat = go.Figure(go.Heatmap(
            z=pivot.values,
            x=pivot.columns.tolist(),
            y=pivot.index.tolist(),
            colorscale=[[0, "#070b14"], [0.3, PURPLE], [0.7, CYAN], [1, GREEN]],
            hovertemplate="Level: %{y}<br>Category: %{x}<br>Jobs: %{z}<extra></extra>",
        ))
        fig_heat.update_layout(**base_layout(
            height=300,
            xaxis=dict(tickangle=-40, side="bottom"),
        ))
        st.plotly_chart(fig_heat, use_container_width=True)

    # Category × Country bubble
    st.markdown('<div class="section-title">🌍 Category × Country Distribution</div>', unsafe_allow_html=True)
    bubble_df = (
        df_f.groupby(["category", "country"])
        .agg(jobs=("position", "count"), median_sal=("salary_usd_month", "median"))
        .reset_index()
    )
    top_cats_bubble = df_f["category"].value_counts().head(12).index.tolist()
    top_countries_bubble = df_f["country"].value_counts().head(10).index.tolist()
    bubble_df = bubble_df[
        bubble_df["category"].isin(top_cats_bubble) &
        bubble_df["country"].isin(top_countries_bubble)
    ]
    if not bubble_df.empty:
        fig_bubble = px.scatter(
            bubble_df, x="country", y="category", size="jobs",
            color="median_sal", color_continuous_scale=[[0, PURPLE], [0.5, CYAN], [1, GREEN]],
            template="plotly_dark",
            hover_data={"jobs": True, "median_sal": ":.0f"},
            size_max=40,
        )
        fig_bubble.update_layout(**base_layout(
            height=420,
            xaxis=dict(gridcolor=GRID, tickangle=-30),
            yaxis=dict(gridcolor=GRID),
            coloraxis_colorbar=dict(title="Median USD/mo"),
        ))
        st.plotly_chart(fig_bubble, use_container_width=True)


# ────────────────────────────────────────────────────────────────────────────
# TAB 4: ALL VACANCIES
# ────────────────────────────────────────────────────────────────────────────
with tab4:
    st.markdown(f'<div class="section-title">📋 All Vacancies ({len(df_f):,})</div>', unsafe_allow_html=True)

    col_s1, col_s2, col_s3, col_s4 = st.columns([2, 1, 1, 1])
    with col_s1:
        search_q = st.text_input("🔎 Search by title / company", placeholder="e.g. Python, Senior, DevOps, MBank…")
    with col_s2:
        sort_col = st.selectbox("Sort by", ["salary_usd_month ↓", "salary_usd_month ↑", "company", "category", "country"])
    with col_s3:
        per_page = st.selectbox("Per page", [25, 50, 100, 250], index=0)
    with col_s4:
        view_mode = st.radio("View", ["Cards", "Table"], horizontal=True)

    df_tbl = df_f.copy()
    if search_q:
        q = search_q.lower()
        df_tbl = df_tbl[
            df_tbl["position"].str.lower().str.contains(q, na=False) |
            df_tbl["company"].str.lower().str.contains(q, na=False) |
            df_tbl["category"].str.lower().str.contains(q, na=False)
        ]

    # Sort
    sort_map = {
        "salary_usd_month ↓": ("salary_usd_month", False),
        "salary_usd_month ↑": ("salary_usd_month", True),
        "company": ("company", True),
        "category": ("category", True),
        "country": ("country", True),
    }
    sort_field, sort_asc = sort_map.get(sort_col, ("salary_usd_month", False))
    df_tbl = df_tbl.sort_values(sort_field, ascending=sort_asc, na_position="last")

    total_results = len(df_tbl)
    st.markdown(f"<small style='color:#4a5568'>{total_results:,} results</small>", unsafe_allow_html=True)

    # Pagination
    page_idx = st.number_input("Page", min_value=1,
        max_value=max(1, (total_results // per_page) + 1), value=1, step=1)
    start = (page_idx - 1) * per_page
    df_page = df_tbl.iloc[start: start + per_page]

    if view_mode == "Table":
        # Compact table view
        table_df = df_page[[
            "source", "position", "company", "category", "level",
            "country", "job_type", "salary_usd_month", "currency", "salary_period", "url"
        ]].copy()
        table_df["salary_usd_month"] = table_df["salary_usd_month"].apply(
            lambda v: f"${v:,.0f}" if pd.notna(v) else "—"
        )
        table_df.columns = [
            "Source", "Position", "Company", "Category", "Level",
            "Country", "Type", "Salary USD/mo", "Currency", "Period", "URL"
        ]
        st.dataframe(table_df, use_container_width=True, hide_index=True)
    else:
        # Card view
        for _, row in df_page.iterrows():
            sal = row.get("salary_usd_month")
            sal_raw = row.get("salary_raw", "")
            if currency_view == "KGS" and pd.notna(sal):
                sal_disp = f"{sal * USD_TO_KGS:,.0f} KGS"
            elif pd.notna(sal):
                sal_disp = f"${sal:,.0f}/mo"
            else:
                sal_disp = sal_raw or "—"

            url = row.get("url", "#")
            src = row.get("source", "")
            flag = SOURCE_FLAGS.get(src, "🔗")
            country_flag = COUNTRY_FLAGS.get(row.get("country", ""), "📍")
            jtype_icon = {"remote": "🏠", "office": "🏢", "hybrid": "🔀"}.get(row.get("job_type", ""), "📍")
            desc = row.get("description", "") or ""

            period_badge = ""
            if row.get("salary_period") and row.get("salary_period") != "month":
                period_badge = f' <span style="color:#4a5568;font-size:.72rem">({row["salary_period"]})</span>'

            tags_html = f'<span class="tag category">{row.get("category","")}</span>'
            tags_html += f'<span class="tag level">{row.get("level","")}</span>'
            tags_html += f'<span class="tag country">{country_flag} {row.get("country","")}</span>'

            st.markdown(f"""
            <div class="job-row">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
                <div style="flex:1;min-width:200px">
                  <a href="{url}" target="_blank"
                     style="font-weight:600;color:#dde4f0;text-decoration:none;font-size:.95rem;
                            hover:color:#00d4ff">
                    {row['position']}
                  </a>
                  <span style="color:#4a5568;margin-left:10px;font-size:.82rem">{row['company']}</span>
                  <span class="source-badge">{flag} {src}</span>
                </div>
                <div style="text-align:right;white-space:nowrap">
                  <span style="font-family:'JetBrains Mono',monospace;color:#00d4ff;font-weight:700;font-size:.95rem">{sal_disp}</span>{period_badge}
                  <span style="color:#4a5568;font-size:.78rem;margin-left:8px">{jtype_icon}</span>
                </div>
              </div>
              <div style="margin-top:8px">{tags_html}</div>
              {"<div style='margin-top:8px;color:#4a5568;font-size:.8rem'>" + desc[:350] + ("…" if len(desc) > 350 else "") + "</div>" if show_desc and desc else ""}
            </div>
            """, unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────
# TAB 5: SALARY ANALYSIS
# ────────────────────────────────────────────────────────────────────────────
with tab5:
    df_sal5 = df_f[df_f["salary_usd_month"].notna()].copy()

    if df_sal5.empty:
        st.info("No salary data available for current filters.")
    else:
        # Histogram
        st.markdown('<div class="section-title">📈 Salary Distribution (USD/month)</div>', unsafe_allow_html=True)
        fig_h = go.Figure()
        fig_h.add_trace(go.Histogram(
            x=df_sal5["salary_usd_month"], nbinsx=30,
            marker_color=PURPLE, marker_line_color=VIOLET, marker_line_width=1, opacity=0.85,
        ))
        fig_h.add_vline(x=df_sal5["salary_usd_month"].median(), line_dash="dash",
            line_color=CYAN, line_width=2,
            annotation_text=f"Median: ${df_sal5['salary_usd_month'].median():,.0f}",
            annotation_font_color=CYAN)
        fig_h.add_vline(x=df_sal5["salary_usd_month"].mean(), line_dash="dot",
            line_color=GREEN, line_width=2,
            annotation_text=f"Mean: ${df_sal5['salary_usd_month'].mean():,.0f}",
            annotation_font_color=GREEN, annotation_yshift=-22)
        fig_h.update_layout(**base_layout(
            height=280, showlegend=False,
            xaxis=dict(gridcolor=GRID, title="USD / month"),
            yaxis=dict(gridcolor=GRID, title="Jobs"),
        ))
        st.plotly_chart(fig_h, use_container_width=True)

        r_a, r_b = st.columns(2)

        with r_a:
            st.markdown('<div class="section-title">📦 Box-plot by Category</div>', unsafe_allow_html=True)
            cats_box = df_sal5["category"].value_counts().head(12).index.tolist()
            fig_box = px.box(
                df_sal5[df_sal5["category"].isin(cats_box)],
                x="category", y="salary_usd_month",
                color="category",
                color_discrete_sequence=px.colors.qualitative.Vivid,
                template="plotly_dark", points="outliers",
            )
            fig_box.update_layout(**base_layout(
                showlegend=False, height=380,
                xaxis=dict(gridcolor=GRID, tickangle=-40),
                yaxis=dict(gridcolor=GRID, title="USD / month"),
            ))
            st.plotly_chart(fig_box, use_container_width=True)

        with r_b:
            st.markdown('<div class="section-title">📦 Box-plot by Level</div>', unsafe_allow_html=True)
            lvl_order5 = ["Intern", "Junior", "Middle", "Senior", "Lead/Head", "Unspecified"]
            lvls_box = [l for l in lvl_order5 if l in df_sal5["level"].unique()]
            fig_box2 = px.box(
                df_sal5[df_sal5["level"].isin(lvls_box)],
                x="level", y="salary_usd_month",
                category_orders={"level": lvls_box},
                color="level",
                color_discrete_sequence=[CYAN, GREEN, VIOLET, ORANGE, "#ff4499", GRID],
                template="plotly_dark", points="outliers",
            )
            fig_box2.update_layout(**base_layout(
                showlegend=False, height=380,
                xaxis=dict(gridcolor=GRID),
                yaxis=dict(gridcolor=GRID, title="USD / month"),
            ))
            st.plotly_chart(fig_box2, use_container_width=True)

        # Scatter: salary vs. level × category
        st.markdown('<div class="section-title">🔵 Salary Scatter: Level × Category</div>', unsafe_allow_html=True)
        scatter_df = df_sal5[
            df_sal5["salary_usd_month"].between(100, 50000) &
            df_sal5["category"].isin(df_sal5["category"].value_counts().head(12).index)
        ].copy()

        if not scatter_df.empty:
            fig_sc = px.strip(
                scatter_df, x="level", y="salary_usd_month", color="category",
                color_discrete_sequence=px.colors.qualitative.Vivid,
                template="plotly_dark",
                stripmode="overlay",
                hover_data=["position", "company", "country"],
                category_orders={"level": ["Intern", "Junior", "Middle", "Senior", "Lead/Head", "Unspecified"]},
            )
            fig_sc.update_traces(marker=dict(size=5, opacity=0.65))
            fig_sc.update_layout(**base_layout(
                height=420,
                xaxis=dict(gridcolor=GRID),
                yaxis=dict(gridcolor=GRID, title="USD / month"),
                legend=dict(title="Category", font=dict(size=11)),
            ))
            st.plotly_chart(fig_sc, use_container_width=True)

        # Currency breakdown table
        st.markdown('<div class="section-title">💱 Salary by Original Currency</div>', unsafe_allow_html=True)
        curr_stats = (
            df_f.groupby(["currency", "salary_period"])
            .agg(jobs=("salary_usd_month", "count"), median_usd=("salary_usd_month", "median"))
            .reset_index()
        )
        curr_stats["median_usd"] = curr_stats["median_usd"].apply(lambda v: f"${v:,.0f}" if pd.notna(v) else "—")
        st.dataframe(curr_stats, use_container_width=True, hide_index=True)


# ── Footer ────────────────────────────────────────────────────────────────────
sources_list = " · ".join(f"{SOURCE_FLAGS.get(s,'🔗')} {s}" for s in sorted(df['source'].unique()))
st.markdown(f"""
<div style="text-align:center;color:#1e2a3a;font-size:.72rem;margin-top:40px;
            font-family:'JetBrains Mono',monospace;padding:20px">
  {sources_list}<br>
  {len(df):,} total jobs · 1 USD = {USD_TO_KGS} KGS · 1 EUR ≈ 1.09 USD · 1 RUB ≈ 0.011 USD
</div>
""", unsafe_allow_html=True)
