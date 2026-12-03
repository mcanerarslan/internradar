# Staj Başvuru Sistemi

Staj başvurularını yönetmek, şirket web sitelerinden iletişim ve kariyer bilgilerini toplamak, canlı ilan keşfetmek ve CV + yetkinlik düzeylerine sadık kalarak e-posta taslağı oluşturmak için geliştirilmiş sade, mobil/iPhone uyumlu (PWA) web uygulaması.

## Tanıtım Videosu

[![Staj Başvuru Sistemi — Tanıtım Videosu](assets/preview.png)](https://youtu.be/yhV-clP-icw)

> 🎬 [YouTube'da tanıtım videosunu izle](https://youtu.be/yhV-clP-icw)

## Özellikler

- **Tablo & Mobil Kart Arayüzü:** Beyaz (açık) ve siyah (koyu) tema; iPhone Safari'den *"Ana Ekrana Ekle"* ile uygulama gibi kullanım.
- **Tam Başvuru Takibi:** Şirket, Faaliyet Alanı, Konum, Mail, Telefon, Başvuru Durumu, Başvuru Tarihi, Kanal, Pozisyon, Uygunluk, Risk/Not, Favori (★), LinkedIn ve Kariyer linkleri; ekle/düzenle/sil, arama, filtreleme ve Excel (`.xlsx`) dışa aktarma.
- **Otomatik Site Tarayıcı (`🌐 Site Tara` & `🔄 Eksikleri Tara`):** Girilen şirket URL'lerini (ana sayfa + iletişim/kariyer alt sayfaları) tarayarak e-posta (KEP/noreply filtreli), telefon, LinkedIn, kariyer sayfası, sosyal medya linkleri ve faaliyet özetini otomatik çıkarır.
- **Canlı İlan Keşfi (`🔎 İlan Keşfet`):** LinkedIn Jobs ve Techcareer üzerinden canlı staj ilanları çeker; Kariyer.net, Youthall, Coderspace ve Indeed için tek tık filtreli arama kısayolları sunar.
- **CV & Yetkinlik Düzeyi Bilgi Bankası (`cvs/`):** `cvs/` klasörüne koyduğun PDF CV'leri (TR / EN) otomatik okur, iletişim bilgilerini çeker; her teknolojideki gerçek düzeyini (`Temel`, `Orta`, `İyi`, `İleri`) düzenleyebilirsin.
- **Onaysız Gönderimsiz Mail Taslağı (`✉️`):** Yalnızca gerçek CV ve yetkinlik düzeylerine göre TR/EN taslak üretir; tek tıkla Gmail taslağı açar, `mailto:` ile Mail uygulamasında açar veya kopyalar. **Otomatik e-posta gönderimi yoktur.**

## Kurulum ve Çalıştırma

```bash
pip install -r requirements.txt
```

1. PDF CV dosyalarını (ör. `Ad_Soyad_CV_TR.pdf`, `Ad_Soyad_CV_EN.pdf`) **`cvs/`** klasörüne koy. *(Kişisel CV dosyaları `.gitignore` ile korunur, GitHub'a yüklenmez.)*
2. Sunucuyu başlat (Windows / macOS / Linux):
   ```bash
   python3 run.py
   ```
   *(Windows'ta `python run.py`)*
3. Tarayıcıdan aç:
   - **Bilgisayar:** `http://127.0.0.1:8000`
   - **iPhone (aynı Wi-Fi):** Arayüzdeki **📱 iPhone** butonunda görünen yerel adresi Safari'de aç → Paylaş → *Ana Ekrana Ekle*.

## Testler

```bash
python3 -m unittest discover -s tests -v
```
