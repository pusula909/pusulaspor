import json
import os
import re
from datetime import datetime, timedelta, timezone
import requests


class PusulaAnalizBeyni:
    def __init__(self, gemini_key="", groq_key=""):
        self.gemini_key = (gemini_key or os.environ.get("GEMINI_KEY", "")).strip()
        self.groq_key = (groq_key or os.environ.get("GROQ_KEY", "")).strip()
        self.arsiv_dosya = "haftalik_arsiv.json"
        self.evrim_dosya = "ai_evrim_hafizasi.json"

    def _ai_sor(self, prompt, max_tokens=450):
        g_key = str(self.gemini_key or "").strip()
        q_key = str(self.groq_key or "").strip()
        son_hata = "API anahtari tanimli degil"

        if g_key and g_key.startswith("AIza"):
            for m in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
                try:
                    u = "https://generativelanguage." + "googleapis." + f"com/v1beta/models/{m}:generateContent?key={g_key}"
                    r = requests.post(u, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=15).json()
                    adaylar = r.get("candidates", [])
                    if adaylar:
                        parcalar = adaylar[0].get("content", {}).get("parts", [])
                        if parcalar:
                            txt = parcalar[0].get("text", "").strip()
                            if txt:
                                return txt
                    son_hata = str(r.get("error", {}).get("message", r))[:140]
                except Exception as e:
                    son_hata = str(e)[:140]

        if q_key:
            q_url = "https://api." + "groq." + "com/openai/v1/chat/completions"
            for m in ("llama-3.1-8b-instant", "meta-llama/llama-4-scout-17b-16e-instruct", "qwen/qwen3-32b", "llama-3.3-70b-versatile"):
                try:
                    resp = requests.post(
                        q_url,
                        headers={"Authorization": f"Bearer {q_key}", "Content-Type": "application/json"},
                        json={
                            "model": m,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.3,
                            "max_tokens": max_tokens,
                        },
                        timeout=15,
                    )
                    if resp.status_code != 200:
                        son_hata = f"HTTP {resp.status_code}: {resp.text[:100]}"
                        continue
                    r = resp.json()
                    secenekler = r.get("choices", [])
                    if secenekler:
                        txt = secenekler[0].get("message", {}).get("content", "").strip()
                        if txt:
                            return txt
                except Exception as e:
                    son_hata = str(e)[:140]
                    secenekler = r.get("choices", [])
                    if secenekler:
                        txt = secenekler[0].get("message", {}).get("content", "").strip()
                        if txt:
                            return txt
                    son_hata = str(r.get("error", {}).get("message", r))[:140]
                except Exception as e:
                    son_hata = str(e)[:140]

        return f"⚠️ AI Yanit Detayi: {son_hata}"

    def _evrim_hafizasi_oku(self):
        if os.path.exists(self.evrim_dosya):
            try:
                with open(self.evrim_dosya, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"versiyon": 1, "son_guncelleme": "", "ogrenilen_kurallar": [], "lig_ayarlari": {}}

    def gece_kendini_gelistir(self):
        if not os.path.exists(self.arsiv_dosya):
            return ""
        try:
            with open(self.arsiv_dosya, "r", encoding="utf-8") as f:
                arsiv = json.load(f)
        except Exception:
            return ""
        if len(arsiv) < 3:
            return ""

        hafiza = self._evrim_hafizasi_oku()
        bugun_str = datetime.now(timezone(timedelta(hours=3))).strftime("%d.%m.%Y")

        lig_istatistik = {}
        for k in arsiv[-50:]:
            l_ad = k.get("lig", "")
            if not l_ad:
                continue
            if l_ad not in lig_istatistik:
                lig_istatistik[l_ad] = {"top": 0, "hit": 0}
            lig_istatistik[l_ad]["top"] += 1
            if k.get("tuttu"):
                lig_istatistik[l_ad]["hit"] += 1

        yeni_lig_ayarlari = {}
        for l_ad, v in lig_istatistik.items():
            if v["top"] >= 3:
                oran = v["hit"] / v["top"]
                if oran < 0.45:
                    yeni_lig_ayarlari[l_ad] = -10
                elif oran < 0.55:
                    yeni_lig_ayarlari[l_ad] = -5
                elif oran >= 0.75:
                    yeni_lig_ayarlari[l_ad] = +6
                else:
                    yeni_lig_ayarlari[l_ad] = 0

        son_kayitlar = arsiv[-15:]
        ozet_metin = "\n".join(
            f"- [{x.get('lig')}] Sonuc: {'TUTTU' if x.get('tuttu') else 'YATTI'}"
            for x in son_kayitlar
        )
        mevcut_kurallar = "\n".join(hafiza.get("ogrenilen_kurallar", [])[-8:])

        prompt = (
            "Sen kendi kendini gelistiren bir Spor Analiz Yapay Zekasisin.\n"
            f"Son 15 tahmin sonucun:\n{ozet_metin}\n\n"
            f"Mevcut Kurallarin:\n{mevcut_kurallar}\n\n"
            "Gorevin: Yatan tahminlere bakarak kendine TEK CUMLELIK, somut ve yeni bir 'Kendi Kendini Duzeltme Kurali' yaz. Sadece yeni kurali yaz."
        )

        yeni_kural = self._ai_sor(prompt, max_tokens=120)
        kurallar = hafiza.get("ogrenilen_kurallar", [])
        if yeni_kural and len(yeni_kural) > 10 and not yeni_kural.startswith("⚠️"):
            kurallar.append(f"[{bugun_str}] {yeni_kural}")

        yeni_versiyon = hafiza.get("versiyon", 1) + 1
        hafiza["versiyon"] = yeni_versiyon
        hafiza["son_guncelleme"] = bugun_str
        hafiza["ogrenilen_kurallar"] = kurallar[-25:]
        hafiza["lig_ayarlari"] = yeni_lig_ayarlari

        with open(self.evrim_dosya, "w", encoding="utf-8") as f:
            json.dump(hafiza, f, ensure_ascii=False, indent=2)

        return f"🧬 AI SISTEM KENDINI GUNCELLEDI (v{yeni_versiyon}.0)\n📌 Yeni Ogrenilen Kural: {yeni_kural}"

    def _oran_coz(self, rec_str):
        try:
            parcalar = [int(x) for x in str(rec_str).split("-") if x.strip().isdigit()]
            toplam = sum(parcalar)
            if len(parcalar) >= 2 and toplam > 0:
                return (parcalar[0] + 2) / (toplam + 4)
        except Exception:
            pass
        return 0.50
    def mac_deger_analizi(
        self,
        spor_turu,
        lig_adi,
        ev_ad,
        dep_ad,
        ev_rec="1-1",
        dep_rec="1-1",
        ev_eksik_puan=0,
        dep_eksik_puan=0,
        piyasa_barem=0.0,
        piyasa_handikap="",
        state="pre",
        ev_skor=0,
        dep_skor=0,
        detay_sure="",
        ev_yorgun=False,
        dep_yorgun=False,
        piyasa_tuzak_notu="",
        kotu_hava=False,
    ):
        ev_guc = self._oran_coz(ev_rec)
        dep_guc = self._oran_coz(dep_rec)

        hafiza = self._evrim_hafizasi_oku()
        kalibrasyon_puani = hafiza.get("lig_ayarlari", {}).get(lig_adi, 0)
        versiyon = hafiza.get("versiyon", 1)

        ev_avantaj = 0.05 if spor_turu == "Futbol" else 0.04
        ev_yorgun_ceza = 0.09 if ev_yorgun else 0.0
        dep_yorgun_ceza = 0.11 if dep_yorgun else 0.0

        ev_net = max(0.08, min(0.92, ev_guc + ev_avantaj - (ev_eksik_puan * 0.025) - ev_yorgun_ceza))
        dep_net = max(0.08, min(0.92, dep_guc - (dep_eksik_puan * 0.025) - dep_yorgun_ceza))

        if state == "in":
            fark = ev_skor - dep_skor
            if spor_turu == "Futbol":
                ev_net = max(0.05, min(0.95, ev_net + (fark * 0.16)))
                dep_net = max(0.05, min(0.95, dep_net - (fark * 0.16)))
            else:
                ev_net = max(0.05, min(0.95, ev_net + (fark * 0.022)))
                dep_net = max(0.05, min(0.95, dep_net - (fark * 0.022)))

        guc_farki = ev_net - dep_net
        abs_fark = abs(guc_farki)
        piyasa_var = bool(piyasa_barem and float(piyasa_barem) > 0)

        tuzak_notu = ""
        if spor_turu == "Futbol":
            if guc_farki >= 0.24:
                ana_tercih = f"{ev_ad} Kazanir (MS 1)"
                ham_guven = int(60 + abs_fark * 42)
            elif guc_farki <= -0.24:
                ana_tercih = f"{dep_ad} Kazanir (MS 2)"
                ham_guven = int(59 + abs_fark * 42)
            elif guc_farki >= 0.14:
                ana_tercih = f"{ev_ad} Yenilmez (1X)"
                ham_guven = int(56 + abs_fark * 30)
            elif guc_farki <= -0.14:
                ana_tercih = f"{dep_ad} Yenilmez (X2)"
                ham_guven = int(55 + abs_fark * 30)
            else:
                ana_tercih = "PAS GEC (Dengeli Mac)"
                ham_guven = 48
                tuzak_notu = "Iki takim gucu birbirine cok yakin, taraf bahsi elendi."
        else:
            if guc_farki >= 0.22:
                ana_tercih = f"{ev_ad} Kazanir (MS 1)"
                ham_guven = int(61 + abs_fark * 45)
            elif guc_farki <= -0.22:
                ana_tercih = f"{dep_ad} Kazanir (MS 2)"
                ham_guven = int(60 + abs_fark * 45)
            else:
                ana_tercih = "PAS GEC (Dengeli / Riskli)"
                ham_guven = 48
                tuzak_notu = "Guc farki yetersiz, surpriz riski nedeniyle taraf elendi."

        if not piyasa_var and state != "in" and ham_guven > 68:
            ham_guven = 68

        guven = max(45, min(88, ham_guven + kalibrasyon_puani))
        if kalibrasyon_puani <= -8 and not tuzak_notu:
            tuzak_notu = f"Oto-Evrim(v{versiyon}.0): Bu ligde son donemde dusuk isabet nedeniyle risk kirildi."
        if piyasa_tuzak_notu:
            tuzak_notu = f"PIYASA TUZAGI: {piyasa_tuzak_notu}"
        if ev_yorgun and guc_farki > 0:
            tuzak_notu = f"YORGUNLUK ALARMI: {ev_ad} dun mac yapti (Back-to-Back), surpriz riski yuksek!"
            guven = max(45, guven - 8)
        elif dep_yorgun and guc_farki < 0:
            tuzak_notu = f"YORGUNLUK ALARMI: {dep_ad} dun mac yapti (Deplasman Back-to-Back), riskli!"
            guven = max(45, guven - 8)
        elif kotu_hava and spor_turu == "Futbol":
            tuzak_notu = "HAVA & ZEMIN UYARISI: Kotu hava kosullari nedeniyle UST yerine ALT odaklanilmali."

        toplam_skor = ev_skor + dep_skor
        if spor_turu == "Futbol":
            if state == "in":
                barem_tercih = f"Canli {toplam_skor + 0.5} UST"
                barem_guven = min(82, int(60 + (ev_net + dep_net) * 14))
            elif ev_net >= 0.58 and dep_net >= 0.54 and not kotu_hava:
                barem_tercih = "Toplam 2.5 UST"
                barem_guven = min(76, int(56 + (ev_net + dep_net) * 14))
            elif ev_net <= 0.42 and dep_net <= 0.42:
                barem_tercih = "Toplam 2.5 ALT"
                barem_guven = 68
            else:
                barem_tercih = "Barem Pas Gec (Gol Temposu Belirsiz)"
                barem_guven = 50
        else:
            ref_barem = float(piyasa_barem) if piyasa_var else (224.0 if "NBA" in lig_adi else 165.0)
            if state == "in" and toplam_skor > 0:
                top_dk = 48.0 if "NBA" in lig_adi else 40.0
                per_dk = 12.0 if "NBA" in lig_adi else 10.0
                s_alt = str(detay_sure).lower()
                oynanan_dk = top_dk * 0.5
                try:
                    kalan_p_dk = 0.0
                    m_saat = re.search(r"(\d{1,2}):(\d{2})", s_alt)
                    if m_saat:
                        kalan_p_dk = float(m_saat.group(1)) + (float(m_saat.group(2)) / 60.0)
                    if any(k in s_alt for k in ("half", "ht", "iy")):
                        oynanan_dk = per_dk * 2
                    elif any(k in s_alt for k in ("end of 1st", "1. ceyrek sonu")):
                        oynanan_dk = per_dk
                    elif any(k in s_alt for k in ("end of 3rd", "3. ceyrek sonu")):
                        oynanan_dk = per_dk * 3
                    elif any(k in s_alt for k in ("1st", "1p", "q1")):
                        oynanan_dk = max(2.0, per_dk - kalan_p_dk)
                    elif any(k in s_alt for k in ("2nd", "2p", "q2")):
                        oynanan_dk = (per_dk * 2) - kalan_p_dk
                    elif any(k in s_alt for k in ("3rd", "3p", "q3")):
                        oynanan_dk = (per_dk * 3) - kalan_p_dk
                    elif any(k in s_alt for k in ("4th", "4p", "q4", "ot")):
                        oynanan_dk = max(per_dk * 3.1, (per_dk * 4) - kalan_p_dk)
                except Exception:
                    oynanan_dk = top_dk * 0.5

                projeksiyon = round((toplam_skor / max(4.0, oynanan_dk)) * top_dk, 1)
                canli_hat = round(projeksiyon) - 0.5
                if projeksiyon >= ref_barem + 8:
                    barem_tercih = f"Canli {canli_hat} UST (Tempo Projeksiyonu: {projeksiyon})"
                    barem_guven = min(86, int(72 + (projeksiyon - ref_barem) * 0.6))
                elif projeksiyon <= ref_barem - 8:
                    barem_tercih = f"Canli {canli_hat} ALT (Tempo Projeksiyonu: {projeksiyon})"
                    barem_guven = min(85, int(72 + (ref_barem - projeksiyon) * 0.6))
                else:
                    yon_txt = "UST" if projeksiyon >= canli_hat else "ALT"
                    barem_tercih = f"Canli {canli_hat} {yon_txt} (Projeksiyon: {projeksiyon})"
                    barem_guven = 66
            elif piyasa_var:
                barem_tercih = f"Piyasa Baremi: {ref_barem}"
                barem_guven = 67
            else:
                barem_tercih = "Barem Pas Gec (Acilis Baremi Yok)"
                barem_guven = 50

        pas_mi = "PAS GEC" in ana_tercih
        ham_puan = (guven / 10.0) - (0.8 if tuzak_notu else 0.0) - (1.8 if pas_mi else 0.0)
        deger_puani = round(min(9.5, max(3.5, ham_puan)), 1)

        return {
            "ana_tercih": ana_tercih,
            "guven": guven,
            "barem_tercih": barem_tercih,
            "barem_guven": barem_guven,
            "deger_puani": deger_puani,
            "tuzak_notu": tuzak_notu,
            "ev_guc_yuzde": int(ev_net * 100),
            "dep_guc_yuzde": int(dep_net * 100),
        }
    def _karne_oz_ogrenme_ozeti(self, lig_adi):
        try:
            if not os.path.exists("haftalik_arsiv.json"):
                return "Henuz yeterli gecmis karne verisi yok."
            with open("haftalik_arsiv.json", "r", encoding="utf-8") as f:
                arsiv = json.load(f)
            if not arsiv:
                return "Henuz yeterli gecmis karne verisi yok."
            genel_top = len(arsiv)
            genel_hit = sum(1 for k in arsiv if k.get("tuttu"))
            lig_maclar = [k for k in arsiv if k.get("lig", "").lower() == str(lig_adi).lower()]
            yatan_ornekler = [
                f"{k.get('mac')} ({k.get('tahmin')} -> Skor {k.get('skor')})"
                for k in arsiv[-25:]
                if not k.get("tuttu")
            ][-3:]
            ozet = f"Genel AI Karnesi: {genel_top} macta {genel_hit} isabet (%{int((genel_hit / genel_top) * 100)}). "
            if lig_maclar:
                l_hit = sum(1 for k in lig_maclar if k.get("tuttu"))
                ozet += f"{lig_adi} ligi ozelinde {len(lig_maclar)} macta {l_hit} isabet (%{int((l_hit / len(lig_maclar)) * 100)}). "
            if yatan_ornekler:
                ozet += f"Son yatan tuzak ornekleri: {', '.join(yatan_ornekler)}."
            return ozet
        except Exception:
            return "Karne verisi okunamadi."

    def canli_web_istihbarati(self, ev_ad, dep_ad, spor_turu):
        bulgular = []
        try:
            from duckduckgo_search import DDGS
            if spor_turu == "Basketbol":
                sorgular = [
                    f"{ev_ad} {dep_ad} starting lineup injury report ruled out",
                    f"{ev_ad} vs {dep_ad} ilk 5 sakatlik son dakika kadro",
                    f"{ev_ad} {dep_ad} back to back fatigue pace report",
                ]
            else:
                sorgular = [
                    f"{ev_ad} {dep_ad} resmi ilk 11 yedek sakat cezali kadro",
                    f"{ev_ad} vs {dep_ad} confirmed starting XI bench injury lineup",
                    f"{ev_ad} {dep_ad} maci hakemi hava durumu fikstur yogunlugu",
                ]
            with DDGS() as ddgs:
                for q in sorgular:
                    sonuclar = list(ddgs.text(q, max_results=1))
                    for s in sonuclar:
                        baslik = s.get("title", "")
                        ozet = s.get("body", "")
                        if baslik or ozet:
                            bulgular.append(f"- {baslik}: {ozet[:175]}")
        except Exception:
            pass
        return "\n".join(bulgular[:7]) if bulgular else "Canli web aramasinda ek son dakika kadro/ilk 11 haberi bulunamadi."

    def ai_karar_ve_onay(self, spor_turu, lig_adi, ev_ad, dep_ad, analiz_ozeti, saha_verisi="", yol="", event_id=""):
        hakem_bilgi = ""
        try:
            import hakem_analiz as _hk_ana
            hakem_bilgi = _hk_ana.mac_hakem_verisi_cek(
                "https://espn.com",
                yol,
                event_id,
                {"User-Agent": "Mozilla/5.0"},
                ev_ad,
                dep_ad,
            )
        except Exception:
            pass

        hafiza = self._evrim_hafizasi_oku()
        ogrenilenler = hafiza.get("ogrenilen_kurallar", [])[-5:]
        kural_metni = "\n".join(ogrenilenler) if ogrenilenler else "Henuz ek ozel kural yok."
        karne_dersi = self._karne_oz_ogrenme_ozeti(lig_adi)
        web_istihbarat = self.canli_web_istihbarati(ev_ad, dep_ad, spor_turu)

        oran_metni = "Bu mac icin canli piyasa orani cekilemedi."
        try:
            from oran_motoru import mac_oran_bul
            o_veri = mac_oran_bul(lig_adi, ev_ad, dep_ad)
            if o_veri:
                msx_yazi = f" | MS X: {o_veri['msx']}" if o_veri.get("msx", 0) > 0 else ""
                barem_yazi = (
                    f" | Acilan Barem: {o_veri['barem']} (Ust: {o_veri['ust']} / Alt: {o_veri['alt']})"
                    if o_veri.get("barem", 0) > 0
                    else ""
                )
                hdp_yazi = f" | Handikap: {o_veri['handikap']}" if o_veri.get("handikap", 0) != 0 else ""
                oran_metni = f"GERCEK BAHIS SIRKETI ORANLARI -> MS 1: {o_veri['ms1']}{msx_yazi} | MS 2: {o_veri['ms2']}{barem_yazi}{hdp_yazi}"
        except Exception:
            pass

        prompt = (
            f"Sen v{hafiza.get('versiyon', 1)}.0 {spor_turu} Bas Analistisin.\n"
            f"Mac: [{lig_adi}] {ev_ad} vs {dep_ad}\n"
            f"{oran_metni}\n"
            f"Mac Durumu & Ozet: {analiz_ozeti}\n"
            f"Saha & Skor Verisi: {saha_verisi}\n"
            f"Karne Dersi: {karne_dersi}\n"
            f"Resmi Hakem & Istihbarat Verisi:\n{hakem_bilgi}\n{web_istihbarat}\n"
            "HAKEM KURALI: Yukarida resmi hakem ismi varsa o hakemin duduk sikligi, faul/serbest atis veya kart/tempo karakterini mutlaka analiz et; hakem ismi yoksa ASLA hakem ismi uydurma.\n"
            f"Kurallar:\n{kural_metni}\n"
            "Piyasa verilerinin hem mac oncesi hem canli olarak gosterdigi yukaridaki GERCEK SECENEKLERI VE DEGERLERI (MS 1/X/2, acilan barem, ust/alt ve handikap) "
            "macin mevcut skoru, dakikasi, resmi ilk 11/ilk 5, sakatlik ve karne dersleriyle tek tek suzerek "
            "gerceklesme ihtimali en yuksek ve en mantikli TEK ISTATISTIKSEL TERCIHI belirle. TAM OLARAK su 3 kisa maddede Turkce rapor ver:\n"
            "• ANA KARAR: (Secenekler icinden suzulen en guclu tek istatistiksel sonuc tercihi ve piyasa degeri)\n"
            "🕵️ İSTİHBARAT & ORAN SÜZME ANALİZİ: (Acilan oranlar/baremler neden bu secenege elendi + ilk 11/sakatlik/skor kaniti - 1-2 cumle)\n"
            "⚠️ KRİTİK RİSK: (En somut tehlike)"
        )
        return f"⚖️ HAKEM DURUMU: {hakem_bilgi}\n\n" + str(self._ai_sor(prompt, max_tokens=450))
