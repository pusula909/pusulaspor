import os
from datetime import datetime, timedelta, timezone
import requests
import streamlit as st

LIG_SPORT_ID = {
    "NBA": 4,
    "EuroLeague": 10,
    "Ingiltere Premier Lig": 11,
    "Ispanya La Liga": 12,
    "Almanya Bundesliga": 13,
    "Italya Serie A": 14,
    "Fransa Ligue 1": 15,
    "Sampiyonlar Ligi": 16,
    "Avrupa Ligi": 17,
    "Trendyol Super Lig": 18,
    "Turkiye Super Lig": 18,
}

_ESPN_SITE_BASE = "https://espn.com"
_RUNDOWN_HOST = "://rapidapi.com"


def _rapid_key_al():
    k = os.environ.get("RAPIDAPI_KEY", "").strip()
    if not k:
        try:
            k = str(st.secrets.get("RAPIDAPI_KEY", "")).strip()
        except Exception:
            pass
    return k


def _us_to_decimal(us_oran):
    try:
        val = float(str(us_oran).replace("+", "").strip())
        if val == 0 or abs(val) < 100 or abs(val) > 50000:
            return 0.0
        if val > 0:
            return round(1.0 + (val / 100.0), 2)
        return round(1.0 + (100.0 / abs(val)), 2)
    except Exception:
        return 0.0


def _isim_norm(ad):
    s = str(ad).translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")).lower().strip()
    for sil in ("fc", "sk", "jk", "fk", "as", "ac", "cf", "sc", "club", "united", "city", "calcio", "ud", "cd", "rcd"):
        s = s.replace(f" {sil}", "").replace(f"{sil} ", "")
    return "".join(c for c in s if c.isalnum())


def _sport_id_bul(lig_adi):
    if lig_adi in LIG_SPORT_ID:
        return LIG_SPORT_ID[lig_adi]
    for k, v in LIG_SPORT_ID.items():
        if k.lower() in str(lig_adi).lower() or str(lig_adi).lower() in k.lower():
            return v
    return 18


@st.cache_data(ttl=120, show_spinner=False)
def gercek_oranlari_getir(lig_adi, lig_yolu=""):
    mac_sozluk = {}
    api_key = _rapid_key_al()
    if not api_key:
        return mac_sozluk

    sport_id = _sport_id_bul(lig_adi)
    simdi_utc = datetime.now(timezone.utc)
    tarihler = [
        (simdi_utc - timedelta(hours=6)).strftime("%Y-%m-%d"),
        simdi_utc.strftime("%Y-%m-%d"),
    ]
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": _RUNDOWN_HOST,
    }

    for tarih_str in dict.fromkeys(tarihler):
        try:
            u = f"https://{_RUNDOWN_HOST}/sports/{sport_id}/events/{tarih_str}"
            r = requests.get(u, headers=headers, params={"include": "scores,all_periods"}, timeout=8)
            if r.status_code != 200:
                continue

            for ev in r.json().get("events", []):
                ev_ad, dep_ad = "", ""
                for t in ev.get("teams_normalized", []) or ev.get("teams", []):
                    if t.get("is_home"):
                        ev_ad = t.get("name", "")
                    elif t.get("is_away"):
                        dep_ad = t.get("name", "")
                if not ev_ad or not dep_ad:
                    continue

                anahtar = f"{_isim_norm(ev_ad)}_{_isim_norm(dep_ad)}"
                lines = ev.get("lines", {}) or {}
                ms1, msx, ms2, barem, ust, alt, hdp = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
                tum_baremler = []

                for _bk_id, ln in lines.items():
                    ml = ln.get("moneyline", {}) or {}
                    tot = ln.get("total", {}) or {}
                    spr = ln.get("spread", {}) or {}

                    if ms1 == 0.0:
                        ms1 = _us_to_decimal(ml.get("moneyline_home", 0))
                        ms2 = _us_to_decimal(ml.get("moneyline_away", 0))
                        msx = _us_to_decimal(ml.get("moneyline_draw", 0))

                    pt = float(tot.get("total_over", 0) or 0)
                    uo = _us_to_decimal(tot.get("total_over_money", 0))
                    ao = _us_to_decimal(tot.get("total_under_money", 0))
                    if pt > 0 and (uo > 0 or ao > 0):
                        if barem == 0.0:
                            barem, ust, alt = pt, (uo or 1.85), (ao or 1.85)
                        if not any(b["barem"] == pt for b in tum_baremler):
                            tum_baremler.append({"barem": pt, "ust": uo or 1.85, "alt": ao or 1.85})

                    if hdp == 0.0:
                        hdp = float(spr.get("point_spread_home", 0) or 0)

                tum_baremler.sort(key=lambda x: x["barem"])
                if ms1 > 0 or ms2 > 0 or barem > 0:
                    mac_sozluk[anahtar] = {
                        "ev": ev_ad,
                        "dep": dep_ad,
                        "ms1": ms1,
                        "msx": msx,
                        "ms2": ms2,
                        "barem": barem,
                        "ust": ust,
                        "alt": alt,
                        "handikap": hdp,
                        "tum_baremler": tum_baremler,
                    }
        except Exception:
            pass
    return mac_sozluk


