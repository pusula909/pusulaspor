import io
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
import pandas as pd
import requests
import streamlit as st
from analiz_motoru import PusulaAnalizBeyni

try:
    import winsound
    SES_AKTIF = True
except Exception:
    SES_AKTIF = False

try:
    from google import genai
    GEMINI_AKTIF = True
except Exception:
    GEMINI_AKTIF = False

st.set_page_config(page_title="AI Pro Spor Veri Merkezi", layout="wide")
st.markdown(
    '<style>.stApp{background-color:#F4F6F9!important}section[data-testid="stSidebar"]{background-color:#FFFFFF!important;border-right:2px solid #E2E8F0!important}h1{color:#0F172A!important;border-bottom:4px solid #DC2626;padding-bottom:8px;font-weight:900!important}h2,h3{color:#1E293B!important;background:#FFFFFF;border-left:5px solid #2563EB;padding:8px 14px;border-radius:6px;box-shadow:0 2px 6px rgba(0,0,0,0.05)}div[data-testid="stMetric"]{background:#FFFFFF!important;border:1px solid #E2E8F0!important;border-top:4px solid #16A34A!important;border-radius:12px!important;padding:15px!important;box-shadow:0 4px 12px rgba(0,0,0,0.06)!important}div[data-testid="stAlert"]{background:#EFF6FF!important;border:1px solid #BFDBFE!important;border-left:5px solid #2563EB!important;border-radius:10px!important}.stDownloadButton>button,.stButton>button{background:#DC2626!important;color:#FFFFFF!important;border-radius:8px!important;font-weight:700!important}</style>',
    unsafe_allow_html=True,
)
st.title("AI Pro Spor Veri Merkezi | Canli Analiz, Radar & Taktik Yorum")
st.markdown("<style>[data-testid='stAppViewContainer'], .stApp, div[data-stale='true'] { opacity: 1 !important; transition: none !important; }</style>", unsafe_allow_html=True)
@st.fragment(run_every=25)
def _canli_otomatik_tetik():
    import time as _t_canli
    if "_son_canli_t" not in st.session_state:
        st.session_state["_son_canli_t"] = _t_canli.time()
    elif _t_canli.time() - st.session_state["_son_canli_t"] >= 23:
        st.session_state["_son_canli_t"] = _t_canli.time()
        st.rerun(scope="app")
