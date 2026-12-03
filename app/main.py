from __future__ import annotations

import os
import concurrent.futures
import os
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import db, discover, mailer, scraper

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Staj Başvuru Sistemi", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class CompanyPayload(BaseModel):
    is_favorite: bool = False
    name: str = Field(..., min_length=1)
    sector: str = ""
    location: str = ""
    email: str = ""
    phone: str = ""
    status: str = "Araştırılacak"
    applied_date: str = ""
    channel: str = ""
    position: str = ""
    fit: str = "Orta"
    notes: str = ""
    source_url: str = ""
    linkedin_url: str = ""
    career_url: str = ""
    social_links: dict[str, str] = Field(default_factory=dict)


class CompanyUpdatePayload(BaseModel):
    is_favorite: Optional[bool] = None
    name: Optional[str] = None
    sector: Optional[str] = None
    location: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = None
    applied_date: Optional[str] = None
    channel: Optional[str] = None
    position: Optional[str] = None
    fit: Optional[str] = None
    notes: Optional[str] = None
    source_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    career_url: Optional[str] = None
    social_links: Optional[Dict[str, str]] = None


class DiscoverRequest(BaseModel):
    keyword: str = "yazılım stajyer"
    location: str = "İstanbul"


class ScrapeRequest(BaseModel):
    urls: List[str]
    auto_add: bool = False


class MailDraftRequest(BaseModel):
    company_id: int
    lang: str = "TR"
    position: Optional[str] = None
    tone: str = "samimi-profesyonel"
    use_ai: bool = False


class SkillItem(BaseModel):
    name: str
    category: str = "Genel"
    level: str = "Orta"
    detail_note: str = ""


class SkillsUpdatePayload(BaseModel):
    skills: List[SkillItem]


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/manifest.json")
def serve_manifest() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "manifest.json"), media_type="application/manifest+json")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "statuses": db.STATUS_OPTIONS,
        "fits": db.FIT_OPTIONS,
        "skill_levels": db.SKILL_LEVELS,
    }


@app.get("/api/network-info")
def network_info() -> dict[str, Any]:
    lan_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    port = int(os.environ.get("PORT", "8000"))
    return {
        "lan_ip": lan_ip,
        "hostname": socket.gethostname(),
        "port": port,
        "iphone_url": f"http://{lan_ip}:{port}",
    }


@app.get("/api/companies")
def get_companies(
    q: str = Query(default=""),
    status: str = Query(default=""),
    fit: str = Query(default=""),
    favorite_only: bool = Query(default=False),
) -> list[dict[str, Any]]:
    return db.list_companies(q=q, status=status, fit=fit, favorite_only=favorite_only)


@app.post("/api/companies")
def post_company(payload: CompanyPayload) -> dict[str, Any]:
    return db.create_company(payload.model_dump())


@app.post("/api/companies/enrich-all")
def post_enrich_all() -> dict[str, Any]:
    companies = db.list_companies()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_enrich_single, companies))
    updated_count = sum(1 for r in results if r.get("filled"))
    return {
        "total": len(companies),
        "updated": updated_count,
        "results": results,
    }