@st.cache_data(ttl=30, show_spinner=False)
def _tr_bulten_cek():
    sonuc = {}
    hdr = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }
    for sp_id in (1, 2):
        for tip in ("pre", "live"):
            try:
                u = "https://" + "sportsbookv2." + "iddaa." + f"com/sportsbook/events?st={sp_id}&type={tip}&version=0"
                r = requests.get(u, headers=hdr, timeout=5)
                if r.status_code != 200:
                    continue
                veri = r.json().get("data", {}).get("events", [])
                for ev in veri:
                    ev_ad = ev.get("hn", "")
                    dep_ad = ev.get("an", "")
                    if not ev_ad or not dep_ad:
                        continue
                    ms1, msx, ms2, barem, ust, alt, hdp = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
                    tum_baremler = []
                    for m in ev.get("m", []):
                        m_tip = m.get("t")
                        m_sub = m.get("st")
                        sov = m.get("sov")
                        outcomes = m.get("o", [])
                        if m_tip in (1, 3, 10) and ms1 == 0.0:
                            for o in outcomes:
                                nm = str(o.get("n", ""))
                                od = float(o.get("odd", 0) or 0)
                                if nm == "1":
                                    ms1 = od
                                elif nm in ("0", "X"):
                                    msx = od
                                elif nm == "2":
                                    ms2 = od
                        elif m_tip in (2, 101, 201, 202) and sov:
                            try:
                                b_val = float(str(sov).replace(",", "."))
                            except Exception:
                                b_val = 0.0
                            uo, ao = 0.0, 0.0
                            for o in outcomes:
                                nm = str(o.get("n", "")).lower()
                                od = float(o.get("odd", 0) or 0)
                                if "üst" in nm or "ust" in nm or nm == "over" or nm == "1":
                                    uo = od
                                elif "alt" in nm or nm == "under" or nm == "2":
                                    ao = od
                            _barem_gecerli = (1.5 <= b_val <= 6.5) if sp_id == 1 else (b_val >= 135.0)
                            if _barem_gecerli and (uo > 1.01 or ao > 1.01):
                                if not any(b["barem"] == b_val for b in tum_baremler):
                                    tum_baremler.append({"barem": b_val, "ust": uo or 1.85, "alt": ao or 1.85})
                    if tum_baremler:
                        tum_baremler.sort(key=lambda x: abs((x["ust"] or 1.85) - (x["alt"] or 1.85)))
                        secili_b = tum_baremler[0]
                        barem, ust, alt = secili_b["barem"], secili_b["ust"], secili_b["alt"]
                        tum_baremler.sort(key=lambda x: x["barem"])
                    if ms1 > 1.0 or ms2 > 1.0 or barem > 0:
                        k1, k2 = _isim_norm(ev_ad), _isim_norm(dep_ad)
                        kayit = {
                            "ev": ev_ad,
                            "dep": dep_ad,
                            "ms1": ms1,
                            "msx": msx,
                            "ms2": ms2,
                            "barem": barem,
                            "ust": ust,
                            "alt": alt,
                            "handikap": hdp,
                            "tum_baremler": tum_baremler,
                            "kaynak": "TR_Bulten",
                        }
                        sonuc[f"{k1}_{k2}"] = kayit
            except Exception:
                continue
    return sonuc