_canli_otomatik_tetik()

    
@st.cache_data(ttl=5, show_spinner=False)
def _el_get(t):
    ev = list()
    try:
        h = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/xml, text/xml",
        }
        yil = int(t[:4])
        ay = int(t[4:6])
        sezon_kodu = f"E{yil if ay >= 8 else yil - 1}"
        el_host = "https://api-live." + "euroleague.net/v1/"

        win_map, loss_map, results_map = {}, {}, {}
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
                    results_map[gc] = {"hs": str(hs), "ds": str(ds), "played": played}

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
        items = ET.fromstring(r_sch.content).findall(".//item")
        suan_tr = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)

        for i in items:
            d_raw = i.findtext("date", "").strip()
            if not d_raw:
                continue

            d_obj = datetime.strptime(d_raw, "%b %d, %Y")
            if d_obj.strftime("%Y%m%d") == t:
                h_ad = i.findtext("hometeam", "").strip()
                a_ad = i.findtext("awayteam", "").strip()
                s_time = i.findtext("startime", "20:00").strip()
                gc = i.findtext("gamecode", "").strip().replace(f"{sezon_kodu}_", "")

                hs, ds = "0", "0"
                st_code = "pre"
                detay = s_time
                ceyrekler_ev = list()
                ceyrekler_dep = list()

                if gc in results_map:
                    hs = results_map[gc]["hs"]
                    ds = results_map[gc]["ds"]
                    if results_map[gc]["played"]:
                        st_code = "post"
                        detay = "Tamamlandi"
                    elif int(hs) > 0 or int(ds) > 0:
                        st_code = "in"
                        detay = "Canli"

                if st_code == "pre":
                    try:
                        m_saat = datetime.strptime(f"{d_raw} {s_time}", "%b %d, %Y %H:%M") + timedelta(hours=2)
                        if m_saat <= suan_tr <= m_saat + timedelta(hours=3):
                            st_code = "in"
                            detay = "Canli Oynaniyor"
                    except Exception:
                        pass

                if st_code in ("in", "post") and gc:
                    try:
                        live_json_url = "https://live." + f"euroleague.net/api/Boxscore?gamecode={gc}&seasoncode={sezon_kodu}"
                        lj = requests.get(live_json_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6).json()
                        by_q = lj.get("ByQuarter", list())
                        if len(by_q) >= 2:
                            ev_q_dict = by_q.pop(0)
                            dep_q_dict = by_q.pop(0)
                            tot_a, tot_b = 0, 0
                            for q_idx in range(1, 5):
                                qa = ev_q_dict.get(f"Quarter{q_idx}")
                                qb = dep_q_dict.get(f"Quarter{q_idx}")
                                if qa is not None and qb is not None and (int(qa) > 0 or int(qb) > 0 or q_idx == 1):
                                    ceyrekler_ev.append({"value": str(qa), "displayValue": str(qa)})
                                    ceyrekler_dep.append({"value": str(qb), "displayValue": str(qb)})
                                    tot_a += int(qa)
                                    tot_b += int(qb)
                            if tot_a > 0 or tot_b > 0:
                                hs, ds = str(tot_a), str(tot_b)
                            _q_ozet = ", ".join(f"{a.get('displayValue','0')}-{b.get('displayValue','0')}" for a, b in zip(ceyrekler_ev, ceyrekler_dep))
                        if st_code == "in":
                            aktif_q = len(ceyrekler_ev) if ceyrekler_ev else 1
                            _el_saat = str(lj.get("Clock") or lj.get("RemainingTime") or "").strip()
                            detay = f"Q{aktif_q}" + (f" ({_el_saat})" if _el_saat else "") + (f" | Çeyrekler: {_q_ozet}" if _q_ozet else "")
                        elif st_code == "post" and _q_ozet:
                            detay = f"Bitti | Çeyrekler: {_q_ozet}"
                    except Exception:
                        pass

                    if hs == "0" and ds == "0":
                        try:
                            gr = requests.get(f"{el_host}games?seasonCode={sezon_kodu}&gameCode={gc}", headers=h, timeout=6)
                            g_xml = ET.fromstring(gr.content)
                            sa1 = g_xml.findtext(".//TotalPointsA", g_xml.findtext(".//ScoreA", "")).strip()
                            sb1 = g_xml.findtext(".//TotalPointsB", g_xml.findtext(".//ScoreB", "")).strip()
                            if sa1 and sb1:
                                hs, ds = sa1, sb1
                            for q in range(1, 5):
                                qa = g_xml.findtext(f".//Quarter{q}A", "").strip()
                                qb = g_xml.findtext(f".//Quarter{q}B", "").strip()
                                if qa and qb:
                                    ceyrekler_ev.append({"value": qa, "displayValue": qa})
                                    ceyrekler_dep.append({"value": qb, "displayValue": qb})
                        except Exception:
                            pass

                ev_r = f"{win_map.get(h_ad, 0)}-{loss_map.get(h_ad, 0)}"
                dep_r = f"{win_map.get(a_ad, 0)}-{loss_map.get(a_ad, 0)}"

                ev.append(
                    {
                        "id": gc,
                        "date": (datetime.strptime(f"{d_raw} {s_time}", "%b %d, %Y %H:%M") - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "status": {"type": {"state": st_code, "shortDetail": detay}},
                        "competitions": list(
                            (
                                {
                                    "status": {"type": {"state": st_code, "shortDetail": detay}},
                                    "competitors": list(
                                        (
                                            {
                                                "homeAway": "home",
                                                "team": {"id": "1", "displayName": h_ad},
                                                "score": hs,
                                                "records": list(({"summary": ev_r},)),
                                                "linescores": ceyrekler_ev,
                                            },
                                            {
                                                "homeAway": "away",
                                                "team": {"id": "2", "displayName": a_ad},
                                                "score": ds,
                                                "records": list(({"summary": dep_r},)),
                                                "linescores": ceyrekler_dep,
                                            },
                                        )
                                    ),
                                },
                            )
                        ),
                    }
                )
    except Exception:
        pass
    return {"events": ev}
if "eski_skorlar" not in st.session_state:
    st.session_state.eski_skorlar = {}
if "radar_sonuclari" not in st.session_state:
    st.session_state.radar_sonuclari = list()
@st.cache_resource
def _kalici_kupon_havuzu():
    return {"liste": list(), "bildirim_atildi": False}

_k_havuz = _kalici_kupon_havuzu()
if "kupon_listesi" not in st.session_state:
    st.session_state.kupon_listesi = _k_havuz["liste"]
if "kupon_bildirim_gonderildi" not in st.session_state:
    st.session_state.kupon_bildirim_gonderildi = _k_havuz["bildirim_atildi"]
if "gonderilen_kritik_uyarilar" not in st.session_state:
    st.session_state.gonderilen_kritik_uyarilar = list()

alan = ".".join(["site", "api", "espn", "com"])
url_basi = "https://" + alan + "/apis/site/v2/sports/"
puan_basi = "https://" + alan + "/apis/v2/sports/"
basliklar = {"User-Agent": "Mozilla/5.0"}

TUM_LIGLER = {
    "Futbol": {
        "Trendyol Super Lig": "soccer/tur.1",
        "Ingiltere Premier Lig": "soccer/eng.1",
        "Ispanya La Liga": "soccer/esp.1",
        "Italya Serie A": "soccer/ita.1",
        "Fransa Ligue 1": "soccer/fra.1",
        "Almanya Bundesliga": "soccer/ger.1",
        "Hollanda Eredivisie": "soccer/ned.1",
        "Belcika Pro League": "soccer/bel.1",
        "Portekiz Liga": "soccer/por.1",
        "Avusturya Bundesliga": "soccer/aut.1",
        "Isvicre Super League": "soccer/sui.1",
        "Isvec Allsvenskan": "soccer/swe.1",
        "Sampiyonlar Ligi": "soccer/uefa.champions",
        "Avrupa Ligi": "soccer/uefa.europa",
        "Sampiyonlar Ligi": "soccer/uefa.champions",
        "Avrupa Ligi": "soccer/uefa.europa",
        "Konferans Ligi": "soccer/uefa.europa.conf",
        
    },
    "Basketbol": {
        "NBA": "basketball/nba",
        "EuroLeague": "euroleague_resmi",
        
    },
}
gizli_tg_token = st.secrets.get("TG_TOKEN", "")
gizli_tg_chat_id = st.secrets.get("TG_CHAT_ID", "")
gizli_gemini_key = st.secrets.get("GEMINI_KEY", "") or st.secrets.get("GEMINI_API_KEY", "")
gemini_api_key = gizli_gemini_key
groq_api_key = st.secrets.get("GROQ_KEY", "") or st.secrets.get("GROQ_API_KEY", "")
beyin = PusulaAnalizBeyni(gemini_key=gemini_api_key, groq_key=groq_api_key)
st.sidebar.header("Kontrol Merkezi")
gorunum = st.sidebar.radio(
    "Mod Secimi",
    ["Maclar ve Canli AI Analiz", "Canli Kupon Takip", "AI Gunun Radari (Tum Ligler)", "Puan Durumu","AI Dogruluk Karnesi"],
)
gun_secimi = st.sidebar.radio(
    "Hizli Gun Secimi",
    ["Bugun", "Yarin", "2 Gun Sonra", "3 Gun Sonra", "Ozel Tarih Sec"],
    horizontal=True
)

bugun_tr = datetime.now(timezone(timedelta(hours=3)))
if gun_secimi == "Bugun":
    tarih_obj = bugun_tr
elif gun_secimi == "Yarin":
    tarih_obj = bugun_tr + timedelta(days=1)
elif gun_secimi == "2 Gun Sonra":
    tarih_obj = bugun_tr + timedelta(days=2)
elif gun_secimi == "3 Gun Sonra":
    tarih_obj = bugun_tr + timedelta(days=3)
else:
    tarih_obj = st.sidebar.date_input("Takvimden Sec", bugun_tr)

tarih = tarih_obj.strftime("%Y%m%d")
st.sidebar.caption(f"📅 Secili Bulten Tarihi: **{tarih_obj.strftime('%d.%m.%Y')}**")

st.sidebar.divider()
st.sidebar.subheader("Telegram Bildirim Ayari")
tg_token = gizli_tg_token
tg_chat_id = gizli_tg_chat_id


def telegram_mesaj_gonder(token, chat_id, mesaj):
    if not token or not chat_id:
        return False
    try:
        tg_adres = "https://" + "api." + "telegram.org" + "/bot" + token.strip() + "/sendMessage"
        r = requests.post(tg_adres, data={"chat_id": str(chat_id).strip(), "text": mesaj}, timeout=8)
        return r.status_code == 200
    except Exception:
        return False

if st.sidebar.button("Telegram Test Mesaji Gonder"):
    if telegram_mesaj_gonder(tg_token, tg_chat_id, "Pusulasporbot baglantisi basarili! Kupon bildirimleri aktif."):
        st.sidebar.success("Test mesaji telefonuna gonderildi!")
    else:
        st.sidebar.error("Gonderilemedi. Bota Telegram'dan BASLAT dediginden emin ol.")

st.sidebar.divider()

st.sidebar.subheader("Gercek Yapay Zeka (Gemini)")
st.sidebar.divider()
spor = st.sidebar.selectbox("Spor Dali", ["Basketbol", "Futbol"])
lig = st.sidebar.selectbox("Lig Secimi", ["Tumu (Butun Ligler)"] + list(TUM_LIGLER[spor].keys()))
yol = "" if lig == "Tumu (Butun Ligler)" else TUM_LIGLER[spor][lig]
yol = "" if lig == "Tumu (Butun Ligler)" else TUM_LIGLER[spor][lig]
durum_filtre = st.sidebar.radio("Mac Durumu", ["Tumu", "Sadece Canli Maclar", "Oynanacak Maclar", "Biten Maclar"])
favori = st.sidebar.text_input("Favori Takim", "").strip().lower()
otomatik_yenile = st.sidebar.checkbox("Canli Otomatik Yenileme & Alarm (30 sn)", value=True)

yol = "" if lig == "Tumu (Butun Ligler)" else TUM_LIGLER[spor][lig]
YILDIZ_LISTESI = (
    "Giannis", "Jokic", "Doncic", "Tatum", "Curry", "LeBron", "Durant", "Embiid", "Shai", "Edwards",
    "Brunson", "Mitchell", "Booker", "Davis", "Wembanyama", "Haliburton", "Maxey", "Banchero", "Morant",
    "Lillard", "Irving", "Young", "Ball", "Towns", "Sengun", "Larkin", "Vezenkov", "James", "Baldwin",
    "Tavares", "Campazzo", "Hezonja", "Lessort", "Nunn", "Sloukas", "Mirotic", "Clyburn", "Icardi", "Osimhen",
    "Dzeko", "Tadic", "Immobile", "Rafa", "Haaland", "Salah", "Mbappe", "Vinicius", "Bellingham", "Kane",
    "Yamal", "Lewandowski", "Palmer", "Saka", "Lautaro"
)

def sakatlik_etki_hesapla(sakat_listesi):
    etki = 0
    kritik_isimler = list()
    for s in sakat_listesi:
        if "(Out)" in s or "(Doubtful)" in s or "(Eksik)" in s:
            if any(y.lower() in s.lower() for y in YILDIZ_LISTESI):
                etki += 3
                kritik_isimler.append(s)
            else:
                etki += 1
    return etki, kritik_isimler

def son_dakika_baski_kontrol(spor_turu, state, detay_sure, ev_ad, dep_ad, ev_s, dep_s, ev_rec, dep_rec):
    if state != "in":
        return ""
    try:
        ev_p = [int(x) for x in ev_rec.split("-") if x.isdigit()]
        dep_p = [int(x) for x in dep_rec.split("-") if x.isdigit()]
        ev_ham_oran = ((ev_p[0] + 2) / (ev_top + 4)) if len(ev_p) >= 2 else 0.50
        dep_ham_oran = ((dep_p[0] + 2) / (dep_top + 4)) if len(dep_p) >= 2 else 0.50
        fark = abs(ev_s - dep_s)

        if spor_turu == "Futbol":
            rakamlar = "".join(c for c in detay_sure if c.isdigit())
            dk = int(rakamlar) if rakamlar else 0
            if dk >= 75 and fark <= 1 and (ev_g >= 0.58 or dep_g >= 0.58):
                baskili_takim = ev_ad if ev_g >= dep_g else dep_ad
                return f"⏳ SON DAKIKA BASKI UYARISI ({dk}. Dk): {ev_ad} {ev_s}-{dep_s} {dep_ad} | {baskili_takim} gol icin yukleniyor!"
        else:
            if ("Q4" in detay_sure or "4C" in detay_sure or "OT" in detay_sure) and fark <= 5:
                return f"⏳ CRUNCH TIME (SON CEYREK HEYECANI): {ev_ad} {ev_s}-{dep_s} {dep_ad} ({detay_sure}) | Fark sadece {fark} sayi!"
    except Exception:
        pass
    return ""
def canli_firsat_etiketi_uret(spor_turu, state, detay_sure, ev_s, dep_s, ev_rec, dep_rec):
    if state != "in":
        return "-"
    try:
        ev_p = list(int(x) for x in ev_rec.split("-"))
        dep_p = list(int(x) for x in dep_rec.split("-"))
        ev_g = ev_p.pop(0) / (sum(ev_p) if sum(ev_p) > 0 else 1)
        dep_g = dep_p.pop(0) / (sum(dep_p) if sum(dep_p) > 0 else 1)
        top_s = ev_s + dep_s

        if spor_turu == "Basketbol":
            if ("Q2" in detay_sure or "Half" in detay_sure or "2C" in detay_sure) and top_s >= 86:
                return "🔥 YUKSEK TEMPO (UST FIRSATI)"
            if "Q4" not in detay_sure and "4C" not in detay_sure and ev_g >= 0.65 and 6 <= (dep_s - ev_s) <= 14:
                return "🔥 FAVORI GERIDE (MS 1 FIRSATI)"
            if "Q4" not in detay_sure and "4C" not in detay_sure and dep_g >= 0.65 and 6 <= (ev_s - dep_s) <= 14:
                return "🔥 FAVORI GERIDE (MS 2 FIRSATI)"
        else:
            if ("45" in detay_sure or "Half" in detay_sure or "HT" in detay_sure) and top_s >= 2:
                return "🔥 GOLLU TEMPO (2.5/3.5 UST)"
            if ("45" in detay_sure or "HT" in detay_sure) and top_s == 0 and (ev_g >= 0.60 or dep_g >= 0.60):
                return "🔥 IY 0-0 (2. YARI GOL FIRSATI)"
    except Exception:
        pass
    return "Normal Akis"
def periyot_ve_iy_cikar(ev_t, dep_t, spor_turu, state):
    if state == "pre":
        return "-"
    ev_ls = list(ev_t.get("linescores", list()))
    dep_ls = list(dep_t.get("linescores", list()))
    if not ev_ls or not dep_ls:
        return "Veri Bekleniyor"
    parcalar = list()
    if spor_turu == "Futbol":
        ev_iy = int(float(ev_ls.pop(0).get("value", 0)))
        dep_iy = int(float(dep_ls.pop(0).get("value", 0)))
        return f"IY: {ev_iy}-{dep_iy}"
    else:
        for sayac, (e_item, d_item) in enumerate(zip(ev_ls, dep_ls), start=1):
            e_v = int(float(e_item.get("value", 0)))
            d_v = int(float(d_item.get("value", 0)))
            isim = f"{sayac}C" if sayac <= 4 else f"UZ{sayac - 4}"
            parcalar.append(f"{isim}: {e_v}-{d_v}")
        return " | ".join(parcalar) if parcalar else "-"


@st.cache_data(ttl=180)
def h2h_ve_form_getir(lig_yolu, mac_id, ev_ad, dep_ad):
    h2h_listesi = list()
    if lig_yolu == "euroleague_resmi":
        return h2h_listesi
    try:
        s_veri = requests.get(f"{url_basi}{lig_yolu}/summary?event={mac_id}", headers=basliklar, timeout=6).json()
        for oyun in s_veri.get("headToHeadGames", list()):
            skor_b = oyun.get("score", "")
            tarih_b = oyun.get("gameDate", "")[:10]
            if skor_b:
                h2h_listesi.append(f"{tarih_b}: {ev_ad} vs {dep_ad} ({skor_b})")
    except Exception:
        pass
    return h2h_listesi[:5]


@st.cache_data(ttl=25)
def koc_ve_rotasyon_etkisi_getir(lig_yolu, mac_id, ev_id, dep_id, spor_turu, ev_ad, dep_ad):
    ozetler = list()
    etki_puani = 0.0
    tempo_etkisi = 0.0
    kritik_alarm = ""
    if lig_yolu == "euroleague_resmi" or not mac_id:
        return "Canli Veri Akisi Aktif", 0.0, 0.0, ""
    try:
        s_veri = requests.get(f"{url_basi}{lig_yolu}/summary?event={mac_id}", headers=basliklar, timeout=4).json()
        # 1. Mac Oncesi & Canli Sakat / Cezali / Eksik Analizi
        sakat_list = s_veri.get("injuries", list())
        ev_eksik_say, dep_eksik_say = 0, 0
        for sk_grp in sakat_list:
            t_id_s = str(sk_grp.get("team", {}).get("id", ""))
            eksikler = [inj for inj in sk_grp.get("injuries", list()) if str(inj.get("status", "")).lower() in ("out", "doubtful", "suspended", "injured")]
            if t_id_s == str(ev_id):
                ev_eksik_say = len(eksikler)
            elif t_id_s == str(dep_id):
                dep_eksik_say = len(eksikler)
        if ev_eksik_say > 0 or dep_eksik_say > 0:
            ozetler.append(f"Eksik/Sakat: {ev_ad[:10]}({ev_eksik_say})-{dep_ad[:10]}({dep_eksik_say})")
            etki_puani += max(-0.10, min(0.10, (dep_eksik_say - ev_eksik_say) * 0.025))
            tempo_etkisi -= (ev_eksik_say + dep_eksik_say) * 0.015

        # 2. Takim Boxscore Istatistikleri (Sut, Korner, Topa Sahip Olma / FG%, Ribaund, Top Kaybi, Faul)
        takim_stats = s_veri.get("boxscore", {}).get("teams", list())
        ev_st, dep_st = {}, {}
        for ts in takim_stats:
            t_id_b = str(ts.get("team", {}).get("id", ""))
            st_map = {str(x.get("name", "")).lower(): str(x.get("displayValue", "0")) for x in ts.get("statistics", list())}
            if t_id_b == str(ev_id):
                ev_st = st_map
            elif t_id_b == str(dep_id):
                dep_st = st_map

        def _f_val(d, k, default=0.0):
            try:
                v = str(d.get(k, default)).replace("%", "").split("-")[0].strip()
                return float(v)
            except Exception:
                return default

        if spor_turu == "Basketbol":
            if ev_st and dep_st:
                ev_fg = _f_val(ev_st, "fieldgoalpct", 45.0)
                dep_fg = _f_val(dep_st, "fieldgoalpct", 45.0)
                ev_3p = _f_val(ev_st, "threepointfieldgoalpct", 35.0)
                dep_3p = _f_val(dep_st, "threepointfieldgoalpct", 35.0)
                ev_reb = _f_val(ev_st, "totalrebounds", 0.0)
                dep_reb = _f_val(dep_st, "totalrebounds", 0.0)
                ev_to = _f_val(ev_st, "turnovers", 0.0)
                dep_to = _f_val(dep_st, "turnovers", 0.0)
                ev_foul = _f_val(ev_st, "fouls", 0.0)
                dep_foul = _f_val(dep_st, "fouls", 0.0)
                if ev_reb + dep_reb > 0:
                    ozetler.append(f"FG:%{int(ev_fg)}-%{int(dep_fg)} | Rib:{int(ev_reb)}-{int(dep_reb)} | TK:{int(ev_to)}-{int(dep_to)}")
                    etki_puani += max(-0.12, min(0.12, ((ev_fg - dep_fg) * 0.005) + ((ev_reb - dep_reb) * 0.004) + ((dep_to - ev_to) * 0.006)))
                    tempo_etkisi += max(-0.12, min(0.12, (((ev_fg + dep_fg) / 2.0) - 45.5) * 0.012 + (((ev_3p + dep_3p) / 2.0) - 35.0) * 0.008))
                if ev_foul >= 18 or dep_foul >= 18:
                    ozetler.append(f"Faul Baskisi:{int(ev_foul)}-{int(dep_foul)}")
                    tempo_etkisi += 0.04
            plays = s_veri.get("plays", list())
            if plays:
                son_olaylar = plays[-25:]
                ev_son_sayi, dep_son_sayi, son_hamle = 0, 0, ""
                for p in son_olaylar:
                    tip = p.get("type", {}).get("text", "")
                    metin = p.get("text", "")
                    skor_degeri = p.get("scoreValue", 0)
                    takim_id = str(p.get("team", {}).get("id", ""))
                    if "Timeout" in tip or "timeout" in metin.lower():
                        son_hamle = f"Mola ({metin[:25]})"
                        ev_son_sayi, dep_son_sayi = 0, 0
                    elif "Substitution" in tip or "enters the game" in metin.lower():
                        son_hamle = "Rotasyon Degisimi"
                        ev_son_sayi, dep_son_sayi = 0, 0
                    if skor_degeri > 0:
                        if takim_id == str(ev_id):
                            ev_son_sayi += skor_degeri
                        elif takim_id == str(dep_id):
                            dep_son_sayi += skor_degeri
                seri_farki = ev_son_sayi - dep_son_sayi
                if abs(seri_farki) >= 6:
                    onde_olan = ev_ad[:12] if seri_farki > 0 else dep_ad[:12]
                    ozetler.append(f"Seri:{onde_olan}({ev_son_sayi}-{dep_son_sayi})")
                    etki_puani += max(-0.08, min(0.08, seri_farki * 0.008))
                    kritik_alarm = f"BASKETBOL SERI: {ev_ad} vs {dep_ad} ({ev_son_sayi}-{dep_son_sayi})"

        elif spor_turu == "Futbol":
            if ev_st and dep_st:
                ev_sut = _f_val(ev_st, "totalshots", 0.0)
                dep_sut = _f_val(dep_st, "totalshots", 0.0)
                ev_isb = _f_val(ev_st, "shotsontarget", 0.0)
                dep_isb = _f_val(dep_st, "shotsontarget", 0.0)
                ev_kor = _f_val(ev_st, "woncorners", 0.0)
                dep_kor = _f_val(dep_st, "woncorners", 0.0)
                ev_pos = _f_val(ev_st, "possessionpct", 50.0)
                dep_pos = _f_val(dep_st, "possessionpct", 50.0)
                ev_kk = _f_val(ev_st, "redcards", 0.0)
                dep_kk = _f_val(dep_st, "redcards", 0.0)
                if ev_sut + dep_sut > 0:
                    ozetler.append(f"Sut:{int(ev_sut)}({int(ev_isb)})-{int(dep_sut)}({int(dep_isb)}) | Kor:{int(ev_kor)}-{int(dep_kor)} | Top:%{int(ev_pos)}")
                    baski_fark = ((ev_isb - dep_isb) * 0.025) + ((ev_sut - dep_sut) * 0.008) + ((ev_kor - dep_kor) * 0.01) + ((dep_kk - ev_kk) * 0.14)
                    etki_puani += max(-0.18, min(0.18, baski_fark))
                    tempo_etkisi += max(-0.25, min(0.45, ((ev_isb + dep_isb) * 0.03) + ((ev_kor + dep_kor) * 0.015) + ((ev_kk + dep_kk) * 0.15) - 0.12))
                if ev_kk > 0 or dep_kk > 0:
                    ozetler.append(f"KIRMIZI KART:{int(ev_kk)}-{int(dep_kk)}")
            olaylar = s_veri.get("keyEvents", list())
            if olaylar:
                son_olay = olaylar[-1]
                tip = son_olay.get("type", {}).get("text", "")
                dk = son_olay.get("clock", {}).get("displayValue", "")
                metin = son_olay.get("text", "")
                ozetler.append(f"{dk} {tip}")
                if any(k in tip for k in ("Goal", "Penalty", "Red Card", "Substitution")):
                    kritik_alarm = f"FUTBOL HAMLE ({dk}): {ev_ad} vs {dep_ad} -> {tip}: {metin}"
    except Exception:
        pass
    durum_metni = " | ".join(ozetler) if ozetler else "Saha & Kadro Dengeli"
    return durum_metni, round(etki_puani, 3), round(tempo_etkisi, 3), kritik_alarm


def coklu_tahmin_motoru(ev_ad, dep_ad, ev_rec, dep_rec, spor_turu, lig_adi, ev_eksik=0, dep_eksik=0, state="pre", ev_skor=0, dep_skor=0):
    try:
        rapor = beyin.mac_deger_analizi(
            spor_turu=spor_turu,
            lig_adi=lig_adi,
            ev_ad=ev_ad,
            dep_ad=dep_ad,
            ev_rec=ev_rec,
            dep_rec=dep_rec,
            ev_eksik_puan=ev_eksik,
            dep_eksik_puan=dep_eksik,
            state=state,
            ev_skor=ev_skor,
            dep_skor=dep_skor
        )
        ev_g = rapor["ev_guc_yuzde"] / 100.0
        dep_g = rapor["dep_guc_yuzde"] / 100.0
        fark = abs(ev_g - dep_g)
        satirlar = list()
        tuzak_etiket = f"⚠️ {rapor['tuzak_notu']}" if rapor["tuzak_notu"] else f"💎 Deger Puani: {rapor['deger_puani']}/10 (Temiz)"
        satirlar.append({
        "Analiz Tipi": "MERKEZ BEYIN",
        "Bahis Kategorisi": "Deger & Tuzak Denetimi",
        "AI Tahmin Secenegi": f"{rapor['ana_tercih']} | {tuzak_etiket}",
        "Guven Seviyesi": f"%{rapor['guven']}",
        "GuvenInt": rapor["guven"]
     })
        etiket = "CANLI AI" if state == "in" else "Mac Onu AI"

        if spor_turu == "Futbol":
            if ev_g > dep_g + 0.14:
                ms_secenek = f"{ev_ad} Kazanir (MS 1)"
                ms_guven = min(89, int(56 + fark * 45))
            elif dep_g > ev_g + 0.14:
                ms_secenek = f"{dep_ad} Kazanir (MS 2)"
                ms_guven = min(88, int(55 + fark * 45))
            else:
                ms_secenek = "Beraberlik / Cifte Sans 1X (MS 0)"
                ms_guven = min(75, int(64 - fark * 20))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Mac Sonucu (MS)", "AI Tahmin Secenegi": ms_secenek, "Guven Seviyesi": f"%{ms_guven}", "GuvenInt": ms_guven})

            toplam_gol = ev_skor + dep_skor
            if state == "in":
                hedef_barem = toplam_gol + 0.5
                au_secenek = f"Canli Toplam {hedef_barem} UST"
                au_guven = min(82, int(62 + (ev_g + dep_g) * 12))
            elif ev_g >= 0.54 and dep_g >= 0.48:
                au_secenek = "Toplam 2.5 UST"
                au_guven = min(79, int(58 + (ev_g + dep_g) * 14))
            elif ev_g <= 0.36 and dep_g <= 0.36:
                au_secenek = "Toplam 2.5 ALT"
                au_guven = min(76, int(60 + (1 - (ev_g + dep_g)) * 16))
            else:
                au_secenek = "Toplam 1.5 UST"
                au_guven = min(84, int(68 + (ev_g + dep_g) * 10))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Toplam Gol Baremi", "AI Tahmin Secenegi": au_secenek, "Guven Seviyesi": f"%{au_guven}", "GuvenInt": au_guven})

            if (state == "in" and ev_skor > 0 and dep_skor > 0) or (ev_g >= 0.45 and dep_g >= 0.45):
                kg_secenek = "KG VAR (Iki Takim da Gol Atar)"
                kg_guven = 99 if (state == "in" and ev_skor > 0 and dep_skor > 0) else min(75, int(55 + min(ev_g, dep_g) * 30))
            else:
                kg_secenek = "KG YOK"
                kg_guven = min(74, int(58 + fark * 25))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Karsilikli Gol (KG)", "AI Tahmin Secenegi": kg_secenek, "Guven Seviyesi": f"%{kg_guven}", "GuvenInt": kg_guven})

            ev_gol_barem = (ev_skor + 0.5) if state == "in" else 1.5
            if ev_g >= 0.55:
                ev_gol_sec = f"{ev_ad} {ev_gol_barem} UST"
                ev_gol_guv = min(78, int(52 + ev_g * 32))
            else:
                ev_gol_sec = f"{ev_ad} {ev_gol_barem} ALT"
                ev_gol_guv = min(75, int(76 - ev_g * 28))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Ev Sahibi Takim Golu", "AI Tahmin Secenegi": ev_gol_sec, "Guven Seviyesi": f"%{ev_gol_guv}", "GuvenInt": ev_gol_guv})

            dep_gol_barem = (dep_skor + 0.5) if state == "in" else 1.5
            if dep_g >= 0.55:
                dep_gol_sec = f"{dep_ad} {dep_gol_barem} UST"
                dep_gol_guv = min(76, int(50 + dep_g * 32))
            else:
                dep_gol_sec = f"{dep_ad} {dep_gol_barem} ALT"
                dep_gol_guv = min(77, int(78 - dep_g * 28))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Deplasman Takim Golu", "AI Tahmin Secenegi": dep_gol_sec, "Guven Seviyesi": f"%{dep_gol_guv}", "GuvenInt": dep_gol_guv})

            en_iyi = sorted(satirlar, key=lambda x: x["GuvenInt"], reverse=True).pop(0)
            ozet_metin = f"{ms_secenek} (%{ms_guven}) | {au_secenek} (%{au_guven})"
            return satirlar, ozet_metin, en_iyi
        else:
            if ev_g >= dep_g:
                ms_secenek = f"{ev_ad} Kazanir (MS 1)"
                ms_guven = min(89, int(54 + fark * 48))
            else:
                ms_secenek = f"{dep_ad} Kazanir (MS 2)"
                ms_guven = min(88, int(54 + fark * 48))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Mac Sonucu (MS)", "AI Tahmin Secenegi": ms_secenek, "Guven Seviyesi": f"%{ms_guven}", "GuvenInt": ms_guven})

            beklenen_toplam = round(212 + (ev_g + dep_g) * 14) + 0.5
            if lig_adi == "EuroLeague":
                beklenen_toplam = round(154 + (ev_g + dep_g) * 14) + 0.5
            if state == "in" and (ev_skor + dep_skor) > 150:
                beklenen_toplam = (ev_skor + dep_skor) + 36.5
            if (ev_g + dep_g) >= 1.05:
                au_secenek = f"Mac Toplami {beklenen_toplam} UST"
                au_guven = min(78, int(56 + (ev_g + dep_g) * 15))
            else:
                au_secenek = f"Mac Toplami {beklenen_toplam} ALT"
                au_guven = min(75, int(68 - (ev_g + dep_g) * 10))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Mac Toplam Sayi", "AI Tahmin Secenegi": au_secenek, "Guven Seviyesi": f"%{au_guven}", "GuvenInt": au_guven})

            taban_ev = 77 if lig_adi == "EuroLeague" else 105
            ev_barem = round(taban_ev + ev_g * 14) + 0.5
            if ev_g >= 0.50:
                ev_sayi_sec = f"{ev_ad} {ev_barem} UST"
                ev_sayi_guv = min(77, int(52 + ev_g * 30))
            else:
                ev_sayi_sec = f"{ev_ad} {ev_barem} ALT"
                ev_sayi_guv = min(74, int(75 - ev_g * 25))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Ev Sahibi Takim Sayisi", "AI Tahmin Secenegi": ev_sayi_sec, "Guven Seviyesi": f"%{ev_sayi_guv}", "GuvenInt": ev_sayi_guv})

            taban_dep = 75 if lig_adi == "EuroLeague" else 103
            dep_barem = round(taban_dep + dep_g * 14) + 0.5
            if dep_g >= 0.50:
                dep_sayi_sec = f"{dep_ad} {dep_barem} UST"
                dep_sayi_guv = min(76, int(51 + dep_g * 30))
            else:
                dep_sayi_sec = f"{dep_ad} {dep_barem} ALT"
                dep_sayi_guv = min(75, int(76 - dep_g * 25))
            satirlar.append({"Analiz Tipi": etiket, "Bahis Kategorisi": "Deplasman Takim Sayisi", "AI Tahmin Secenegi": dep_sayi_sec, "Guven Seviyesi": f"%{dep_sayi_guv}", "GuvenInt": dep_sayi_guv})

            en_iyi = sorted(satirlar, key=lambda x: x["GuvenInt"], reverse=True).pop(0)
            ozet_metin = f"{ms_secenek} (%{ms_guven}) | {au_secenek} (%{au_guven})"
            return satirlar, ozet_metin, en_iyi
    except Exception:
        varsayilan = list(({"Analiz Tipi": "Genel", "Bahis Kategorisi": "Genel Analiz", "AI Tahmin Secenegi": "Form Verisi Bekleniyor", "Guven Seviyesi": "%55", "GuvenInt": 55},))
        return varsayilan, "Veri Bekleniyor (%55)", varsayilan.pop(0)


@st.cache_data(ttl=120)
def ai_kadro_ve_eksik_getir(lig_yolu, mac_id, ev_id, dep_id, spor_turu):
    kadro_limiti = 11 if spor_turu == "Futbol" else 5
    ev_sakatlar, dep_sakatlar = list(), list()
    ev_ilk_kadro, dep_ilk_kadro = list(), list()
    kaynak_durumu = "Resmi Kadro Havuzu (Sakatlar Cikarildi - Ilk 5 Mac Saati Aciklanir)"
    if lig_yolu == "euroleague_resmi":
        return ev_ilk_kadro, dep_ilk_kadro, ev_sakatlar, dep_sakatlar, "EuroLeague Resmi Veri Akisi"
    try:
        sum_url = f"{url_basi}{lig_yolu}/summary?event={mac_id}"
        s_veri = requests.get(sum_url, headers=basliklar, timeout=8).json()
        for grup in s_veri.get("injuries", list()):
            t_id = str(grup.get("team", {}).get("id", ""))
            for sakat in grup.get("injuries", list()):
                ad = sakat.get("athlete", {}).get("displayName", "")
                durum = sakat.get("status", "Eksik")
                if ad:
                    bilgi = f"{ad} ({durum})"
                    if t_id == str(ev_id):
                        ev_sakatlar.append(bilgi)
                    elif t_id == str(dep_id):
                        dep_sakatlar.append(bilgi)
        for r_grup in s_veri.get("rosters", list()):
            t_id = str(r_grup.get("team", {}).get("id", ""))
            baslayanlar = list()
            for oyuncu in r_grup.get("roster", list()):
                if oyuncu.get("starter"):
                    o_ad = oyuncu.get("athlete", {}).get("displayName", "")
                    poz = oyuncu.get("position", {}).get("abbreviation", "")
                    if o_ad:
                        baslayanlar.append(f"{o_ad} ({poz})" if poz else o_ad)
            if baslayanlar:
                kaynak_durumu = "Resmi Aciklanan Mac Kadrosu"
                if t_id == str(ev_id):
                    ev_ilk_kadro = baslayanlar[:kadro_limiti]
                elif t_id == str(dep_id):
                    dep_ilk_kadro = baslayanlar[:kadro_limiti]
        sakat_isimler_temiz = list(x.split(" (").pop(0) for x in (ev_sakatlar + dep_sakatlar))
        if not ev_ilk_kadro and ev_id:
            r_ev = requests.get(f"{url_basi}{lig_yolu}/teams/{ev_id}/roster", headers=basliklar, timeout=8).json()
            for item in r_ev.get("athletes", list()):
                if "items" in item:
                    for alt in item.get("items", list()):
                        ad = alt.get("displayName", "")
                        poz = alt.get("position", {}).get("abbreviation", "")
                        if ad and ad not in sakat_isimler_temiz and len(ev_ilk_kadro) < kadro_limiti:
                            ev_ilk_kadro.append(f"{ad} ({poz})" if poz else ad)
                else:
                    ad = item.get("displayName", "")
                    poz = item.get("position", {}).get("abbreviation", "")
                    if ad and ad not in sakat_isimler_temiz and len(ev_ilk_kadro) < kadro_limiti:
                        ev_ilk_kadro.append(f"{ad} ({poz})" if poz else ad)
        if not dep_ilk_kadro and dep_id:
            r_dep = requests.get(f"{url_basi}{lig_yolu}/teams/{dep_id}/roster", headers=basliklar, timeout=8).json()
            for item in r_dep.get("athletes", list()):
                if "items" in item:
                    for alt in item.get("items", list()):
                        ad = alt.get("displayName", "")
                        poz = alt.get("position", {}).get("abbreviation", "")
                        if ad and ad not in sakat_isimler_temiz and len(dep_ilk_kadro) < kadro_limiti:
                            dep_ilk_kadro.append(f"{ad} ({poz})" if poz else ad)
                else:
                    ad = item.get("displayName", "")
                    poz = item.get("position", {}).get("abbreviation", "")
                    if ad and ad not in sakat_isimler_temiz and len(dep_ilk_kadro) < kadro_limiti:
                        dep_ilk_kadro.append(f"{ad} ({poz})" if poz else ad)
    except Exception:
        pass
    return ev_ilk_kadro, dep_ilk_kadro, ev_sakatlar, dep_sakatlar, kaynak_durumu
def canli_oyuncu_ve_olay_cek(mac_id, lig_yolu, spor_turu, sezon_kodu="E2026"):
    detay_ozet = list()
    try:
        if lig_yolu == "euroleague_resmi" and mac_id:
            u = "https://live." + f"euroleague.net/api/Boxscore?gamecode={mac_id}&seasoncode={sezon_kodu}"
            j = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=5).json()
            for idx, st_blok in enumerate(j.get("Stats", list())[:2]):
                t_ad = st_blok.get("Team", f"Takim {idx+1}")
                oyuncular = st_blok.get("PlayersStats", list())
                sahadakiler = list()
                faul_problemi = list()
                for o in oyuncular:
                    isim = o.get("Player", "").strip()
                    pts = int(o.get("Points", 0) or 0)
                    fls = int(o.get("FoulsCommited", 0) or 0)
                    is_playing = o.get("IsPlaying", 0)
                    if is_playing == 1 and isim:
                        sahadakiler.append(f"{isim} ({pts}s, {fls}f)")
                    if fls >= 3 and isim:
                        faul_problemi.append(f"{isim} ({fls} faul)")
                if sahadakiler:
                    detay_ozet.append(f"{t_ad} Sahadaki Bes: {', '.join(sahadakiler[:5])}")
                if faul_problemi:
                    detay_ozet.append(f"{t_ad} Faul Siniri: {', '.join(faul_problemi[:4])}")
        elif mac_id and "/" in lig_yolu:
            u = f"{url_basi}{lig_yolu}/summary?event={mac_id}"
            j = requests.get(u, headers=basliklar, timeout=5).json()
            for item in j.get("keyEvents", list())[-6:]:
                tip = item.get("type", {}).get("text", "")
                dk = item.get("clock", {}).get("displayValue", "")
                txt = item.get("text", "")
                if txt:
                    detay_ozet.append(f"[{dk}] {tip}: {txt}")
            for box_t in j.get("boxscore", {}).get("players", list())[:2]:
                t_ad = box_t.get("team", {}).get("displayName", "")
                stats_grp = box_t.get("statistics", list())
                if stats_grp:
                    ath_list = stats_grp.pop(0).get("athletes", list())
                    aktifler = list()
                    for a in ath_list[:6]:
                        a_ad = a.get("athlete", {}).get("displayName", "")
                        st_vals = a.get("stats", list())
                        if a_ad and st_vals:
                            aktifler.append(f"{a_ad} ({'/'.join(st_vals[:3])})")
                    if aktifler:
                        detay_ozet.append(f"{t_ad} Rotasyon: {', '.join(aktifler)}")
    except Exception:
        pass
    return " | ".join(detay_ozet) if detay_ozet else "Canli oyuncu/olay verisi henuz olusmadi."


