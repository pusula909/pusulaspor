# PusulaSpor AI Veri Merkezi — Sistem Mimari Özeti

## 1. Genel Yapı ve Çalışan Bileşenler
- **Web Arayüzü (`canli.py`):** Streamlit Cloud üzerinde çalışır (`pusulaspor.streamlit.app`). Futbol ve Basketbol için canlı fikstür, 5 katmanlı analiz kartları ve Günlük Performans Karnesi sunar.
- **Matematik & Analiz Çekirdeği (`mimari_5katman.py`):**
  - Futbolda **Poisson Dağılımı**, Basketbolda **Normal Dağılım (CDF)** ile gol/sayı projeksiyonu üretir.
  - ESPN canlı puan durumu, son maç formu ve sakat/eksik oyuncu kesintilerini uygular.
  - The Odds API üzerinden gerçek piyasa oranlarını çekerek Beklenen Değer (`EV`) hesaplar; oran yoksa varsayılan oran uydurmaz, `"Oran Yok"` / `"İstatistik Üstün"` yazar.
- **Yapay Zekâ Karar Katmanı (`ai_beyin.py`, `analiz_motoru.py`, `ortak_beyin.py`):** Gemini (`2.5-flash`) ve Groq (`llama-3.3-70b`) modellerini yedekli kullanır.
- **Arka Plan Otomasyonu (`.github/workflows/canli_radar.yml` -> `otomatik_bulten.py`):**
  - Her 15 dakikada bir GitHub Actions üzerinde otomatik çalışır.
  - Biten/canlı maçların sonuçlarını günceller (`✅ TUTTU`, `❌ YATTI`, `⏳ Canlı`) ve güncel karne verisini (`gunluk_performans_karne_v2.json`) doğrudan Cloudflare KV hafızasına gönderir.
- **Telegram Botu (`Cloudflare Worker: rapid-cell-74eb` + `PUSULA_KV`):**
  - Cloudflare Worker doğrudan GitHub yerine kendi `PUSULA_KV` veritabanını kullanır (Cloudflare Error 1003 engeli nedeniyle).
  - Hem `canli.py` (web açıldığında) hem de `otomatik_bulten.py` (15 dakikada bir) `{"karne_kaydet": ...}` POST isteği ile `PUSULA_KV`'yi güncel tutar.
  - Telegram komutları: `/Ms` (Taraf Karnesi) ve `/Üst` (Alt/Üst Karnesi).

## 2. Kritik Kurallar (İlerideki Düzenlemeler İçin)
1. Cloudflare Worker içinden `github.com` veya `://githubusercontent.com` adreslerine `fetch` atılmamalıdır (Cloudflare `Error 1003` verir); veri her zaman `env.PUSULA_KV` üzerinden okunmalıdır.
2. Telegram bot mesajları yalnızca Cloudflare Worker üzerinden yanıtlanır; Python dosyalarına `getUpdates` döngüsü eklenmemelidir.
3. Gerekli Secrets anahtarları: `TG_TOKEN`, `TG_CHAT_ID`, `GEMINI_KEY`, `GROQ_KEY`, `ODDS_API_KEY`, `RAPIDAPI_KEY`.
