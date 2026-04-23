"""
Multi-Source Jobs Scraper
Sources:
  1. devkg.com           — Kyrgyzstan tech jobs (KGS / USD)
  2. hh.kg               — HH Kyrgyzstan via API (KGS)
  3. hh.ru               — HH Russia via API (RUB)
  4. remotive.com        — Remote global via API (USD)
  5. weworkremotely.com  — Remote global HTML (USD)
  6. wellfound.com       — Startup jobs HTML (USD)
  7. workingnomads.com   — Nomad remote via API (USD)
  8. nodesk.co           — Remote jobs HTML (USD)
  9. remote.co           — Remote jobs HTML (USD)

Run:
  python scraper.py --source all
  python scraper.py --source devkg,remotive
  python scraper.py --source hh_kg
Result: jobs_combined.json
"""

import json
import re
import time
import sys
import argparse
from pathlib import Path
from datetime import datetime

import requests
from bs4 import BeautifulSoup

OUTPUT = Path(__file__).parent / "jobs_combined.json"
DELAY = 1.5  # seconds between requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)
SCRAPED_AT = datetime.utcnow().isoformat() + "Z"

# ── Exchange rates (update periodically) ──────────────────────────────────────
FX_TO_USD = {
    "USD": 1.0,
    "KGS": 1 / 87.0,
    "RUB": 1 / 92.0,
    "KZT": 1 / 450.0,
    "EUR": 1.09,
    "GBP": 1.27,
}

# ── Salary helpers ────────────────────────────────────────────────────────────

def detect_currency(text: str) -> str:
    t = text.upper()
    if "$" in t or "USD" in t:      return "USD"
    if "€" in t or "EUR" in t:      return "EUR"
    if "£" in t or "GBP" in t:      return "GBP"
    if "KGS" in t or "СОМ" in t or "СОМОВ" in t:  return "KGS"
    if "RUB" in t or "₽" in t or "РУБ" in t:       return "RUB"
    if "KZT" in t or "ТЕНГЕ" in t or "₸" in t:     return "KZT"
    return "USD"


def detect_period(text: str) -> str:
    t = text.lower()
    period_keywords = {
        "year": ["год", "в год", "year", "/year", "annually", "yr", "annual", "per year", "pa", "p.a"],
        "hour": ["час", "в час", "hour", "/hour", "hourly", "hr", "per hour", "/hr"],
    }
    for period, kws in period_keywords.items():
        if any(kw in t for kw in kws):
            return period
    return "month"


def extract_numbers(text: str, period: str = "month") -> list:
    # Handle K notation: $89.4K -> 89400
    text = re.sub(r"(\d+\.?\d*)[Kk]", lambda m: str(int(float(m.group(1)) * 1000)), text)
    cleaned = re.sub(r"[,\s]", "", text)
    # For hourly rates, accept numbers >= 5; for monthly >= 100
    min_val = 5 if period == "hour" else 100
    nums = [int(n) for n in re.findall(r"\d+", cleaned) if int(n) >= min_val]
    return nums


def normalize_to_usd_monthly(amount, currency: str, period: str):
    if amount is None:
        return None
    rate = FX_TO_USD.get(currency.upper(), None)
    if rate is None:
        return None
    usd = amount * rate
    if period == "year":
        return usd / 12
    if period == "hour":
        return usd * 160
    return usd


def parse_salary_text(text: str) -> dict:
    if not text or not text.strip():
        return {"salary_from": None, "salary_to": None, "currency": None,
                "salary_period": None, "salary_usd_month": None}
    text = text.strip()
    currency = detect_currency(text)
    period = detect_period(text)
    nums = extract_numbers(text, period)

    salary_from = nums[0] if nums else None
    salary_to = nums[1] if len(nums) > 1 else None
    if salary_to == salary_from:
        salary_to = None

    mid = None
    if salary_from is not None:
        hi = salary_to or salary_from
        mid = (salary_from + hi) / 2

    usd = normalize_to_usd_monthly(mid, currency, period)
    return {
        "salary_from": salary_from,
        "salary_to": salary_to,
        "currency": currency,
        "salary_period": period,
        "salary_usd_month": round(usd, 2) if usd else None,
    }

