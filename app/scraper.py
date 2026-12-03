from __future__ import annotations

import concurrent.futures
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,12}")
PHONE_RE = re.compile(
    r"(?:\+90|0090|0)?[\s.\-]?(?:\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{2}[\s.\-]?\d{2})"
)

JUNK_EMAIL_SUBSTRINGS = (
    "example.com", "example.org", "sentry.io", "wixpress.com", "schema.org",
    "w3.org", "noreply", "no-reply", "donotreply", "yoursite.com", "domain.com",
    "email.com", "test@", "user@", "name@", "placeholder", "cloudflare",
    ".kep.tr", "hs01.kep", "hs02.kep", "hs03.kep",
)
JUNK_EMAIL_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff")

INTERNAL_PAGE_HINTS = (
    "iletisim", "iletişim", "contact", "kariyer", "career", "careers",
    "jobs", "is-ilanlari", "hakkimizda", "hakkımızda", "about", "ik", "hr",
)
CAREER_DOMAINS = (
    "kariyer.net", "youthall.com", "hiroo.co", "lever.co", "greenhouse.io",
    "workable.com", "bamboohr.com", "smartrecruiters.com", "ashbyhq.com",
    "jobs.", "careers.", "kariyer.",
)


def normalize_url(raw: str) -> str:
    url = raw.strip()
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url


class _Redirect308Handler(urllib.request.HTTPRedirectHandler):
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302


