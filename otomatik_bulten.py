import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
import requests
from analiz_motoru import PusulaAnalizBeyni
from ortak_beyin import lig_basari_bonusu_getir, sharp_piyasa_durumu_getir

try:
    from google import genai
    GEMINI_AKTIF = True
except Exception:
    GEMINI_AKTIF = False

TG_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_KEY", "").strip()
GROQ_KEY = os.environ.get("GROQ_KEY", "").strip()
WORKER_KV_URL = "https://workers.dev"

beyin = PusulaAnalizBeyni(gemini_key=GEMINI_KEY, groq_key=GROQ_KEY)
suan_tr = datetime.now(timezone(timedelta(hours=3)))
tarih = suan_tr.strftime("%Y%m%d")
tarih_guzel = suan_tr.strftime("%d.%m.%Y")

URL_BASI = "https://espn.com"
BASLIKLAR = {"User-Agent": "Mozilla/5.0"}

TUM_LIGLER = {
    "Futbol": {
        "Turkiye Super Lig": "soccer/tur.1",
        "Sampiyonlar Ligi": "soccer/uefa.champions",
        "Avrupa Ligi": "soccer/uefa.europa",
        "Konferans Ligi": "soccer/uefa.europa.conf",
        "Ingiltere Premier League": "soccer/eng.1",
        "Ispanya La Liga": "soccer/esp.1",
        "Italya Serie A": "soccer/ita.1",
        "Almanya Bundesliga": "soccer/ger.1",
        "Fransa Ligue 1": "soccer/fra.1",
        "Hollanda Eredivisie": "soccer/ned.1",
        "Belcika Pro League": "soccer/bel.1",
        "Portekiz Primeira Liga": "soccer/por.1",
        "Almanya DFB-Pokal": "soccer/ger.dfb_pokal",
        "Ispanya Kral Kupasi": "soccer/esp.copa_del_rey",
        "Italya Kupasi": "soccer/ita.coppa_italia",
        "Hollanda KNVB Kupasi": "soccer/ned.cup",
        "Ingiltere FA Cup": "soccer/eng.fa",
        "Ingiltere Lig Kupasi": "soccer/eng.league_cup",
        "Fransa Kupasi": "soccer/fra.coupe_de_france",
        "Portekiz Kupasi": "soccer/por.taca.portugal",
        "Belcika Kupasi": "soccer/bel.cup",
        "Turkiye Kupasi": "soccer/tur.cup",
    },
    "Basketbol": {
        "NBA": "basketball/nba",
        "EuroLeague": "euroleague_resmi",
    },
}


def telegram_gonder(mesaj, parse_mode=None):
    if not TG_TOKEN or not TG_CHAT_ID or not mesaj:
        return
    try:
        tg_adres = f"https://telegram.org{TG_TOKEN}/sendMessage"
        payload = {"chat_id": TG_CHAT_ID, "text": mesaj}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        requests.post(tg_adres, data=payload, timeout=10)
    except Exception:
        pass


def kv_karne_gonder(kv_veri):
    if not kv_veri:
        return
    try:
        requests.post(WORKER_KV_URL, json={"karne_kaydet": kv_veri}, timeout=8)
    except Exception:
        pass