# ── Classification helpers ────────────────────────────────────────────────────

def detect_level(position: str) -> str:
    p = position.lower()
    if any(kw in p for kw in ["lead", "head", "chief", "director", "vp ", "principal", "staff engineer"]):
        return "Lead/Head"
    if any(kw in p for kw in ["senior", "sr.", "sr ", "ведущий", "старший"]):
        return "Senior"
    if any(kw in p for kw in ["middle", "mid ", "mid-level", "мидл"]):
        return "Middle"
    if any(kw in p for kw in ["junior", "jr.", "jr ", "джун", "начинающий"]):
        return "Junior"
    if any(kw in p for kw in ["intern", "стажёр", "стажер", "trainee"]):
        return "Intern"
    return "Unspecified"


CATEGORIES = {
    "DevOps/Infra":        ["devops", "sre ", "infrastructure", "kubernetes", "docker", "ansible", "terraform", "sysadmin", "network admin", "сетевой администр", "linux admin"],
    "Backend":             ["backend", "back-end", "python dev", "java dev", "golang", "ruby", "php", "node.js", "django", "spring", "laravel", "разработчик с#", ".net dev", "c# dev", "api developer"],
    "Frontend":            ["frontend", "front-end", "react dev", "vue dev", "angular", "javascript dev", "typescript dev", "фронтенд"],
    "Mobile":              ["ios dev", "android dev", "flutter", "react native", "swift dev", "kotlin", "mobile dev", "ios/macos", "ios разработчик"],
    "Fullstack":           ["full-stack", "fullstack", "full stack"],
    "Data/ML/AI":          ["data science", "machine learning", "ml engineer", "data engineer", "mlops", "ai engineer", "deep learning", "nlp engineer", "data analyst", "bi developer", "аналитик данных"],
    "QA/Testing":          ["qa engineer", "qa lead", "quality assurance", "test engineer", "тестировщик", "tester", "automation qa"],
    "UX/Design":           ["ux designer", "ui/ux", "product design", "graphic design", "дизайнер", "motion design", "ui designer"],
    "Product":             ["product manager", "product owner", "product lead", "head of product", "product analyst"],
    "Project Mgmt":        ["project manager", "project coordinator", "scrum master", "agile coach", "менеджер проекта", "project coordinator"],
    "Finance/Accounting":  ["financial analyst", "financial director", "accountant", "бухгалтер", "finance manager", "cfo", "controller", "treasury", "финансов", "accounting"],
    "General Management":  ["ceo", "cto", "coo", "chief", "head of engineering", "vp of", "руководитель"],
    "Sales/Marketing":     ["sales manager", "marketing", "growth hacker", "seo specialist", "smm", "content manager", "copywriter", "менеджер по продаж"],
    "Security":            ["security engineer", "cybersecurity", "информационная безопасность", "pentest", "soc analyst", "information security"],
    "Support":             ["customer support", "customer success", "helpdesk", "support engineer"],
    "HR/Recruit":          ["recruiter", "hr manager", "talent acquisition", "people partner"],
    "Analytics/BI":        ["business analyst", "бизнес-аналитик", "system analyst", "bi analyst", "data analyst"],
    "Embedded/C++":        [" c++ ", "embedded", "firmware", "fpga", "c/c++"],
    "Blockchain/Web3":     ["blockchain", "web3", "solidity", "smart contract", "crypto"],
    "Game Dev":            ["unity dev", "unreal", "game developer", "game engineer"],
}


def detect_category(position: str) -> str:
    p = " " + position.lower() + " "
    for cat, kws in CATEGORIES.items():
        if any(kw in p for kw in kws):
            return cat
    return "Other"