@st.cache_data(ttl=90, show_spinner=False)
def gemini_taktik_yorumu_uret(api_key, spor_turu, lig_adi, ev_ad, dep_ad, ev_rec, dep_rec, ev_eksik, dep_eksik, durum_metni):
    soru = (
        f"Sen dunya capinda bir {spor_turu} Bas Analisti ve Basantrenor Danismanisin. "
        f"Duz istatistik ezberine (ilk yari cok sayi/gol oldu kesin ust biter gibi kliselere) ASLA dusme! "
        f"Mac: {lig_adi} | {ev_ad} (Form: {ev_rec}) vs {dep_ad} (Form: {dep_rec}). "
        f"Anlik Durum, Skor, Ceyrek/Yari Akisi ve Canli Saha/Oyuncu/Rotasyon Verileri: {durum_metni}. "
        f"{ev_ad} Eksikler: {ev_eksik}. {dep_ad} Eksikler: {dep_eksik}. "
        f"Analiz Kriterlerin:\n"
        f"1) Skor farki acildiysa kocun yildizlari kenara alip yedeklere donme (garbage time / rotasyon) ihtimalini hesapla.\n"
        f"2) Ilk yari anormal yuksek/dusuk tempo ciktiysa, ikinci yarida kocun savunma sertligi veya tempo kirma hamlesiyle baremin tersine donup donmeyecegini tart.\n"
        f"3) Sahadaki mevcut 5'leri, faul problemindeki kilit oyunculari, kartlari ve sakatliklari hesaba kat.\n"
        f"4) SIKI KURAL: Hafizandaki eski sezon oyuncularini (ornegin Trae Young, John Collins, Dejounte Murray gibi eski takimlarina gitmis isimleri) ASLA yazma! Yalnızca verilen Kadro Havuzu ve Canli Saha listesindeki oyunculari kullan.\n\n"
        f"Ciktiyi Turkce olarak TAM OLARAK su 3 baslikta, net ve ikna edici yaz:\n"
        f"🎯 NOKTA ATISI ANA KARAR: (Tek bir net secenek ve kendi belirledigin mantikli barem)\n"
        f"🧠 KOC, ROTASYON VE OYUN OKUMASI: (Neden bu karari verdigini sahadaki oyuncular, koc hamlesi ve tempo kirilmasiyla acikla)\n"
        f"⚠️ EN BUYUK RISK / DIKKAT NOKTASI: (Bu tahmini bozabilecek tek kritik senaryo)"
    )

    son_hata = ""
    if GEMINI_AKTIF and api_key:
        modeller = ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview")
        try:
            client = genai.Client(api_key=api_key.strip(), http_options={"api_version": "v1beta"})
            for m in modeller:
                try:
                    yanit = client.models.generate_content(model=m, contents=soru)
                    if yanit and yanit.text:
                        return yanit.text
                except Exception as ic_hata:
                    son_hata = str(ic_hata)
                    continue
        except Exception as e:
            son_hata = str(e)

    groq_anahtar = ""
    try:
        groq_anahtar = str(st.secrets["GROQ_KEY"]).strip()
    except Exception:
        pass

    if groq_anahtar:
        g_base = "https://" + "api." + "groq.com" + "/openai/v1"
        g_headers = {"Authorization": f"Bearer {groq_anahtar}", "Content-Type": "application/json"}
        denenecek_modeller = ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]
        for aktif_model in denenecek_modeller[:6]:
            try:
                g_resp = requests.post(
                    f"{g_base}/chat/completions",
                    headers=g_headers,
                    json={
                        "model": aktif_model,
                        "messages": [{"role": "user", "content": soru}],
                        "temperature": 0.4,
                        "max_tokens": 450,
                    },
                    timeout=12,
                ).json()
                if "choices" in g_resp and len(g_resp["choices"]) > 0:
                    yanit_metin = g_resp["choices"].pop(0).get("message", {}).get("content", "").strip()
                    if yanit_metin:
                        return yanit_metin
                elif "error" in g_resp:
                    son_hata = f"Groq ({aktif_model}): {g_resp['error'].get('message', '')}"
            except Exception as ge:
                son_hata = f"Groq Baglanti: {ge}"

    return f"AI baglanti uyarisi: {son_hata}"
def excel_dosyasi_olustur(df):
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as yazici:
        df.to_excel(yazici, index=False, sheet_name="AI_Analiz")
    return tampon.getvalue()