@st.cache_data(ttl=45, show_spinner=False)
def _espn_yedek_oran(lig_adi, ev_ad, dep_ad, lig_yolu=""):
    yol_map = {
        "NBA": "basketball/nba",
        "Ingiltere Premier Lig": "soccer/eng.1",
        "Ispanya La Liga": "soccer/esp.1",
        "Almanya Bundesliga": "soccer/ger.1",
        "Italya Serie A": "soccer/ita.1",
        "Fransa Ligue 1": "soccer/fra.1",
        "Sampiyonlar Ligi": "soccer/uefa.champions",
        "Avrupa Ligi": "soccer/uefa.europa",
        "Trendyol Super Lig": "soccer/tur.1",
        "Turkiye Super Lig": "soccer/tur.1",
    }
    yol = lig_yolu if (lig_yolu and "/" in lig_yolu) else yol_map.get(lig_adi)
    aranacak_yollar = [yol] if yol else [
        "basketball/nba", "soccer/eng.1", "soccer/esp.1", "soccer/ger.1",
        "soccer/ita.1", "soccer/fra.1", "soccer/uefa.champions", "soccer/tur.1",
    ]
    k1 = _isim_norm(ev_ad)
    k2 = _isim_norm(dep_ad)
    simdi = datetime.now(timezone.utc)
    for y in aranacak_yollar:
        for g in (0, 1, -1):
            t_str = (simdi + timedelta(days=g)).strftime("%Y%m%d")
            try:
                r = requests.get(f"{_ESPN_SITE_BASE}/{y}/scoreboard?dates={t_str}", timeout=5).json()
                for ev in r.get("events", []):
                    comp = (ev.get("competitions") or [{}])[0]
                    taks = comp.get("competitors", [])
                    if len(taks) < 2:
                        continue
                    h_ad = next((t.get("team", {}).get("displayName", "") for t in taks if t.get("homeAway") == "home"), "")
                    a_ad = next((t.get("team", {}).get("displayName", "") for t in taks if t.get("homeAway") == "away"), "")
                    hn, an = _isim_norm(h_ad), _isim_norm(a_ad)
                    if (k1[:4] and k1[:4] in hn) and (k2[:4] and k2[:4] in an):
                        odds_list = comp.get("odds", [])
                        if not odds_list:
                            ev_id = ev.get("id", "")
                            if ev_id:
                                sum_r = requests.get(f"{_ESPN_SITE_BASE}/{y}/summary?event={ev_id}", timeout=4).json()
                                odds_list = sum_r.get("pickcenter", [])
                        if not odds_list:
                            continue
                        od = odds_list[0]
                        barem = float(od.get("overUnder", 0) or 0)
                        hdp = float(od.get("spread", 0) or 0)
                        ms1 = _us_to_decimal(od.get("homeTeamOdds", {}).get("moneyLine", 0))
                        ms2 = _us_to_decimal(od.get("awayTeamOdds", {}).get("moneyLine", 0))
                        msx = _us_to_decimal(od.get("drawOdds", {}).get("moneyLine", 0))
                        if barem > 0 or ms1 > 0 or ms2 > 0:
                            return {
                                "ev": h_ad,
                                "dep": a_ad,
                                "ms1": ms1,
                                "msx": msx,
                                "ms2": ms2,
                                "barem": barem,
                                "ust": 1.88,
                                "alt": 1.88,
                                "handikap": hdp,
                                "tum_baremler": [{"barem": barem, "ust": 1.88, "alt": 1.88}] if barem > 0 else [],
                                "kaynak": "ESPN",
                            }
            except Exception:
                continue
    return None