@app.put("/api/companies/{company_id}")
def put_company(company_id: int, payload: CompanyUpdatePayload) -> dict[str, Any]:
    updated = db.update_company(company_id, payload.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Şirket bulunamadı")
    return updated


@app.delete("/api/companies/{company_id}")
def del_company(company_id: int) -> dict[str, bool]:
    if not db.delete_company(company_id):
        raise HTTPException(status_code=404, detail="Şirket bulunamadı")
    return {"deleted": True}


@app.patch("/api/companies/{company_id}/favorite")
def patch_favorite(company_id: int) -> dict[str, Any]:
    updated = db.toggle_favorite(company_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Şirket bulunamadı")
    return updated


def _enrich_single(company: dict[str, Any]) -> dict[str, Any]:
    target_url = (company.get("source_url") or company.get("career_url") or "").strip()
    if not target_url or "linkedin.com" in target_url.lower():
        return {"id": company["id"], "name": company["name"], "status": "skipped", "filled": []}

    scraped = scraper.scrape_site(target_url)
    if not scraped.get("ok"):
        return {"id": company["id"], "name": company["name"], "status": "error", "error": scraped.get("error", ""), "filled": []}

    updates: dict[str, Any] = {}
    filled: list[str] = []

    if (not company.get("email") or ".kep.tr" in company.get("email", "").lower()) and scraped.get("emails"):
        updates["email"] = scraped["emails"][0]
        filled.append("email")
    if not company.get("phone") and scraped.get("phones"):
        updates["phone"] = scraped["phones"][0]
        filled.append("phone")
    if not company.get("linkedin_url") and scraped.get("linkedin_url"):
        updates["linkedin_url"] = scraped["linkedin_url"]
        filled.append("linkedin")
    if not company.get("career_url") and scraped.get("career_url"):
        updates["career_url"] = scraped["career_url"]
        filled.append("career")
    cur_sector = (company.get("sector") or "").strip()
    if (not cur_sector or cur_sector.lower().startswith("http")) and scraped.get("sector"):
        updates["sector"] = scraped["sector"]
        filled.append("sector")

    merged_socials = dict(company.get("social_links") or {})
    new_socials = scraped.get("social_links") or {}
    social_changed = False
    for k, v in new_socials.items():
        if v and k not in merged_socials:
            merged_socials[k] = v
            social_changed = True
    if social_changed:
        updates["social_links"] = merged_socials
        filled.append("socials")

    if updates:
        db.update_company(company["id"], updates)

    return {"id": company["id"], "name": company["name"], "status": "ok", "filled": filled}


@app.post("/api/companies/{company_id}/enrich")
def post_enrich_company(company_id: int) -> dict[str, Any]:
    company = db.get_company(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Şirket bulunamadı")
    res = _enrich_single(company)
    res["company"] = db.get_company(company_id)
    return res


@app.post("/api/discover")
def post_discover(req: DiscoverRequest) -> dict[str, Any]:
    existing = {c["name"] for c in db.list_companies()}
    return discover.discover_jobs(
        keyword=req.keyword,
        location=req.location,
        existing_names=existing,
    )


@app.post("/api/scrape")
def post_scrape(req: ScrapeRequest) -> dict[str, Any]:
    results = scraper.scrape_urls(req.urls)
    added = []
    if req.auto_add:
        for r in results:
            if not r.get("name"):
                continue
            created = db.create_company(
                {
                    "name": r["name"],
                    "sector": r.get("sector", ""),
                    "email": r["emails"][0] if r.get("emails") else "",
                    "phone": r["phones"][0] if r.get("phones") else "",
                    "status": "Araştırıldı",
                    "channel": "E-posta" if r.get("emails") else ("Kariyer sitesi" if r.get("career_url") else "Web"),
                    "position": "Yazılım Stajyeri",
                    "fit": "Orta",
                    "source_url": r.get("url", ""),
                    "linkedin_url": r.get("linkedin_url", ""),
                    "career_url": r.get("career_url", ""),
                    "social_links": r.get("social_links", {}),
                    "notes": (
                        f"Diğer e-postalar: {', '.join(r['emails'][1:4])}"
                        if len(r.get("emails", [])) > 1
                        else ""
                    ),
                }
            )
            added.append(created)
    return {"results": results, "added": added}


@app.get("/api/profile")
def get_profile() -> dict[str, Any]:
    return db.get_profile()


@app.put("/api/profile")
def put_profile(payload: dict[str, Any]) -> dict[str, Any]:
    return db.update_profile(payload)


@app.get("/api/skills")
def get_skills() -> list[dict[str, Any]]:
    return db.list_skills()


@app.put("/api/skills")
def put_skills(payload: SkillsUpdatePayload) -> list[dict[str, Any]]:
    return db.replace_skills([s.model_dump() for s in payload.skills])


@app.get("/api/cvs")
def get_cvs() -> list[dict[str, Any]]:
    return db.list_cvs()


@app.post("/api/cvs/rescan")
def post_cvs_rescan() -> list[dict[str, Any]]:
    return db.rescan_cvs()


@app.post("/api/mail/draft")
def post_mail_draft(req: MailDraftRequest) -> dict[str, Any]:
    company = db.get_company(req.company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Şirket bulunamadı")
    profile = db.get_profile()
    skills = db.list_skills()
    cvs = db.list_cvs()
    return mailer.generate_mail_draft(
        company=company,
        profile=profile,
        skills=skills,
        lang=req.lang,
        position=req.position,
        tone=req.tone,
        use_ai=req.use_ai,
        cvs=cvs,
    )


@app.get("/api/export/xlsx")
def export_xlsx() -> StreamingResponse:
    buf = db.export_companies_xlsx()
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="Staj_Sirket_Takip_Guncel.xlsx"'},
    )
