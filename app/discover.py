from __future__ import annotations

import concurrent.futures
import ssl
import urllib.parse
import urllib.request
from typing import Any

from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _fetch(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"},
    )
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read(700_000).decode("utf-8", errors="ignore")


def _search_linkedin(keyword: str, location: str, limit: int = 15) -> list[dict[str, Any]]:
    loc_query = location.strip() or "Turkey"
    if "turkey" not in loc_query.lower() and "türkiye" not in loc_query.lower():
        loc_query = f"{loc_query}, Turkey"
    url = (
        "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
        f"?keywords={urllib.parse.quote(keyword)}&location={urllib.parse.quote(loc_query)}&start=0"
    )
    try:
        html = _fetch(url)
    except Exception:
        return []

    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, Any]] = []
    for li in soup.select("li")[:limit]:
        title_el = li.select_one(".base-search-card__title")
        comp_el = li.select_one(".base-search-card__subtitle")
        loc_el = li.select_one(".job-search-card__location")
        link_el = li.select_one("a.base-card__full-link")
        time_el = li.select_one("time")
        title = title_el.get_text(strip=True) if title_el else ""
        company = comp_el.get_text(strip=True) if comp_el else ""
        href = link_el["href"].split("?")[0] if link_el and link_el.has_attr("href") else ""
        if not title or not company or not href:
            continue
        results.append(
            {
                "platform": "LinkedIn",
                "company": company,
                "position": title,
                "location": loc_el.get_text(strip=True) if loc_el else location,
                "posted_at": (time_el.get("datetime") or time_el.get_text(strip=True)) if time_el else "",
                "url": href,
                "linkedin_url": href,
                "career_url": href,
            }
        )
    return results


def _search_techcareer(keyword: str, location: str, limit: int = 15) -> list[dict[str, Any]]:
    url = f"https://www.techcareer.net/jobs?search={urllib.parse.quote(keyword)}"
    try:
        html = _fetch(url)
    except Exception:
        return []

    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    loc_low = location.strip().lower()

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/jobs/detail/" not in href:
            continue
        full = urllib.parse.urljoin("https://www.techcareer.net", href)
        if full in seen_urls:
            continue
        seen_urls.add(full)
        parts = [p.strip() for p in a.get_text("\n", strip=True).splitlines() if p.strip()]
        if len(parts) < 2:
            continue
        position = parts[0]
        company = parts[1]
        loc = parts[2] if len(parts) > 2 else ""
        if loc_low and loc and loc_low not in loc.lower() and "uzaktan" not in loc.lower() and "remote" not in loc.lower():
            # Keep if city matches or remote; otherwise still allow if user didn't filter strictly
            pass
        results.append(
            {
                "platform": "Techcareer",
                "company": company,
                "position": position,
                "location": loc,
                "posted_at": "",
                "url": full,
                "linkedin_url": "",
                "career_url": full,
            }
        )
        if len(results) >= limit:
            break
    return results


def build_quick_links(keyword: str, location: str) -> list[dict[str, str]]:
    kw = keyword.strip() or "yazılım stajyer"
    loc = location.strip() or "İstanbul"
    q_kw = urllib.parse.quote(kw)
    q_loc = urllib.parse.quote(loc)
    slug_kw = urllib.parse.quote(kw.lower().replace(" ", "+"))
    return [
        {
            "platform": "Kariyer.net",
            "url": f"https://www.kariyer.net/is-ilanlari?kw={q_kw}",
            "note": "Kariyer.net canlı arama",
        },
        {
            "platform": "Youthall",
            "url": f"https://www.youthall.com/tr/jobs/?q={q_kw}",
            "note": "Staj & Genç Yetenek ilanları",
        },
        {
            "platform": "LinkedIn Jobs",
            "url": f"https://www.linkedin.com/jobs/search/?keywords={q_kw}&location={q_loc}",
            "note": "LinkedIn filtreli arama",
        },
        {
            "platform": "Techcareer",
            "url": f"https://www.techcareer.net/jobs?search={q_kw}",
            "note": "Teknoloji ilanları",
        },
        {
            "platform": "Indeed TR",
            "url": f"https://tr.indeed.com/jobs?q={slug_kw}&l={q_loc}",
            "note": "Indeed Türkiye ilanları",
        },
        {
            "platform": "Coderspace",
            "url": "https://coderspace.io/is-ilanlari/",
            "note": "Yazılımcı & staj ilanları",
        },
    ]


def discover_jobs(
    keyword: str = "yazılım stajyer",
    location: str = "İstanbul",
    existing_names: set[str] | None = None,
) -> dict[str, Any]:
    kw = (keyword or "yazılım stajyer").strip()
    loc = (location or "İstanbul").strip()
    existing = {n.strip().lower() for n in (existing_names or set()) if n}

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_li = pool.submit(_search_linkedin, kw, loc)
        f_tc = pool.submit(_search_techcareer, kw, loc)
        items = f_li.result() + f_tc.result()

    # Deduplicate by (company, position)
    deduped: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    for it in items:
        key = (it["company"].lower(), it["position"].lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        it["already_in_db"] = it["company"].strip().lower() in existing
        deduped.append(it)

    return {
        "keyword": kw,
        "location": loc,
        "count": len(deduped),
        "items": deduped,
        "quick_links": build_quick_links(kw, loc),
    }