def normalize_country(raw: str) -> str:
    """Normalize country/location — uses exact-match first to avoid substring bugs."""
    if not raw:
        return "Unknown"
    s = raw.strip()
    low = s.lower()

    # 2-letter codes: exact match only
    exact_codes = {
        "kg": "Kyrgyzstan", "ru": "Russia", "us": "USA", "uk": "UK",
        "de": "Germany", "pl": "Poland", "kz": "Kazakhstan", "ua": "Ukraine",
        "fr": "France", "nl": "Netherlands", "ca": "Canada", "au": "Australia",
    }
    if low in exact_codes:
        return exact_codes[low]

    # Ordered substring checks (longer/more-specific strings first)
    rules = [
        (["kyrgyzstan", "кыргызстан", "bishkek", "бишкек", "ош"], "Kyrgyzstan"),
        (["russia", "россия", "москва", "moscow", "санкт", "novosib", "ekaterinburg"], "Russia"),
        (["united states", "us only", "us-only", "u.s."], "USA"),
        (["united kingdom", "britain", "england"], "UK"),
        (["germany", "deutschland", "berlin", "munich"], "Germany"),
        (["poland", "polska", "warsaw"], "Poland"),
        (["kazakhstan", "казахстан", "алматы", "almaty", "астана"], "Kazakhstan"),
        (["ukraine", "украина", "киев", "kyiv"], "Ukraine"),
        (["canada", "toronto", "vancouver"], "Canada"),
        (["australia", "sydney", "melbourne"], "Australia"),
        (["france", "paris"], "France"),
        (["netherlands", "amsterdam"], "Netherlands"),
        (["worldwide", "anywhere", "global", "all countries", "any country", "international"], "Worldwide"),
        (["remote", "distributed", "fully remote", "work from home", "wfh"], "Remote/Worldwide"),
        (["europe", "eu only", "eu-only", "emea"], "Europe"),
        (["latin america", "latam"], "Latin America"),
        (["north america"], "North America"),
        (["usa", "america"], "USA"),
    ]
    for keywords, label in rules:
        if any(kw in low for kw in keywords):
            return label

    if len(s) > 40:
        return "Remote/Worldwide"
    return s.title()


def make_job(source, url, position, company, salary_text="", location="",
             country="", job_type="", tags=None, posted_at="") -> dict:
    sal = parse_salary_text(salary_text)
    return {
        "source": source,
        "url": url,
        "position": position,
        "company": company or "—",
        "salary_raw": salary_text,
        "salary_from": sal["salary_from"],
        "salary_to": sal["salary_to"],
        "currency": sal["currency"],
        "salary_period": sal["salary_period"],
        "salary_usd_month": sal["salary_usd_month"],
        "location_raw": location,
        "country": normalize_country(country or location),
        "job_type": job_type or "remote",
        "level": detect_level(position),
        "category": detect_category(position),
        "tags": tags or [],
        "posted_at": posted_at,
        "scraped_at": SCRAPED_AT,
    }

# ── HTTP helpers ──────────────────────────────────────────────────────────────

def fetch(url: str, timeout: int = 20, retries: int = 2):
    for attempt in range(retries + 1):
        try:
            r = SESSION.get(url, timeout=timeout)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except requests.RequestException as e:
            if attempt < retries:
                time.sleep(2)
            else:
                print(f"  ⚠️  {url} → {e}", file=sys.stderr)
    return None


def fetch_json(url: str, params: dict = None):
    try:
        r = SESSION.get(url, params=params, timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"  ⚠️  JSON {url} → {e}", file=sys.stderr)
        return None

# ══════════════════════════════════════════════════════════════════════════════
# PARSERS
# ══════════════════════════════════════════════════════════════════════════════

