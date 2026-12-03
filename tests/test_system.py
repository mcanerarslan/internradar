from __future__ import annotations

import json
import socket
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import uvicorn

from app import db, discover, mailer, scraper
from app.main import app


class TestStajSystem(unittest.TestCase):
    def test_db_clean_init_and_crud(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdb = Path(tmp) / "test.db"
            db.init_db(db_path=tdb, seed=False)

            self.assertEqual(db.list_companies(db_path=tdb), [])

            # Profile & skills CRUD
            prof = db.update_profile(
                {
                    "full_name": "Örnek Aday",
                    "email": "aday@example.org",
                    "university": "Örnek Üniversitesi Bilgisayar Mühendisliği",
                },
                db_path=tdb,
            )
            self.assertEqual(prof["full_name"], "Örnek Aday")

            saved_skills = db.replace_skills(
                [
                    {"name": "Python", "category": "Programlama", "level": "İyi", "detail_note": "Projeler"},
                    {"name": "Docker", "category": "Araçlar", "level": "Temel", "detail_note": "Temel bilgi"},
                ],
                db_path=tdb,
            )
            self.assertEqual(len(saved_skills), 2)
            self.assertEqual(saved_skills[1]["level"], "Temel")

            # Company Create, toggle favorite, update, delete
            created = db.create_company(
                {
                    "name": "Test Teknoloji",
                    "sector": "Yapay Zeka ve Python",
                    "email": "ik@testteknoloji.com",
                    "phone": "0216 555 12 34",
                    "linkedin_url": "https://linkedin.com/company/test-teknoloji",
                },
                db_path=tdb,
            )
            self.assertFalse(created["is_favorite"])
            fav = db.toggle_favorite(created["id"], db_path=tdb)
            self.assertTrue(fav["is_favorite"])

            fav_list = db.list_companies(favorite_only=True, db_path=tdb)
            self.assertEqual([c["id"] for c in fav_list], [created["id"]])

            updated = db.update_company(created["id"], {"status": "Taslak hazır"}, db_path=tdb)
            self.assertEqual(updated["status"], "Taslak hazır")

            self.assertTrue(db.delete_company(created["id"], db_path=tdb))
            self.assertIsNone(db.get_company(created["id"], db_path=tdb))

    def test_scraper_extraction_and_filtering(self) -> None:
        sample_html = """
        <html>
          <head>
            <title>Örnek Yazılım | Ana Sayfa</title>
            <meta name="description" content="Kurumsal bulut ve yapay zeka yazılım çözümleri geliştiriyoruz." />
          </head>
          <body>
            <a href="mailto:ik@ornekyazilim.com.tr">Başvur</a>
            <a href="mailto:noreply@ornekyazilim.com.tr">NoReply</a>
            <a href="mailto:ornek@hs01.kep.tr">KEP</a>
            <p>Bize ulaşın: info@ornekyazilim.com.tr veya +90 (216) 444 12 34</p>
            <img src="logo@2x.png" />
            <a href="https://www.linkedin.com/company/ornek-yazilim/">LinkedIn</a>
            <a href="/kariyer">Kariyer Fırsatları</a>
            <a href="https://github.com/ornekyazilim">GitHub</a>
          </body>
        </html>
        """
        with patch.object(scraper, "_fetch_html", return_value=("https://ornekyazilim.com.tr/", sample_html)):
            res = scraper.scrape_site("ornekyazilim.com.tr")

        self.assertTrue(res["ok"])
        self.assertEqual(res["name"], "Örnek Yazılım")
        self.assertEqual(res["emails"][0], "ik@ornekyazilim.com.tr")
        self.assertNotIn("noreply@ornekyazilim.com.tr", res["emails"])
        self.assertNotIn("ornek@hs01.kep.tr", res["emails"])
        self.assertIn("0216 444 12 34", res["phones"])
        self.assertEqual(res["linkedin_url"], "https://www.linkedin.com/company/ornek-yazilim/")
        self.assertEqual(res["career_url"], "https://ornekyazilim.com.tr/kariyer")
        self.assertEqual(res["social_links"].get("github"), "https://github.com/ornekyazilim")

    def test_mailer_draft_respects_levels_and_never_sends(self) -> None:
        company = {
            "id": 1,
            "name": "Bulut A.Ş.",
            "sector": "Docker, Python ve React tabanlı SaaS",
            "email": "ik@bulut.com",
            "position": "Yazılım Stajyeri",
        }
        profile = {
            "full_name": "Örnek Aday",
            "email": "aday@example.org",
            "phone": "0500 000 00 00",
            "university": "Örnek Üniversitesi",
            "github": "https://github.com/ornek",
            "linkedin": "https://linkedin.com/in/ornek",
            "projects": [],
        }
        skills = [
            {"name": "Python", "category": "Programlama", "level": "İyi", "detail_note": ""},
            {"name": "Docker", "category": "Araçlar", "level": "Temel", "detail_note": ""},
            {"name": "React", "category": "Web", "level": "Orta", "detail_note": ""},
        ]
        cvs = [{"lang": "TR", "filename": "Aday_CV_TR.pdf"}, {"lang": "EN", "filename": "Aday_CV_EN.pdf"}]

        draft_tr = mailer.generate_mail_draft(company, profile, skills, lang="TR", use_ai=False, cvs=cvs)
        self.assertIn("Docker (temel düzey)", draft_tr["body"])
        self.assertIn("https://mail.google.com/mail/?view=cm", draft_tr["gmail_compose_url"])
        self.assertTrue(draft_tr["mailto_url"].startswith("mailto:ik%40bulut.com"))
        self.assertIn("Onaysız gönderim kapalıdır", draft_tr["draft_only_notice"])
        self.assertEqual(draft_tr["recommended_cv"], "Aday_CV_TR.pdf")

        draft_en = mailer.generate_mail_draft(company, profile, skills, lang="EN", use_ai=False, cvs=cvs)
        self.assertIn("Docker (basic)", draft_en["body"])
        self.assertEqual(draft_en["recommended_cv"], "Aday_CV_EN.pdf")

    def test_discover_quick_links(self) -> None:
        links = discover.build_quick_links("yazılım stajyer", "İstanbul")
        platforms = {x["platform"] for x in links}
        self.assertTrue({"Kariyer.net", "Youthall", "LinkedIn Jobs", "Techcareer"}.issubset(platforms))

    def test_api_endpoints_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdb = Path(tmp) / "api_test.db"
            with patch.object(db, "DB_PATH", tdb), patch.object(db, "CVS_DIR", Path(tmp) / "empty_cvs"):
                db.init_db(db_path=tdb, seed=True)
                sock = socket.socket()
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
                sock.close()

                config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
                server = uvicorn.Server(config)
                thread = threading.Thread(target=server.run, daemon=True)
                thread.start()
                try:
                    for _ in range(30):
                        try:
                            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as resp:
                                self.assertTrue(json.loads(resp.read().decode())["ok"])
                                break
                        except Exception:
                            time.sleep(0.15)
                    else:
                        self.fail("Sunucu ayağa kalkmadı")

                    # Empty on clean start
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/companies", timeout=5) as resp:
                        self.assertEqual(json.loads(resp.read().decode()), [])

                    # Create company & generate draft
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/companies",
                        data=json.dumps({"name": "Demo A.Ş.", "email": "ik@demo.com"}).encode(),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        created = json.loads(resp.read().decode())

                    req2 = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/mail/draft",
                        data=json.dumps({"company_id": created["id"], "lang": "TR", "use_ai": False}).encode(),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req2, timeout=5) as resp:
                        draft = json.loads(resp.read().decode())
                        self.assertIn("gmail_compose_url", draft)

                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/export/xlsx", timeout=5) as resp:
                        self.assertIn("spreadsheetml", resp.headers.get("Content-Type", ""))
                        self.assertGreater(len(resp.read()), 1000)
                finally:
                    server.should_exit = True
                    thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
