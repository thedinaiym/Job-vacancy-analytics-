"""
DevKG Jobs Analytics — Streamlit дашборд
Запуск: streamlit run app.py
Требует: jobs.json  (сначала запусти scraper.py)
"""

import json
import re
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ── page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="DevKG · Jobs Analytics",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ──────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Syne:wght@400;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Syne', sans-serif; }
.stApp { background: #0d0f14; color: #e8eaf0; }
h1,h2,h3 { font-family: 'Syne', sans-serif !important; }
.metric-card {
    background: linear-gradient(135deg,#1a1d27 0%,#141720 100%);
    border: 1px solid #2a2e3e; border-radius: 12px;
    padding: 20px 24px; margin-bottom: 12px; position: relative; overflow: hidden;
}
.metric-card::before {
    content:''; position:absolute; top:0; left:0; right:0; height:3px;
    background: linear-gradient(90deg,#6c63ff,#48c6ef);
}
.metric-value {
    font-family:'JetBrains Mono',monospace; font-size:2rem;
    font-weight:700; color:#a78bfa; line-height:1;
}
.metric-label { font-size:.8rem; color:#6b7280; text-transform:uppercase; letter-spacing:.1em; margin-top:6px; }
.tag {
    display:inline-block; background:#1e2130; border:1px solid #3b3f55;
    border-radius:6px; padding:3px 10px; font-size:.78rem;
    font-family:'JetBrains Mono',monospace; color:#a78bfa; margin:3px;
}
.header-bar {
    background:linear-gradient(90deg,#6c63ff22,#48c6ef11);
    border-left:4px solid #6c63ff; padding:14px 20px;
    border-radius:0 8px 8px 0; margin-bottom:24px;
}
.job-row {
    background:#1a1d27; border:1px solid #22263a; border-radius:8px;
    padding:12px 16px; margin-bottom:8px;
}
.section-title {
    font-size:1.1rem; font-weight:700; color:#a78bfa;
    border-bottom:1px solid #2a2e3e; padding-bottom:8px;
    margin-bottom:16px; letter-spacing:.05em;
}
div[data-testid="stDataFrame"] { background:#1a1d27 !important; }
</style>
""", unsafe_allow_html=True)

USD_TO_KGS = 87    # 1 USD  → KGS
KZT_TO_KGS = 0.19 # 1 KZT  → KGS  (1 KGS ≈ 5.3 KZT)

# ── keyword taxonomy ─────────────────────────────────────────────────────────
KEYWORD_MAP = {
    "Java":          ["java"],
    "Kafka":         ["kafka"],
    "C# / .NET":     ["c#", ".net", "net developer", "разработчик с#"],
    "iOS / Swift":   ["ios", "swift", "macos"],
    "Flutter":       ["flutter"],
    "Unity":         ["unity"],
    "C / C++":       ["c/c++", " c++", "software engineer"],
    "Python":        ["python"],
    "Go":            [" go ", "golang"],
    "React / JS":    ["react", "javascript", "typescript", "frontend", "фронтенд"],
    "Android":       ["android", "kotlin"],
    "DevOps":        ["devops", "docker", "kubernetes", "linux", "ci/cd", "сетевой администр"],
    "QA":            ["qa", "quality assurance", "тестировщик", "tester"],
    "UX/UI":         ["ux", "ui", "дизайнер", "designer"],
    "Data":          ["data", "ml", "machine learning", "аналитик данных", "bi"],
    "Management":    ["project manager", "project coordinator", "менеджер по продажам", "product manager"],
    "Analyst":       ["бизнес-аналитик", "business analyst", "аналитик в команду"],
    "Finance":       ["financial", "финансов"],
    "Security":      ["security", "безопасност", "кибербезопасност"],
}

def classify(position: str) -> list[str]:
    p = " " + position.lower() + " "
    tags = [cat for cat, kws in KEYWORD_MAP.items() if any(kw in p for kw in kws)]
    return tags if tags else ["Другое"]


# ── load data ────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def load_data() -> pd.DataFrame:
    path = Path(__file__).parent / "jobs.json"
    if not path.exists():
        st.error("❌ Файл `jobs.json` не найден. Сначала запусти `scraper.py`!")
        st.stop()
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    df = pd.DataFrame(raw)

    # нормализация
    df["salary_from"] = pd.to_numeric(df["salary_from"], errors="coerce")
    df["salary_to"]   = pd.to_numeric(df["salary_to"],   errors="coerce")
    df["currency"]    = df["currency"].fillna("KGS").str.upper().str.strip()
    # KZT / тенге → считать как KZT
    df["currency"] = df["currency"].replace({"KZT": "KZT", "ТЕНГЕ": "KZT", "TENGE": "KZT"})

    # конвертация всего в KGS
    df["salary_kgs_from"] = df["salary_from"].copy()
    df["salary_kgs_to"]   = df["salary_to"].copy()

    mask_usd = df["currency"] == "USD"
    mask_kzt = df["currency"] == "KZT"

    df.loc[mask_usd, "salary_kgs_from"] = df.loc[mask_usd, "salary_from"] * USD_TO_KGS
    df.loc[mask_usd, "salary_kgs_to"]   = df.loc[mask_usd, "salary_to"]   * USD_TO_KGS
    df.loc[mask_kzt, "salary_kgs_from"] = df.loc[mask_kzt, "salary_from"] * KZT_TO_KGS
    df.loc[mask_kzt, "salary_kgs_to"]   = df.loc[mask_kzt, "salary_to"]   * KZT_TO_KGS

    df["salary_kgs_to"]  = df["salary_kgs_to"].fillna(df["salary_kgs_from"])
    df["salary_kgs_mid"] = (df["salary_kgs_from"] + df["salary_kgs_to"]) / 2
    df["salary_usd_mid"] = df["salary_kgs_mid"] / USD_TO_KGS

    df["keywords"]         = df["position"].apply(classify)
    df["keyword_primary"]  = df["keywords"].apply(lambda x: x[0])
    df["type"]             = df["type"].fillna("office")
    df["company"]          = df["company"].fillna("—")
    return df


df = load_data()

# ── sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🔍 Фильтры")

    all_types = df["type"].dropna().unique().tolist()
    sel_type = st.multiselect(
        "Тип работы", options=all_types, default=all_types,
        format_func=lambda x: "🏠 Удалённо" if x == "remote" else "🏢 Офис",
    )

    kw_options = sorted(KEYWORD_MAP.keys()) + ["Другое"]
    sel_kw = st.multiselect("Навыки / технологии", options=kw_options, default=[])

    all_companies = sorted(df["company"].unique())
    sel_company = st.multiselect("Компания", options=all_companies, default=[])

    sal_min_kgs = int(df["salary_kgs_from"].dropna().min())
    sal_max_kgs = int(df["salary_kgs_mid"].dropna().max())
    sal_range = st.slider(
        "Зарплата (KGS/мес)", sal_min_kgs, sal_max_kgs,
        (sal_min_kgs, sal_max_kgs), step=5000,
        format="%d KGS",
    )

    currency_view = st.radio("Валюта отображения", ["KGS (сом)", "USD"], horizontal=True)
    show_desc     = st.checkbox("Показывать описание вакансий", value=False)
    st.markdown("---")
    st.markdown(f'<span style="color:#6b7280;font-size:.75rem">1 USD ≈ {USD_TO_KGS} KGS · 1 KZT ≈ {KZT_TO_KGS} KGS</span>', unsafe_allow_html=True)
    if st.button("🔄 Обновить данные"):
        st.cache_data.clear()
        st.rerun()

# ── apply filters ─────────────────────────────────────────────────────────────
mask = df["type"].isin(sel_type)
mask &= df["salary_kgs_mid"].between(sal_range[0], sal_range[1], inclusive="both") | df["salary_kgs_mid"].isna()
if sel_kw:
    mask &= df["keywords"].apply(lambda kws: bool(set(kws) & set(sel_kw)))
if sel_company:
    mask &= df["company"].isin(sel_company)

df_f    = df[mask].copy()
df_kw_f = df_f.explode("keywords")

sal_col   = "salary_kgs_mid" if currency_view == "KGS (сом)" else "salary_usd_mid"
sal_label = "KGS / мес" if currency_view == "KGS (сом)" else "USD / мес"
fmt_sal   = (lambda v: f"{v:,.0f} с") if currency_view == "KGS (сом)" else (lambda v: f"${v:,.0f}")

DARK    = "#0d0f14"
BG_CARD = "#1a1d27"
PURPLE  = "#6c63ff"
VIOLET  = "#a78bfa"
CYAN    = "#48c6ef"
GRID    = "#1e2130"

def base_layout(**kwargs):
    return dict(
        paper_bgcolor=DARK, plot_bgcolor=DARK,
        font=dict(family="JetBrains Mono", color="#9ca3af", size=11),
        margin=dict(l=0, r=10, t=10, b=10),
        **kwargs,
    )

# ── header ───────────────────────────────────────────────────────────────────
st.markdown(f"""
<div class="header-bar">
  <span style="font-size:1.6rem;font-weight:800;color:#e8eaf0">DevKG Jobs</span>
  <span style="color:#6b7280;font-size:.9rem;margin-left:12px">
    Аналитика · Кыргызстан IT рынок · {len(df)} вакансий собрано
  </span>
</div>""", unsafe_allow_html=True)

# ── KPI ──────────────────────────────────────────────────────────────────────
c1, c2, c3, c4, c5, c6 = st.columns(6)
def kpi(col, value, label):
    col.markdown(f"""<div class="metric-card">
        <div class="metric-value">{value}</div>
        <div class="metric-label">{label}</div></div>""", unsafe_allow_html=True)

med = df_f[sal_col].median() if len(df_f) else 0
# топ навык — исключаем "Другое"
kw_counts_no_other = df_kw_f[df_kw_f["keywords"] != "Другое"]["keywords"].value_counts()
top_kw = kw_counts_no_other.idxmax() if len(kw_counts_no_other) else "—"
rem_pct = int(100 * (df_f["type"] == "remote").sum() / max(len(df_f), 1))
max_sal = df_f[sal_col].dropna().max() if len(df_f) else 0
max_sal_str = fmt_sal(max_sal) if max_sal else "—"

kpi(c1, len(df_f), "вакансий")
kpi(c2, df_f["company"].nunique(), "компаний")
kpi(c3, f"{rem_pct}%", "удалённо")
kpi(c4, fmt_sal(med), "медиана")
kpi(c5, top_kw, "топ навык")
kpi(c6, max_sal_str, "максимум")

st.markdown("<br>", unsafe_allow_html=True)

# ── row 1: keywords + donut ──────────────────────────────────────────────────
r1l, r1r = st.columns([1.3, 0.7])

with r1l:
    st.markdown('<div class="section-title">📊 Вакансий по технологиям</div>', unsafe_allow_html=True)
    kw_cnt = df_kw_f["keywords"].value_counts().reset_index()
    kw_cnt.columns = ["Навык", "n"]
    fig = px.bar(
        kw_cnt.sort_values("n"), x="n", y="Навык", orientation="h",
        color="n", color_continuous_scale=[GRID, PURPLE, VIOLET],
        template="plotly_dark",
        hover_data={"n": True, "Навык": True},
    )
    fig.update_traces(hovertemplate="<b>%{y}</b>: %{x} вакансий<extra></extra>")
    fig.update_layout(**base_layout(
        coloraxis_showscale=False, height=420,
        xaxis=dict(gridcolor=GRID, title="Кол-во"),
        yaxis=dict(gridcolor="rgba(0,0,0,0)"),
    ))
    st.plotly_chart(fig, use_container_width=True)

with r1r:
    st.markdown('<div class="section-title">🥧 Формат работы</div>', unsafe_allow_html=True)
    tc = df_f["type"].value_counts()
    lmap = {"office": "Офис / Бишкек", "remote": "Удалённо"}
    fig2 = go.Figure(go.Pie(
        labels=[lmap.get(x, x) for x in tc.index],
        values=tc.values, hole=0.62,
        marker_colors=[PURPLE, CYAN],
        textfont=dict(family="JetBrains Mono", size=13),
    ))
    fig2.update_layout(**base_layout(
        height=420,
        legend=dict(font=dict(color="#9ca3af")),
        annotations=[dict(
            text=f"<b>{len(df_f)}</b><br>вакансий",
            x=0.5, y=0.5,
            font=dict(size=15, color="#e8eaf0", family="Syne"),
            showarrow=False,
        )],
    ))
    st.plotly_chart(fig2, use_container_width=True)

# ── row 2: salary by keyword + top companies ─────────────────────────────────
r2l, r2r = st.columns([1.2, 0.8])

with r2l:
    st.markdown('<div class="section-title">💰 Зарплаты по технологиям (медиана)</div>', unsafe_allow_html=True)
    sal_kw = (
        df_kw_f.groupby("keywords")[sal_col]
        .agg(median="median", min_val="min", max_val="max", count="count")
        .reset_index().sort_values("median", ascending=True)
    )
    fig3 = go.Figure()
    fig3.add_trace(go.Bar(
        y=sal_kw["keywords"], x=sal_kw["median"], orientation="h",
        marker=dict(
            color=sal_kw["median"],
            colorscale=[[0, "#2a1d6e"], [0.5, PURPLE], [1, VIOLET]],
            showscale=False,
        ),
        error_x=dict(
            type="data", symmetric=False,
            array=sal_kw["max_val"] - sal_kw["median"],
            arrayminus=sal_kw["median"] - sal_kw["min_val"],
            color=CYAN, thickness=2, width=6,
        ),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Медиана: %{x:,.0f}<br>"
            "Мин: %{customdata[0]:,.0f} / Макс: %{customdata[1]:,.0f}<br>"
            "Вакансий: %{customdata[2]}<extra></extra>"
        ),
        customdata=sal_kw[["min_val", "max_val", "count"]].values,
    ))
    fig3.update_layout(**base_layout(
        height=420,
        xaxis=dict(gridcolor=GRID, title=sal_label),
        yaxis=dict(gridcolor="rgba(0,0,0,0)"),
    ))
    st.plotly_chart(fig3, use_container_width=True)

with r2r:
    st.markdown('<div class="section-title">🏢 Топ работодателей</div>', unsafe_allow_html=True)
    top_co = df_f["company"].value_counts().head(12).reset_index()
    top_co.columns = ["Компания", "n"]
    fig4 = px.bar(
        top_co.sort_values("n"), x="n", y="Компания", orientation="h",
        color="n", color_continuous_scale=[BG_CARD, CYAN],
        template="plotly_dark",
    )
    fig4.update_traces(hovertemplate="<b>%{y}</b>: %{x} вакансий<extra></extra>")
    fig4.update_layout(**base_layout(
        coloraxis_showscale=False, height=420,
        xaxis=dict(gridcolor=GRID, dtick=1, title=""),
        yaxis=dict(gridcolor="rgba(0,0,0,0)"),
    ))
    st.plotly_chart(fig4, use_container_width=True)

# ── salary histogram ─────────────────────────────────────────────────────────
st.markdown('<div class="section-title">📈 Распределение зарплат</div>', unsafe_allow_html=True)
sal_data = df_f[sal_col].dropna()
fig5 = go.Figure()
fig5.add_trace(go.Histogram(
    x=sal_data, nbinsx=20,
    marker_color=PURPLE, marker_line_color=VIOLET, marker_line_width=1,
    opacity=0.85,
    hovertemplate="%{x:,.0f} / мес — %{y} вакансий<extra></extra>",
))
if len(sal_data):
    fig5.add_vline(x=sal_data.median(), line_dash="dash", line_color=CYAN, line_width=2,
        annotation_text=f"Медиана: {fmt_sal(sal_data.median())}",
        annotation_font_color=CYAN, annotation_font_family="JetBrains Mono",
    )
    fig5.add_vline(x=sal_data.mean(), line_dash="dot", line_color=VIOLET, line_width=1.5,
        annotation_text=f"Среднее: {fmt_sal(sal_data.mean())}",
        annotation_font_color=VIOLET, annotation_font_family="JetBrains Mono",
        annotation_yshift=-24,
    )
fig5.update_layout(**base_layout(
    height=260,
    xaxis=dict(gridcolor=GRID, title=sal_label),
    yaxis=dict(gridcolor=GRID, title="вакансий"),
    showlegend=False,
))
st.plotly_chart(fig5, use_container_width=True)

# ── salary box by keyword ─────────────────────────────────────────────────────
st.markdown('<div class="section-title">📦 Box-plot зарплат по технологиям</div>', unsafe_allow_html=True)
fig6 = px.box(
    df_kw_f.dropna(subset=[sal_col]), x="keywords", y=sal_col,
    color="keywords",
    color_discrete_sequence=px.colors.sequential.Purples_r,
    template="plotly_dark",
    points="outliers",
)
fig6.update_traces(hovertemplate="%{y:,.0f}<extra></extra>")
fig6.update_layout(**base_layout(
    height=360, showlegend=False,
    xaxis=dict(gridcolor=GRID, title="", tickangle=-30),
    yaxis=dict(gridcolor=GRID, title=sal_label),
))
st.plotly_chart(fig6, use_container_width=True)

# ── table ─────────────────────────────────────────────────────────────────────
st.markdown(f'<div class="section-title">📋 Все вакансии ({len(df_f)})</div>', unsafe_allow_html=True)

search_q = st.text_input("🔎 Поиск по названию / компании", placeholder="например: Java, MBank, Senior …")
df_tbl = df_f.copy()
if search_q:
    q = search_q.lower()
    df_tbl = df_tbl[
        df_tbl["position"].str.lower().str.contains(q) |
        df_tbl["company"].str.lower().str.contains(q)
    ]

df_tbl_sorted = df_tbl.sort_values(sal_col, ascending=False, na_position="last")

for _, row in df_tbl_sorted.iterrows():
    mid = row[sal_col]
    sal_str = fmt_sal(mid) if pd.notna(mid) else "—"
    tags_html = "".join(f'<span class="tag">{t}</span>' for t in row["keywords"])
    type_icon = "🏠" if row["type"] == "remote" else "🏢"
    url  = row.get("url", "#")
    desc = row.get("description", "")

    st.markdown(f"""
    <div class="job-row">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
        <div>
          <a href="{url}" target="_blank"
             style="font-weight:700;color:#e8eaf0;text-decoration:none;font-size:1rem">
            {row['position']}
          </a>
          <span style="color:#6b7280;margin-left:10px;font-size:.85rem">{row['company']}</span>
        </div>
        <div style="text-align:right;white-space:nowrap">
          <span style="font-family:'JetBrains Mono',monospace;color:#a78bfa;font-weight:700">{sal_str}</span>
          <span style="color:#6b7280;font-size:.8rem;margin-left:8px">{type_icon} {row.get('city','')}</span>
        </div>
      </div>
      <div style="margin-top:8px">{tags_html}</div>
      {"<div style='margin-top:8px;color:#6b7280;font-size:.82rem'>"+desc[:300]+"…</div>" if show_desc and desc else ""}
    </div>
    """, unsafe_allow_html=True)

st.markdown(f"""
<div style="text-align:center;color:#374151;font-size:.75rem;margin-top:32px;
            font-family:'JetBrains Mono',monospace">
  devkg.com/ru/jobs · {len(df)} вакансий · 1 USD ≈ {USD_TO_KGS} KGS · 1 KZT ≈ {KZT_TO_KGS} KGS
</div>""", unsafe_allow_html=True)