def scrape_devkg() -> list:
    """devkg.com/ru/jobs — Kyrgyzstan IT jobs."""
    print("🇰🇬 [DevKG] Starting…")
    BASE = "https://devkg.com"
    jobs = []
    url = BASE + "/ru/jobs"
    page = 1

    while url:
        print(f"  → page {page}: {url}")
        soup = fetch(url)
        if not soup:
            break

        for article in soup.find_all("article", class_="item"):
            a_tag = article.find("a", class_="link")
            if not a_tag:
                continue
            href = a_tag.get("href", "")

            def field(name):
                tag = article.find("div", class_=f"jobs-item-field {name}")
                if not tag:
                    return ""
                label = tag.find("span", class_="label")
                if label:
                    label.decompose()
                return tag.get_text(strip=True)

            position = field("position")
            if not position:
                continue

            job_type_raw = field("type")
            work_type = "remote" if "удал" in job_type_raw.lower() else "office"
            city_m = re.search(r"/\s*(.+)$", job_type_raw)
            city = city_m.group(1).strip() if city_m else ("remote" if work_type == "remote" else "Bishkek")

            jobs.append(make_job(
                source="devkg.com",
                url=BASE + href,
                position=position,
                company=field("company"),
                salary_text=field("price"),
                location=city,
                country="KG",
                job_type=work_type,
            ))

        next_a = soup.find("a", class_="nav", string=re.compile("Следующая", re.I))
        if not next_a:
            next_a = soup.find("a", href=re.compile(r"\?page=\d+"))
        url = BASE + next_a["href"] if next_a else None
        page += 1
        if url:
            time.sleep(DELAY)

    print(f"  ✅ DevKG: {len(jobs)} jobs")
    return jobs


def scrape_hh_kg() -> list:
    """HH Kyrgyzstan — public API."""
    print("🇰🇬 [HH.KG] Starting via API…")
    jobs = []
    api = "https://api.hh.ru/vacancies"

    for page in range(20):
        data = fetch_json(api, params={"area": 13, "per_page": 100, "page": page})
        if not data or not data.get("items"):
            break
        for item in data["items"]:
            sal = item.get("salary") or {}
            sal_f = sal.get("from")
            sal_t = sal.get("to")
            curr = sal.get("currency", "KGS")
            parts = []
            if sal_f: parts.append(f"от {sal_f}")
            if sal_t: parts.append(f"до {sal_t}")
            sal_text = " ".join(parts) + f" {curr}" if parts else ""

            schedule = item.get("schedule", {}).get("id", "")
            jtype = "remote" if schedule == "remote" else "office"

            jobs.append(make_job(
                source="hh.kg",
                url=item.get("alternate_url", ""),
                position=item.get("name", ""),
                company=item.get("employer", {}).get("name", ""),
                salary_text=sal_text,
                location=item.get("area", {}).get("name", "Bishkek"),
                country="KG",
                job_type=jtype,
                posted_at=item.get("published_at", ""),
            ))

        if page + 1 >= data.get("pages", 0):
            break
        time.sleep(DELAY)

    print(f"  ✅ HH.KG: {len(jobs)} jobs")
    return jobs


def scrape_hh_ru() -> list:
    """HH Russia — public API, IT + Finance queries."""
    print("🇷🇺 [HH.RU] Starting via API…")
    jobs = []
    api = "https://api.hh.ru/vacancies"
    queries = ["разработчик", "devops", "аналитик", "финансовый аналитик",
               "project manager", "data engineer", "frontend", "backend"]

    seen_urls = set()
    for q in queries:
        for page in range(5):
            data = fetch_json(api, params={"text": q, "area": 113, "per_page": 100, "page": page})
            if not data or not data.get("items"):
                break
            for item in data["items"]:
                url = item.get("alternate_url", "")
                if url in seen_urls:
                    continue
                seen_urls.add(url)

                sal = item.get("salary") or {}
                sal_f = sal.get("from")
                sal_t = sal.get("to")
                curr = sal.get("currency", "RUB")
                parts = []
                if sal_f: parts.append(f"от {sal_f}")
                if sal_t: parts.append(f"до {sal_t}")
                sal_text = " ".join(parts) + f" {curr}" if parts else ""

                schedule = item.get("schedule", {}).get("id", "")
                jtype = "remote" if schedule == "remote" else "office"

                jobs.append(make_job(
                    source="hh.ru",
                    url=url,
                    position=item.get("name", ""),
                    company=item.get("employer", {}).get("name", ""),
                    salary_text=sal_text,
                    location=item.get("area", {}).get("name", "Russia"),
                    country="Russia",
                    job_type=jtype,
                    posted_at=item.get("published_at", ""),
                ))

            if page + 1 >= data.get("pages", 0):
                break
            time.sleep(DELAY)

    print(f"  ✅ HH.RU: {len(jobs)} jobs")
    return jobs


