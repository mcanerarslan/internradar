from __future__ import annotations

import os
import shutil
import subprocess
import urllib.parse
from typing import Any


def _match_skills(company: dict[str, Any], skills: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    haystack = " ".join([
        company.get("name", ""),
        company.get("sector", ""),
        company.get("position", ""),
        company.get("notes", ""),
    ]).lower()

    matched: list[dict[str, Any]] = []
    strong: list[dict[str, Any]] = []

    for s in skills:
        name_tokens = [t.strip().lower() for t in s["name"].replace("&", ",").split(",") if len(t.strip()) >= 2]
        if any(tok in haystack for tok in name_tokens):
            matched.append(s)
        if s.get("level") in ("İleri", "İyi", "Orta"):
            strong.append(s)

    if not matched:
        matched = [s for s in strong if s.get("category") in ("Programlama", "Web", "Veritabanı")][:5] or strong[:5]
    return matched[:6], strong


def _match_projects(company: dict[str, Any], projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    haystack = " ".join([company.get("sector", ""), company.get("position", "")]).lower()
    scored: list[tuple[int, dict[str, Any]]] = []
    for p in projects:
        techs = [str(t).lower() for t in p.get("tech", [])]
        score = sum(1 for t in techs if t in haystack)
        scored.append((score, p))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in scored[:2]]


def _format_skill_phrase_tr(skills: list[dict[str, Any]]) -> str:
    parts = []
    for s in skills:
        lvl = s.get("level", "Orta")
        if lvl == "Temel":
            parts.append(f"{s['name']} (temel düzey)")
        else:
            parts.append(s["name"])
    return ", ".join(parts)


def _format_skill_phrase_en(skills: list[dict[str, Any]]) -> str:
    lvl_map = {"Temel": "basic", "Orta": "intermediate", "İyi": "solid", "İleri": "advanced"}
    parts = []
    for s in skills:
        lvl = s.get("level", "Orta")
        if lvl == "Temel":
            parts.append(f"{s['name']} ({lvl_map[lvl]})")
        else:
            parts.append(s["name"])
    return ", ".join(parts)


def _build_signature(profile: dict[str, Any]) -> str:
    lines = [profile.get("full_name") or "[Ad Soyad]"]
    contact = " | ".join(x for x in (profile.get("phone"), profile.get("email")) if x)
    if contact:
        lines.append(contact)
    if profile.get("github"):
        lines.append(f"GitHub: {profile['github']}")
    if profile.get("linkedin"):
        lines.append(f"LinkedIn: {profile['linkedin']}")
    return "\n".join(lines)


def _build_offline_draft(
    company: dict[str, Any],
    profile: dict[str, Any],
    skills: list[dict[str, Any]],
    lang: str,
    position: str,
    tone: str,
) -> tuple[str, str]:
    full_name = profile.get("full_name") or "[Ad Soyad]"
    university = (profile.get("university") or "").strip()
    comp_name = company.get("name") or ("your company" if lang == "EN" else "Şirketiniz")
    sector = (company.get("sector") or "").strip()
    pos = position or company.get("position") or ("Software Engineering Intern" if lang == "EN" else "Yazılım Stajyeri")
    matched_skills, _ = _match_skills(company, skills)
    top_projects = _match_projects(company, profile.get("projects") or [])
    sig = _build_signature(profile)

    if lang == "EN":
        subject = f"Internship Application – {pos} | {full_name}"
        skill_line = _format_skill_phrase_en(matched_skills)
        sector_clause = f" particularly in {sector}," if sector else ""
        edu_clause = f" ({university})" if university else ""
        greeting = f"Dear {comp_name} Recruitment Team," if tone == "resmi" else f"Hello {comp_name} Team,"

        blocks = [
            greeting,
            f"I am {full_name}{edu_clause}. I am writing to apply for the {pos} opportunity at {comp_name}.",
            (
                f"I have been following your work{sector_clause} and would value the opportunity to contribute "
                f"while gaining hands-on engineering experience with your team."
                + (f" My current technical stack includes {skill_line}." if skill_line else "")
            ),
        ]
        if top_projects:
            proj_lines = "\n".join(f"- {p['name']}: {p.get('summary', '')}" for p in top_projects)
            blocks.append(f"Selected hands-on projects:\n{proj_lines}")
        blocks.append(
            "My updated CV is ready to attach. I would be glad to discuss how I can contribute to your team."
        )
        blocks.append(f"Best regards,\n{sig}")
        return subject, "\n\n".join(blocks)

    subject = f"Staj Başvurusu – {pos} | {full_name}"
    skill_line = _format_skill_phrase_tr(matched_skills)
    sector_clause = f" özellikle {sector} alanındaki çalışmalarınızı" if sector else " çalışmalarınızı"
    edu_clause = f" ({university})" if university else ""
    greeting = f"Sayın {comp_name} İnsan Kaynakları Ekibi," if tone == "resmi" else f"Merhaba {comp_name} Ekibi,"

    blocks = [
        greeting,
        f"Ben {full_name}{edu_clause}. {comp_name} bünyesinde {pos} pozisyonu için staj başvurusunda bulunmak istiyorum.",
        (
            f"Şirketinizin{sector_clause} yakından takip ediyorum. Gerçek bir mühendislik ekibinde sorumluluk "
            f"alarak hem katkı sağlamak hem de pratik deneyimimi derinleştirmek istiyorum."
            + (f" Aktif olarak çalıştığım teknolojiler arasında {skill_line} yer alıyor." if skill_line else "")
        ),
    ]
    if top_projects:
        proj_lines = "\n".join(f"- {p['name']}: {p.get('summary', '')}" for p in top_projects)
        blocks.append(f"Öne çıkan uygulamalı projelerim:\n{proj_lines}")
    blocks.append(
        "Güncel CV'mi eke ekleyerek paylaşıyorum. Uygun görürseniz görüşme fırsatı bulmaktan memnuniyet duyarım."
    )
    blocks.append(f"Saygılarımla,\n{sig}")
    return subject, "\n\n".join(blocks)


def _try_optional_llm(prompt: str, timeout: int = 25) -> str | None:
    cmd = os.environ.get("LLM_CLI_CMD", "").strip()
    if not cmd:
        return None
    exe = shutil.which(cmd)
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, "ask", prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and len(out) > 120:
            return out
    except Exception:
        return None
    return None


def _pick_cv_filename(cvs: list[dict[str, Any]] | None, lang: str) -> str:
    if cvs:
        for cv in cvs:
            if (cv.get("lang") or "").upper() == lang:
                return cv["filename"]
        return cvs[0]["filename"]
    return f"cvs/ klasörüne {lang} CV PDF dosyanızı ekleyin"


def generate_mail_draft(
    company: dict[str, Any],
    profile: dict[str, Any],
    skills: list[dict[str, Any]],
    lang: str = "TR",
    position: str | None = None,
    tone: str = "samimi-profesyonel",
    use_ai: bool = False,
    cvs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    lang = "EN" if (lang or "").upper() == "EN" else "TR"
    pos = (position or company.get("position") or "").strip()
    subject, body = _build_offline_draft(company, profile, skills, lang, pos, tone)
    engine = "template"

    if use_ai:
        skills_summary = "; ".join(
            f"{s['name']} [{s['level']}] ({s.get('detail_note', '')})" for s in skills
        )
        prompt = (
            f"Write a concise, natural internship application email in {'English' if lang == 'EN' else 'Turkish'}.\n"
            f"STRICT RULES: NEVER fabricate any prior job or internship experience. "
            f"Strictly respect skill proficiency levels (do not exaggerate 'Temel' skills).\n"
            f"Candidate: {profile.get('full_name')}, {profile.get('university')}.\n"
            f"Contact: {profile.get('phone')}, {profile.get('email')}, {profile.get('github')}, {profile.get('linkedin')}.\n"
            f"Skills & levels: {skills_summary}\n"
            f"Projects: {profile.get('projects', [])}\n"
            f"Company: {company.get('name')} | Sector: {company.get('sector')} | Position: {pos or 'Yazılım Stajyeri'}\n"
            f"Tone: {tone}. Output ONLY the email body (no subject line, no markdown fences)."
        )
        ai_body = _try_optional_llm(prompt)
        if ai_body:
            body = ai_body
            engine = "ai"

    to_email = (company.get("email") or "").strip()
    mailto_url = (
        f"mailto:{urllib.parse.quote(to_email)}"
        f"?subject={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(body)}"
    )
    gmail_url = (
        "https://mail.google.com/mail/?view=cm&fs=1"
        f"&to={urllib.parse.quote(to_email)}"
        f"&su={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(body)}"
    )

    return {
        "company_id": company.get("id"),
        "to": to_email,
        "subject": subject,
        "body": body,
        "lang": lang,
        "engine": engine,
        "recommended_cv": _pick_cv_filename(cvs, lang),
        "mailto_url": mailto_url,
        "gmail_compose_url": gmail_url,
        "draft_only_notice": "Onaysız gönderim kapalıdır. Taslağı kontrol edip kendiniz gönderin.",
    }