def _el_get(t):
    ev = []
    try:
        h = {"User-Agent": "Mozilla/5.0", "Accept": "application/xml, text/xml"}
        yil = int(t[:4])
        ay = int(t[4:6])
        sezon_kodu = f"E{yil if ay >= 8 else yil - 1}"
        el_host = "https://euroleague.net"

        win_map, loss_map, res_map = {}, {}, {}
        try:
            r_res = requests.get(f"{el_host}results?seasonCode={sezon_kodu}", headers=h, timeout=8)
            for g in ET.fromstring(r_res.content).findall(".//game"):
                gc = g.findtext("gamecode", "").strip().replace(f"{sezon_kodu}_", "")
                t1 = g.findtext("hometeam", "").strip()
                t2 = g.findtext("awayteam", "").strip()
                hs = int(g.findtext("homescore", "0") or 0)
                ds = int(g.findtext("awayscore", "0") or 0)
                played = g.findtext("played", "false").lower() == "true"
                if gc:
                    res_map[gc] = {"hs": str(hs), "ds": str(ds), "state": "post" if played else "pre"}
                if played and (hs > 0 or ds > 0):
                    if hs > ds:
                        win_map[t1] = win_map.get(t1, 0) + 1
                        loss_map[t2] = loss_map.get(t2, 0) + 1
                    else:
                        win_map[t2] = win_map.get(t2, 0) + 1
                        loss_map[t1] = loss_map.get(t1, 0) + 1
        except Exception:
            pass

        r_sch = requests.get(f"{el_host}schedules?seasonCode={sezon_kodu}", headers=h, timeout=8)
        for i in ET.fromstring(r_sch.content).findall(".//item"):
            d_raw = i.findtext("date", "").strip()
            if not d_raw:
                continue
            if datetime.strptime(d_raw, "%b %d, %Y").strftime("%Y%m%d") == t:
                h_ad = i.findtext("hometeam", "").strip()
                a_ad = i.findtext("awayteam", "").strip()
                s_time = i.findtext("startime", "20:00").strip()
                gc = i.findtext("gamecode", "").strip().replace(f"{sezon_kodu}_", "")
                info = res_map.get(gc, {"hs": "0", "ds": "0", "state": "pre"})
                ev_r = f"{win_map.get(h_ad, 0)}-{loss_map.get(h_ad, 0)}"
                dep_r = f"{win_map.get(a_ad, 0)}-{loss_map.get(a_ad, 0)}"
                ev.append({
                    "id": gc,
                    "date": (datetime.strptime(f"{d_raw} {s_time}", "%b %d, %Y %H:%M") - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "status": {"type": {"state": info["state"], "shortDetail": s_time}},
                    "competitions": [{
                        "status": {"type": {"state": info["state"], "shortDetail": s_time}},
                        "competitors": [
                            {"homeAway": "home", "team": {"displayName": h_ad}, "score": info["hs"], "records": [{"summary": ev_r}]},
                            {"homeAway": "away", "team": {"displayName": a_ad}, "score": info["ds"], "records": [{"summary": dep_r}]},
                        ],
                    }],
                })
    except Exception:
        pass
    return {"events": ev}


def en_guclu_tahmini_bul(ev_ad, dep_ad, ev_rec, dep_rec, spor_turu, lig_adi):
    try:
        from mimari_5katman import bes_katman_analiz
        odds_k = os.environ.get("ODDS_API_KEY", "").strip()
        r5 = bes_katman_analiz(spor_turu, lig_adi, ev_ad, dep_ad, ev_rec, dep_rec, state="pre", odds_api_key=odds_k)
        if isinstance(r5, dict):
            tercih = str(r5.get("ana_tercih") or "")
            karar = str(r5.get("karar_etiket") or "")
            if "PAS GEC" in tercih or "ASKIDA" in karar:
                return tercih, 45, karar
            guven = int(r5.get("guven") or 60)
            etiket = f"{karar} | {r5.get('oran_sutun', '')} | {r5.get('ev_sutun', '')} | {r5.get('barem_tercih', '')}"
            return tercih, guven, etiket
    except Exception:
        pass
    try:
        rapor = beyin.mac_deger_analizi(spor_turu=spor_turu, lig_adi=lig_adi, ev_ad=ev_ad, dep_ad=dep_ad, ev_rec=ev_rec, dep_rec=dep_rec, state="pre")
        guven = rapor["guven"] if not rapor["tuzak_notu"] else 55
        etiket = f"Deger: {rapor['deger_puani']}/10"
        return rapor["ana_tercih"], guven, etiket
    except Exception:
        return "Form Analizi", 55, ""


YILDIZLAR = (
    "Giannis", "Jokic", "Doncic", "Tatum", "Curry", "LeBron", "Durant", "Embiid", "Shai", "Edwards",
    "Brunson", "Mitchell", "Booker", "Davis", "Wembanyama", "Sengun", "Larkin", "Vezenkov", "Tavares",
    "Campazzo", "Hezonja", "Lessort", "Nunn", "Sloukas", "Icardi", "Osimhen", "Dzeko", "Tadic", "Immobile",
    "Rafa", "Haaland", "Salah", "Mbappe", "Vinicius", "Bellingham", "Kane", "Yamal", "Lewandowski", "Palmer", "Saka",
)


def piyasa_ve_sakatlik_kontrol(lig_yolu, mac_id):
    sakat_ceza = 0
    sakat_notlar = []
    piyasa_ozet = ""
    hava_uyari = ""
    if lig_yolu == "euroleague_resmi" or "/" not in lig_yolu or not mac_id:
        return sakat_ceza, sakat_notlar, piyasa_ozet, hava_uyari
    try:
        j = requests.get(f"{URL_BASI}{lig_yolu}/summary?event={mac_id}", headers=BASLIKLAR, timeout=6).json()
        for grp in j.get("injuries", []):
            t_ad = grp.get("team", {}).get("displayName", "")
            for inj in grp.get("injuries", []):
                durum = inj.get("status", "")
                oyuncu = inj.get("athlete", {}).get("displayName", "")
                if durum in ("Out", "Doubtful") and oyuncu:
                    if any(y.lower() in oyuncu.lower() for y in YILDIZLAR):
                        sakat_ceza += 8
                        sakat_notlar.append(f"{t_ad}: {oyuncu} ({durum})")
                    else:
                        sakat_ceza += 2
        for p in j.get("pickcenter", [])[:1]:
            ou = p.get("overUnder", "")
            det = p.get("details", "")
            if ou or det:
                piyasa_ozet = f"Piyasa: {det} | Barem: {ou}"

        w_obj = j.get("gameInfo", {}).get("weather", {})
        w_durum = str(w_obj.get("displayValue", "")).lower()
        if any(k in w_durum for k in ("rain", "storm", "snow", "heavy", "wind")):
            hava_uyari = f"Agir Hava/Zemin ({w_obj.get('displayValue', '')})"
    except Exception:
        pass
    return sakat_ceza, sakat_notlar[:3], piyasa_ozet, hava_uyari
    def hakem_ai_tuzak_ele(aday_listesi):
    if not aday_listesi:
        return aday_listesi
    aday_metin = "\n".join(
        f"- ID:{m['id']} | [{m['lig']}] {m['mac']} -> {m['tahmin']} (Guven:%{m['guven']}) | {m.get('piyasa', '')} | Eksikler: {', '.join(m.get('eksikler', [])) or 'Yok'}"
        for m in aday_listesi
    )
    soru = (
        "Sen profesyonel bir spor risk analistisin. Asagidaki mac adaylarini incele. "
        "Yildiz eksigi olan, tuzak olabilecek veya piyasa cizgisiyle celisen maclari ELE. "
        "Sadece en saglam, en dusuk riskli EN FAZLA 4 macin ID numarasini ve her biri icin 1 cumlelik secim gerekcesini yaz.\n"
        "Format TAM OLARAK soyle olsun:\n"
        "ID:12345 | Gerekce: ...\n\n"
        f"Adaylar:\n{aday_metin}"
    )
    yanit_metin = ""
    if GEMINI_AKTIF and GEMINI_KEY:
        try:
            client = genai.Client(api_key=GEMINI_KEY, http_options={"api_version": "v1beta"})
            for m_ad in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
                try:
                    y = client.models.generate_content(model=m_ad, contents=soru)
                    if y and y.text:
                        yanit_metin = y.text.strip()
                        break
                except Exception:
                    continue
        except Exception:
            pass

    if not yanit_metin:
        return aday_listesi[:4]

    secilenler = []
    for satir in yanit_metin.splitlines():
        if "ID:" in satir:
            for aday in aday_listesi:
                if f"ID:{aday['id']}" in satir and aday not in secilenler:
                    gerekce = satir.split("Gerekce:")[-1].strip() if "Gerekce:" in satir else ""
                    aday["ai_gerekce"] = gerekce
                    secilenler.append(aday)
    return secilenler[:4] if secilenler else aday_listesi[:4]


def bulten_olustur_ve_gonder():
    firsatlar = []
    for s_adi, lig_sozluk in TUM_LIGLER.items():
        for l_adi, l_yolu in lig_sozluk.items():
            try:
                resp = (
                    _el_get(tarih)
                    if l_yolu == "euroleague_resmi"
                    else requests.get(f"{URL_BASI}{l_yolu}/scoreboard?dates={tarih}", headers=BASLIKLAR, timeout=8).json()
                )
                for ev in resp.get("events", []):
                    comp = (ev.get("competitions") or [{}])[0]
                    t_list = comp.get("competitors") or []
                    if len(t_list) < 2:
                        continue
                    ev_t = next((t for t in t_list if t.get("homeAway") == "home"), t_list[0])
                    dep_t = next((t for t in t_list if t.get("homeAway") == "away"), t_list[1])
                    ev_ad, dep_ad = ev_t["team"]["displayName"], dep_t["team"]["displayName"]
                    ev_r = (ev_t.get("records") or [{}])[0].get("summary", "1-1")
                    dep_r = (dep_t.get("records") or [{}])[0].get("summary", "1-1")
                    saat = ev.get("status", {}).get("type", {}).get("shortDetail", "")
                    mac_id = str(ev.get("id", ""))
                    tahmin, guven, deger = en_guclu_tahmini_bul(ev_ad, dep_ad, ev_r, dep_r, s_adi, l_adi)
                    firsatlar.append({
                        "id": mac_id,
                        "yol": l_yolu,
                        "tarih": tarih,
                        "tarih_guzel": tarih_guzel,
                        "lig": l_adi,
                        "ev": ev_ad,
                        "dep": dep_ad,
                        "mac": f"{ev_ad} - {dep_ad}",
                        "saat": saat,
                        "tahmin": tahmin,
                        "guven": guven,
                        "deger": deger,
                    })
            except Exception:
                pass

    en_guclu_adaylar = sorted(firsatlar, key=lambda x: x["guven"], reverse=True)[:10]
    filtrelenmis_adaylar = []
    for aday in en_guclu_adaylar:
        ceza, eksikler, piyasa, hava = piyasa_ve_sakatlik_kontrol(aday["yol"], aday["id"])
        if hava and "UST" in aday["tahmin"]:
            aday["tahmin"] = "Toplam 2.5 ALT"
            piyasa = f"{piyasa} | {hava}" if piyasa else f"{hava}"
        lig_bonus = lig_basari_bonusu_getir(aday["lig"])
        sharp_bonus, sharp_not = sharp_piyasa_durumu_getir(aday["id"])
        aday["guven"] = max(50, min(96, aday["guven"] - ceza + lig_bonus + sharp_bonus))
        if sharp_not:
            piyasa = f"{piyasa} | {sharp_not}" if piyasa else f"{sharp_not}"
        aday["eksikler"] = eksikler
        aday["piyasa"] = piyasa
        if aday["guven"] >= 62:
            filtrelenmis_adaylar.append(aday)

    en_iyiler = hakem_ai_tuzak_ele(sorted(filtrelenmis_adaylar, key=lambda x: x["guven"], reverse=True)[:8])
    with open("son_bulten.json", "w", encoding="utf-8") as f:
        json.dump(en_iyiler, f, ensure_ascii=False, indent=2)

    if not en_iyiler:
        mesaj = f"📅 {tarih_guzel} PusulaSpor Akilli Filtre Bulteni\nBugun tuzak filtresini gecen yuksek guvenli mac bulunamadi."
    else:
        satirlar = [f"🏆 {tarih_guzel} PUSULASPOR AKILLI FILTRE BANKOLARI\n"]
        for idx, m in enumerate(en_iyiler, 1):
            etiket_ek = f" | {m['deger']}" if m.get("deger") else ""
            gerekce_ek = f"\n   🧠 Hakem AI: {m['ai_gerekce']}" if m.get("ai_gerekce") else ""
            piyasa_ek = f"\n   💰 {m['piyasa']}" if m.get("piyasa") else ""
            satirlar.append(
                f"{idx}. [{m['lig']}] {m['mac']} ({m['saat']})\n"
                f"   👉 Tahmin: {m['tahmin']} (Net Guven: %{m['guven']}){etiket_ek}{piyasa_ek}{gerekce_ek}"
            )
        mesaj = "\n".join(satirlar)
    telegram_gonder(mesaj)
    def sonuc_raporu_kontrol_et():
    if not os.path.exists("son_bulten.json"):
        return
    with open("son_bulten.json", "r", encoding="utf-8") as f:
        kayitli_maclar = json.load(f)

    if not kayitli_maclar or not isinstance(kayitli_maclar, list):
        return

    arsiv = []
    if os.path.exists("haftalik_arsiv.json"):
        try:
            with open("haftalik_arsiv.json", "r", encoding="utf-8") as f:
                arsiv = json.load(f)
        except Exception:
            arsiv = []

    rapor_tarih = kayitli_maclar[0].get("tarih_guzel", tarih_guzel)
    satirlar = [f"📊 {rapor_tarih} PUSULASPOR AI GECE SONUC KARNESI\n"]
    tuttu_sayisi = 0
    biten_sayisi = 0

    for idx, m in enumerate(kayitli_maclar, 1):
        ev_s, dep_s, st_code = 0, 0, "pre"
        try:
            resp = (
                _el_get(m["tarih"])
                if m["yol"] == "euroleague_resmi"
                else requests.get(f"{URL_BASI}{m['yol']}/scoreboard?dates={m['tarih']}", headers=BASLIKLAR, timeout=8).json()
            )
            for ev in resp.get("events", []):
                if str(ev.get("id", "")) == str(m["id"]):
                    st_code = ev.get("status", {}).get("type", {}).get("state", "pre")
                    comp = (ev.get("competitions") or [{}])[0]
                    for t_obj in comp.get("competitors", []):
                        if t_obj.get("homeAway") == "home":
                            ev_s = int(float(t_obj.get("score", 0) or 0))
                        else:
                            dep_s = int(float(t_obj.get("score", 0) or 0))
                    break
        except Exception:
            pass

        if st_code != "post":
            satirlar.append(f"{idx}. [{m['lig']}] {m['mac']}\n   ⏳ Mac Henuz Tamamlanmadi ({ev_s}-{dep_s})")
            continue

        biten_sayisi += 1
        t = m["tahmin"]
        top_s = ev_s + dep_s
        tuttu = False

        if "(MS 1)" in t and ev_s > dep_s:
            tuttu = True
        elif "(MS 2)" in t and dep_s > ev_s:
            tuttu = True
        elif "(MS 0)" in t and ev_s >= dep_s:
            tuttu = True
        elif "1X" in t and ev_s >= dep_s:
            tuttu = True
        elif "X2" in t and dep_s >= ev_s:
            tuttu = True
        elif "KG VAR" in t and ev_s > 0 and dep_s > 0:
            tuttu = True
        elif "UST" in t:
            barem = float(next((x for x in t.replace("(", " ").split() if "." in x and x.replace(".", "", 1).isdigit()), 2.5))
            hedef = ev_s if t.startswith(m["ev"]) else (dep_s if t.startswith(m["dep"]) else top_s)
            if hedef > barem:
                tuttu = True
        elif "ALT" in t:
            barem = float(next((x for x in t.replace("(", " ").split() if "." in x and x.replace(".", "", 1).isdigit()), 2.5))
            hedef = ev_s if t.startswith(m["ev"]) else (dep_s if t.startswith(m["dep"]) else top_s)
            if hedef < barem:
                tuttu = True

        if tuttu:
            tuttu_sayisi += 1
            ikon = "✅ TUTTU"
        else:
            ikon = "❌ YATTI"

        arsiv.append({"tarih": rapor_tarih, "lig": m["lig"], "mac": m["mac"], "tahmin": t, "skor": f"{ev_s}-{dep_s}", "tuttu": tuttu})
        satirlar.append(f"{idx}. [{m['lig']}] {m['mac']} -> Skor: {ev_s}-{dep_s}\n   🎯 {t} | {ikon}")

    with open("haftalik_arsiv.json", "w", encoding="utf-8") as f:
        json.dump(arsiv[-70:], f, ensure_ascii=False, indent=2)

    if biten_sayisi > 0:
        oran = int((tuttu_sayisi / biten_sayisi) * 100)
        satirlar.append(f"\n📈 GENEL BASARI: {biten_sayisi} Macta {tuttu_sayisi} Isabet (%{oran})")
    telegram_gonder("\n".join(satirlar))

    if suan_tr.weekday() == 0 and len(arsiv) >= 5:
        lig_ozet = {}
        for kayit in arsiv[-35:]:
            l_ad = kayit["lig"]
            if l_ad not in lig_ozet:
                lig_ozet[l_ad] = {"top": 0, "hit": 0}
            lig_ozet[l_ad]["top"] += 1
            if kayit["tuttu"]:
                lig_ozet[l_ad]["hit"] += 1
        h_satir = ["🏅 HAFTALIK LIG BAZLI BASARI KARNESI\n"]
        for l_ad, v in lig_ozet.items():
            yuzde = int((v["hit"] / v["top"]) * 100)
            h_satir.append(f"• {l_ad}: {v['top']} Macta {v['hit']} Isabet (%{yuzde})")
        telegram_gonder("\n".join(h_satir))

    evrim_raporu = beyin.gece_kendini_gelistir()
    if evrim_raporu:
        try:
            v_yol = "sistem_versiyon.json"
            sv = json.load(open(v_yol, "r", encoding="utf-8")) if os.path.exists(v_yol) else {"surum": 1.0, "esik": 62}
            if os.path.exists("haftalik_arsiv.json"):
                son_kayitlar = json.load(open("haftalik_arsiv.json", "r", encoding="utf-8"))[-25:]
                if len(son_kayitlar) >= 8:
                    oran = sum(1 for x in son_kayitlar if x.get("tuttu")) / len(son_kayitlar)
                    yeni_esik = min(68, sv.get("esik", 62) + 2) if oran < 0.55 else (max(60, sv.get("esik", 62) - 1) if oran >= 0.68 else sv.get("esik", 62))
                    if yeni_esik != sv.get("esik", 62):
                        sv["surum"] = round(sv.get("surum", 1.0) + 0.1, 1)
                        sv["esik"] = yeni_esik
                        json.dump(sv, open(v_yol, "w", encoding="utf-8"))
                        telegram_gonder(f"🔄 SİSTEM v{sv['surum']} GÜNCELLEMESİ\nSon {len(son_kayitlar)} maçtaki %{int(oran*100)} başarı oranına göre güven barajı otomatik %{yeni_esik} olarak kalibre edildi.")
        except Exception:
            pass
        telegram_gonder(evrim_raporu)
        def canli_radar_tara():
    try:
        from mimari_5katman import _canli_saha_baski_getir
        tarih_bugun = datetime.now(timezone(timedelta(hours=3))).strftime("%Y%m%d")
        arsiv_alarm = json.load(open("canli_alarmlar.json", "r", encoding="utf-8")) if os.path.exists("canli_alarmlar.json") else []
        alarmlar = []
        for lig_ad, yol in TUM_LIGLER.get("Futbol", {}).items():
            r = requests.get(f"{URL_BASI}{yol}/scoreboard?dates={tarih_bugun}", headers=BASLIKLAR, timeout=5)
            if r.status_code != 200:
                continue
            for ev in (r.json().get("events") or []):
                comp = (ev.get("competitions") or [{}])[0]
                st_ad = ((comp.get("status") or {}).get("type") or {}).get("state", "")
                dk_str = str(((comp.get("status") or {}).get("type") or {}).get("shortDetail") or "")
                dk_num = int("".join(c for c in dk_str.split("+")[0] if c.isdigit()) or 0)
                mac_id = str(ev.get("id") or "")
                iy_pencere = 35 <= dk_num <= 45
                sy_pencere = 55 <= dk_num <= 82
                if st_ad != "in" or dk_num > 88:
                    continue
                taks = comp.get("competitors") or []
                if len(taks) < 2:
                    continue
                ev_t = next((t for t in taks if t.get("homeAway") == "home"), taks[0])
                dep_t = next((t for t in taks if t.get("homeAway") == "away"), taks[1])
                ev_ad = (ev_t.get("team") or {}).get("displayName", "Ev")
                dep_ad = (dep_t.get("team") or {}).get("displayName", "Dep")
                ev_sk, dep_sk = int(float(ev_t.get("score") or 0)), int(float(dep_t.get("score") or 0))
                sb = _canli_saha_baski_getir(lig_ad, ev_ad, dep_ad, tarih_bugun)
                if not sb:
                    continue
                ev_kk = int(sb.get("ev_kirmizi", 0))
                dep_kk = int(sb.get("dep_kirmizi", 0))
                if (ev_kk > 0 or dep_kk > 0) and f"{mac_id}_kk" not in arsiv_alarm:
                    kk_taraf = f"{ev_ad} ({ev_kk} KK)" if ev_kk > 0 else f"{dep_ad} ({dep_kk} KK)"
                    arsiv_alarm.append(f"{mac_id}_kk")
                    alarmlar.append(f"🟥 [KIRMIZI KART ALARMI] [{lig_ad}] {ev_ad} {ev_sk}-{dep_sk} {dep_ad} ({dk_str}) | Eksilen: {kk_taraf}")
                if mac_id in arsiv_alarm or (not iy_pencere and not sy_pencere):
                    continue
                top_isabet = int(sb.get("ev_isabet", 0)) + int(sb.get("dep_isabet", 0))
                top_korner = int(sb.get("ev_korner", 0)) + int(sb.get("dep_korner", 0))
                iy_sinyal = iy_pencere and (ev_sk == 0 and dep_sk == 0) and (top_isabet >= 4 or top_korner >= 5)
                sy_sinyal = sy_pencere and abs(ev_sk - dep_sk) <= 1 and (top_isabet >= 7 or top_korner >= 9)
                if iy_sinyal or sy_sinyal:
                    etiket = "🔥 [İY BASKI · 0-0]" if iy_pencere else "⚡ [2Y ABLUKA · GOL YAKIN]"
                    arsiv_alarm.append(mac_id)
                    alarmlar.append(f"{etiket} [{lig_ad}] {ev_ad} {ev_sk}-{dep_sk} {dep_ad} ({dk_str}) | 🎯 Şut: {top_isabet} · 🚩 Korner: {top_korner}")
        if alarmlar:
            with open("canli_alarmlar.json", "w", encoding="utf-8") as f:
                json.dump(arsiv_alarm[-150:], f)
            telegram_gonder("🚨 CANLI GOL & GERİ DÖNÜŞ RADARI (Spam Korumalı)\n\n" + "\n\n".join(alarmlar[:4]))
    except Exception:
        pass


def kuponlari_kontrol_et():
    try:
        if not os.path.exists("kayitli_kuponlar.json"):
            return
        kuponlar = json.load(open("kayitli_kuponlar.json", "r", encoding="utf-8"))
        degisti = False
        for kp in kuponlar:
            if kp.get("tamamlandi"):
                continue
            yatan, bitti_say, detaylar = 0, 0, []
            for m in kp.get("maclar", []):
                r = requests.get(f"{URL_BASI}{m.get('yol')}/summary?event={m.get('id')}", headers=BASLIKLAR, timeout=5)
                if r.status_code != 200:
                    continue
                comp = ((r.json().get("header") or {}).get("competitions") or [{}])[0]
                st_ad = ((comp.get("status") or {}).get("type") or {}).get("state", "pre")
                taks = comp.get("competitors") or []
                ev_s = int(float(next((t.get("score") for t in taks if t.get("homeAway") == "home"), 0) or 0))
                dep_s = int(float(next((t.get("score") for t in taks if t.get("homeAway") == "away"), 0) or 0))
                t = str(m.get("tahmin", ""))
                tuttu = (
                    (t == "MS 1" and ev_s > dep_s)
                    or (t == "MS 2" and dep_s > ev_s)
                    or (t == "MS 0" and ev_s == dep_s)
                    or ("UST" in t and (ev_s + dep_s) > float(next((x for x in t.split() if "." in x), 2.5)))
                    or ("ALT" in t and (ev_s + dep_s) < float(next((x for x in t.split() if "." in x), 2.5)))
                )
                if st_ad == "post":
                    bitti_say += 1
                    if not tuttu:
                        yatan += 1
                    detaylar.append(f"{'✅' if tuttu else '❌'} {m.get('ev')} {ev_s}-{dep_s} {m.get('dep')} ({t})")
                else:
                    detaylar.append(f"⏳ {m.get('ev')} {ev_s}-{dep_s} {m.get('dep')} ({t})")
            if yatan > 0 or (bitti_say == len(kp.get("maclar", [])) and bitti_say > 0):
                kp["tamamlandi"] = True
                degisti = True
                baslik = "🎉 KUPON KAZANDI!" if yatan == 0 else "❌ KUPON KAYBETTİ!"
                telegram_gonder(f"{baslik}\n\n" + "\n".join(detaylar))
        if degisti:
            json.dump(kuponlar[-20:], open("kayitli_kuponlar.json", "w", encoding="utf-8"))
    except Exception:
        pass
        def otonom_gunluk_tahmin_ve_komut_motoru():
    tr_now = datetime.now(timezone(timedelta(hours=3)))
    bugun_s = tr_now.strftime("%Y%m%d")
    kv = json.load(open("gunluk_performans_karne_v2.json", "r", encoding="utf-8")) if os.path.exists("gunluk_performans_karne_v2.json") else {}
    kv.setdefault("taraf", {}).setdefault(bugun_s, {})
    kv.setdefault("barem", {}).setdefault(bugun_s, {})
    try:
        for _k in list(kv["taraf"][bugun_s].keys()):
            if _k.startswith("HATA"):
                kv["taraf"][bugun_s].pop(_k, None)

        for sp_ad, lgs in TUM_LIGLER.items():
            for l_ad, yol in lgs.items():
                try:
                    r = _el_get(bugun_s) if yol == "euroleague_resmi" else requests.get(f"{URL_BASI}{yol}/scoreboard", params={"dates": bugun_s}, headers=BASLIKLAR, timeout=8).json()
                    for ev in (r.get("events") if isinstance(r, dict) else []):
                        if not isinstance(ev, dict):
                            continue
                        cmp = next((x for x in (ev.get("competitions") or []) if isinstance(x, dict)), None)
                        if not cmp:
                            continue
                        st = ((cmp.get("status") or {}).get("type") or {}).get("state", "pre")
                        if st != "pre":
                            continue
                        tks = [x for x in (cmp.get("competitors") or []) if isinstance(x, dict)]
                        if len(tks) < 2:
                            continue
                        ev_t = next((t for t in tks if t.get("homeAway") == "home"), tks[0])
                        dp_t = next((t for t in tks if t.get("homeAway") == "away"), tks[1])
                        ev_ad = (ev_t.get("team") or {}).get("displayName", "")
                        dp_ad = (dp_t.get("team") or {}).get("displayName", "")
                        if not ev_ad or not dp_ad:
                            continue
                        mac_ad = f"{ev_ad} vs {dp_ad}"
                        ev_rec = next((x.get("summary", "0-0") for x in (ev_t.get("records") or []) if isinstance(x, dict)), "0-0")
                        dp_rec = next((x.get("summary", "0-0") for x in (dp_t.get("records") or []) if isinstance(x, dict)), "0-0")
                        saat_tr = (datetime.fromisoformat(ev.get("date", "").replace("Z", "+00:00")) + timedelta(hours=3)).strftime("%H:%M")

                        rapor = beyin.mac_deger_analizi(spor_turu=sp_ad, lig_adi=l_ad, ev_ad=ev_ad, dep_ad=dp_ad, ev_rec=ev_rec, dep_rec=dp_rec, state="pre")
                        if not isinstance(rapor, dict):
                            rapor = {}
                        try:
                            import mimari_5katman as _m5
                            _ek = _m5.bes_katman_analiz(sp_ad, l_ad, ev_ad, dp_ad, ev_rec, dp_rec, state="pre", odds_api_key=os.environ.get("ODDS_API_KEY", "").strip())
                            if isinstance(_ek, dict):
                                rapor.update(_ek)
                        except Exception:
                            pass

                        tercih = str(rapor.get("ana_tercih") or "-")
                        barem = str(rapor.get("barem_tercih") or "-")
                        if tercih not in ("-", "", "None") and "PAS" not in tercih.upper() and mac_ad not in kv["taraf"][bugun_s]:
                            kv["taraf"][bugun_s][mac_ad] = {"spor": sp_ad, "saat": saat_tr, "mac": mac_ad, "tercih": tercih, "skor": "vs", "durum": "⏳ Bekliyor"}
                        if barem not in ("-", "", "None") and "PAS" not in barem.upper() and mac_ad not in kv["barem"][bugun_s]:
                            kv["barem"][bugun_s][mac_ad] = {"spor": sp_ad, "saat": saat_tr, "mac": mac_ad, "tercih": barem, "skor": "vs", "durum": "⏳ Bekliyor"}
                except Exception:
                    pass

        with open("gunluk_performans_karne_v2.json", "w", encoding="utf-8") as f:
            json.dump(kv, f, ensure_ascii=False, indent=2)
        kv_karne_gonder(kv)
    except Exception as _err:
        kv.setdefault("taraf", {}).setdefault(bugun_s, {})["HATA"] = {"spor": "Sistem", "saat": "00:00", "mac": "Kod Hatası", "tercih": str(_err)[:180], "skor": "-", "durum": "⚠️"}
        with open("gunluk_performans_karne_v2.json", "w", encoding="utf-8") as f:
            json.dump(kv, f, ensure_ascii=False, indent=2)
            def karne_otomatik_guncelle():
    try:
        if not os.path.exists("gunluk_performans_karne_v2.json"):
            return
        kv = json.load(open("gunluk_performans_karne_v2.json", "r", encoding="utf-8"))
        tr_now = datetime.now(timezone(timedelta(hours=3)))
        tarihler = [(tr_now - timedelta(days=1)).strftime("%Y%m%d"), tr_now.strftime("%Y%m%d")]
        if not any(v.get("durum") not in ("✅ TUTTU", "❌ YATTI") for k in ("taraf", "barem") for dt in tarihler for v in ((kv.get(k) or {}).get(dt) or {}).values()):
            return
        sonuc_harita = {}
        for sp, lgs in [
            ("soccer", ["eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "tur.1", "ned.1", "por.1", "bel.1", "uefa.champions", "uefa.europa"]),
            ("basketball", ["nba", "euroleague", "tur.1"]),
        ]:
            for lg in lgs:
                for dt in tarihler:
                    try:
                        r = requests.get(f"{URL_BASI}{sp}/{lg}/scoreboard", params={"dates": dt}, timeout=5).json()
                        for ev in r.get("events", []):
                            cmp = (ev.get("competitions") or [{}])[0]
                            st = ((cmp.get("status") or {}).get("type") or {}).get("state", "")
                            tks = cmp.get("competitors") or []
                            if len(tks) >= 2:
                                ev_t = next((t for t in tks if t.get("homeAway") == "home"), tks[0])
                                dp_t = next((t for t in tks if t.get("homeAway") == "away"), tks[1])
                                nm = f"{(ev_t.get('team') or {}).get('displayName', '')} vs {(dp_t.get('team') or {}).get('displayName', '')}"
                                sonuc_harita[nm] = (st, int(float(ev_t.get("score") or 0)), int(float(dp_t.get("score") or 0)))
                    except Exception:
                        pass
        deg = False
        for k in ("taraf", "barem"):
            for dt in tarihler:
                for m_ad, kayit in ((kv.get(k) or {}).get(dt) or {}).items():
                    if kayit.get("durum") in ("✅ TUTTU", "❌ YATTI") or m_ad not in sonuc_harita:
                        continue
                    st_b, es_b, ds_b = sonuc_harita[m_ad]
                    sk_b = f"{es_b}-{ds_b}"
                    if st_b == "post":
                        tp_b = kayit.get("tercih", "")
                        if k == "taraf":
                            ok_b = ("1X" in tp_b and es_b >= ds_b) or ("X2" in tp_b and ds_b >= es_b) or ("MS 1" in tp_b and es_b > ds_b) or ("MS 2" in tp_b and ds_b > es_b) or ("MS X" in tp_b and es_b == ds_b)
                        else:
                            lm_b = float(next((x for x in tp_b.replace("(", " ").split() if "." in x and x.replace(".", "", 1).isdigit()), 2.5))
                            ok_b = ((es_b + ds_b) > lm_b) if "UST" in tp_b else ((es_b + ds_b) < lm_b)
                        kayit["skor"], kayit["durum"], deg = sk_b, ("✅ TUTTU" if ok_b else "❌ YATTI"), True
                    elif st_b == "in" and kayit.get("skor") != sk_b:
                        kayit["skor"], kayit["durum"], deg = sk_b, f"⚡ Canlı ({sk_b})", True
        if deg:
            with open("gunluk_performans_karne_v2.json", "w", encoding="utf-8") as f:
                json.dump(kv, f, ensure_ascii=False, indent=2)
        kv_karne_gonder(kv)
    except Exception:
        pass


def rotasyon_ve_ilk11_uyarisi():
    try:
        kv = json.load(open("gunluk_performans_karne_v2.json", "r", encoding="utf-8")) if os.path.exists("gunluk_performans_karne_v2.json") else {}
        simdi_tr = datetime.now(timezone(timedelta(hours=3)))
        bugun_s = simdi_tr.strftime("%Y%m%d")
        hedefler = {}
        for kat in ("taraf", "barem"):
            for m_ad, kayit in ((kv.get(kat) or {}).get(bugun_s) or {}).items():
                if kayit.get("durum") == "⏳ Bekliyor" and ":" in str(kayit.get("saat", "")):
                    hedefler[m_ad] = kayit
        if not hedefler:
            return
        uyarilan = kv.setdefault("_rotasyon_uyarildi", {})
        deg = False
        for _sp_ad, lgs in TUM_LIGLER.items():
            for _l_ad, yol in lgs.items():
                if yol == "euroleague_resmi":
                    continue
                try:
                    r = requests.get(f"{URL_BASI}{yol}/scoreboard", params={"dates": bugun_s}, timeout=4).json()
                    for ev in r.get("events", []):
                        cmp = (ev.get("competitions") or [{}])[0]
                        tks = cmp.get("competitors") or []
                        if len(tks) < 2:
                            continue
                        ev_t = next((t for t in tks if t.get("homeAway") == "home"), tks[0])
                        dp_t = next((t for t in tks if t.get("homeAway") == "away"), tks[1])
                        m_ad = f"{(ev_t.get('team') or {}).get('displayName', '')} vs {(dp_t.get('team') or {}).get('displayName', '')}"
                        if m_ad not in hedefler or f"{bugun_s}_{m_ad}" in uyarilan:
                            continue
                        mac_dt = datetime.fromisoformat(str(ev.get("date", "")).replace("Z", "+00:00")) + timedelta(hours=3)
                        kalan_dk = int((mac_dt - simdi_tr).total_seconds() // 60)
                        if 10 <= kalan_dk <= 75:
                            sm = requests.get(f"{URL_BASI}{yol}/summary", params={"event": ev.get("id")}, timeout=4).json()
                            inj = sm.get("injuries") or []
                            ev_eks = len(inj[0].get("injuries") or []) if len(inj) > 0 else 0
                            dp_eks = len(inj[1].get("injuries") or []) if len(inj) > 1 else 0
                            rost = sm.get("rosters") or []
                            kadro_hazir = any(len(x.get("roster") or []) >= 5 for x in rost)
                            t_not = ((kv.get("taraf") or {}).get(bugun_s) or {}).get(m_ad, {}).get("tercih", "-")
                            b_not = ((kv.get("barem") or {}).get(bugun_s) or {}).get(m_ad, {}).get("tercih", "-")
                            msj = (
                                f"⏰ *MAÇ ÖNCESİ KADRO & ROTASYON KONTROLÜ ({kalan_dk} Dk Kala)*\n\n"
                                f"🏟️ *Maç:* {m_ad}\n"
                                f"🩺 *Eksik / Sakat Oyuncu:* Ev {ev_eks} - Dep {dp_eks}\n"
                                f"📋 *Resmi Kadro / İlk 11:* {'Yayınlandı ✅' if kadro_hazir else 'Henüz Bekleniyor'}\n"
                                f"🎯 *Kayıtlı Tercih:* {t_not} | {b_not}"
                            )
                            telegram_gonder(msj, parse_mode="Markdown")
                            uyarilan[f"{bugun_s}_{m_ad}"] = simdi_tr.strftime("%H:%M")
                            deg = True
                except Exception:
                    pass
        if deg:
            with open("gunluk_performans_karne_v2.json", "w", encoding="utf-8") as f:
                json.dump(kv, f, ensure_ascii=False, indent=2)
            kv_karne_gonder(kv)
    except Exception:
        pass


if __name__ == "__main__":
    komut = sys.argv[1] if len(sys.argv) > 1 else ""
    if komut == "gunluk":
        bulten_olustur_ve_gonder()
        sonuc_raporu_kontrol_et()
    elif komut == "canli":
        canli_radar_tara()
        kuponlari_kontrol_et()
        otonom_gunluk_tahmin_ve_komut_motoru()
        karne_otomatik_guncelle()
        rotasyon_ve_ilk11_uyarisi()
    else:
        bulten_olustur_ve_gonder()
        canli_radar_tara()
        kuponlari_kontrol_et()