def scrape_remotive() -> list:
    """remotive.com — free public API."""
    print("🌐 [Remotive] Starting via API…")
    jobs = []
    data = fetch_json("https://remotive.com/api/remote-jobs", params={"limit": 500})
    if not data:
        print("  ⚠️  Remotive API unavailable")
        return jobs

    for item in data.get("jobs", []):
        sal_text = item.get("salary", "") or ""
        jobs.append(make_job(
            source="remotive.com",
            url=item.get("url", ""),
            position=item.get("title", ""),
            company=item.get("company_name", ""),
            salary_text=sal_text,
            location=item.get("candidate_required_location", "Worldwide"),
            country="Worldwide",
            job_type="remote",
            tags=item.get("tags", []),
            posted_at=item.get("publication_date", ""),
        ))

    print(f"  ✅ Remotive: {len(jobs)} jobs")
    return jobs


def scrape_weworkremotely() -> list:
    """weworkremotely.com — HTML scrape."""
    print("🌐 [WeWorkRemotely] Starting…")
    jobs = []
    BASE = "https://weworkremotely.com"
    cats = [
        "/categories/remote-full-stack-programming-jobs",
        "/categories/remote-back-end-programming-jobs",
        "/categories/remote-front-end-programming-jobs",
        "/categories/remote-devops-sysadmin-jobs",
        "/categories/remote-management-and-finance-jobs",
        "/categories/remote-product-jobs",
    ]

    for cat_path in cats:
        soup = fetch(BASE + cat_path)
        if not soup:
            continue

        for li in soup.select("li"):
            title_el = li.select_one(".title, span.title")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            if not title or len(title) < 3:
                continue

            company_el = li.select_one(".company, span.company")
            region_el = li.select_one(".region, span.region")
            link = li.select_one("a")

            href = link["href"] if link and link.get("href") else ""
            full_url = BASE + href if href.startswith("/") else href

            # Salary often in region text like "$100k-$150k"
            region_text = region_el.get_text(strip=True) if region_el else "Worldwide"
            sal_text = ""
            if "$" in region_text or "k" in region_text.lower():
                parts = region_text.split("·")
                for p in parts:
                    if "$" in p or "K" in p:
                        sal_text = p.strip()
                        break

            jobs.append(make_job(
                source="weworkremotely.com",
                url=full_url,
                position=title,
                company=company_el.get_text(strip=True) if company_el else "",
                salary_text=sal_text,
                location=region_text,
                country="Worldwide",
                job_type="remote",
            ))
        time.sleep(DELAY)

    seen = set()
    unique = []
    for j in jobs:
        if j["url"] not in seen and j["url"]:
            seen.add(j["url"])
            unique.append(j)

    print(f"  ✅ WeWorkRemotely: {len(unique)} jobs")
    return unique


def scrape_wellfound() -> list:
    """wellfound.com — JSON-LD + HTML card scrape."""
    print("🌐 [Wellfound] Starting…")
    jobs = []
    soup = fetch("https://wellfound.com/jobs")
    if not soup:
        return jobs

    # Try JSON-LD first
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            items = data if isinstance(data, list) else [data]
            for item in items:
                if item.get("@type") != "JobPosting":
                    continue
                sal_obj = item.get("baseSalary", {})
                sal_val = sal_obj.get("value", {})
                sal_min = sal_val.get("minValue")
                sal_max = sal_val.get("maxValue")
                sal_unit = sal_val.get("unitText", "YEAR")
                currency = sal_obj.get("currency", "USD")
                sal_text = f"{sal_min or ''}-{sal_max or ''} {currency} per {sal_unit}".strip("- ")

                loc = item.get("jobLocation", {})
                if isinstance(loc, list):
                    loc = loc[0] if loc else {}
                loc_country = loc.get("address", {}).get("addressCountry", "Worldwide")

                jobs.append(make_job(
                    source="wellfound.com",
                    url=item.get("url", ""),
                    position=item.get("title", ""),
                    company=item.get("hiringOrganization", {}).get("name", ""),
                    salary_text=sal_text,
                    location=loc_country,
                    country="Worldwide",
                    job_type="remote" if "remote" in str(item.get("jobLocationType", "")).lower() else "office",
                    posted_at=item.get("datePosted", ""),
                ))
        except Exception:
            pass

    # HTML cards fallback
    if not jobs:
        for card in soup.select("[data-test*='JobCard'], .job-card, .job-listing-item"):
            title = card.select_one("[data-test*='Title'], h2, .title")
            company = card.select_one("[data-test*='Company'], .company-name")
            salary = card.select_one("[data-test*='Salary'], .salary, .compensation")
            location = card.select_one("[data-test*='Location'], .location")
            link = card.select_one("a")
            if not title:
                continue
            href = link["href"] if link else ""
            full_url = "https://wellfound.com" + href if href.startswith("/") else href
            jobs.append(make_job(
                source="wellfound.com",
                url=full_url,
                position=title.get_text(strip=True),
                company=company.get_text(strip=True) if company else "",
                salary_text=salary.get_text(strip=True) if salary else "",
                location=location.get_text(strip=True) if location else "Worldwide",
                country="Worldwide",
                job_type="remote",
            ))

    print(f"  ✅ Wellfound: {len(jobs)} jobs")
    return jobs