if gorunum == "Canli Kupon Takip":
    st.subheader("Canli Kombine Kupon Olusturucu & Anlik Takip")
    c1, c2, c_ara, c3 = st.columns([1.2, 1.5, 1.5, 2.2])
    k_spor = c1.selectbox("Spor", ("Tumu (Futbol + Basketbol)", "Basketbol", "Futbol"), key="k_spor")
    _lig_secenekleri = ["Tumu (Butun Ligler)"] if k_spor.startswith("Tumu") else (["Tumu (Butun Ligler)"] + list(TUM_LIGLER[k_spor].keys()))
    k_lig = c2.selectbox("Lig", _lig_secenekleri, key="k_lig")
    k_arama = c_ara.text_input("🔍 Takım / Maç Ara", placeholder="Örn: Galatasaray, Lakers...", key="k_arama").strip().lower()

    k_maclar_veri = list()
    _hedef_liste = []
    for _sp_iter, _lg_sozluk in TUM_LIGLER.items():
        if not k_spor.startswith("Tumu") and _sp_iter != k_spor:
            continue
        for _lg_ad_it, _lg_yol_it in _lg_sozluk.items():
            if k_lig != "Tumu (Butun Ligler)" and _lg_ad_it != k_lig:
                continue
            _hedef_liste.append((_sp_iter, _lg_ad_it, _lg_yol_it))

    for _sp_it, _lg_ad_it, k_yol in _hedef_liste:
        try:
            resp = _el_get(tarih) if k_yol == "euroleague_resmi" else requests.get(f"{url_basi}{k_yol}/scoreboard?dates={tarih}", headers=basliklar, timeout=5).json()
            for ev in resp.get("events", list()):
                comp = ev.get("competitions", list(())).pop(0)
                takimlar = comp.get("competitors", list())
                if len(takimlar) >= 2:
                    ev_t = next((t for t in takimlar if t.get("homeAway") == "home"), takimlar.pop(0))
                    dep_t = next((t for t in takimlar if t.get("homeAway") == "away"), takimlar.pop(0))
                    ev_ad = ev_t.get("team", ()).get("displayName", "Ev")
                    dep_ad = dep_t.get("team", ()).get("displayName", "Dep")
                    if k_arama and (k_arama not in ev_ad.lower()) and (k_arama not in dep_ad.lower()) and (k_arama not in _lg_ad_it.lower()):
                        continue
                    k_maclar_veri.append({
                        "id": ev.get("id"),
                        "yol": k_yol,
                        "spor": _sp_it,
                        "ev": ev_ad,
                        "dep": dep_ad,
                        "etiket": f"[{_lg_ad_it}] {ev_ad} vs {dep_ad}" if k_lig == "Tumu (Butun Ligler)" else f"{ev_ad} vs {dep_ad}",
                    })
        except Exception:
            continue
    

    if k_maclar_veri:
        secilen_k_etiket = c3.selectbox("Mac Sec", list(m["etiket"] for m in k_maclar_veri), key="k_mac")
        secilen_k_obj = next(m for m in k_maclar_veri if m["etiket"] == secilen_k_etiket)
        t_col1, t_col2 = st.columns(2)

        if secilen_k_obj["spor"] == "Futbol":
            secenekler = (
                "MS 1",
                "MS 0",
                "MS 2",
                "1.5 UST",
                "2.5 UST",
                "2.5 ALT",
                "KG VAR",
                "KG YOK",
                "Toplam Barem UST",
                "Toplam Barem ALT",
                "Ev Sahibi Barem UST",
                "Ev Sahibi Barem ALT",
                "Deplasman Barem UST",
                "Deplasman Barem ALT",
            )
            secilen_tip = t_col1.selectbox("Tahmin Tipi", secenekler, key="k_tahmin")

            if "Barem" in secilen_tip:
                taraf = (
                    "Ev Sahibi"
                    if "Ev Sahibi" in secilen_tip
                    else ("Deplasman" if "Deplasman" in secilen_tip else "Toplam")
                )
                ornek_val = 1.5 if taraf in ("Ev Sahibi", "Deplasman") else 3.5
                ozel_b = t_col2.number_input(
                    f"{taraf} Barem Gir (Ornek: {ornek_val})",
                    min_value=0.5,
                    max_value=15.5,
                    value=ornek_val,
                    step=1.0,
                    key="k_barem_f",
                )
                yon = "UST" if "UST" in secilen_tip else "ALT"
                oynanan_tahmin = f"{taraf} {ozel_b} {yon}"
            else:
                oynanan_tahmin = secilen_tip
        else:
            secenekler = (
                "MS 1",
                "MS 2",
                "Toplam UST (El Ile Barem)",
                "Toplam ALT (El Ile Barem)",
                "Ev Sahibi UST (El Ile Barem)",
                "Ev Sahibi ALT (El Ile Barem)",
                "Deplasman UST (El Ile Barem)",
                "Deplasman ALT (El Ile Barem)",
            )
            secilen_tip = t_col1.selectbox("Tahmin Tipi", secenekler, key="k_tahmin_b")

            if "El Ile Barem" in secilen_tip:
                if "Ev Sahibi" in secilen_tip:
                    taraf, varsayilan, min_v, max_v = "Ev Sahibi", 82.5, 40.5, 160.5
                elif "Deplasman" in secilen_tip:
                    taraf, varsayilan, min_v, max_v = "Deplasman", 82.5, 40.5, 160.5
                else:
                    taraf, varsayilan, min_v, max_v = "Toplam", 165.5, 100.5, 280.5

                ozel_b = t_col2.number_input(
                    f"{taraf} Barem Sayisi Gir (Ornek: {varsayilan})",
                    min_value=min_v,
                    max_value=max_v,
                    value=varsayilan,
                    step=1.0,
                    key=f"k_barem_b_{taraf}",
                )
                yon = "UST" if "UST" in secilen_tip else "ALT"
                oynanan_tahmin = f"{taraf} {ozel_b} {yon}"
            else:
                oynanan_tahmin = secilen_tip

        if st.button("Kupona Ekle"):
            st.session_state.kupon_listesi.append(
                {
                    "id": secilen_k_obj["id"],
                    "yol": secilen_k_obj["yol"],
                    "spor": secilen_k_obj["spor"],
                    "ev": secilen_k_obj["ev"],
                    "dep": secilen_k_obj["dep"],
                    "tahmin": oynanan_tahmin,
                }
            )
            st.session_state.kupon_bildirim_gonderildi = False
            st.rerun()
    else:
        st.info("Bu ligde secili tarihte mac bulunamadi.")

    st.divider()
    if st.session_state.kupon_listesi:
        st.subheader("Aktif Kuponum & Canli Tutma Ihtimali")
        kupon_tablosu = list()
        genel_ihtimal = 1.0
        hepsi_bitti_ve_tuttu = True

        for idx, item in enumerate(st.session_state.kupon_listesi):
            ev_s, dep_s, state_k, detay_k = 0, 0, "pre", "Baslamadi"
            try:
                if item["yol"] == "euroleague_resmi":
                    bulunan_ev = next(
                        (x for x in _el_get(tarih).get("events", list()) if str(x.get("id")) == str(item["id"])),
                        {},
                    )
                    header_comp = bulunan_ev.get("competitions", list(({},))).pop(0)
                    state_k = bulunan_ev.get("status", {}).get("type", {}).get("state", "pre")
                    detay_k = bulunan_ev.get("status", {}).get("type", {}).get("shortDetail", "")
                else:
                    s_res = requests.get(
                        f"{url_basi}{item['yol']}/summary?event={item['id']}", headers=basliklar, timeout=5
                    ).json()
                    header_comp = s_res.get("header", {}).get("competitions", list(({},))).pop(0)
                    state_k = header_comp.get("status", {}).get("type", {}).get("state", "pre")
                    detay_k = header_comp.get("status", {}).get("type", {}).get("shortDetail", "")

                for t_obj in header_comp.get("competitors", list()):
                    if t_obj.get("homeAway") == "home":
                        ev_s = int(float(t_obj.get("score", 0) or 0))
                    else:
                        dep_s = int(float(t_obj.get("score", 0) or 0))
            except Exception:
                pass

            t = item["tahmin"]
            toplam_s = ev_s + dep_s
            durum_ikon = "⏳ Beklemede"
            tekil_olasilik = 0.58

            if state_k in ("in", "post"):
                tuttu_mu = False
                if t == "MS 1" and ev_s > dep_s:
                    tuttu_mu = True
                elif t == "MS 2" and dep_s > ev_s:
                    tuttu_mu = True
                elif t == "MS 0" and ev_s == dep_s:
                    tuttu_mu = True
                elif t == "KG VAR" and ev_s > 0 and dep_s > 0:
                    tuttu_mu = True
                elif t == "KG YOK" and (ev_s == 0 or dep_s == 0):
                    tuttu_mu = True
                elif "UST" in t:
                    barem = float(list(x for x in t.split() if "." in x).pop(0))
                    hedef_skor = ev_s if "Ev Sahibi" in t else (dep_s if "Deplasman" in t else toplam_s)
                    if hedef_skor > barem:
                        tuttu_mu = True
                elif "ALT" in t:
                    barem = float(list(x for x in t.split() if "." in x).pop(0))
                    hedef_skor = ev_s if "Ev Sahibi" in t else (dep_s if "Deplasman" in t else toplam_s)
                    if hedef_skor < barem:
                        tuttu_mu = True

                if state_k == "post":
                    if tuttu_mu:
                        durum_ikon = "✅ TUTTU"
                        tekil_olasilik = 1.0
                    else:
                        durum_ikon = "❌ YATTI"
                        tekil_olasilik = 0.0
                        hepsi_bitti_ve_tuttu = False
                else:
                    hepsi_bitti_ve_tuttu = False
                    if tuttu_mu:
                        durum_ikon = "🟢 Su An Tutuyor"
                        tekil_olasilik = 0.78
                    else:
                        durum_ikon = "🟡 Geride / Bekliyor"
                        tekil_olasilik = 0.35
            else:
                hepsi_bitti_ve_tuttu = False

            if state_k == "in":
                _, _, k_alarm = koc_ve_rotasyon_etkisi_getir(
                    item["yol"], item["id"], "", "", item["spor"], item["ev"], item["dep"]
                )
                skor_anahtari = f"{item['id']}_{ev_s}_{dep_s}"
                if (ev_s + dep_s) > 0 and skor_anahtari not in st.session_state.gonderilen_kritik_uyarilar:
                    st.session_state.gonderilen_kritik_uyarilar.append(skor_anahtari)
                    if item["spor"] == "Futbol":
                        telegram_mesaj_gonder(
                            tg_token,
                            tg_chat_id,
                            f"GOL! {item['ev']} {ev_s} - {dep_s} {item['dep']} ({detay_k}) | Oynanan: {t}",
                        )
                if k_alarm and k_alarm not in st.session_state.gonderilen_kritik_uyarilar:
                    st.session_state.gonderilen_kritik_uyarilar.append(k_alarm)
                    telegram_mesaj_gonder(tg_token, tg_chat_id, f"KRITIK AN: {k_alarm} | Oynanan: {t}")

            genel_ihtimal *= tekil_olasilik
            kupon_tablosu.append(
                {
                    "Mac": f"{item['ev']} vs {item['dep']}",
                    "Oynanan": t,
                    "Skor": f"{ev_s} - {dep_s}",
                    "Sure": detay_k,
                    "Durum": durum_ikon,
                    "Canli Ihtimal": f"%{int(tekil_olasilik * 100)}",
                }
            )

        st.dataframe(pd.DataFrame(kupon_tablosu), use_container_width=True, hide_index=True)
        _toplam_m = len(kupon_tablosu)
        _gelen_m = sum(1 for r_k in kupon_tablosu if "TUTTU" in str(r_k.get("Durum", "")))
        _onde_m = sum(1 for r_k in kupon_tablosu if "Su An Tutuyor" in str(r_k.get("Durum", "")))
        _yatan_m = sum(1 for r_k in kupon_tablosu if "YATTI" in str(r_k.get("Durum", "")))
        _bekleyen_m = _toplam_m - (_gelen_m + _onde_m + _yatan_m)
        _ilerleme_yuzde = int(round(((_gelen_m * 1.0 + _onde_m * 0.65 + _bekleyen_m * 0.35) / max(1, _toplam_m)) * 100)) if _yatan_m == 0 else 0

        if _yatan_m > 0:
            st.error(f"❌ **KUPON KAYBETTİ!** ({_yatan_m} maç yattı | Gelen: {_gelen_m}/{_toplam_m} | İlerleme: %0)")
            st.progress(0)
        elif hepsi_bitti_ve_tuttu and _toplam_m > 0:
            st.success(f"🏆 **TEBRİKLER, KUPON KAZANDI!** ({_gelen_m}/{_toplam_m} Maç Tamamlandı | Başarı: %100)")
            st.progress(100)
        else:
            st.info(f"📊 **Kupon Canlı İlerlemesi: %{_ilerleme_yuzde}** — ✅ Gelen: **{_gelen_m}/{_toplam_m}** | 🟢 Şu An Tutan: **{_onde_m}** | ⏳ Bekleyen: **{_bekleyen_m}**")
            st.progress(max(0, min(100, _ilerleme_yuzde)))

        if not _k_havuz.get("bildirim_atildi", False) and not st.session_state.get("kupon_bildirim_gonderildi", False) and _toplam_m > 0:
            if _yatan_m > 0 or hepsi_bitti_ve_tuttu:
                _sonuc_baslik = "✅ KUPON KAZANDI!" if (hepsi_bitti_ve_tuttu and _yatan_m == 0) else "❌ KUPON KAYBETTİ!"
                _ozet_satirlar = list((f"{_sonuc_baslik} (Gelen: {_gelen_m}/{_toplam_m})", "-------------------------"))
                for _rm in kupon_tablosu:
                    _ozet_satirlar.append(f"• {_rm.get('Mac')} | {_rm.get('Oynanan')} -> {_rm.get('Skor')} ({_rm.get('Durum')})")
                telegram_mesaj_gonder(tg_token, tg_chat_id, "\n".join(_ozet_satirlar))
                st.session_state.kupon_bildirim_gonderildi = True
        try:
            import json as _jk
            _kp_dosya = _jk.load(open("kayitli_kuponlar.json", "r", encoding="utf-8")) if os.path.exists("kayitli_kuponlar.json") else []
            _kp_id = "_".join(str(x.get("id")) + str(x.get("tahmin")) for x in st.session_state.kupon_listesi)
            if not any(k.get("kp_id") == _kp_id for k in _kp_dosya):
                _kp_dosya.append({"kp_id": _kp_id, "tarih": tarih, "tamamlandi": False, "maclar": list(st.session_state.kupon_listesi)})
                _jk.dump(_kp_dosya[-20:], open("kayitli_kuponlar.json", "w", encoding="utf-8"))
        except Exception:
            pass
        _k_havuz["bildirim_atildi"] = True

        st.divider()
        kupon_turu = st.radio(
            "Kupon Tipi Secimi",
            ["Kombine Kupon", "Tekli (Ayri Ayri) Kupon"],
            horizontal=True,
            key="kupon_turu_secim"
        )

        k1, k2, k3 = st.columns([2, 2, 1])

        if kupon_turu == "Kombine Kupon":
            k1.metric("Kombine Canli Tutma Ihtimali", f"%{int(genel_ihtimal * 100)}")
        else:
            ort_ihtimal = int((sum(float(x["Canli Ihtimal"].replace("%", "")) for x in kupon_tablosu) / len(kupon_tablosu))) if kupon_tablosu else 0
            k1.metric("Tekli Maclar Ortalama Ihtimal", f"%{ort_ihtimal}")

        if k2.button("📲 Kuponu Kaydet & Telegram'a Gonder", use_container_width=True):
            _k_havuz["bildirim_atildi"] = False
            st.session_state.kupon_bildirim_gonderildi = False
            tarih_etiket = datetime.now(timezone(timedelta(hours=3))).strftime("%d.%m.%Y %H:%M")
            baslik_ikon = "🔗" if kupon_turu == "Kombine Kupon" else "🎯"

            mesaj_satirlari = [
                f"{baslik_ikon} YENI {kupon_turu.upper()} KAYDEDILDI ({tarih_etiket})",
                f"📋 Toplam Mac Sayisi: {len(kupon_tablosu)}",
                "--------------------------------"
            ]

            for idx_m, satir_m in enumerate(kupon_tablosu, 1):
                mesaj_satirlari.append(
                    f"{idx_m}. {satir_m['Mac']}\n"
                    f"   👉 Tahmin: {satir_m['Oynanan']} | Skor: {satir_m['Skor']} ({satir_m['Durum']})"
                )

            mesaj_satirlari.append("--------------------------------")
            if kupon_turu == "Kombine Kupon":
                mesaj_satirlari.append(f"📊 Kombine Tutma Ihtimali: %{int(genel_ihtimal * 100)}")
            else:
                mesaj_satirlari.append("💡 Tekli kupon olarak kaydedildi. Her mac bagimsiz takip edilir.")

            if telegram_mesaj_gonder(tg_token, tg_chat_id, "\n".join(mesaj_satirlari)):
                st.success("✅ Kupon kaydedildi ve detaylari Telegram ekranina gonderildi!")
            else:
                st.error("❌ Telegram gonderilemedi! Sol menuden TG_TOKEN ve TG_CHAT_ID ayarlarini kontrol et.")

        if k3.button("🗑️ Temizle", use_container_width=True):
            _k_havuz["liste"].clear()
            _k_havuz["bildirim_atildi"] = False
            st.session_state.kupon_listesi = _k_havuz["liste"]
            st.session_state.kupon_bildirim_gonderildi = False
            st.rerun()

        if hepsi_bitti_ve_tuttu and len(st.session_state.kupon_listesi) > 0:
            st.success("🎉 TEBRIKLER! KUPONUNUZDAKI TUM MACLAR KAZANDI!")
            st.balloons()
            if not st.session_state.kupon_bildirim_gonderildi:
                if SES_AKTIF:
                    winsound.Beep(1000, 700)
                ozet_msj = "TEBRIKLER! KUPONUNUZ KAZANDI! - " + " | ".join(
                    list(f"{x['Mac']} -> {x['Oynanan']} ({x['Skor']})" for x in kupon_tablosu)
                )
                telegram_mesaj_gonder(tg_token, tg_chat_id, ozet_msj)
                st.session_state.kupon_bildirim_gonderildi = True
        st.divider()
    st.subheader("🎯 Kombine Toplam Gol / Sayı Havuzu (Manuel Barem & AI İhtimal Analizi)")
    st.caption("Seçtiğiniz maçların toplam gol veya toplam sayı havuzu için barem ve oranı manuel girin; AI istatistikleri araştırıp gelme ihtimalini hesaplasın ve canlı takip etsin.")

    @st.cache_resource
    def _kalici_havuz_deposu():
        return {"aktif": False, "maclar": list(), "barem": 0.0, "tercih": "ALT", "oran": 1.85, "ai_rapor": "", "bildirim_atildi": False}

    _hv_dep = _kalici_havuz_deposu()
    @st.cache_data(ttl=120, show_spinner=False)
    def _havuz_tum_bulten_cek(t_str):
        _tumu = {}
        try:
            _dt_ana = datetime.strptime(str(t_str), "%Y%m%d")
            _gunler = ((_dt_ana - timedelta(days=1)).strftime("%Y%m%d"), t_str, (_dt_ana + timedelta(days=1)).strftime("%Y%m%d"))
        except Exception:
            _gunler = (t_str,)

        for _g_str in _gunler:
            for _sp_k, _lig_dict in TUM_LIGLER.items():
                for _lg_k, _yl_k in _lig_dict.items():
                    if "sampiyonlar" in _lg_k.lower() or "avrupa ligi" in _lg_k.lower() or "konferans" in _lg_k.lower():
                        _kat = "Futbol - Avrupa Kupaları"
                    elif _sp_k == "Futbol":
                        _kat = "Futbol - Normal Sezon Ligleri"
                    elif "nba" in _lg_k.lower():
                        _kat = "Basketbol - NBA"
                    else:
                        _kat = "Basketbol - EuroLeague & Diğer"
                    try:
                        _rp = _el_get(_g_str) if _yl_k == "euroleague_resmi" else requests.get(f"{url_basi}{_yl_k}/scoreboard?dates={_g_str}", headers=basliklar, timeout=5).json()
                        for _ev_p in _rp.get("events", list()):
                            _cp = next(iter(_ev_p.get("competitions") or ()), {})
                            _tkp = _cp.get("competitors", list())
                            if len(_tkp) >= 2:
                                _eh = next((t.get("team", {}).get("displayName", "Ev") for t in _tkp if t.get("homeAway") == "home"), "Ev")
                                _da = next((t.get("team", {}).get("displayName", "Dep") for t in _tkp if t.get("homeAway") == "away"), "Dep")
                                _etk = f"[{_lg_k}] {_eh} vs {_da}"
                                if _etk not in _tumu:
                                    _tumu[_etk] = {"id": _ev_p.get("id"), "yol": _yl_k, "spor": _sp_k, "kat": _kat, "tarih_g": _g_str, "ev": _eh, "dep": _da, "etiket": _etk}
                    except Exception:
                        continue
        return _tumu

    _hv_map = _havuz_tum_bulten_cek(tarih)
    if not _hv_map:
        _hv_map = {m.get("etiket", ""): {**m, "kat": m.get("spor", "Tümü"), "tarih_g": tarih} for m in k_maclar_veri if m.get("etiket")}

    _hf1, _hf2 = st.columns([1.2, 1.8])
    _hv_kat_sec = _hf1.selectbox(
        "Kategori Filtresi",
        ["Tümü (Bütün Maçlar)", "Basketbol - NBA", "Basketbol - EuroLeague & Diğer", "Futbol - Avrupa Kupaları", "Futbol - Normal Sezon Ligleri"],
        key="hv_kat_filtre"
    )
    def _tr_norm(metin):
        s = str(metin or "").lower()
        for a, b in (("ó", "o"), ("ą", "a"), ("ć", "c"), ("ę", "e"), ("ł", "l"), ("ń", "n"), ("ś", "s"), ("ź", "z"), ("ż", "z"), ("ç", "c"), ("ğ", "g"), ("ı", "i"), ("ö", "o"), ("ş", "s"), ("ü", "u"), ("é", "e"), ("á", "a"), ("í", "i"), ("ú", "u"), ("ñ", "n")):
            s = s.replace(a, b)
        return s

    _hv_arama = _tr_norm(_hf2.text_input("🔎 Takım veya Maç Ara (Dünyadaki Tüm Ligler - Örn: Rakow, Galatasaray, Boca, Lakers...)", "").strip())
    if len(_hv_arama) >= 3:
        try:
            _g_hdr = {"User-Agent": "Mozilla/5.0"}
            _sdb = "https:" + chr(47) + chr(47) + "www" + "." + "thesportsdb" + "." + "com" + chr(47) + "api" + chr(47) + "v1" + chr(47) + "json" + chr(47) + "3" + chr(47)
            _sr = requests.get(f"{_sdb}searchteams.php", params={"t": _hv_arama}, headers=_g_hdr, timeout=5)
            if _sr.status_code == 200:
                for _stm in (_sr.json().get("teams") or list())[:5]:
                    _tid = str(_stm.get("idTeam") or "")
                    _tspor = "Basketbol" if "basketball" in str(_stm.get("strSport") or "").lower() else "Futbol"
                    _tlig = str(_stm.get("strLeague") or "Dunya Ligi")
                    if _tid:
                        _er = requests.get(f"{_sdb}eventsnext.php", params={"id": _tid}, headers=_g_hdr, timeout=5)
                        if _er.status_code == 200:
                            for _sev in (_er.json().get("events") or list())[:2]:
                                _sev_ad = str(_sev.get("strEvent") or "")
                                _sev_tar = str(_sev.get("dateEvent") or "")
                                _getk = f"[{_tlig} | {_sev_tar}] {_sev_ad}"
                                if _sev_ad and _getk not in _hv_map:
                                    _hv_map[_getk] = {"id": str(_sev.get("idEvent") or ""), "yol": "sdb", "spor": _tspor, "kat": "Dünya Geneli", "tarih_g": _sev_tar}
        except Exception:
            pass

    _tum_mac_secenekleri = list()
    for _etk_item, _obj_item in _hv_map.items():
        if _hv_kat_sec != "Tümü (Bütün Maçlar)" and _obj_item.get("kat") != _hv_kat_sec and len(_hv_arama) < 3:
            continue
        if _hv_arama and _hv_arama not in _tr_norm(_etk_item):
            continue
        _tum_mac_secenekleri.append(_etk_item)

    if "sepet" not in _hv_dep:
        _hv_dep["sepet"] = list(_hv_dep.get("maclar", list()))

    _hs1, _hs2 = st.columns([2.2, 1.0])
    _hv_aday_mac = _hs1.selectbox(
        f"Bulunan Maçlar ({len(_tum_mac_secenekleri)} maç)",
        options=_tum_mac_secenekleri if _tum_mac_secenekleri else ["Maç bulunamadı"],
        key="hv_aday_secim"
    )
    _hs2.write("")
    _hs2.write("")
    if _hs2.button("➕ Havuz Sepetine Ekle", use_container_width=True):
        if _hv_aday_mac in _hv_map and _hv_aday_mac not in _hv_dep["sepet"]:
            _hv_dep["sepet"].append(_hv_aday_mac)
            st.rerun()

    _hv_secilen_maclar = list(_hv_dep["sepet"])
    if _hv_secilen_maclar:
        st.markdown(f"**🛒 Havuz Sepetinizdeki Maçlar ({len(_hv_secilen_maclar)} maç eklendi):**")
        for _idx_sp, _m_sp in enumerate(_hv_secilen_maclar):
            _sc1, _sc2 = st.columns([4.5, 0.8])
            _sc1.write(f"{_idx_sp + 1}. {_m_sp}")
            if _sc2.button("❌ Çıkar", key=f"hv_sil_{_idx_sp}_{hash(_m_sp)}"):
                _hv_dep["sepet"].remove(_m_sp)
                st.rerun()
    else:
        st.caption("🛒 Havuz sepetiniz şu an boş. Yukarıdan takım arayıp '➕ Havuz Sepetine Ekle' butonuna basın.")
    _hc1, _hc2, _hc3 = st.columns(3)
    _hv_barem = _hc1.number_input("Toplam Havuz Baremi (Örn: 731.5 veya 12.5)", min_value=0.5, max_value=2500.0, value=float(_hv_dep.get("barem") or 731.5), step=0.5, key="hv_barem_in")
    _hv_tercih = _hc2.selectbox("Tercih", ["ALT", "ÜST"], index=0 if _hv_dep.get("tercih", "ALT") == "ALT" else 1, key="hv_tercih_in")
    _hv_oran = _hc3.number_input("Büro Oranı (Manuel)", min_value=1.01, max_value=100.0, value=float(_hv_dep.get("oran") or 1.85), step=0.05, key="hv_oran_in")

    def _havuz_canli_skor_cek(mac_obj):
        try:
            _y_h = mac_obj.get("yol", "")
            _id_h = str(mac_obj.get("id", ""))
            _dt_ref = datetime.strptime(str(tarih).replace("-", "")[:8], "%Y%m%d")
            _tar_liste = [(_dt_ref - timedelta(days=1)).strftime("%Y%m%d"), tarih, (_dt_ref + timedelta(days=1)).strftime("%Y%m%d")]
            _tum_evler = list()
            for _tg_x in _tar_liste:
                _r_x = _el_get(_tg_x) if _y_h == "euroleague_resmi" else requests.get(f"{url_basi}{_y_h}/scoreboard?dates={_tg_x}", headers=basliklar, timeout=6).json()
                _tum_evler.extend(_r_x.get("events", list()))
            for _ev_h in _tum_evler:
                if str(_ev_h.get("id", "")) == _id_h:
                    _c_h = next(iter(_ev_h.get("competitions") or ()), {})
                    _t_h = _c_h.get("competitors", list())
                    _s_top = sum(int(t.get("score", 0) or 0) for t in _t_h if str(t.get("score", "")).isdigit())
                    _sk_yazi = " - ".join(str(t.get("score", "0")) for t in _t_h[:2])
                    _st_h = ((_c_h.get("status") or {}).get("type") or {}).get("state", "pre")
                    _det_h = ((_c_h.get("status") or {}).get("type") or {}).get("shortDetail", "-")
                    _clk_h = str((_c_h.get("status") or {}).get("displayClock") or "").strip()
                    _per_h = (_c_h.get("status") or {}).get("period", 0)
                    _tr_saat = "-"
                    try:
                        _raw_dt = str(_ev_h.get("date") or _ev_h.get("startDate") or _c_h.get("date") or _c_h.get("startDate") or "")
                        if _raw_dt:
                            _utc_dt = datetime.fromisoformat(_raw_dt.replace("Z", "+00:00"))
                            _tr_saat = (_utc_dt + timedelta(hours=3)).strftime("%d.%m %H:%M")
                    except Exception:
                        pass
                    _lin_list = list()
                    if len(_t_h) >= 2:
                        _l1 = _t_h[0].get("linescores", list())
                        _l2 = _t_h[1].get("linescores", list())
                        _lin_list = [f"{int(float(a.get('value',0)))}-{int(float(b.get('value',0)))}" for a, b in zip(_l1, _l2)]
                    _lin_str = f" | Periyotlar: {', '.join(_lin_list)}" if _lin_list else ""
                    if _st_h == "pre":
                        _sure_bilgi = f"Başlangıç: {_tr_saat}"
                    elif _st_h == "post":
                        _sure_bilgi = f"Bitti ({_tr_saat}){_lin_str}"
                    else:
                        _sure_bilgi = f"{_det_h}" + (f" [{_clk_h}]" if (_clk_h and _clk_h not in _det_h) else "") + _lin_str
                    return _sk_yazi, _s_top, (_st_h == "post"), _sure_bilgi
        except Exception as _ex_hv:
            return "0 - 0", 0, False, f"Hata: {str(_ex_hv)[:45]}"
    _hb1, _hb2 = st.columns(2)
    if _hb1.button("🔍 AI İhtimal Analizi Yap & Canlı Takibi Başlat", use_container_width=True):
        if len(_hv_secilen_maclar) < 2:
            st.warning("Lütfen havuz analizi için en az 2 maç seçin.")
        else:
            _secili_objeler = [_hv_map[m] for m in _hv_secilen_maclar if m in _hv_map]
            if len(_secili_objeler) < 2:
                st.warning("Sepetteki maçların tarihi geçmiş olabilir. Lütfen '🗑️ Havuzu Temizle' butonuna basıp güncel bültenden en az 2 maç ekleyin.")
                st.stop()
            _mac_detay_list = list()
            for _mo in _secili_objeler:
                _sy, _st_top, _, _dt = _havuz_canli_skor_cek(_mo)
                _gercek_veri_not = ""
                try:
                    _y_oz = str(_mo.get("yol", ""))
                    _id_oz = str(_mo.get("id", ""))
                    if _y_oz == "euroleague_resmi":
                        _el_st = requests.get("https://euroleague.net", timeout=4).json()
                        _el_not = list()
                        for _grp in (_el_st.get("standings") or _el_st.get("teams") or list()):
                            _tm_el = ((_grp.get("club") or _grp.get("team") or {}).get("name") or "").lower()
                            if _tm_el and (_tm_el in _mo.get("ev", "").lower() or _tm_el in _mo.get("dep", "").lower()):
                                _gp = max(1, int(_grp.get("gamesPlayed") or _grp.get("played") or 1))
                                _pf = round(float(_grp.get("pointsFor") or 0) / _gp, 1)
                                _pa = round(float(_grp.get("pointsAgainst") or 0) / _gp, 1)
                                if _pf > 0:
                                    _el_not.append(f"{_tm_el.title()} Attığı:{_pf} Yediği:{_pa}")
                        if _el_not:
                            _gercek_veri_not = f" | EL Sezon Ort: {', '.join(_el_not)}"
                    elif _y_oz and _id_oz:
                        _sum_j = requests.get(f"{url_basi}{_y_oz}/summary?event={_id_oz}", headers=basliklar, timeout=5).json()
                        _st_oz = list()
                        for _bt in ((_sum_j.get("boxscore") or {}).get("teams") or list()):
                            _t_nm = (_bt.get("team") or {}).get("abbreviation", "")
                            _ppg = next((s.get("displayValue") for s in _bt.get("statistics", list()) if s.get("name") in ("avgPoints", "points", "goalsFor")), "")
                            if _t_nm and _ppg:
                                _st_oz.append(f"{_t_nm} Ort:{_ppg}")
                        for _fm in (_sum_j.get("form") or list()):
                            _f_tm = (_fm.get("team") or {}).get("abbreviation", "")
                            _evs = _fm.get("events", list())[:5]
                            if _f_tm and _evs:
                                _gol_top = sum(int(str(e.get("homeTeamScore", 0))) + int(str(e.get("awayTeamScore", 0))) for e in _evs if str(e.get("homeTeamScore", "")).isdigit())
                                _st_oz.append(f"{_f_tm} Son{len(_evs)}MacOrt:{round(_gol_top/len(_evs), 2)}")
                        _inj_list = list()
                        for _ij_grp in (_sum_j.get("injuries") or list()):
                            _ij_tm = (_ij_grp.get("team") or {}).get("abbreviation", "")
                            for _ij_p in _ij_grp.get("injuries", list())[:3]:
                                _ath = (_ij_p.get("athlete") or {}).get("shortName", "")
                                _ist = _ij_p.get("status", "")
                                if _ath:
                                    _inj_list.append(f"{_ij_tm}:{_ath}({_ist})")
                        if _st_oz or _inj_list:
                            _gercek_veri_not = f" | Gerçek Veri: {', '.join(_st_oz)} | Eksikler: {', '.join(_inj_list) if _inj_list else 'Tam kadro'}"
                except Exception:
                    pass
                import hakem_analiz as _hk_mod
                _gercek_veri_not += _hk_mod.mac_hakem_verisi_cek(url_basi, str(_mo.get("yol", "")), str(_mo.get("id", "")), basliklar)
                _mac_detay_list.append(f"{_mo.get('etiket')} (Skor: {_sy}, Durum: {_dt}{_gercek_veri_not})")
                _mac_basi_ort = round(_hv_barem / max(1, len(_secili_objeler)), 2)
            _anlik_top_b = 0
            _sure_top_b = 0.0
            _proj_top_b = 0.0
            for _mo_p in _secili_objeler:
                _sk_p, _top_p, _bit_p, _det_p = _havuz_canli_skor_cek(_mo_p)
                _anlik_top_b += _top_p
                _yol_p = str(_mo_p.get("yol", ""))
                _sp_p = str(_mo_p.get("spor", "Basketbol"))
                _lig_ort_p = 225.5 if "nba" in _yol_p else (164.5 if _sp_p == "Basketbol" else 2.75)
                if _bit_p:
                    _sure_top_b += 1.0
                    _proj_top_b += _top_p
                elif _top_p > 0:
                    _du_p = _det_p.upper()
                    _or_p = 0.88 if ("Q4" in _du_p or "OT" in _du_p or "UZ" in _du_p) else (0.65 if "Q3" in _du_p else (0.50 if ("DEVRE" in _du_p or "HT" in _du_p) else (0.35 if "Q2" in _du_p else (0.18 if "Q1" in _du_p else 0.50))))
                    _sure_top_b += _or_p
                    _proj_top_b += (_top_p * _or_p + _lig_ort_p * (1.0 - _or_p)) / max(0.25, _or_p) if _or_p >= 0.35 else (_top_p + _lig_ort_p * (1.0 - _or_p))
                else:
                    _proj_top_b += _lig_ort_p
            _proj_top_b = round(_proj_top_b, 1)
            _sure_yz_b = round((_sure_top_b / max(1, len(_secili_objeler))) * 100)
            _fark_b = (_hv_barem - _proj_top_b) if _hv_tercih == "ALT" else (_proj_top_b - _hv_barem)
            _olcek_b = max(4.0, _hv_barem * 0.055)
            _mat_yuzde = max(8, min(95, int(round(54 + (_fark_b / _olcek_b) * 24))))
            _ai_yorum_kisa = "Takımların sezonluk sayı/gol temposuna ve barem mesafesine göre istatistiksel takip aktif."
            if groq_api_key:
                try:
                    _p_hv = (
                        f"Secilen {len(_secili_objeler)} macin toplam skor/gol havuzu istatistik analizi:\n"
                        + "\n".join(_mac_detay_list)
                        + f"\nHedef Barem: {_hv_barem} {_hv_tercih} (Mac basi ort: {_mac_basi_ort}) | Su Anki Toplam: {_anlik_top_b} | Lig Ort Projeksiyonu: {_proj_top_b}.\n"
                        "Bu takimlarin gercek sezonluk hucum/savunma tempolarini, sakatlik/eksik durumlarini ve mevcut skorlari analiz ederek SADECE su 3 satiri yaz (baska hicbir sey yazma):\n"
                        "IHTIMAL: [25 ile 88 arasi gercekci tam sayi]\n"
                        "PROJEKSIYON: [Tahmini toplam sayi/gol ornegin 668.5]\n"
                        "YORUM: [Her macin adini tek tek yazarak kendi sakatlik ve tempo gerekcesini 1 kisa cumleyle ozetle; ornek: Orlando-Detroit: ... | Washington-Boston: ... | Denver-Dallas: ...]"
                    )
                    _q_hv = requests.post(
                        "https://" + "api" + ".groq.com" + "/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {groq_api_key}", "Content-Type": "application/json"},
                        json={"model": "openai/gpt-oss-120b", "messages": list(({"role": "user", "content": _p_hv},)), "temperature": 0.0, "seed": 42},
                        timeout=10,
                    ).json()
                    _c_hv = next(iter(_q_hv.get("choices") or ()), {})
                    _txt_hv = (_c_hv.get("message") or {}).get("content", "").strip()
                    if _txt_hv:
                        for _ln_h in _txt_hv.splitlines():
                            _ln_s = _ln_h.strip()
                            if _ln_s.upper().startswith("IHTIMAL:"):
                                _rakam_i = "".join(ch for ch in _ln_s.split(":", 1)[1] if ch.isdigit())
                                if _rakam_i:
                                    _mat_yuzde = max(15, min(92, int(_rakam_i)))
                            elif _ln_s.upper().startswith("PROJEKSIYON:"):
                                _rakam_p = "".join(ch for ch in _ln_s.split(":", 1)[1] if (ch.isdigit() or ch == "."))
                                if _rakam_p:
                                    _proj_top_b = round(float(_rakam_p), 1)
                            elif _ln_s.upper().startswith("YORUM:"):
                                _ai_yorum_kisa = _ln_s.split(":", 1)[1].strip()
                except Exception:
                    pass
            try:
                import importlib, havuz_ekstra as _hx_yor
                importlib.reload(_hx_yor)
                _mat_yuzde, _proj_top_b, _deg_etk, _yor_metin = _hx_yor.profesyonel_yorumcu_ve_suzgec(_mac_detay_list, _hv_barem, _hv_tercih, _hv_oran, beyin._ai_sor)
                _ai_yorum_kisa = f"[{_deg_etk}]\n{_yor_metin}"
            except Exception as _hx_hata:
                _ai_yorum_kisa = f"Modül Uyarı: {_hx_hata}"
            _hv_dep["baslangic_ihtimal"] = _mat_yuzde
            _hv_dep["baslangic_proj"] = _proj_top_b
            _ai_hv_sonuc = (
                f"• GELME İHTİMALİ: **%{_mat_yuzde}** (Süre İlerlemesi: %{_sure_yz_b})\n"
                f"• BEKLENEN TOPLAM PROJEKSİYON: **{_proj_top_b}** (Şu An: {_anlik_top_b} / Hedef: {_hv_barem} {_hv_tercih})\n"
                f"• AI DEĞERLENDİRME: {_ai_yorum_kisa}"
            )
            _hv_dep["aktif"] = True   
            
            _hv_dep["maclar"] = list(_hv_secilen_maclar)
            _hv_dep["objeler"] = _secili_objeler
            _hv_dep["barem"] = float(_hv_barem)
            _hv_dep["tercih"] = _hv_tercih
            _hv_dep["oran"] = float(_hv_oran)
            _hv_dep["ai_rapor"] = _ai_hv_sonuc
            _hv_dep["bildirim_atildi"] = False
            telegram_mesaj_gonder(
                tg_token,
                tg_chat_id,
                f"🎯 YENİ KOMBİNE HAVUZ TAKİBİ BAŞLADI\n• Barem: {_hv_barem} {_hv_tercih} | Oran: {_hv_oran}\n• Maç Sayısı: {len(_secili_objeler)}\n{_ai_hv_sonuc}"
            )
            st.rerun()

    if _hb2.button("🗑️ Havuzu Temizle", use_container_width=True):
        _hv_dep["aktif"] = False
        _hv_dep["maclar"] = list()
        _hv_dep["objeler"] = list()
        _hv_dep["ai_rapor"] = ""
        _hv_dep["bildirim_atildi"] = False
        st.rerun()

    if _hv_dep.get("aktif") and _hv_dep.get("objeler"):
        _anlik_toplam = 0
        _biten_havuz_mac = 0
        _hv_tablo_satir = list()
        for _mo_t in _hv_dep["objeler"]:
            _sk_str, _m_top, _bitti_mi, _dur_str = _havuz_canli_skor_cek(_mo_t)
            _anlik_toplam += _m_top
            if _bitti_mi:
                _biten_havuz_mac += 1
            _hv_tablo_satir.append({"Maç": _mo_t.get("etiket", "-"), "Saat / Süre": _dur_str, "Canlı Skor": _sk_str, "Maç Toplamı": _m_top})

        _sure_orani_top = 0.0
        _canli_proj_top = 0.0
        _bas_proj = float(_hv_dep.get("baslangic_proj") or _hv_dep["barem"])
        _mac_say_c = max(1, len(_hv_dep["objeler"]))
        _mac_basi_bas = _bas_proj / _mac_say_c
        for _mo_c in _hv_dep["objeler"]:
            _sk_c, _top_c, _bit_c, _det_c = _havuz_canli_skor_cek(_mo_c)
            if _bit_c:
                _sure_orani_top += 1.0
                _canli_proj_top += _top_c
            elif _top_c > 0:
                _d_up = _det_c.upper()
                _or_c = 0.88 if ("Q4" in _d_up or "OT" in _d_up or "UZ" in _d_up) else (0.65 if "Q3" in _d_up else (0.50 if ("DEVRE" in _d_up or "HT" in _d_up) else (0.35 if "Q2" in _d_up else (0.18 if "Q1" in _d_up else 0.50))))
                _sure_orani_top += _or_c
                _canli_proj_top += _top_c + (_mac_basi_bas * (1.0 - _or_c))
            else:
                _canli_proj_top += _mac_basi_bas
        _canli_proj_top = round(_canli_proj_top, 1)
        _genel_sure_yuzde = round((_sure_orani_top / _mac_say_c) * 100)
        _hedef_val = float(_hv_dep["barem"])
        _bas_ih = int(_hv_dep.get("baslangic_ihtimal") or 55)

        if _hv_dep["tercih"] == "ÜST":
            if _anlik_toplam > _hedef_val:
                _genel_kupon_yuzde = 100
            elif _genel_sure_yuzde == 0:
                _genel_kupon_yuzde = _bas_ih
            else:
                _fark_c = _canli_proj_top - _hedef_val
                _olcek_c = max(4.0, _hedef_val * 0.055)
                _tempo_ih = max(5, min(98, int(round(54 + (_fark_c / _olcek_c) * 24))))
                _agirlik_c = min(1.0, _genel_sure_yuzde / 75.0)
                _genel_kupon_yuzde = max(5, min(99, int(round(_bas_ih * (1.0 - _agirlik_c) + _tempo_ih * _agirlik_c))))
        else:
            if _anlik_toplam > _hedef_val:
                _genel_kupon_yuzde = 0
            elif _genel_sure_yuzde == 0:
                _genel_kupon_yuzde = _bas_ih
            else:
                _fark_c = _hedef_val - _canli_proj_top
                _olcek_c = max(4.0, _hedef_val * 0.055)
                _tempo_ih = max(5, min(98, int(round(54 + (_fark_c / _olcek_c) * 24))))
                _agirlik_c = min(1.0, _genel_sure_yuzde / 75.0)
                _genel_kupon_yuzde = max(5, min(99, int(round(_bas_ih * (1.0 - _agirlik_c) + _tempo_ih * _agirlik_c))))
        with st.container(border=True):
            _ai_kisa_not = _hv_dep.get("ai_rapor", "").split("DEĞERLENDİRME:").pop(-1).strip() if "DEĞERLENDİRME:" in _hv_dep.get("ai_rapor", "") else ""
            st.info(
                f"**🤖 Canlı Havuz Durumu ({_hv_dep['barem']} {_hv_dep['tercih']} | Oran: {_hv_dep['oran']}):**\n\n"
                f"• **GELME İHTİMALİ / İLERLEME:** **%{_genel_kupon_yuzde}** (Süre İlerlemesi: %{_genel_sure_yuzde})\n"
                f"• **BEKLENEN PROJEKSİYON:** **{_canli_proj_top}** (Şu An: {_anlik_toplam} / Hedef: {_hv_dep['barem']} {_hv_tercih})\n"
                + (f"• **AI DEĞERLENDİRME:** {_ai_kisa_not}" if _ai_kisa_not else "")
            )
            st.dataframe(pd.DataFrame(_hv_tablo_satir), use_container_width=True, hide_index=True)
            import havuz_ekstra as _hx
            st.caption(_hx.kalan_ortalama_bilgisi(_hv_dep["objeler"], _havuz_canli_skor_cek, _hv_dep["barem"], _hv_dep["tercih"]))
                
            
            _hedef_b = float(_hv_dep["barem"])
            _sec_t = _hv_dep["tercih"]
            _kalan_fark = round(_hedef_b - _anlik_toplam, 1)
            _tamam_mi = (_biten_havuz_mac == len(_hv_dep["objeler"]))

            if _sec_t == "ALT" and _anlik_toplam > _hedef_b:
                st.error(f"❌ **HAVUZ KAYBETTİ!** Toplam Skor ({_anlik_toplam}) sınırı ({_hedef_b} ALT) aştı!")
                st.progress(0)
                if not _hv_dep.get("bildirim_atildi"):
                    telegram_mesaj_gonder(tg_token, tg_chat_id, f"❌ HAVUZ KAYBETTİ! ({_hedef_b} ALT | Gerçekleşen Toplam: {_anlik_toplam})")
                    _hv_dep["bildirim_atildi"] = True
            elif _sec_t == "ÜST" and _anlik_toplam > _hedef_b:
                st.success(f"🏆 **HAVUZ ŞİMDİDEN KAZANDI!** Toplam Skor ({_anlik_toplam}) sınırı ({_hedef_b} ÜST) geçti!")
                st.progress(100)
                if not _hv_dep.get("bildirim_atildi"):
                    telegram_mesaj_gonder(tg_token, tg_chat_id, f"✅ HAVUZ KAZANDI! ({_hedef_b} ÜST | Gerçekleşen Toplam: {_anlik_toplam})")
                    _hv_dep["bildirim_atildi"] = True
            elif _tamam_mi:
                _kazandi_son = (_anlik_toplam < _hedef_b) if _sec_t == "ALT" else (_anlik_toplam > _hedef_b)
                if _kazandi_son:
                    st.success(f"🏆 **TEBRİKLER, HAVUZ KAZANDI!** ({_hedef_b} {_sec_t} | Final Toplam: {_anlik_toplam} | Oran: {_hv_dep['oran']})")
                    st.progress(100)
                else:
                    st.error(f"❌ **HAVUZ KAYBETTİ!** ({_hedef_b} {_sec_t} | Final Toplam: {_anlik_toplam})")
                    st.progress(0)
                if not _hv_dep.get("bildirim_atildi"):
                    _son_etiket = "✅ HAVUZ KAZANDI!" if _kazandi_son else "❌ HAVUZ KAYBETTİ!"
                    telegram_mesaj_gonder(tg_token, tg_chat_id, f"{_son_etiket} ({_hedef_b} {_sec_t} | Final Toplam: {_anlik_toplam} | Oran: {_hv_dep['oran']})")
                    _hv_dep["bildirim_atildi"] = True
            
            elif _sec_t == "ÜST" and _anlik_toplam > _hedef_b:
                st.success(f"🏆 **HAVUZ ŞİMDİDEN KAZANDI!** Toplam Skor ({_anlik_toplam}) sınırı ({_hedef_b} ÜST) geçti!")
                st.progress(100)
                if not _hv_dep.get("bildirim_atildi"):
                    telegram_mesaj_gonder(tg_token, tg_chat_id, f"✅ HAVUZ KAZANDI! ({_hedef_b} ÜST | Gerçekleşen Toplam: {_anlik_toplam})")
                    _hv_dep["bildirim_atildi"] = True
            elif _tamam_mi:
                _kazandi_son = (_anlik_toplam < _hedef_b) if _sec_t == "ALT" else (_anlik_toplam > _hedef_b)
                if _kazandi_son:
                    st.success(f"🏆 **TEBRİKLER, HAVUZ KAZANDI!** ({_hedef_b} {_sec_t} | Final Toplam: {_anlik_toplam} | Oran: {_hv_dep['oran']})")
                    st.progress(100)
                else:
                    st.error(f"❌ **HAVUZ KAYBETTİ!** ({_hedef_b} {_sec_t} | Final Toplam: {_anlik_toplam})")
                    st.progress(0)
                if not _hv_dep.get("bildirim_atildi"):
                    _son_etiket = "✅ HAVUZ KAZANDI!" if _kazandi_son else "❌ HAVUZ KAYBETTİ!"
                    telegram_mesaj_gonder(tg_token, tg_chat_id, f"{_son_etiket} ({_hedef_b} {_sec_t} | Final Toplam: {_anlik_toplam} | Oran: {_hv_dep['oran']})")
                    _hv_dep["bildirim_atildi"] = True
            else:
                _doluluk = int(min(100, round((_anlik_toplam / max(1.0, _hedef_b)) * 100)))
                st.info(f"📊 **Anlık Havuz Toplamı: {_anlik_toplam} / {_hedef_b} {_sec_t}** | Kalan Pay: **{_kalan_fark}** | Biten Maç: **{_biten_havuz_mac}/{len(_hv_dep['maclar'])}**")
                st.progress(_doluluk)
            import havuz_ekstra as _hx2
        _hx2.kasa_panosu_ciz(_anlik_toplam, _hedef_b, _sec_t, _hv_dep.get("oran", 1.5), _tamam_mi)    