def _fetch_html(url: str, timeout: int = 8) -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"})
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    opener = urllib.request.build_opener(_Redirect308Handler(), urllib.request.HTTPSHandler(context=ctx))
    with opener.open(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" not in ctype and "application/xhtml" not in ctype and ctype:
            return final_url, ""
        raw = resp.read(700_000)
        return final_url, raw.decode("utf-8", errors="ignore")


def _clean_emails(candidates: set[str]) -> list[str]:
    valid: list[str] = []
    seen: set[str] = set()
    for em in candidates:
        em = em.strip(".,;:()<>\"' ").lower()
        if len(em) > 90 or "@" not in em:
            continue
        if any(em.endswith(ext) for ext in JUNK_EMAIL_EXTS):
            continue
        if any(bad in em for bad in JUNK_EMAIL_SUBSTRINGS):
            continue
        if em not in seen:
            seen.add(em)
            valid.append(em)

    def priority(addr: str) -> int:
        local = addr.split("@", 1)[0]
        if any(k in local for k in ("ik", "hr", "kariyer", "career", "staj", "intern", "talent", "jobs", "basvuru")):
            return 0
        if any(k in local for k in ("info", "bilgi", "iletisim", "contact", "hello", "merhaba")):
            return 1
        return 2

    valid.sort(key=priority)
    return valid


def _clean_phones(text: str, tel_hrefs: list[str]) -> list[str]:
    candidates = list(tel_hrefs) + PHONE_RE.findall(text)
    cleaned: list[str] = []
    seen_digits: set[str] = set()
    for raw in candidates:
        digits = re.sub(r"\D", "", raw)
        if digits.startswith("90") and len(digits) == 12:
            digits = "0" + digits[2:]
        elif digits.startswith("0090") and len(digits) == 14:
            digits = "0" + digits[4:]
        elif len(digits) == 10 and digits[0] in ("2", "3", "4", "5", "8"):
            digits = "0" + digits
        if len(digits) != 11 or not digits.startswith("0"):
            continue
        if digits[1] not in ("2", "3", "4", "5", "8"):
            continue
        # Reject repeated dummy numbers like 00000000000 or 05555555555
        if len(set(digits[2:])) <= 2:
            continue
        if digits not in seen_digits:
            seen_digits.add(digits)
            formatted = f"{digits[:4]} {digits[4:7]} {digits[7:9]} {digits[9:]}"
            cleaned.append(formatted)
    return cleaned[:5]


def _extract_from_soup(
    soup: BeautifulSoup,
    page_url: str,
    base_host: str,
    emails: set[str],
    tel_hrefs: list[str],
    socials: dict[str, str],
    career_links: list[str],
    internal_candidates: list[str],
) -> None:
    text = soup.get_text(" ", strip=True)
    for m in EMAIL_RE.findall(text):
        emails.add(m)

    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        low = href.lower()
        if low.startswith("mailto:"):
            addr = href[7:].split("?", 1)[0].strip()
            if addr:
                emails.add(addr)
            continue
        if low.startswith("tel:"):
            tel_hrefs.append(href[4:].strip())
            continue

        full = urllib.parse.urljoin(page_url, href)
        full_low = full.lower()
        parsed = urllib.parse.urlparse(full)
        host = (parsed.netloc or "").lower()
        link_text = (a.get_text(" ", strip=True) or "").lower()

        # Social links (LinkedIn prioritized)
        if "linkedin.com" in host:
            if "linkedin" not in socials or "/company/" in full_low:
                socials["linkedin"] = full.split("?", 1)[0]
            if "/jobs" in full_low and full not in career_links:
                career_links.append(full)
        elif "github.com" in host and "github" not in socials:
            socials["github"] = full.split("?", 1)[0]
        elif "instagram.com" in host and "instagram" not in socials:
            socials["instagram"] = full.split("?", 1)[0]
        elif ("twitter.com" in host or "x.com" in host) and "x" not in socials:
            socials["x"] = full.split("?", 1)[0]
        elif "youtube.com" in host and "youtube" not in socials:
            socials["youtube"] = full.split("?", 1)[0]
        elif "facebook.com" in host and "facebook" not in socials:
            socials["facebook"] = full.split("?", 1)[0]

        # Career / Job links
        if any(cd in full_low for cd in CAREER_DOMAINS) or any(
            k in full_low or k in link_text for k in ("kariyer", "career", "jobs", "iş ilan", "staj", "open positions")
        ):
            if full not in career_links and not full_low.startswith("mailto:"):
                career_links.append(full)

        # Internal pages worth following
        if base_host and (host == base_host or host.endswith("." + base_host)):
            if any(h in full_low or h in link_text for h in INTERNAL_PAGE_HINTS):
                clean_internal = full.split("#", 1)[0]
                if clean_internal not in internal_candidates and clean_internal != page_url:
                    internal_candidates.append(clean_internal)


GENERIC_TITLE_PARTS = {
    "ana sayfa", "anasayfa", "home", "homepage", "welcome", "hoş geldiniz",
    "iletişim", "iletisim", "contact", "kariyer", "careers", "jobs", "hakkımızda", "about",
}


def _guess_name(soup: BeautifulSoup, final_url: str) -> str:
    og = soup.find("meta", property="og:site_name")
    if og and og.get("content"):
        return og["content"].strip()[:100]
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
        for sep in (" | ", " - ", " – ", " — ", " :: "):
            if sep in title:
                parts = [p.strip() for p in title.split(sep) if p.strip()]
                filtered = [p for p in parts if p.lower() not in GENERIC_TITLE_PARTS]
                candidates = filtered or parts
                if candidates:
                    return candidates[0][:100]
        return title[:100]
    host = urllib.parse.urlparse(final_url).netloc.lower()
    host = re.sub(r"^www\.", "", host)
    return host.split(".")[0].capitalize() if host else final_url


def _guess_sector(soup: BeautifulSoup) -> str:
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            desc = re.sub(r"\s+", " ", tag["content"]).strip()
            if len(desc) >= 12:
                return desc[:240]
    return ""


def scrape_site(raw_url: str) -> dict[str, Any]:
    url = normalize_url(raw_url)
    if not url:
        return {"url": raw_url, "ok": False, "error": "Boş URL"}

    result: dict[str, Any] = {
        "url": url,
        "ok": False,
        "name": "",
        "sector": "",
        "emails": [],
        "phones": [],
        "linkedin_url": "",
        "career_url": "",
        "social_links": {},
        "pages_scanned": 0,
        "error": "",
    }

    try:
        final_url, html = _fetch_html(url)
    except Exception as exc:
        result["error"] = f"Siteye erişilemedi: {exc}"
        host = urllib.parse.urlparse(url).netloc.replace("www.", "")
        result["name"] = host.split(".")[0].capitalize() if host else url
        if "linkedin.com" in url.lower():
            result["linkedin_url"] = url
            result["social_links"] = {"linkedin": url}
        return result

    if not html:
        result["error"] = "HTML içeriği bulunamadı"
        return result

    base_host = urllib.parse.urlparse(final_url).netloc.lower()
    soup = BeautifulSoup(html, "html.parser")
    result["name"] = _guess_name(soup, final_url)
    result["sector"] = _guess_sector(soup)
    result["pages_scanned"] = 1

    emails: set[str] = set()
    tel_hrefs: list[str] = []
    socials: dict[str, str] = {}
    career_links: list[str] = []
    internal_candidates: list[str] = []
    all_text_parts = [soup.get_text(" ", strip=True)]

    if "linkedin.com" in base_host:
        socials["linkedin"] = final_url

    _extract_from_soup(
        soup, final_url, base_host, emails, tel_hrefs, socials, career_links, internal_candidates
    )

    # Prioritize contact & career internal pages (up to 4 extra pages)
    def page_rank(u: str) -> int:
        low = u.lower()
        if any(k in low for k in ("kariyer", "career", "jobs")):
            return 0
        if any(k in low for k in ("iletisim", "contact")):
            return 1
        return 2

    internal_candidates.sort(key=page_rank)
    for sub_url in internal_candidates[:4]:
        try:
            sub_final, sub_html = _fetch_html(sub_url, timeout=6)
            if not sub_html:
                continue
            sub_soup = BeautifulSoup(sub_html, "html.parser")
            all_text_parts.append(sub_soup.get_text(" ", strip=True))
            _extract_from_soup(
                sub_soup, sub_final, base_host, emails, tel_hrefs, socials, career_links, []
            )
            result["pages_scanned"] += 1
        except Exception:
            continue

    cleaned_emails = _clean_emails(emails)
    cleaned_phones = _clean_phones("\n".join(all_text_parts), tel_hrefs)

    result["ok"] = True
    result["emails"] = cleaned_emails
    result["phones"] = cleaned_phones
    result["social_links"] = socials
    result["linkedin_url"] = socials.get("linkedin", "")
    result["career_url"] = career_links[0] if career_links else ""
    return result


def scrape_urls(urls: list[str]) -> list[dict[str, Any]]:
    clean = [u.strip() for u in urls if u and u.strip()]
    if not clean:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(clean))) as pool:
        return list(pool.map(scrape_site, clean))