def scrape_workingnomads() -> list:
    """workingnomads.com — public JSON API."""
    print("🌐 [WorkingNomads] Starting…")
    jobs = []
    data = fetch_json("https://www.workingnomads.com/api/exposed_jobs/?limit=500")
    if data:
        items = data if isinstance(data, list) else data.get("results", [])
        for item in items:
            jobs.append(make_job(
                source="workingnomads.com",
                url=item.get("url", ""),
                position=item.get("title", ""),
                company=item.get("company", ""),
                salary_text="",
                location=item.get("location", "Worldwide"),
                country="Worldwide",
                job_type="remote",
                tags=item.get("tags", []),
                posted_at=item.get("pub_date", ""),
            ))
    else:
        # HTML fallback
        soup = fetch("https://www.workingnomads.com/jobs")
        if soup:
            for item in soup.select(".job-wrap, .job, li[data-job-id]"):
                title = item.select_one("h2, .job-title, a.title")
                company = item.select_one(".company, .employer")
                link = item.select_one("a")
                if not title:
                    continue
                jobs.append(make_job(
                    source="workingnomads.com",
                    url=link["href"] if link else "",
                    position=title.get_text(strip=True),
                    company=company.get_text(strip=True) if company else "",
                    location="Worldwide",
                    country="Worldwide",
                    job_type="remote",
                ))

    print(f"  ✅ WorkingNomads: {len(jobs)} jobs")
    return jobs


def scrape_nodesk() -> list:
    """nodesk.co/remote-jobs — HTML scrape."""
    print("🌐 [Nodesk] Starting…")
    jobs = []
    BASE = "https://nodesk.co"
    soup = fetch(BASE + "/remote-jobs/")
    if not soup:
        return jobs

    for li in soup.select("li"):
        # Look for job listings which have h2 with a link
        h2 = li.find("h2")
        if not h2 or not h2.find("a"):
            continue

        link = h2.find("a")
        title = link.get_text(strip=True)
        if not title or len(title) < 4:
            continue

        h3 = li.find("h3")
        company = h3.get_text(strip=True) if h3 else ""

        sal_text = ""
        loc_text = "Worldwide"
        for h4 in li.find_all("h4"):
            t = h4.get_text(strip=True)
            if "$" in t or "€" in t or "K" in t:
                sal_text = t
        for h5 in li.find_all("h5"):
            loc_text = h5.get_text(strip=True)
            break

        href = link.get("href", "")
        full_url = BASE + href if href.startswith("/") else href

        jobs.append(make_job(
            source="nodesk.co",
            url=full_url,
            position=title,
            company=company,
            salary_text=sal_text,
            location=loc_text,
            country="Worldwide",
            job_type="remote",
        ))

    print(f"  ✅ Nodesk: {len(jobs)} jobs")
    return jobs


