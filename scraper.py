"""
DevKG Jobs — полный парсер всех страниц
Запуск: python scraper.py
Результат: jobs.json  (рядом с этим файлом)
"""

import json
import re
import time
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_URL   = "https://devkg.com"
START_PATH = "/ru/jobs"
OUTPUT     = Path(__file__).parent / "jobs.json"
DELAY      = 1.2   # секунд между запросами

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# ── helpers ──────────────────────────────────────────────────────────────────

def fetch(url: str) -> BeautifulSoup | None:
    try:
        r = SESSION.get(url, timeout=20)
        r.raise_for_status()
        return BeautifulSoup(r.text, "html.parser")
    except requests.RequestException as e:
        print(f"  ⚠️  {url} → {e}", file=sys.stderr)
        return None


def parse_salary(text: str) -> dict:
    """
    Примеры входа:
      '3000 - 7000 USD в месяц'
      'От 80000 KGS в месяц'
      '100000 - 100000 KGS в месяц'
    """
    text = text.strip()
    currency = "USD" if "USD" in text.upper() else "KGS"
    nums = [int(n.replace(" ", "")) for n in re.findall(r"[\d\s]+", text) if n.strip()]
    salary_from = nums[0] if nums else None
    salary_to   = nums[1] if len(nums) > 1 else None
    # если to == from — оставляем одно значение
    if salary_to == salary_from:
        salary_to = None
    return {"salary_from": salary_from, "salary_to": salary_to, "currency": currency}


def parse_card(article) -> dict | None:
    """Парсит одну карточку вакансии со списка."""
    a_tag = article.find("a", class_="link")
    if not a_tag:
        return None
    href = a_tag.get("href", "")

    def field(name):
        tag = article.find("div", class_=f"jobs-item-field {name}")
        if not tag:
            return ""
        # убираем label
        label = tag.find("span", class_="label")
        if label:
            label.decompose()
        return tag.get_text(strip=True)

    position = field("position")
    company  = field("company")
    price    = field("price")
    job_type = field("type")

    if not position:
        return None

    sal = parse_salary(price)
    work_type = "remote" if "удал" in job_type.lower() else "office"
    city_match = re.search(r"/\s*(.+)$", job_type)
    city = city_match.group(1).strip() if city_match else ("remote" if work_type == "remote" else "Бишкек")

    return {
        "url":          BASE_URL + href,
        "company":      company,
        "position":     position,
        "salary_from":  sal["salary_from"],
        "salary_to":    sal["salary_to"],
        "currency":     sal["currency"],
        "type":         work_type,
        "city":         city,
    }


def scrape_list_page(soup: BeautifulSoup) -> tuple[list[dict], str | None]:
    """Возвращает (список вакансий со страницы, URL следующей страницы или None)."""
    jobs = []
    for article in soup.find_all("article", class_="item"):
        job = parse_card(article)
        if job:
            jobs.append(job)

    # Ссылка на следующую страницу
    next_a = soup.find("a", class_="nav", string=re.compile("Следующая", re.I))
    if not next_a:
        # fallback — ищем любую ссылку с ?page=
        next_a = soup.find("a", href=re.compile(r"\?page=\d+"))
    next_url = BASE_URL + next_a["href"] if next_a else None
    return jobs, next_url


# ── detail page (опционально, можно отключить) ───────────────────────────────

def enrich_with_detail(jobs: list[dict]) -> list[dict]:
    """
    Заходит на страницу каждой вакансии и добавляет поле description.
    Медленно — включите если нужен полный текст.
    """
    total = len(jobs)
    for i, job in enumerate(jobs, 1):
        print(f"  detail {i}/{total} …", end="\r")
        soup = fetch(job["url"])
        if not soup:
            continue
        spec = soup.find("div", class_="spec")
        job["description"] = spec.get_text(" ", strip=True) if spec else ""
        time.sleep(DELAY)
    print()
    return jobs


# ── main ─────────────────────────────────────────────────────────────────────

def main(fetch_details: bool = False):
    all_jobs: list[dict] = []
    current_url = BASE_URL + START_PATH
    page = 1

    print("🔍 Парсинг devkg.com/ru/jobs …")
    while current_url:
        print(f"  → страница {page}: {current_url}")
        soup = fetch(current_url)
        if soup is None:
            break
        jobs, next_url = scrape_list_page(soup)

        # Останавливаемся, если хотя бы одна вакансия без оклада —
        # это граница актуальных/архивных вакансий.
        empty_salary = [j for j in jobs if j["salary_from"] is None]
        if empty_salary:
            # Добавляем только те, у которых оклад есть
            valid = [j for j in jobs if j["salary_from"] is not None]
            all_jobs.extend(valid)
            print(f"     найдено {len(jobs)} вакансий, "
                  f"{len(empty_salary)} без оклада → стоп (добавлено {len(valid)})")
            break

        print(f"     найдено {len(jobs)} вакансий")
        all_jobs.extend(jobs)

        current_url = next_url
        page += 1
        if next_url:
            time.sleep(DELAY)

    print(f"\n✅ Всего вакансий: {len(all_jobs)}")

    if fetch_details and all_jobs:
        print("📄 Загружаем детали вакансий …")
        all_jobs = enrich_with_detail(all_jobs)

    OUTPUT.write_text(
        json.dumps(all_jobs, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"💾 Сохранено в {OUTPUT}")
    return all_jobs


if __name__ == "__main__":
    fetch_details = "--details" in sys.argv
    main(fetch_details=fetch_details)