elif gorunum == "AI Dogruluk Karnesi":
    st.subheader("📊 AI Doğruluk Karnesi & Spor Bazlı Başarı Analizi")
    import json, os
    if os.path.exists("gunluk_performans_karne_v2.json"):
        with open("gunluk_performans_karne_v2.json", "r", encoding="utf-8") as f:
            kv = json.load(f)
        kayitlar = []
        for kat_key, kat_ad in [("taraf", "Taraf (MS)"), ("barem", "Alt / Üst")]:
            for tarih_k, maclar in (kv.get(kat_key) or {}).items():
                if not isinstance(maclar, dict):
                    continue
                for m_ad, m in maclar.items():
                    if not isinstance(m, dict):
                        continue
                    t_str = str(m.get("tercih") or "")
                    if not t_str or t_str == "-" or t_str.upper().startswith("PAS"):
                        continue
                    dur = str(m.get("durum") or "")
                    sonuc = "Tuttu" if ("TUTTU" in dur or "Kazand" in dur) else ("Yattı" if ("YATTI" in dur or "Kaybet" in dur) else "Bekliyor")
                    kayitlar.append({
                        "Tarih": f"{tarih_k[6:8]}.{tarih_k[4:6]}.{tarih_k[0:4]}",
                        "Saat": m.get("saat", "--:--"),
                        "Kategori": kat_ad,
                        "Spor": m.get("spor", "Genel"),
                        "Maç": m_ad,
                        "Tahmin": t_str,
                        "Skor": m.get("skor", "vs"),
                        "Durum": sonuc
                    })
        if kayitlar:
            df_tum = pd.DataFrame(kayitlar)
            df_tum["_sira_s"] = df_tum["Saat"].astype(str).apply(lambda s: ("1" + s) if s[:2] < "12" else ("0" + s))
            df_tum = df_tum.sort_values(by=["Tarih", "_sira_s"], ascending=[False, True]).drop(columns=["_sira_s"])
            f1, f2, f3 = st.columns(3)
            tarihler = ["Tüm Günler (Genel Arşiv)"] + sorted(df_tum["Tarih"].unique().tolist(), reverse=True)
            secili_t = f1.selectbox("📅 Tarih:", tarihler)
            secili_s = f2.selectbox("🏅 Spor Dalı:", ["Tümü", "Futbol", "Basketbol"])
            secili_k = f3.selectbox("🎯 Kategori:", ["Tümü", "Taraf (MS)", "Alt / Üst"])

            df_k = df_tum.copy()
            if secili_t != "Tüm Günler (Genel Arşiv)":
                df_k = df_k[df_k["Tarih"] == secili_t]
            if secili_s != "Tümü":
                df_k = df_k[df_k["Spor"] == secili_s]
            if secili_k != "Tümü":
                df_k = df_k[df_k["Kategori"] == secili_k]

            tamamlanan = df_k[df_k["Durum"].isin(["Tuttu", "Yattı"])]
            toplam_t = len(df_k)
            tuttu_s = int((tamamlanan["Durum"] == "Tuttu").sum())
            yatti_s = int((tamamlanan["Durum"] == "Yattı").sum())
            bekleyen_s = int((df_k["Durum"] == "Bekliyor").sum())
            oran = int(round((tuttu_s / max(1, tuttu_s + yatti_s)) * 100)) if (tuttu_s + yatti_s) > 0 else 0

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Toplam AI Tahmini", f"{toplam_t} Maç")
            c2.metric("Tuttu (✅)", f"{tuttu_s} Maç")
            c3.metric("Yattı (❌)", f"{yatti_s} Maç")
            c4.metric("Net Başarı Oranı", f"%{oran}" if (tuttu_s + yatti_s) > 0 else f"⏳ {bekleyen_s} Bekliyor")

            st.divider()
            if not tamamlanan.empty:
                st.subheader("🏆 Spor & Kategori Bazlı Başarı (%)")
                ozet = tamamlanan.groupby(["Spor", "Kategori"]).agg(
                    Tamamlanan=("Durum", "count"),
                    Tuttu=("Durum", lambda s: int((s == "Tuttu").sum())),
                    Yatti=("Durum", lambda s: int((s == "Yattı").sum()))
                ).reset_index()
                ozet["Basari (%)"] = ((ozet["Tuttu"] / ozet["Tamamlanan"]) * 100).round(1)
                st.dataframe(ozet, use_container_width=True, hide_index=True)

            st.subheader(f"📋 Kayıtlı AI Tahminleri ({secili_t})")
            st.dataframe(df_k, use_container_width=True, hide_index=True)
        else:
            st.info("Henüz kayıtlı tahmin bulunmuyor. Maçlar analiz edildikçe tablo otomatik dolacaktır.")
    else:
        st.info("Karne dosyası henüz oluşmadı. Bülten taraması çalıştığında otomatik dolacaktır.")
