from __future__ import annotations

import glob
import io
import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "staj.db"
CVS_DIR = BASE_DIR / "cvs"

STATUS_OPTIONS = [
    "Araştırılacak",
    "Araştırıldı",
    "Taslak hazır",
    "Gönderildi",
    "Görüşme",
    "İlan kapalı",
    "Olumsuz",
]
FIT_OPTIONS = ["Yüksek", "Orta", "Düşük"]
SKILL_LEVELS = ["Temel", "Orta", "İyi", "İleri"]

DEFAULT_PROFILE: dict[str, Any] = {
    "full_name": "",
    "title": "Öğrenci / Stajyer Adayı",
    "email": "",
    "phone": "",
    "location": "",
    "github": "",
    "linkedin": "",
    "university": "",
    "summary_tr": "",
    "summary_en": "",
    "projects": [],
    "rules_note": (
        "Başvuru metinlerinde uydurma çalışma veya staj deneyimi kesinlikle kullanılmayacak. "
        "Yalnızca CV'de ve yetkinlik tablosunda belirtilen gerçek düzeyler kullanılacak. "
        "E-postalar onaysız gönderilmeyecek, yalnızca taslak hazırlanacak."
    ),
}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    conn = get_conn(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                is_favorite INTEGER NOT NULL DEFAULT 0,
                name TEXT NOT NULL,
                sector TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Araştırılacak',
                applied_date TEXT NOT NULL DEFAULT '',
                channel TEXT NOT NULL DEFAULT '',
                position TEXT NOT NULL DEFAULT '',
                fit TEXT NOT NULL DEFAULT 'Orta',
                notes TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                linkedin_url TEXT NOT NULL DEFAULT '',
                career_url TEXT NOT NULL DEFAULT '',
                social_links_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                full_name TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                github TEXT NOT NULL DEFAULT '',
                linkedin TEXT NOT NULL DEFAULT '',
                university TEXT NOT NULL DEFAULT '',
                summary_tr TEXT NOT NULL DEFAULT '',
                summary_en TEXT NOT NULL DEFAULT '',
                projects_json TEXT NOT NULL DEFAULT '[]',
                rules_note TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Genel',
                level TEXT NOT NULL DEFAULT 'Orta',
                detail_note TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS cv_documents (
                lang TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                extracted_text TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
        if seed:
            _seed_profile(conn)
            _seed_cvs(conn)
    finally:
        conn.close()


def _seed_profile(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT id FROM profile WHERE id = 1").fetchone()
    if not row:
        now = _now()
        p = DEFAULT_PROFILE
        conn.execute(
            """
            INSERT INTO profile (
                id, full_name, title, email, phone, location, github, linkedin,
                university, summary_tr, summary_en, projects_json, rules_note, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["full_name"],
                p["title"],
                p["email"],
                p["phone"],
                p["location"],
                p["github"],
                p["linkedin"],
                p["university"],
                p["summary_tr"],
                p["summary_en"],
                json.dumps(p["projects"], ensure_ascii=False),
                p["rules_note"],
                now,
            ),
        )
        conn.commit()


def _detect_cv_lang(filename: str) -> str:
    upper = filename.upper()
    if "EN-TR" in upper or "TR-EN" in upper:
        return "EN-TR"
    if "(EN)" in upper or "_EN" in upper or "-EN" in upper:
        return "EN"
    if "(TR)" in upper or "_TR" in upper or "-TR" in upper:
        return "TR"
    return Path(filename).stem


def _find_cv_pdfs(cv_dir: Path | None = None) -> list[str]:
    target = cv_dir if cv_dir is not None else CVS_DIR
    return sorted(glob.glob(str(target / "*.pdf"))) if target.exists() else []


def _autofill_profile_from_cv_text(conn: sqlite3.Connection, combined_text: str) -> None:
    row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    if not row or not combined_text.strip():
        return
    updates: dict[str, str] = {}
    if not row["email"]:
        m = re.search(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,12}", combined_text)
        if m:
            updates["email"] = m.group(0)
    if not row["phone"]:
        m = re.search(r"(?:\+90|0)?[\s.\-]?(?:\(?5\d{2}\)?[\s.\-]?\d{3}[\s.\-]?\d{2}[\s.\-]?\d{2})", combined_text)
        if m:
            updates["phone"] = m.group(0).strip()
    if not row["github"]:
        m = re.search(r"(?:https?://)?(?:www\.)?github\.com/[a-zA-Z0-9_\-]+", combined_text, re.I)
        if m:
            val = m.group(0)
            updates["github"] = val if val.lower().startswith("http") else "https://" + val
    if not row["linkedin"]:
        m = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[a-zA-Z0-9_\-]+", combined_text, re.I)
        if m:
            val = m.group(0)
            updates["linkedin"] = val if val.lower().startswith("http") else "https://" + val
    if not row["full_name"]:
        first_line = next((ln.strip() for ln in combined_text.splitlines() if 3 <= len(ln.strip()) <= 50), "")
        if first_line and "@" not in first_line and not any(ch.isdigit() for ch in first_line):
            updates["full_name"] = first_line

    if updates:
        sets = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE profile SET {sets}, updated_at = ? WHERE id = 1", [*updates.values(), _now()])
        conn.commit()


def _seed_cvs(conn: sqlite3.Connection, force: bool = False, cv_dir: Path | None = None) -> int:
    pdfs = _find_cv_pdfs(cv_dir)
    if not pdfs:
        return 0
    if not force and conn.execute("SELECT COUNT(*) FROM cv_documents").fetchone()[0] > 0:
        return 0
    count = 0
    now = _now()
    all_texts: list[str] = []
    for pdf_path in pdfs:
        fname = os.path.basename(pdf_path)
        lang = _detect_cv_lang(fname)
        try:
            reader = PdfReader(pdf_path)
            text = "\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
        except Exception as exc:
            text = f"PDF okunamadı: {exc}"
        all_texts.append(text)
        conn.execute(
            """
            INSERT INTO cv_documents (lang, filename, extracted_text, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(lang) DO UPDATE SET
                filename = excluded.filename,
                extracted_text = excluded.extracted_text,
                updated_at = excluded.updated_at
            """,
            (lang, fname, text, now),
        )
        count += 1
    conn.commit()
    _autofill_profile_from_cv_text(conn, "\n".join(all_texts))
    return count


def _row_to_company(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["is_favorite"] = bool(d["is_favorite"])
    try:
        d["social_links"] = json.loads(d.pop("social_links_json", "{}") or "{}")
    except json.JSONDecodeError:
        d["social_links"] = {}
    return d


def list_companies(
    q: str = "",
    status: str = "",
    fit: str = "",
    favorite_only: bool = False,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    conn = get_conn(db_path)
    try:
        clauses = []
        params: list[Any] = []
        if q.strip():
            like = f"%{q.strip()}%"
            clauses.append(
                "(name LIKE ? OR sector LIKE ? OR location LIKE ? OR email LIKE ? OR phone LIKE ? OR position LIKE ? OR notes LIKE ?)"
            )
            params.extend([like] * 7)
        if status.strip():
            clauses.append("status = ?")
            params.append(status.strip())
        if fit.strip():
            clauses.append("fit = ?")
            params.append(fit.strip())
        if favorite_only:
            clauses.append("is_favorite = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM companies {where} ORDER BY is_favorite DESC, id DESC"
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_company(r) for r in rows]
    finally:
        conn.close()


def get_company(company_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return _row_to_company(row) if row else None
    finally:
        conn.close()


def create_company(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    conn = get_conn(db_path)
    try:
        now = _now()
        socials = data.get("social_links") or {}
        cur = conn.execute(
            """
            INSERT INTO companies (
                is_favorite, name, sector, location, email, phone, status,
                applied_date, channel, position, fit, notes, source_url,
                linkedin_url, career_url, social_links_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1 if data.get("is_favorite") else 0,
                (data.get("name") or "").strip(),
                (data.get("sector") or "").strip(),
                (data.get("location") or "").strip(),
                (data.get("email") or "").strip(),
                (data.get("phone") or "").strip(),
                (data.get("status") or "Araştırılacak").strip(),
                (data.get("applied_date") or "").strip(),
                (data.get("channel") or "").strip(),
                (data.get("position") or "").strip(),
                (data.get("fit") or "Orta").strip(),
                (data.get("notes") or "").strip(),
                (data.get("source_url") or "").strip(),
                (data.get("linkedin_url") or "").strip(),
                (data.get("career_url") or "").strip(),
                json.dumps(socials, ensure_ascii=False),
                now,
                now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_company(row)
    finally:
        conn.close()


def update_company(company_id: int, data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any] | None:
    conn = get_conn(db_path)
    try:
        existing = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        if not existing:
            return None
        cur_data = _row_to_company(existing)
        fields = [
            "name", "sector", "location", "email", "phone", "status",
            "applied_date", "channel", "position", "fit", "notes",
            "source_url", "linkedin_url", "career_url",
        ]
        for f in fields:
            if f in data and data[f] is not None:
                cur_data[f] = str(data[f]).strip()
        if "is_favorite" in data and data["is_favorite"] is not None:
            cur_data["is_favorite"] = bool(data["is_favorite"])
        if "social_links" in data and data["social_links"] is not None:
            cur_data["social_links"] = data["social_links"]

        conn.execute(
            """
            UPDATE companies SET
                is_favorite = ?, name = ?, sector = ?, location = ?, email = ?, phone = ?,
                status = ?, applied_date = ?, channel = ?, position = ?, fit = ?, notes = ?,
                source_url = ?, linkedin_url = ?, career_url = ?, social_links_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                1 if cur_data["is_favorite"] else 0,
                cur_data["name"],
                cur_data["sector"],
                cur_data["location"],
                cur_data["email"],
                cur_data["phone"],
                cur_data["status"],
                cur_data["applied_date"],
                cur_data["channel"],
                cur_data["position"],
                cur_data["fit"],
                cur_data["notes"],
                cur_data["source_url"],
                cur_data["linkedin_url"],
                cur_data["career_url"],
                json.dumps(cur_data["social_links"], ensure_ascii=False),
                _now(),
                company_id,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return _row_to_company(row)
    finally:
        conn.close()


def delete_company(company_id: int, db_path: Path | None = None) -> bool:
    conn = get_conn(db_path)
    try:
        cur = conn.execute("DELETE FROM companies WHERE id = ?", (company_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def toggle_favorite(company_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT is_favorite FROM companies WHERE id = ?", (company_id,)).fetchone()
        if not row:
            return None
        new_val = 0 if row["is_favorite"] else 1
        conn.execute(
            "UPDATE companies SET is_favorite = ?, updated_at = ? WHERE id = ?",
            (new_val, _now(), company_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return _row_to_company(updated)
    finally:
        conn.close()


def get_profile(db_path: Path | None = None) -> dict[str, Any]:
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
        if not row:
            return dict(DEFAULT_PROFILE)
        d = dict(row)
        try:
            d["projects"] = json.loads(d.pop("projects_json", "[]") or "[]")
        except json.JSONDecodeError:
            d["projects"] = []
        return d
    finally:
        conn.close()


def update_profile(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    conn = get_conn(db_path)
    try:
        current = get_profile(db_path)
        for key in (
            "full_name", "title", "email", "phone", "location",
            "github", "linkedin", "university", "summary_tr", "summary_en", "rules_note",
        ):
            if key in data and data[key] is not None:
                current[key] = str(data[key]).strip()
        if "projects" in data and isinstance(data["projects"], list):
            current["projects"] = data["projects"]
        conn.execute(
            """
            INSERT INTO profile (
                id, full_name, title, email, phone, location, github, linkedin,
                university, summary_tr, summary_en, projects_json, rules_note, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                full_name = excluded.full_name,
                title = excluded.title,
                email = excluded.email,
                phone = excluded.phone,
                location = excluded.location,
                github = excluded.github,
                linkedin = excluded.linkedin,
                university = excluded.university,
                summary_tr = excluded.summary_tr,
                summary_en = excluded.summary_en,
                projects_json = excluded.projects_json,
                rules_note = excluded.rules_note,
                updated_at = excluded.updated_at
            """,
            (
                current["full_name"],
                current["title"],
                current["email"],
                current["phone"],
                current["location"],
                current["github"],
                current["linkedin"],
                current["university"],
                current["summary_tr"],
                current["summary_en"],
                json.dumps(current["projects"], ensure_ascii=False),
                current["rules_note"],
                _now(),
            ),
        )
        conn.commit()
        return get_profile(db_path)
    finally:
        conn.close()


def list_skills(db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = get_conn(db_path)
    try:
        rows = conn.execute("SELECT * FROM skills ORDER BY sort_order ASC, id ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def replace_skills(skills: list[dict[str, Any]], db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = get_conn(db_path)
    try:
        conn.execute("DELETE FROM skills")
        for idx, s in enumerate(skills):
            name = (s.get("name") or "").strip()
            if not name:
                continue
            level = (s.get("level") or "Orta").strip()
            if level not in SKILL_LEVELS:
                level = "Orta"
            conn.execute(
                "INSERT INTO skills (name, category, level, detail_note, sort_order) VALUES (?, ?, ?, ?, ?)",
                (
                    name,
                    (s.get("category") or "Genel").strip(),
                    level,
                    (s.get("detail_note") or "").strip(),
                    idx,
                ),
            )
        conn.commit()
        return list_skills(db_path)
    finally:
        conn.close()


def list_cvs(db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = get_conn(db_path)
    try:
        rows = conn.execute("SELECT lang, filename, extracted_text, updated_at FROM cv_documents ORDER BY lang").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def rescan_cvs(db_path: Path | None = None, cv_dir: Path | None = None) -> list[dict[str, Any]]:
    conn = get_conn(db_path)
    try:
        conn.execute("DELETE FROM cv_documents")
        conn.commit()
        _seed_cvs(conn, force=True, cv_dir=cv_dir)
    finally:
        conn.close()
    return list_cvs(db_path)


def export_companies_xlsx(db_path: Path | None = None) -> io.BytesIO:
    companies = list_companies(db_path=db_path)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Şirketler"

    headers = [
        "Favori", "Şirket", "Faaliyet Alanı", "Konum", "E-posta", "Telefon",
        "Başvuru Durumu", "Başvuru Tarihi", "Kanal", "Pozisyon / Başvuru",
        "Uygunluk", "Risk / Not", "Kaynak", "LinkedIn", "Kariyer Sayfası",
    ]
    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="17365D")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for c in companies:
        ws.append([
            "★" if c["is_favorite"] else "",
            c["name"],
            c["sector"],
            c["location"],
            c["email"],
            c["phone"],
            c["status"],
            c["applied_date"],
            c["channel"],
            c["position"],
            c["fit"],
            c["notes"],
            c["source_url"],
            c["linkedin_url"],
            c["career_url"],
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