def _oran_hareket_isle(anahtar, veri):
    if not veri:
        return veri
    if "_oran_acilis_hafiza" not in st.session_state:
        st.session_state["_oran_acilis_hafiza"] = {}
    hafiza = st.session_state["_oran_acilis_hafiza"]
    if anahtar not in hafiza:
        hafiza[anahtar] = {
            "acilis_ms1": veri.get("ms1", 0.0),
            "acilis_msx": veri.get("msx", 0.0),
            "acilis_ms2": veri.get("ms2", 0.0),
            "acilis_barem": veri.get("barem", 0.0),
        }
    ilk = hafiza[anahtar]
    v = dict(veri)
    v["acilis_ms1"] = ilk["acilis_ms1"]
    v["acilis_ms2"] = ilk["acilis_ms2"]
    v["acilis_barem"] = ilk["acilis_barem"]
    v["ms1_fark"] = round(v.get("ms1", 0.0) - ilk["acilis_ms1"], 2) if (v.get("ms1", 0) > 1 and ilk["acilis_ms1"] > 1) else 0.0
    v["ms2_fark"] = round(v.get("ms2", 0.0) - ilk["acilis_ms2"], 2) if (v.get("ms2", 0) > 1 and ilk["acilis_ms2"] > 1) else 0.0
    v["barem_fark"] = round(v.get("barem", 0.0) - ilk["acilis_barem"], 1) if (v.get("barem", 0) > 0 and ilk["acilis_barem"] > 0) else 0.0
    return v


def mac_oran_bul(lig_adi, ev_ad, dep_ad, lig_yolu="", ev_skor=0, dep_skor=0, state="pre", dakikastr=""):
    k1 = _isim_norm(ev_ad)
    k2 = _isim_norm(dep_ad)
    tam = f"{k1}_{k2}"

    tr_maclar = _tr_bulten_cek()
    if tr_maclar:
        if tam in tr_maclar:
            return _oran_hareket_isle(tam, tr_maclar[tam])
        _alias_map = {
            "crvenazvezda": "kizilyildiz", "redstar": "kizilyildiz",
            "olimpia": "milano", "milan": "milano", "armani": "milano",
            "munich": "munih", "bayern": "bayern",
            "cologne": "koln", "copenhagen": "kopenhag", "athens": "atina",
            "olympiacos": "olympiakos", "fenerbahce": "fenerbahce",
            "anadoluefes": "efes", "valencia": "valencia", "partizan": "partizan",
            "besiktas": "besiktas", "galatasaray": "galatasaray", "trabzonspor": "trabzon",
            "basaksehir": "basaksehir", "kasimpasa": "kasimpasa", "goztepe": "goztepe",
            "antalyaspor": "antalya", "konyaspor": "konya", "sivasspor": "sivas",
            "kayserispor": "kayseri", "alanyaspor": "alanya", "rizespor": "rize",
            "gaziantep": "gaziantep", "eyupspor": "eyup", "samsunspor": "samsun",
            "bodrum": "bodrum", "hatayspor": "hatay", "adanademir": "adanademir",
        }
        def _kok_bul(_s):
            for _sil in ("tarfin", "kosner", "mozzart", "meridianbet", "rapyd", "beko", "ibi", "vitoriagasteiz", "telaviv", "belgrade", "istanbul", "basket", "basketball", "spor", "kulubu"):
                _s = _s.replace(_sil, "")
            for _k_en, _k_tr in _alias_map.items():
                if _k_en in _s:
                    return _k_tr[:5]
            return _s[:5]
        _rk1, _rk2 = _kok_bul(k1), _kok_bul(k2)
        for anahtar, veri in tr_maclar.items():
            if (_rk1 and _rk1 in anahtar) and (_rk2 and _rk2 in anahtar):
                return _oran_hareket_isle(tam, veri)
    maclar = gercek_oranlari_getir(lig_adi, lig_yolu)
    if maclar:
        if tam in maclar:
            return _oran_hareket_isle(tam, maclar[tam])
        for anahtar, veri in maclar.items():
            if (len(k1) >= 4 and k1[:4] in anahtar) and (len(k2) >= 4 and k2[:4] in anahtar):
                return _oran_hareket_isle(tam, veri)

    espn_veri = _espn_yedek_oran(lig_adi, ev_ad, dep_ad, lig_yolu)
    return _oran_hareket_isle(tam, espn_veri)