elif gorunum == "Puan Durumu":
    st.subheader(f"{lig} - Guncel Puan Durumu")
    try:
        r = requests.get(f"{puan_basi}{yol}/standings", headers=basliklar, timeout=8).json()
        satirlar = list()
        for g in r.get("children", list()):
            for i, e in enumerate(g.get("standings", {}).get("entries", list()), 1):
                st_dict = {s["name"]: s["displayValue"] for s in e.get("stats", list())}
                satirlar.append(
                    {
                        "Grup": g.get("name", ""),
                        "Sira": i,
                        "Takim": e["team"]["displayName"],
                        "O": st_dict.get("gamesPlayed", "-"),
                        "G": st_dict.get("wins", "-"),
                        "M": st_dict.get("losses", "-"),
                        "Puan/Oran": st_dict.get("points", st_dict.get("winPercent", "-")),
                    }
                )
        if satirlar:
            puan_df = pd.DataFrame(satirlar)
            st.dataframe(puan_df, use_container_width=True, hide_index=True)
            st.download_button(
                "Puan Durumunu Excel Olarak Indir",
                data=excel_dosyasi_olustur(puan_df),
                file_name=f"{lig}_Puan_Durumu.xlsx",
            )
        else:
            st.info("Bu lig icin su an puan durumu tablosu yok.")
    except Exception:
        st.info("Bu lig icin su an puan durumu tablosu mevcut degil.")

