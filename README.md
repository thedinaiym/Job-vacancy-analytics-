# 🌏 Multi-Source Job Analytics

Unified job market analytics across 9 sources: DevKG, HH.KG, HH.RU, Remotive, WeWorkRemotely, Wellfound, WorkingNomads, Nodesk, Remote.co

## Quick Start

```bash
pip install -r requirements.txt

# Scrape all sources
python scraper.py --source all

# Or individual sources
python scraper.py --source devkg,hh_kg,remotive

# Run dashboard
streamlit run main.py
```

## Sources

| Source | Country | Salary Currency | API |
|--------|---------|-----------------|-----|
| devkg.com | 🇰🇬 KG | KGS / USD | HTML |
| hh.kg | 🇰🇬 KG | KGS | REST API |
| hh.ru | 🇷🇺 RU | RUB | REST API |
| remotive.com | 🌐 Global | USD | REST API |
| weworkremotely.com | 🌐 Global | USD | HTML |
| wellfound.com | 🌐 Global | USD | HTML + JSON-LD |
| workingnomads.com | 🌐 Global | USD | REST API |
| nodesk.co | 🌐 Global | USD | HTML |
| remote.co | 🌐 Global | USD | HTML |

## Salary Normalization

All salaries are converted to **USD/month**:
- Per-year salaries → divided by 12
- Per-hour salaries → multiplied by 160 (working hours/month)
- KGS: 1 USD = 87 KGS
- RUB: 1 USD = 92 RUB
- KZT: 1 USD = 450 KZT

## Unified Schema (jobs_combined.json)

```json
{
  "source": "remotive.com",
  "url": "https://...",
  "position": "Senior Python Developer",
  "company": "Acme Corp",
  "salary_raw": "$80K - $120K/year",
  "salary_from": 80000,
  "salary_to": 120000,
  "currency": "USD",
  "salary_period": "year",
  "salary_usd_month": 8333,
  "location_raw": "US Only",
  "country": "USA",
  "job_type": "remote",
  "level": "Senior",
  "category": "Backend",
  "tags": ["python", "django"],
  "posted_at": "2024-04-01",
  "scraped_at": "2024-04-10T12:00:00Z"
}
```

## Dashboard Features

- **Overview Tab** — Jobs by source, work type donut, seniority levels, top employers
- **By Country Tab** — Country bar chart, salary box-plots, stats table
- **By Category Tab** — Category breakdown, salary by category, heatmap, bubble chart
- **All Vacancies Tab** — Searchable/sortable card or table view with pagination
- **Salary Analysis Tab** — Histogram, box-plots by level & category, scatter strip

## Filters

- Data source (per site)
- Country / Region
- Category / Role (DevOps, Backend, Finance, etc.)
- Seniority Level (Junior → Lead/Head)
- Work Type (Remote / Office / Hybrid)
- Salary range (USD/month)
- Display currency (USD or KGS)