def scrape_remote_co() -> list:
    """remote.co — HTML scrape across categories."""
    print("🌐 [Remote.co] Starting…")
    jobs = []
    BASE = "https://remote.co"
    cats = [
        "/remote-jobs/popular/developer/",
        "/remote-jobs/popular/finance/",
        "/remote-jobs/popular/product-management/",
        "/remote-jobs/popular/devops-sysadmin/",
        "/remote-jobs/popular/data-science/",
    ]

    for cat in cats:
        soup = fetch(BASE + cat)
        if not soup:
            continue

        for card in soup.select(".job_listings .job_listing, .jobs_list li, .job-card"):
            title_el = card.select_one("h3 a, .position a, a.job_link")
            if not title_el:
                continue
            company_el = card.select_one(".company, .employer")
            loc_el = card.select_one(".location")
            href = title_el.get("href", "")
            full_url = BASE + href if href.startswith("/") else href

            jobs.append(make_job(
                source="remote.co",
                url=full_url,
                position=title_el.get_text(strip=True),
                company=company_el.get_text(strip=True) if company_el else "",
                location=loc_el.get_text(strip=True) if loc_el else "Worldwide",
                country="Worldwide",
                job_type="remote",
            ))
        time.sleep(DELAY)

    seen = set()
    unique = []
    for j in jobs:
        if j["url"] not in seen and j["url"]:
            seen.add(j["url"])
            unique.append(j)

    print(f"  ✅ Remote.co: {len(unique)} jobs")
    return unique


def load_existing_jobs() -> list:
    """Load existing jobs.json and migrate to unified schema."""
    path = Path(__file__).parent / "jobs.json"
    if not path.exists():
        return []
    print("📂 Loading existing jobs.json (DevKG data)…")
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)

    jobs = []
    for item in raw:
        sf = item.get("salary_from")
        st = item.get("salary_to")
        curr = item.get("currency", "KGS")
        parts = []
        if sf: parts.append(str(sf))
        if st: parts.append(str(st))
        sal_text = " - ".join(parts) + f" {curr}" if parts else ""

        city = item.get("city", "Bishkek") or "Bishkek"
        jobs.append(make_job(
            source="devkg.com",
            url=item.get("url", ""),
            position=item.get("position", ""),
            company=item.get("company", ""),
            salary_text=sal_text,
            location=city,
            country="KG",
            job_type=item.get("type", "office"),
        ))
    print(f"  ✅ Existing: {len(jobs)} jobs")
    return jobs

# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

SOURCES = {
    "devkg":    scrape_devkg,
    "hh_kg":    scrape_hh_kg,
    "hh_ru":    scrape_hh_ru,
    "remotive": scrape_remotive,
    "wwr":      scrape_weworkremotely,
    "wellfound":scrape_wellfound,
    "nomads":   scrape_workingnomads,
    "nodesk":   scrape_nodesk,
    "remote":   scrape_remote_co,
}


def main():
    parser = argparse.ArgumentParser(description="Multi-source job scraper")
    parser.add_argument("--source", default="all",
        help="Comma-separated sources or 'all'. Options: " + ", ".join(SOURCES.keys()))
    parser.add_argument("--skip-existing", action="store_true",
        help="Don't load existing jobs.json")
    args = parser.parse_args()

    all_jobs = []

    if not args.skip_existing:
        all_jobs.extend(load_existing_jobs())

    selected = list(SOURCES.keys()) if args.source.lower() == "all" else \
               [s.strip() for s in args.source.split(",")]

    for src_name in selected:
        fn = SOURCES.get(src_name)
        if not fn:
            print(f"  ⚠️  Unknown source: {src_name}. Valid: {list(SOURCES.keys())}")
            continue
        try:
            result = fn()
            all_jobs.extend(result)
        except Exception as e:
            print(f"  ❌ Error in {src_name}: {e}", file=sys.stderr)

    # Deduplicate by URL
    seen = set()
    unique = []
    for job in all_jobs:
        url = job.get("url", "")
        if url and url in seen:
            continue
        if url:
            seen.add(url)
        unique.append(job)

    print(f"\n✅ Total unique jobs collected: {len(unique)}")
    OUTPUT.write_text(json.dumps(unique, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"💾 Saved → {OUTPUT}")
    return unique


if __name__ == "__main__":
    main()