elif gorunum == "AI Gunun Radari (Tum Ligler)":
    st.subheader(f"AI Gunun Radari | {tarih_obj.strftime('%d.%m.%Y')} Tum Ligler Taramasi")
    st.write("Tek tikla dunya genelindeki tum aktif ligleri tarayarak en yuksek guven oranina sahip banko tahminleri listeler.")
    if st.button("Tum Ligleri Simdi Tara ve En Guclu Tahminleri Bul", type="primary"):
        tum_radar = list()
        ilerleme = st.progress(0)
        toplam_islem = sum(len(v) for v in TUM_LIGLER.values())
        sayac = 0
        for s_adi, lig_sozluk in TUM_LIGLER.items():
            for l_adi, l_yolu in lig_sozluk.items():
                sayac += 1
                ilerleme.progress(min(1.0, sayac / toplam_islem))
                try:
                    resp = (
                        _el_get(tarih)
                        if l_yolu == "euroleague_resmi"
                        else requests.get(
                            f"{url_basi}{l_yolu}/scoreboard?dates={tarih}", headers=basliklar, timeout=5
                        ).json()
                    )
                    for ev in resp.get("events", list()):
                        comp = ev.get("competitions", list()).pop(0)
                        t_list = comp.get("competitors", list())
                        t1, t2 = t_list.pop(0), t_list.pop(0)
                        ev_t = t1 if t1["homeAway"] == "home" else t2
                        dep_t = t2 if t1["homeAway"] == "home" else t1
                        ev_ad, dep_ad = ev_t["team"]["displayName"], dep_t["team"]["displayName"]
                        ev_r = ev_t.get("records", list()).pop(0).get("summary", "0-0") if ev_t.get("records") else "0-0"
                        dep_r = dep_t.get("records", list()).pop(0).get("summary", "0-0") if dep_t.get("records") else "0-0"
                        st_code = ev["status"]["type"]["state"]
                        _, _, en_iyi = coklu_tahmin_motoru(
                            ev_ad,
                            dep_ad,
                            ev_r,
                            dep_r,
                            s_adi,
                            l_adi,
                            0,
                            0,
                            st_code,
                            int(ev_t.get("score", 0)),
                            int(dep_t.get("score", 0)),
                        )
                        tum_radar.append(
                            {
                                "Spor": s_adi,
                                "Lig": l_adi,
                                "Mac": f"{ev_ad} vs {dep_ad}",
                                "Durum": ev["status"]["type"]["shortDetail"],
                                "AI En Guclu Tahmin": en_iyi["AI Tahmin Secenegi"],
                                "Guven": f"%{en_iyi['GuvenInt']}",
                                "GuvenInt": en_iyi["GuvenInt"],
                            }
                        )
                except Exception:
                    pass
        st.session_state.radar_sonuclari = sorted(tum_radar, key=lambda x: x["GuvenInt"], reverse=True)
    if st.session_state.radar_sonuclari:
        radar_df = pd.DataFrame(st.session_state.radar_sonuclari).drop(columns=("GuvenInt",), errors="ignore")
        st.success(f"Toplam {len(radar_df)} mac tarandi ve guven sirasina gore listelendi!")
        st.dataframe(radar_df, use_container_width=True, hide_index=True)
        st.download_button(
            "Gunun Radar Raporunu Excel Indir",
            data=excel_dosyasi_olustur(radar_df),
            file_name=f"AI_Radar_{tarih}.xlsx",
    )


else:
    secili_ligler = list(TUM_LIGLER[spor].items()) if lig == "Tumu (Butun Ligler)" else [(lig, yol)]
    maclar = list()
    banko_havuzu = list()
    from concurrent.futures import ThreadPoolExecutor as _TPE
    def _lig_hizli_cek(_item):
        _la, _ay = _item
        if _ay == "euroleague_resmi":
            return _la, _ay, {}
        try:
            return _la, _ay, requests.get(f"{url_basi}{_ay}/scoreboard?dates={tarih}&limit=100", headers=basliklar, timeout=5).json()
        except Exception:
            return _la, _ay, {}
    with _TPE(max_workers=12) as _ex:
        _paralel_sonuc = list(_ex.map(_lig_hizli_cek, secili_ligler))
    if any(_ay == "euroleague_resmi" for _, _ay in secili_ligler):
        _paralel_sonuc.append(("EuroLeague", "euroleague_resmi", _el_get(tarih)))
    for aktif_lig_ad, aktif_yol, r in _paralel_sonuc:
        for ev in r.get("events", list()):
            try:
                mac_id = ev.get("id", "")
                comp = ev.get("competitions", list()).pop(0)
                t_list = comp.get("competitors", list())
                t1, t2 = t_list.pop(0), t_list.pop(0)
                ev_t = t1 if t1.get("homeAway") == "home" else t2
                dep_t = t2 if t1.get("homeAway") == "home" else t1
                ev_ad_ham = ev_t.get("team", {}).get("displayName", "")
                dep_ad = dep_t.get("team", {}).get("displayName", "")
                ev_ad = ev_ad_ham
                ev_id, dep_id = ev_t.get("team", {}).get("id", ""), dep_t.get("team", {}).get("id", "")
                ev_r_l, dep_r_l = ev_t.get("records", list()), dep_t.get("records", list())
                ev_rec = ev_r_l.pop(0).get("summary", "0-0") if ev_r_l else "0-0"
                dep_rec = dep_r_l.pop(0).get("summary", "0-0") if dep_r_l else "0-0"
                state = ev.get("status", {}).get("type", {}).get("state", "pre")
                durum_detay = ev.get("status", {}).get("type", {}).get("shortDetail", "")
                ev_s_int = int(float(ev_t.get("score", 0) or 0))
                dep_s_int = int(float(dep_t.get("score", 0) or 0))
                if (durum_filtre == "Sadece Canli Maclar" and state != "in") or (durum_filtre == "Oynanacak Maclar" and state != "pre") or (durum_filtre == "Biten Maclar" and state != "post"):
                    continue
                is_fav = bool(favori and (favori in ev_ad.lower() or favori in dep_ad.lower()))
                if favori and not is_fav:
                    continue
                mac_saat_tr = (datetime.fromisoformat(ev.get("date", "").replace("Z", "+00:00")) + timedelta(hours=3)).strftime("%H:%M") if ev.get("date") else durum_detay
                temiz_sure = durum_detay.replace("Half", "IY").replace("End of", "Sonu").replace("1st", "1P").replace("2nd", "2P").replace("3rd", "3P").replace("4th", "4P")
                durum_gosterim = f"🔴 {temiz_sure} CANLI" if state == "in" else (f"🏁 MS ({temiz_sure})" if state == "post" else f"⏰ {mac_saat_tr}")
                skor_gosterim = f"{ev_s_int} - {dep_s_int}" if state in ("in", "post") else "vs"
                if state == "in":
                    if mac_id in st.session_state.eski_skorlar and st.session_state.eski_skorlar.get(mac_id) != skor_gosterim:
                        st.toast(f"SKOR DEGISTI! {ev_ad} {skor_gosterim} {dep_ad}")
                    st.session_state.eski_skorlar[mac_id] = skor_gosterim
                iy_ceyrek_str = periyot_ve_iy_cikar(ev_t, dep_t, spor, state)
                if aktif_yol == "euroleague_resmi" or "euroleague" in aktif_lig_ad.lower() or "basket" in aktif_lig_ad.lower(): spor = "Basketbol"
                ozet_tahmin = ""
                _saha_ozet, _etki_p, _tempo_p, _kritik_al = "Saha & Kadro Dengeli", 0.0, 0.0, ""
                if state == "in":
                    _saha_ozet, _etki_p, _tempo_p, _kritik_al = koc_ve_rotasyon_etkisi_getir(aktif_yol, mac_id, ev_id, dep_id, spor, ev_ad, dep_ad)
                deger_rapor = {"tuzak_notu": ""}
                if state in ("pre", "in"):
                    deger_rapor = beyin.mac_deger_analizi(spor, aktif_lig_ad, ev_ad, dep_ad, ev_rec, dep_rec, state=state)
                try:
                    import mimari_5katman as _m5
                    _m5_sonuc = _m5.bes_katman_analiz(spor, aktif_lig_ad, ev_ad, dep_ad, ev_rec, dep_rec, state, ev_s_int, dep_s_int, durum_detay)
                    deger_rapor.update(_m5_sonuc)
                    if _etki_p != 0.0 or _tempo_p != 0.0:
                        _m5.saha_ve_kadro_etkisi_uygula(deger_rapor, spor, ev_ad, dep_ad, _etki_p, _tempo_p, _saha_ozet)
                    ozet_tahmin = deger_rapor.get("ozet_satir", _m5_sonuc["ozet_satir"])
                except Exception as _m5_err:
                    ozet_tahmin = f"M5 Hata: ({_m5_err})"

                if not deger_rapor.get("tuzak_notu"):
                    banko_havuzu.append({
                        "mac": f"{ev_ad} vs {dep_ad}",
                        "lig": aktif_lig_ad,
                        "yol": aktif_yol,
                        "ev": ev_ad,
                        "dep": dep_ad,
                        "ozet": ozet_tahmin,
                        "saha": _saha_ozet,
                        "guven": deger_rapor.get("oran_sutun", ""),
                        "guven_int": int(deger_rapor.get("guven", 0)),
                    })

                maclar.append({"ID": mac_id, "Spor": spor, "Lig": aktif_lig_ad, "LigYolu": aktif_yol, "EvID": ev_id, "DepID": dep_id, "State": state, "Durum": durum_detay})
                _mac_tek = f"{ev_ad} vs {dep_ad}"
                _bitti_mi = state not in ("pre", "in") or not isinstance(deger_rapor, dict)
                _ev_v = "-" if _bitti_mi else deger_rapor.get("ev_sutun", "-")
                _brm_v = "-" if _bitti_mi else deger_rapor.get("barem_tercih", "-")
                _db_birlesik = "-" if _bitti_mi else (f"{_ev_v} | {_brm_v}" if _ev_v != "-" else _brm_v)
                maclar[-1]["Mac"] = _mac_tek
                maclar[-1]["Maç"] = _mac_tek
                maclar[-1]["Dakika / Ceyrek"] = durum_gosterim
                maclar[-1]["Canli Skor"] = skor_gosterim
                maclar[-1]["📊 Karar"] = "🏁 Maç Bitti" if _bitti_mi else (_saha_ozet if (state in ("pre", "in") and _saha_ozet != "Saha & Kadro Dengeli") else deger_rapor.get("karar_etiket", ozet_tahmin))
                maclar[-1]["🎯 Tercih"] = "-" if _bitti_mi else deger_rapor.get("ana_tercih", "-")
                maclar[-1]["📈 İhtimal & Oran"] = "-" if _bitti_mi else deger_rapor.get("oran_sutun", "-")
                maclar[-1]["🎯 Değer & Barem"] = _db_birlesik
            except Exception:
                continue

    

    st.markdown("""
        <style>
        .pro-wrap {background:linear-gradient(180deg,#F8FAFC 0%,#F1F5F9 100%); padding:18px; border-radius:20px; border:1px solid #E2E8F0; margin:12px 0 20px 0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;}
        .pro-head {display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; padding:0 6px;}
        .pro-title {font-size:18px; font-weight:800; color:#0F172A; letter-spacing:-0.3px;}
        .pro-sub {font-size:12px; color:#475569; font-weight:700; background:#FFFFFF; padding:5px 12px; border-radius:99px; border:1px solid #E2E8F0; box-shadow:0 1px 2px rgba(0,0,0,0.03);}
        .pro-row {display:grid; grid-template-columns:86px 1.55fr 145px 1.45fr 1.45fr; align-items:center; gap:14px; background:#FFFFFF; border:1px solid #E2E8F0; border-left:4px solid #CBD5E1; border-radius:14px; padding:12px 16px; margin-bottom:9px; box-shadow:0 2px 6px rgba(15,23,42,0.03); transition:all .18s ease;}
        .pro-row:hover {border-color:#94A3B8; box-shadow:0 6px 16px rgba(15,23,42,0.07); transform:translateY(-1px);}
        .pro-row.accent-green {border-left-color:#16A34A;}
        .pro-row.accent-blue {border-left-color:#0284C7;}
        .pro-row.accent-amber {border-left-color:#D97706;}
        .p-time-box {display:flex; flex-direction:column; align-items:center; justify-content:center; background:#F8FAFC; border:1px solid #E2E8F0; border-radius:10px; padding:6px 4px; text-align:center;}
        .p-dk {font-size:12px; font-weight:800; color:#1E293B;}
        .p-live {display:inline-block; background:#FEF2F2; color:#DC2626; padding:3px 7px; border-radius:7px; font-weight:800; font-size:11px; border:1px solid #FECACA;}
        .p-skor-mini {font-size:11px; font-weight:700; color:#64748B; margin-top:2px;}
        .p-teams {display:flex; flex-direction:column; gap:3px;}
        .p-team-line {font-size:13.5px; font-weight:700; color:#0F172A; line-height:1.25; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
        .p-team-line.away {color:#334155; font-weight:600;}
        .p-badge {display:inline-flex; align-items:center; justify-content:center; padding:5px 10px; border-radius:99px; font-size:11px; font-weight:700; white-space:nowrap; text-align:center;}
        .b-green {background:#DCFCE7; color:#15803D; border:1px solid #BBF7D0;}
        .b-blue {background:#E0F2FE; color:#0369A1; border:1px solid #BAE6FD;}
        .b-amber {background:#FEF3C7; color:#B45309; border:1px solid #FDE68A;}
        .b-gray {background:#F1F5F9; color:#475569; border:1px solid #E2E8F0;}
        .p-pick-box {display:flex; flex-direction:column; gap:4px;}
        .p-tercih {font-size:13px; font-weight:800; color:#0F172A; line-height:1.25;}
        .p-oran-pill {display:inline-block; width:fit-content; font-size:11.5px; font-weight:700; color:#334155; background:#F8FAFC; padding:2px 8px; border-radius:6px; border:1px solid #E2E8F0;}
        .p-detay {display:flex; flex-direction:column; gap:3px; font-size:12px; font-weight:700; color:#1E293B; line-height:1.3;}
        .p-eksik-pill {font-size:11px; font-weight:600; color:#64748B;}
        </style>
        """, unsafe_allow_html=True)
import os as _os_s, json as _js_s, re as _re_s
_sv_bilgi = _js_s.load(open("sistem_versiyon.json", "r", encoding="utf-8")) if _os_s.path.exists("sistem_versiyon.json") else {"surum": 1.0, "esik": 62}
if not maclar:
    st.info(f"📅 Seçili tarihte ({tarih}) aktif/başlamamış yeni maç kalmadı; aşağıda o güne ait Performans Karnesi sonuçları listelenmektedir.")
_ara_q = st.text_input("🔍 Takım veya Tahmin Ara (Futbol / Basketbol)", placeholder="Örn: Barcelona, Lakers, 2.5 ÜST, MS 1...", key="alt_karne_ara")
if _ara_q:
    maclar = [m for m in maclar if _ara_q.lower() in f"{m.get('Maç','')} {m.get('Lig','')} {m.get('🎯 Tercih','')} {m.get('📊 Değer & Barem','')}".lower()]
def _temiz_tk_ad(_ad_ham):
    for _sp_kel in ("TARFIN ISTANBUL", "MERIDIANBET BELGRADE", "MOZZART BET BELGRADE", "RAPYD TEL AVIV", "VITORIA-GASTEIZ", "KOSNER ", "IBI ", "OLIMPIA MILAN", "BASKETBALL", "BASKET"):
        _ad_ham = _re_s.sub(_sp_kel, "", _ad_ham, flags=_re_s.IGNORECASE)
    return " ".join(_ad_ham.split()).title() if _ad_ham.isupper() else " ".join(_ad_ham.split())
_kart_html = [f"<div class='pro-wrap'><div class='pro-head'><div class='pro-title'>⚡ {lig} · Canlı Analiz & Akış Terminali</div><div class='pro-sub'>{len(maclar)} Karşılaşma · v{_sv_bilgi.get('surum',1.0)} · Eşik %{_sv_bilgi.get('esik',62)}</div></div>"]
for _m in sorted(maclar, key=lambda x: (0 if "CANLI" in str(x.get("Dakika / Çeyrek","")) else (2 if ("Bitti" in str(x.get("Dakika / Çeyrek","")) or "MS (" in str(x.get("Dakika / Çeyrek",""))) else 1))):
    _dk = str(next((v for k, v in _m.items() if any(x in k for x in ("Dakika", "Saat", "Durum", "Çeyrek")) and v), ""))
    def _tr_saat_ve_sira(_m_item):
        _dk_raw = str(next((v for k, v in _m_item.items() if any(x in k for x in ("Dakika", "Saat", "Durum", "Çeyrek")) and v), ""))
        _m_est = _re_s.search(r"(\d{1,2}):(\d{2})\s*(AM|PM)\s*EST", _dk_raw, _re_s.IGNORECASE)
        _m_cet = _re_s.match(r"^(\d{1,2}):(\d{2})$", _dk_raw.strip())
        if _m_est:
            _eh, _em, _ap = int(_m_est.group(1)), int(_m_est.group(2)), _m_est.group(3).upper()
            if _ap == "PM" and _eh != 12: _eh += 12
            elif _ap == "AM" and _eh == 12: _eh = 0
            _dk_raw = f"{(_eh + 8) % 24:02d}:{_em:02d}"
        elif _m_cet:
            _ch, _cm = int(_m_cet.group(1)), int(_m_cet.group(2))
            _dk_raw = f"{(_ch + 2) % 24:02d}:{_cm:02d}"
        if "CANLI" in _dk_raw:
            return (0, 0, 0, _dk_raw)
        if "Bitti" in _dk_raw or "MS (" in _dk_raw:
            return (2, 99, 99, _dk_raw)
        _sp = _re_s.match(r"^(\d{2}):(\d{2})$", _dk_raw.strip())
        if _sp:
            _hh, _mm = int(_sp.group(1)), int(_sp.group(2))
            return (1, _hh + 24 if _hh < 12 else _hh, _mm, _dk_raw)
        return (1, 99, 99, _dk_raw)

for _m in sorted(maclar, key=lambda x: _tr_saat_ve_sira(x)[:3]):
    _dk = _tr_saat_ve_sira(_m)[3]
    _skr_val = str(_m.get("Canlı Skor", "vs"))
    _skr_html = f"<div class='p-skor-mini'>{_skr_val}</div>" if _skr_val and _skr_val != "vs" else ""
    _dk_h = f"<div class='p-time-box'><span class='p-live'>{_dk}</span>{_skr_html}</div>" if "CANLI" in _dk else f"<div class='p-time-box'><span class='p-dk'>{_dk}</span>{_skr_html}</div>"
    _kr = str(next((v for k, v in _m.items() if "Karar" in k), ""))
    _cls = "b-green" if "DEĞERLİ" in _kr else ("b-blue" if ("CANLI" in _kr or "İSTATİSTİK" in _kr or "FAVORİ" in _kr) else ("b-amber" if "ASKIDA" in _kr else "b-gray"))
    _row_acc = "accent-green" if "DEĞERLİ" in _kr else ("accent-blue" if ("CANLI" in _kr or "İSTATİSTİK" in _kr or "FAVORİ" in _kr) else ("accent-amber" if "ASKIDA" in _kr else ""))
    _mac_raw = str(_m.get("Maç", ""))
    if " vs " in _mac_raw:
        _t_ev, _t_dep = _mac_raw.split(" vs ", 1)
        _teams_h = f"<div class='p-teams'><div class='p-team-line'>{_temiz_tk_ad(_t_ev)}</div><div class='p-team-line away'>{_temiz_tk_ad(_t_dep)}</div></div>"
    else:
        _teams_h = f"<div class='p-teams'><div class='p-team-line'>{_temiz_tk_ad(_mac_raw)}</div></div>"
    _trc_s = _temiz_tk_ad(str(next((v for k, v in _m.items() if "Tercih" in k), "-")))
    _orn_s = str(next((v for k, v in _m.items() if "Oran" in k or "İhtimal" in k), "-"))
    _d_parca = str(next((v for k, v in _m.items() if "Barem" in k), "")).replace("⚡ Canlı Akış | ", "").split(" · ")
    _ust_d = _d_parca[0]
    _alt_d = " · ".join(_d_parca[1:]) if len(_d_parca) > 1 else ""
    _sag_html = f"<div class='p-detay'><div>{_ust_d}</div>" + (f"<div class='p-eksik-pill'>{_alt_d}</div></div>" if _alt_d else "</div>")
    _kart_html.append(f"<div class='pro-row {_row_acc}'>{_dk_h}{_teams_h}<span class='p-badge {_cls}'>{_kr}</span><div class='p-pick-box'><div class='p-tercih'>{_trc_s}</div><div class='p-oran-pill'>{_orn_s}</div></div>{_sag_html}</div>")
_kart_html.append("</div>")
st.markdown("".join(_kart_html), unsafe_allow_html=True)
import os as _os_k, json as _js_k
_karne_yol = "gunluk_performans_karne_v2.json"
if not _os_k.path.exists(_karne_yol) and not st.session_state.get("_kv_karne_cekildi"):
    st.session_state["_kv_karne_cekildi"] = True
    try:
        _kv_r = requests.get("https://rapid-cell-74eb." + "demirbasmehmet140." + "workers.dev/", params={"karne_oku": "1"}, timeout=5)
        if _kv_r.status_code == 200 and isinstance(_kv_r.json(), dict) and ("taraf" in _kv_r.json() or "barem" in _kv_r.json()):
            _js_k.dump(_kv_r.json(), open(_karne_yol, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass
_kr_veri = _js_k.load(open(_karne_yol, "r", encoding="utf-8")) if _os_k.path.exists(_karne_yol) else {"taraf": {}, "barem": {}}
_kr_veri.setdefault("taraf", {})
_kr_veri.setdefault("barem", {})
_t_str = str(tarih)
_kr_veri["taraf"].setdefault(_t_str, {})
_kr_veri["barem"].setdefault(_t_str, {})
_deg = False
for _k_cln in ("taraf", "barem"):
 _d29 = (_kr_veri.get(_k_cln) or {}).get("20261129", {})
 for _m_cln in [k for k, v in _d29.items() if v.get("spor") == "Basketbol" and str(v.get("saat","")).startswith(("02:", "03:", "04:", "05:"))]:
     del _d29[_m_cln]
     _deg = True
for _m in maclar:
    _mac_ad = str(_m.get("Maç", ""))
    _terc = str(next((v for k, v in _m.items() if "Tercih" in k), ""))
    _brm_raw = str(next((v for k, v in _m.items() if "Barem" in k), "")).split(" · ")
    _brm = _brm_raw[0].split(" | ")[-1].strip()
    _dk_m = str(next((v for k, v in _m.items() if "Dakika" in str(k)), ""))
    _sk_m = str(next((v for k, v in _m.items() if "Skor" in str(k)), "vs"))
    if not _mac_ad:
        continue
    if "CANLI" not in _dk_m and "Bitti" not in _dk_m and "MS (" not in _dk_m:
        _pas_taraf = ("PAS GEÇ" in _terc.upper() or "PAS GEC" in _terc.upper() or not _terc.strip() or _terc.strip() == "-")
        if _pas_taraf and _mac_ad in _kr_veri["taraf"][_t_str]:
            del _kr_veri["taraf"][_t_str][_mac_ad]
            _deg = True
        elif not _pas_taraf and _mac_ad not in _kr_veri["taraf"][_t_str] and ":" in _dk_m and str(tarih) >= datetime.now(timezone(timedelta(hours=3))).strftime("%Y%m%d"):
            _kr_veri["taraf"][_t_str][_mac_ad] = {"spor": str(_m.get("Spor", "Spor")), "saat": _dk_m, "mac": _mac_ad, "tercih": _terc, "skor": "vs", "durum": "⏳ Bekliyor"}
            _deg = True
        _pas_barem = ("PAS" in _brm.upper() or ("UST" not in _brm.upper() and "ÜST" not in _brm.upper() and "ALT" not in _brm.upper()))
        if _pas_barem and _mac_ad in _kr_veri["barem"][_t_str]:
            del _kr_veri["barem"][_t_str][_mac_ad]
            _deg = True
        elif not _pas_barem and _mac_ad not in _kr_veri["barem"][_t_str] and ":" in _dk_m and str(tarih) >= datetime.now(timezone(timedelta(hours=3))).strftime("%Y%m%d"):
            _kr_veri["barem"][_t_str][_mac_ad] = {"spor": str(_m.get("Spor", "Spor")), "saat": _dk_m, "mac": _mac_ad, "tercih": _brm, "skor": "vs", "durum": "⏳ Bekliyor"}
            _deg = True
            _kr_veri["barem"][_t_str][_mac_ad] = {"spor": str(_m.get("Spor", "Spor")), "mac": _mac_ad, "tercih": _brm, "skor": "vs", "durum": "⏳ Bekliyor"}
            _deg = True
    for _kat in ("taraf", "barem"):
        if _mac_ad in _kr_veri[_kat][_t_str]:
            _eski = _kr_veri[_kat][_t_str][_mac_ad]
            if _dk_m and "CANLI" not in _dk_m and "Bitti" not in _dk_m and "MS (" not in _dk_m and not _eski.get("saat"):
                _eski["saat"] = _dk_m
                _eski["spor"] = str(_m.get("Spor", _eski.get("spor", "Spor")))
                _deg = True
            if _kat == "taraf" and not _eski.get("tercih") and _terc and "PAS" not in _terc.upper():
                _eski["tercih"] = _terc
                _deg = True
            if "CANLI" not in _dk_m and ":" not in _dk_m and "-" in _sk_m and _eski.get("durum") not in ("✅ TUTTU", "❌ YATTI"):
                _p_sk = [int(float(x.strip())) for x in _sk_m.split("-")]
                _es, _ds = _p_sk[0], _p_sk[1]
                _t_up = _eski.get("tercih", "")
                if _kat == "taraf":
                    _tuttu = (("1X" in _t_up and _es >= _ds) or ("X2" in _t_up and _ds >= _es) or ("MS 1" in _t_up and _es > _ds) or ("MS 2" in _t_up and _ds > _es) or ("MS X" in _t_up and _es == _ds))
                else:
                    _lim = float(next((x for x in _t_up.replace("(", " ").replace(")", " ").split() if "." in x and x.replace(".", "", 1).isdigit()), 2.5))
                    _ev_ad_k, _dep_ad_k = [p.strip() for p in _mac_ad.split(" vs ")] if " vs " in _mac_ad else ("", "")
                    _kontrol_sk = float(_es + _ds)
                    _tuttu = (_kontrol_sk > _lim) if "UST" in _t_up else (_kontrol_sk < _lim)
                _eski["skor"] = _sk_m
                _eski["durum"] = "✅ TUTTU" if _tuttu else "❌ YATTI"
                _deg = True
            elif "CANLI" in _dk_m and "-" in _sk_m:
                _eski["skor"] = _sk_m
                _eski["durum"] = f"📡 Canlı ({_sk_m})"
                _deg = True
_bekleyen_var = any(v.get("durum") not in ("✅ TUTTU", "❌ YATTI") for _k_x in ("taraf", "barem") for _g_x in list((_kr_veri.get(_k_x) or {}).values())[-2:] for v in _g_x.values())
if _bekleyen_var and (time.time() - st.session_state.get("_son_sonuc_t", 0)) > 600:
    st.session_state["_son_sonuc_t"] = time.time()
    try:
        _dun_s = (datetime.now(timezone(timedelta(hours=3))) - timedelta(days=1)).strftime("%Y%m%d")
        _bugun_gercek = datetime.now(timezone(timedelta(hours=3))).strftime("%Y%m%d")
        _sonuc_harita = {}
        for _sp_u, _lgs_u in [("soccer", ["eng.1","esp.1","ita.1","ger.1","fra.1","tur.1","ned.1","por.1","bel.1","uefa.champions","uefa.europa","ger.dfb_pokal","esp.copa_del_rey","ita.coppa_italia","ned.cup","eng.fa","eng.league_cup","fra.coupe_de_france","por.taca.portugal","bel.cup","tur.cup"]), ("basketball", ["nba","euroleague","eurocup","tur.bsl","esp.acb","ita.lba","ger.bbl","fra.lnb"])]:
            for _lg_u in _lgs_u:
                for _dt_u in (_dun_s, _bugun_gercek):
                    try:
                        _ru = requests.get(f"https://espn.com{_sp_u}/{_lg_u}/scoreboard", params={"dates": _dt_u}, timeout=4).json()
                        for _evu in _ru.get("events", []):
                            _cmpu = (_evu.get("competitions") or [{}])[0]
                            _st_u = ((_cmpu.get("status") or {}).get("type") or {}).get("state", "")
                            _tk_u = _cmpu.get("competitors") or []
                            if len(_tk_u) >= 2:
                                _ev_u = next((t for t in _tk_u if t.get("homeAway") == "home"), _tk_u[0])
                                _dp_u = next((t for t in _tk_u if t.get("homeAway") == "away"), _tk_u[1])
                                _nm_u = f"{(_ev_u.get('team') or {}).get('displayName','')} vs {(_dp_u.get('team') or {}).get('displayName','')}"
                                _sonuc_harita[_nm_u] = (_st_u, int(float(_ev_u.get("score") or 0)), int(float(_dp_u.get("score") or 0)))
                    except Exception:
                        pass
        for _k_x in ("taraf", "barem"):
            for _dt_k in (_dun_s, _bugun_gercek):
                for _m_ad, _kayit in ((_kr_veri.get(_k_x) or {}).get(_dt_k) or {}).items():
                    if _kayit.get("durum") in ("✅ TUTTU", "❌ YATTI"):
                        continue
                    if _m_ad in _sonuc_harita:
                        _st_b, _es_b, _ds_b = _sonuc_harita[_m_ad]
                        _sk_b = f"{_es_b}-{_ds_b}"
                        if _st_b == "post":
                            _tp_b = _kayit.get("tercih", "")
                            if _k_x == "taraf":
                                _ok_b = (("1X" in _tp_b and _es_b >= _ds_b) or ("X2" in _tp_b and _ds_b >= _es_b) or ("MS 1" in _tp_b and _es_b > _ds_b) or ("MS 2" in _tp_b and _ds_b > _es_b) or ("MS X" in _tp_b and _es_b == _ds_b))
                            else:
                                _lm_b = float(next((x for x in _tp_b.replace("(", " ").split() if "." in x and x.replace(".","").isdigit()), 2.5))
                                _ok_b = ((_es_b + _ds_b) > _lm_b) if "UST" in _tp_b else ((_es_b + _ds_b) < _lm_b)
                            _kayit["skor"], _kayit["durum"], _deg = _sk_b, ("✅ TUTTU" if _ok_b else "❌ YATTI"), True
                        elif _st_b == "in" and _kayit.get("skor") != _sk_b:
                            _kayit["skor"], _kayit["durum"], _deg = _sk_b, f"⚡ Canlı ({_sk_b})", True
    except Exception:
        pass
if _deg:
    for _kat in ("taraf", "barem"):
        _kr_veri[_kat] = dict(list(_kr_veri[_kat].items())[-14:])
    _js_k.dump(_kr_veri, open(_karne_yol, "w", encoding="utf-8"), ensure_ascii=False)
st.markdown("### 📊 Günlük Performans & AI Tahmin Karnesi (Futbol & Basketbol)")
_kr_tarihler = sorted(set(list((_kr_veri.get("taraf") or {}).keys()) + list((_kr_veri.get("barem") or {}).keys()) + [str(tarih)]), reverse=True)
_secili_kr_t = st.selectbox("📅 Karne Tarihi Seçin:", _kr_tarihler, index=0, format_func=lambda x: f"{x[6:8]}.{x[4:6]}.{x[:4]}" if len(str(x)) == 8 else str(x), key="karne_tarih_sec")
_tab_taraf, _tab_barem = st.tabs(["🎯 Taraf Karnesi (MS & Çifte Şans)", "⚽ Gol / Sayı Karnesi (Alt & Üst)"])
def _saat_sirasi(x_item):
    _s_txt = "".join(ch for ch in str(x_item.get("saat", "99:99")) if ch.isdigit() or ch == ":")
    if ":" in _s_txt and len(_s_txt) >= 4:
        _p = _s_txt.split(":")
        _h = int(_p[0]) if _p[0].isdigit() else 99
        _m_v = int(_p[1][:2]) if len(_p) > 1 and _p[1][:2].isdigit() else 99
        return (1 if _h < 12 else 0, _h, _m_v)
    return (2, 99, 99)
    for _tab_obj, _kat_ad in ((_tab_taraf, "taraf"), (_tab_barem, "barem")):
        with _tab_obj:
            _dolu = [str(_secili_kr_t)] if _kr_veri[_kat_ad].get(str(_secili_kr_t)) else []
            for _g_t in _dolu:
                _g_tum = list(_kr_veri[_kat_ad][_g_t].values())
                _g_tut = sum(1 for x in _g_tum if x.get("durum") == "✅ TUTTU")
                _g_yat = sum(1 for x in _g_tum if x.get("durum") == "❌ YATTI")
                _g_fmt = f"{_g_t[6:8]}.{_g_t[4:6]}.{_g_t[:4]}" if len(str(_g_t)) == 8 else str(_g_t)
                with st.expander(f"🗓️ {_g_fmt} Karnesi ({len(_g_tum)} Maç) | ✅ {_g_tut} Tuttu · ❌ {_g_yat} Yattı", expanded=True):
                    for _sp_ad, _sp_ikon in (("Futbol", "⚽"), ("Basketbol", "🏀")):
                        _g_m = sorted([x for x in _g_tum if x.get("spor") == _sp_ad or (_sp_ad == "Futbol" and x.get("spor") not in ("Futbol", "Basketbol"))], key=_saat_sirasi)
                        if not _g_m:
                            continue
                        _tut = sum(1 for x in _g_m if x.get("durum") == "✅ TUTTU")
                        _yat = sum(1 for x in _g_m if x.get("durum") == "❌ YATTI")
                        _bit = _tut + _yat
                        _bsr = f"%{round((_tut / _bit) * 100, 1)}" if _bit > 0 else "Maçlar Bekleniyor"
                        st.markdown(f"<div style='background:#EFF6FF;border:1px solid #BFDBFE;padding:8px 12px;border-radius:8px;margin-bottom:6px;font-weight:700;'>{_sp_ikon} {_sp_ad} · {_g_fmt} ({len(_g_m)} Tahmin) | ✅ {_tut} Tuttu · ❌ {_yat} Yattı | 🎯 Başarı: {_bsr}</div>", unsafe_allow_html=True)
                        for _km in _g_m:
                            _rnk = "#DCFCE7" if _km.get("durum") == "✅ TUTTU" else ("#FEE2E2" if _km.get("durum") == "❌ YATTI" else "#F8FAFC")
                            _saat_ek = f"⏰ {_km.get('saat')} | " if _km.get('saat') else ""
                            st.markdown(f"<div style='background:{_rnk};padding:8px 12px;border-radius:6px;margin-bottom:4px;font-size:13px;'>{_sp_ikon} {_saat_ek}<b>{_km.get('mac','')}</b> — <i>{_km.get('tercih','')}</i> <span style='float:right;'>Skor: <b>{_km.get('skor','-')}</b> | <b>{_km.get('durum','')}</b></span></div>", unsafe_allow_html=True)
        _stat_g = {k: list((0, 0)) for k in ("Futbol", "Basketbol", "MS 1/2", "Çifte Şans (1X/X2)", "ÜST / ALT")}
        for _k_s in ("taraf", "barem"):
            for _dt_s in (_kr_veri.get(_k_s) or {}).values():
                for _it_s in (_dt_s or {}).values():
                    _dr_s = _it_s.get("durum", "")
                    if _dr_s not in ("✅ TUTTU", "❌ YATTI"):
                        continue
                    _ok_s = 1 if _dr_s == "✅ TUTTU" else 0
                    _sp_s = "Basketbol" if _it_s.get("spor") == "Basketbol" else "Futbol"
                    _stat_g[_sp_s][0] += _ok_s
                    _stat_g[_sp_s][1] += 1
                    _tr_s = str(_it_s.get("tercih", "")).upper()
                    _grp_s = "ÜST / ALT" if _k_s == "barem" else ("Çifte Şans (1X/X2)" if ("1X" in _tr_s or "X2" in _tr_s) else "MS 1/2")
                    _stat_g[_grp_s][0] += _ok_s
                    _stat_g[_grp_s][1] += 1
        _ozet_parca = [f"{k}: **%{round((v[0]/v[1])*100)}** ({v[0]}/{v[1]})" for k, v in _stat_g.items() if v[1] > 0]
        if _ozet_parca:
            st.info("🏆 **Genel Performans & En Çok Kazandıran Tercihler:**  " + "  |  ".join(_ozet_parca))       
        try:
            if _kr_veri:
                        requests.post("https://rapid-cell-74eb." + "demirbasmehmet140." + "workers.dev/", json={"karne_kaydet": _kr_veri}, timeout=5)
        except Exception:
            pass



    
