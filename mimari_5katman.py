import json
import math
import os
import re
from datetime import datetime
import requests
import streamlit as st

_LIG_ESLESME = {
    "Trendyol Super Lig": "soccer/tur.1",
    "Turkiye Super Lig": "soccer/tur.1",
    "Ingiltere Premier Lig": "soccer/eng.1",
    "Ingiltere Premier League": "soccer/eng.1",
    "Ispanya La Liga": "soccer/esp.1",
    "Italya Serie A": "soccer/ita.1",
    "Almanya Bundesliga": "soccer/ger.1",
    "Fransa Ligue 1": "soccer/fra.1",
    "Hollanda Eredivisie": "soccer/ned.1",
    "Belcika Pro League": "soccer/bel.1",
    "Portekiz Primeira Liga": "soccer/por.1",
    "Portekiz Liga": "soccer/por.1",
    "Avusturya Bundesliga": "soccer/aut.1",
    "Isvicre Super League": "soccer/sui.1",
    "Isvec Allsvenskan": "soccer/swe.1",
    "UEFA Sampiyonlar Ligi": "soccer/uefa.champions",
    "Sampiyonlar Ligi": "soccer/uefa.champions",
    "UEFA Avrupa Ligi": "soccer/uefa.europa",
    "Avrupa Ligi": "soccer/uefa.europa",
    "UEFA Konferans Ligi": "soccer/uefa.europa.conf",
    "Konferans Ligi": "soccer/uefa.europa.conf",
    "NBA": "basketball/nba",
    "EuroLeague": "basketball/euroleague",
    "EuroCup": "basketball/eurocup",
    "Turkiye Basketbol Super Ligi": "basketball/tur.1",
    "Ispanya ACB": "basketball/esp.1",
    "Italya LBA": "basketball/ita.1",
    "Almanya BBL": "basketball/ger.1",
    "Fransa LNB": "basketball/fra.1",
    "Almanya Bundesliga 2": "soccer/ger.2",
    "Ispanya La Liga 2": "soccer/esp.2",
    "Italya Serie B": "soccer/ita.2",
    "Hollanda Eerste Divisie": "soccer/ned.2",
    "Ingiltere Championship": "soccer/eng.2",
    "Fransa Ligue 2": "soccer/fra.2",
    "Turkiye 1. Lig": "soccer/tur.2",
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
}

_LIG_GOL_ORT = {
    "Almanya Bundesliga": 1.56,
    "Almanya DFB-Pokal": 1.58,
    "Hollanda Eredivisie": 1.55,
    "Hollanda KNVB Kupasi": 1.55,
    "Ingiltere Premier Lig": 1.48,
    "Ingiltere Premier League": 1.48,
    "Ingiltere FA Cup": 1.48,
    "Ingiltere Lig Kupasi": 1.48,
    "Sampiyonlar Ligi": 1.52,
    "Avrupa Ligi": 1.46,
    "Konferans Ligi": 1.45,
    "Avusturya Bundesliga": 1.48,
    "Isvicre Super League": 1.47,
    "Belcika Pro League": 1.46,
    "Trendyol Super Lig": 1.44,
    "Turkiye Super Lig": 1.44,
    "Turkiye Kupasi": 1.45,
    "Fransa Ligue 1": 1.38,
    "Italya Serie A": 1.34,
    "Ispanya La Liga": 1.32,
}

_ESPN_SITE_BASE = "https://espn.com"
_ESPN_V2_BASE = "https://espn.com"
_ODDS_API_BASE = "https://the-odds-api.com"
_HDR = {"User-Agent": "Mozilla/5.0"}


def _norm_tk(s):
    temiz = (
        str(s or "")
        .upper()
        .replace("Ü", "U")
        .replace("Ö", "O")
        .replace("Ş", "S")
        .replace("Ç", "C")
        .replace("Ğ", "G")
        .replace("İ", "I")
        .replace("BAYERN MUNICH", "BAYERN")
        .replace("BAYERN MUNCHEN", "BAYERN")
        .replace("COLOGNE", "KOLN")
    )
    for ek in ("AFC ", "VFL ", "VFB ", "FSV ", "TSG ", "SV ", "RB ", "1. ", "BORUSSIA ", "FORTUNA ", "EINTRACHT ", "BC ", "KK ", "CB ", "FC ", "CF ", "SC ", "AC ", "AS ", "SK ", "FK ", "JK ", " FC", " SK", " JK", " BC"):
        temiz = temiz.replace(ek, " ")
    return " ".join(temiz.split()).strip()


def _poisson_olasilik(lam, k):
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return (math.exp(-lam) * (lam ** k)) / math.factorial(k)


def _normal_cdf(x, mu, sigma):
    if sigma <= 0:
        return 1.0 if x >= mu else 0.0
    return 0.5 * (1.0 + math.erf((x - mu) / (sigma * math.sqrt(2.0))))


def _am_to_dec(ml):
    try:
        v = float(ml)
        if v == 0:
            return 0.0
        if 1.01 <= v <= 50.0:
            return round(v, 2)
        if v >= 100:
            return round((v / 100.0) + 1.0, 2)
        if v <= -100:
            return round((100.0 / abs(v)) + 1.0, 2)
        return 0.0
    except Exception:
        return 0.0


def _kayit_orani(kayit_str):
    parcalar = tuple(int(x) for x in str(kayit_str or "").split("-") if x.isdigit())
    if not parcalar or sum(parcalar) == 0:
        return 0.50
    gal = parcalar[0]
    return max(0.15, min(0.88, gal / sum(parcalar)))


@st.cache_data(ttl=900, show_spinner=False)
def _canli_piyasa_oranlari_cek(odds_api_key):
    if not odds_api_key:
        return {}
    sozluk = {}
    spor_kodlari = (
        "basketball_nba",
        "basketball_euroleague",
        "soccer_turkey_super_league",
        "soccer_epl",
        "soccer_spain_la_liga",
        "soccer_spain_segunda_division",
        "soccer_italy_serie_a",
        "soccer_germany_bundesliga",
        "soccer_france_ligue_one",
        "soccer_netherlands_eredivisie",
        "soccer_portugal_primeira_liga",
        "soccer_belgium_first_div",
        "soccer_uefa_champs_league",
        "soccer_uefa_europa_league",
    )
    for sk in spor_kodlari:
        try:
            url = f"{_ODDS_API_BASE}{sk}/odds/?apiKey={odds_api_key}&regions=eu&markets=h2h,totals&oddsFormat=decimal"
            r = requests.get(url, timeout=4)
            if r.status_code != 200:
                continue
            for mac in r.json():
                ev_n = _norm_tk(mac.get("home_team") or "")
                dep_n = _norm_tk(mac.get("away_team") or "")
                bm = next(iter(mac.get("bookmakers") or []), None)
                if not bm or not ev_n or not dep_n:
                    continue
                ms1, msx, ms2, tot_hat, tot_ust, tot_alt = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
                for mk in (bm.get("markets") or []):
                    if mk.get("key") == "h2h":
                        for out in (mk.get("outcomes") or []):
                            ad_o = _norm_tk(out.get("name") or "")
                            fiyat = float(out.get("price") or 0.0)
                            if ad_o == "DRAW":
                                msx = fiyat
                            elif ad_o == ev_n or (ev_n[:5] and ev_n[:5] in ad_o):
                                ms1 = fiyat
                            elif ad_o == dep_n or (dep_n[:5] and dep_n[:5] in ad_o):
                                ms2 = fiyat
                    elif mk.get("key") == "totals":
                        for out in (mk.get("outcomes") or []):
                            yon = str(out.get("name") or "").lower()
                            hat = float(out.get("point") or 0.0)
                            fiyat = float(out.get("price") or 0.0)
                            if hat > 0:
                                tot_hat = hat
                            if yon == "over":
                                tot_ust = fiyat
                            elif yon == "under":
                                tot_alt = fiyat
                if "basketball" in sk and tot_hat < 160.0:
                    tot_hat, tot_ust, tot_alt = 0.0, 0.0, 0.0
                if ms1 > 1.01 or ms2 > 1.01 or tot_hat > 0:
                    sozluk[(ev_n, dep_n)] = {"ms1": ms1, "msx": msx, "ms2": ms2, "barem": tot_hat, "ust": tot_ust, "alt": tot_alt}
        except Exception:
            continue
    return sozluk
@st.cache_data(ttl=5, show_spinner=False)
def _espn_sinirsiz_oranlar(yol):
    oran_map = {}
    if not yol or "/" not in yol:
        return oran_map
    sp_k, lg_k = yol.split("/", 1)
    try:
        u = "https://" + "site." + "web.api." + "espn." + "com/apis/v2/scoreboard/header"
        r = requests.get(u, params={"sport": sp_k, "league": lg_k, "region": "us", "lang": "en"}, headers=_HDR, timeout=4)
        if r.status_code != 200:
            return oran_map
        for sp_obj in (r.json().get("sports") or []):
            for lg_obj in (sp_obj.get("leagues") or []):
                for ev in (lg_obj.get("events") or []):
                    od = ev.get("odds") or {}
                    if not od:
                        continue
                    ms1 = _am_to_dec((od.get("home") or {}).get("moneyLine") or (od.get("homeTeamOdds") or {}).get("moneyLine") or 0)
                    ms2 = _am_to_dec((od.get("away") or {}).get("moneyLine") or (od.get("awayTeamOdds") or {}).get("moneyLine") or 0)
                    msx = _am_to_dec((od.get("draw") or {}).get("moneyLine") or (od.get("drawOdds") or {}).get("moneyLine") or 0)
                    brm = float(od.get("overUnder") or 0.0)
                    comps = ev.get("competitors") or []
                    ev_isim, dep_isim = "", ""
                    for c in comps:
                        if c.get("homeAway") == "home":
                            ev_isim = _norm_tk(c.get("displayName") or c.get("name") or "")
                        elif c.get("homeAway") == "away":
                            dep_isim = _norm_tk(c.get("displayName") or c.get("name") or "")
                    if ev_isim and dep_isim and (ms1 > 1.01 or ms2 > 1.01 or brm > 0):
                        oran_map[(ev_isim, dep_isim)] = {"ms1": ms1, "msx": msx, "ms2": ms2, "barem": brm}
    except Exception:
        pass
    return oran_map
@st.cache_data(ttl=900, show_spinner=False)
def _espn_sakatlik_sayisi(yol):
    sakat_map = {}
    if not yol or "/" not in yol:
        return sakat_map
    try:
        u = "https://" + "site.api." + "espn." + f"com/apis/site/v2/sports/{yol}/injuries"
        r = requests.get(u, headers=_HDR, timeout=4)
        if r.status_code != 200:
            return sakat_map
        rj = r.json()
        for tk in (rj.get("injuries") or rj.get("items") or []):
            t_obj = tk.get("team") or tk
            t_ad = _norm_tk(t_obj.get("displayName") or t_obj.get("name") or "")
            inj_list = tk.get("injuries") or []
            eksik = len(inj_list)
            if t_ad and eksik > 0:
                sakat_map[t_ad] = eksik
    except Exception:
        pass
    return sakat_map
def _espn_takim_hucum_savunma(tarih_str):
    veri = {}
    ana_ligler = (
        "soccer/tur.1", "soccer/eng.1", "soccer/esp.1", "soccer/ita.1",
        "soccer/ger.1", "soccer/fra.1", "soccer/ned.1", "soccer/bel.1",
        "soccer/por.1", "soccer/aut.1", "soccer/sui.1", "soccer/swe.1",
        "soccer/ger.2", "soccer/esp.2", "soccer/ita.2", "soccer/ned.2",
        "soccer/eng.2", "soccer/fra.2", "soccer/tur.2",
        "basketball/nba", "basketball/euroleague", "basketball/tur.1",
        "basketball/esp.1", "basketball/ita.1", "basketball/ger.1", "basketball/fra.1",
    )
    for y in ana_ligler:
        try:
            r = requests.get("https://" + "site.api." + "espn." + f"com/apis/v2/sports/{y}/standings", headers=_HDR, timeout=4)
            if r.status_code != 200:
                continue
            _rj = r.json()
            gruplar = []
            for _c1 in (_rj.get("children") or [_rj]):
                if (_c1.get("standings") or {}).get("entries"):
                    gruplar.append(_c1)
                for _c2 in (_c1.get("children") or []):
                    if (_c2.get("standings") or {}).get("entries"):
                        gruplar.append(_c2)
            for grp in gruplar:
                for ent in ((grp.get("standings") or {}).get("entries") or []):
                    t_ad = _norm_tk((ent.get("team") or {}).get("displayName") or "")
                    st_map = {str(s.get("name") or ""): float(s.get("value") or 0) for s in (ent.get("stats") or []) if s.get("value") is not None}
                    gp = st_map.get("gamesPlayed", 0.0)
                    kademe = 2 if ".2" in y else 1
                    if st_map.get("avgPointsFor", 0) > 0 and st_map.get("avgPointsAgainst", 0) > 0:
                        veri[t_ad] = (round(st_map["avgPointsFor"], 2), round(st_map["avgPointsAgainst"], 2), kademe)
                    else:
                        att = st_map.get("pointsFor", st_map.get("goalsFor", 0.0))
                        yed = st_map.get("pointsAgainst", st_map.get("goalsAgainst", 0.0))
                        if t_ad and gp >= 2 and (att > 0 or yed > 0):
                            veri[t_ad] = (round(att / gp, 2), round(yed / gp, 2), kademe)
        except Exception:
            continue
    try:
        _yil = int(tarih_str[:4])
        _ay = int(tarih_str[4:6])
        _sc = f"E{_yil if _ay >= 8 else _yil - 1}"
        _el_h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/xml, text/xml"}
        _el_r = requests.get("https://" + "api-live." + "euroleague." + f"net/v1/results?seasonCode={_sc}", headers=_el_h, timeout=6)
        if _el_r.status_code == 200 and "<game>" in _el_r.text:
            import xml.etree.ElementTree as _ET
            _el_stats = {}
            for _g in _ET.fromstring(_el_r.content).findall(".//game"):
                if (_g.findtext("played") or "").strip().lower() != "true":
                    continue
                _t1 = _norm_tk(_g.findtext("hometeam") or "")
                _t2 = _norm_tk(_g.findtext("awayteam") or "")
                _hs = float(_g.findtext("homescore") or 0)
                _ds = float(_g.findtext("awayscore") or 0)
                if _t1 and _t2 and (_hs > 30 and _ds > 30):
                    for _tk, _att, _yed in ((_t1, _hs, _ds), (_t2, _ds, _hs)):
                        _cur = _el_stats.get(_tk, [0.0, 0.0, 0])
                        _cur[0] += _att; _cur[1] += _yed; _cur[2] += 1
                        _el_stats[_tk] = _cur
            for _tk, (_sa, _sy, _gm) in _el_stats.items():
                if _gm >= 1:
                    _val_el = (round(_sa / _gm, 2), round(_sy / _gm, 2), 1)
                    veri[_tk] = _val_el
                    for _pr in _tk.split():
                        if len(_pr) >= 5 and _pr not in ("basket", "basketball", "istanbul", "madrid", "belgrade", "tel", "aviv", "milan", "munich", "paris", "berlin", "athens", "bologna", "monaco", "valencia", "vitoria", "gasteiz", "lyon", "villeurbanne"):
                            veri[_pr] = _val_el
    except Exception:
        pass
    return veri

@st.cache_data(ttl=60, show_spinner=False)
def _kuresel_sakatlik_haritasi(tarih_str):
    import xml.etree.ElementTree as _ET_inj
    sakat_map = {}
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/xml, text/xml, application/json"}

    # 1. EUROLEAGUE RESMI API (Bloklanmayan Resmi Uç Nokta - Son Mac Kadro Eksikleri)
    try:
        _yil = int(tarih_str[:4])
        _ay = int(tarih_str[4:6])
        _sc = f"E{_yil if _ay >= 8 else _yil - 1}"
        r_res = requests.get("https://" + "api-live." + "euroleague." + f"net/v1/results?seasonCode={_sc}", headers=hdr, timeout=5)
        if r_res.status_code == 200 and "<game>" in r_res.text:
            son_maclar = {}
            for _g in _ET_inj.fromstring(r_res.content).findall(".//game"):
                if (_g.findtext("played") or "").strip().lower() != "true":
                    continue
                _gc = (_g.findtext("gamecode") or "").strip()
                _t1 = _norm_tk(_g.findtext("hometeam") or "")
                _t2 = _norm_tk(_g.findtext("awayteam") or "")
                if _gc and _t1 and _t2:
                    son_maclar[_t1] = _gc
                    son_maclar[_t2] = _gc
            incelenen_gc = set()
            for _tk, _gc in son_maclar.items():
                if _gc in incelenen_gc:
                    continue
                incelenen_gc.add(_gc)
                r_gm = requests.get("https://" + "api-live." + "euroleague." + f"net/v1/boxscore?seasonCode={_sc}&gameCode={_gc}", headers=hdr, timeout=4)
                if r_gm.status_code == 200 and "<" in r_gm.text:
                    root_g = _ET_inj.fromstring(r_gm.content)
                    for _side, _tag in (("hometeam", "local"), ("awayteam", "road")):
                        _tn = _norm_tk(root_g.findtext(f".//{_side}") or root_g.findtext(f".//{_tag}club") or "")
                        _oyuncular = root_g.findall(f".//{_tag}players//player") or root_g.findall(f".//{_tag}//player")
                        if _tn and _oyuncular:
                            _dnp = sum(1 for _p in _oyuncular if (_p.findtext("minutes") or _p.findtext("timeplayed") or "").strip() in ("0", "00:00", "DNP", ""))
                            if _dnp > 0:
                                sakat_map[_tn] = _dnp
    except Exception:
        pass
    try:
        r_nba = requests.get(f"{_ESPN_SITE_BASE}/basketball/nba/injuries", headers=hdr, timeout=5)
        if r_nba.status_code == 200:
            for item in r_nba.json().get("injuries", []):
                tk_ad = _norm_tk(item.get("displayName", "") or (item.get("team") or {}).get("displayName", ""))
                injs = item.get("injuries", [])
                if tk_ad and injs:
                    sakat_map[tk_ad] = max(sakat_map.get(tk_ad, 0), len(injs))
    except Exception:
        pass

    # 3. FUTBOL TUM LIGLER (Super Lig + Avrupa Ligleri - ESPN + RotoWire Duz Metin)
    for _f_lig in ("tur.1", "eng.1", "esp.1", "ger.1", "ita.1", "fra.1", "uefa.champions", "uefa.europa"):
        try:
            r_fb = requests.get(f"{_ESPN_SITE_BASE}/soccer/{_f_lig}/injuries", headers=hdr, timeout=4)
            if r_fb.status_code == 200:
                for item in r_fb.json().get("injuries", []):
                    tk_ad = _norm_tk(item.get("displayName", "") or (item.get("team") or {}).get("displayName", ""))
                    injs = item.get("injuries", [])
                    if tk_ad and injs:
                        sakat_map[tk_ad] = max(sakat_map.get(tk_ad, 0), len(injs))
        except Exception:
            continue

    try:
        r_rw_fb = requests.get("https://" + "www.rotowire." + "com/soccer/news.php?view=injuries", headers=hdr, timeout=5)
        if r_rw_fb.status_code == 200:
            for m_tk in _re_inj.findall(r'class="news-update__player-link"[^>]*>.*?</div>\s*<div[^>]*>(.*?)</div>', r_rw_fb.text, _re_inj.DOTALL):
                tk_clean = _norm_tk(_re_inj.sub(r"<[^>]+>", "", m_tk))
                if tk_clean and len(tk_clean) >= 4:
                    sakat_map[tk_clean] = sakat_map.get(tk_clean, 0) + 1
    except Exception:
        pass

    return sakat_map


def _takim_eksik_sayisi_bul(tk_ad, sakat_map):
    if not tk_ad or not sakat_map:
        return 0
    kn = _norm_tk(tk_ad)
    if kn in sakat_map:
        return sakat_map[kn]
    _alias = {
        "crvenazvezda": "redstar", "kizilyildiz": "redstar",
        "olimpia": "milano", "armani": "milano", "milan": "milano",
        "munich": "bayern", "munih": "bayern",
        "fenerbahce": "fenerbahce", "anadoluefes": "efes",
        "baskonia": "baskonia", "maccabi": "maccabi",
        "partizan": "partizan", "virtus": "virtus",
        "hapoel": "hapoel", "paris": "paris", "valencia": "valencia",
        "realmadrid": "realmadrid", "barcelona": "barcelona",
        "galatasaray": "galatasaray", "besiktas": "besiktas", "trabzonspor": "trabzon",
    }
    for _k1, _k2 in _alias.items():
        if _k1 in kn:
            for sk_k, sk_v in sakat_map.items():
                if _k2 in sk_k or _k1 in sk_k:
                    return sk_v
    for sk_k, sk_v in sakat_map.items():
        if (len(kn) >= 5 and kn[:5] in sk_k) or (len(sk_k) >= 5 and sk_k[:5] in kn):
            return sk_v
    return 0
@st.cache_data(ttl=15, show_spinner=False)
def _canli_saha_baski_getir(lig_adi, ev_ad, dep_ad, tarih_str):
    yol = _LIG_ESLESME.get(lig_adi, "")
    if not yol:
        return None
    try:
        r = requests.get(f"{_ESPN_SITE_BASE}{yol}/scoreboard?dates={tarih_str}", headers=_HDR, timeout=2)
        if r.status_code != 200:
            return None
        ev_u, dep_u = _norm_tk(ev_ad), _norm_tk(dep_ad)
        for ev in (r.json().get("events") or []):
            ad = _norm_tk(ev.get("name") or "")
            if (ev_u[:5] and ev_u[:5] in ad) and (dep_u[:5] and dep_u[:5] in ad):
                ev_id = str(ev.get("id") or "")
                comp0 = (ev.get("competitions") or [{}])[0]
                sj = requests.get(f"{_ESPN_SITE_BASE}{yol}/summary?event={ev_id}", headers=_HDR, timeout=4).json()
                t_list = (sj.get("boxscore") or {}).get("teams") or []
                inj_list = sj.get("injuries") or []
                ev_eksik = len(inj_list[0].get("injuries") or []) if len(inj_list) >= 1 else 0
                dep_eksik = len(inj_list[1].get("injuries") or []) if len(inj_list) >= 2 else 0

                pick0 = ((sj.get("pickcenter") or comp0.get("odds") or [{}])[0])
                _h_od = pick0.get("homeTeamOdds") or {}
                _a_od = pick0.get("awayTeamOdds") or {}
                _d_od = pick0.get("drawOdds") or {}
                gercek_ms1 = _am_to_dec(_h_od.get("moneyLine") or (_h_od.get("current") or {}).get("moneyLine") or 0)
                gercek_ms2 = _am_to_dec(_a_od.get("moneyLine") or (_a_od.get("current") or {}).get("moneyLine") or 0)
                gercek_msx = _am_to_dec(_d_od.get("moneyLine") or (_d_od.get("current") or {}).get("moneyLine") or 0)
                gercek_barem = float(pick0.get("overUnder") or (pick0.get("total") or {}).get("over", {}).get("line", 0) or 0.0)
                if gercek_ms1 == 0.0 and "/" in yol:
                 try:
                     _sp_k, _lg_k = yol.split("/", 1)
                     _core_u = "https://core.api." + "espn." + f"com/v2/sports/{_sp_k}/leagues/{_lg_k}/events/{ev_id}/competitions/{ev_id}/odds"
                     _cj = requests.get(_core_u, headers=_HDR, timeout=3).json()
                     _it0 = (_cj.get("items") or [{}])[0]
                     _ch = _it0.get("homeTeamOdds") or {}
                     _ca = _it0.get("awayTeamOdds") or {}
                     _cd = _it0.get("drawOdds") or {}
                     gercek_ms1 = _am_to_dec(_ch.get("moneyLine") or (_ch.get("current") or {}).get("moneyLine") or 0)
                     gercek_ms2 = _am_to_dec(_ca.get("moneyLine") or (_ca.get("current") or {}).get("moneyLine") or 0)
                     gercek_msx = _am_to_dec(_cd.get("moneyLine") or (_cd.get("current") or {}).get("moneyLine") or 0)
                     if gercek_barem == 0.0:
                         gercek_barem = float(_it0.get("overUnder") or 0.0)
                 except Exception:
                     pass

                s_ev, s_dep = {}, {}
                if len(t_list) >= 2:
                    for hedef_map, ham_stats in ((s_ev, t_list[0].get("statistics") or []), (s_dep, t_list[1].get("statistics") or [])):
                        for x in ham_stats:
                            val_s = str(x.get("displayValue") or "0").replace("%", "").strip()
                            try:
                                hedef_map[str(x.get("name") or "")] = float(val_s)
                            except Exception:
                                pass

                form_ev_att, form_ev_yed, form_ev_puan, form_ev_str = 0.0, 0.0, 0.5, ""
                form_dep_att, form_dep_yed, form_dep_puan, form_dep_str = 0.0, 0.0, 0.5, ""
                for fm in (sj.get("form") or []):
                    fm_tk = _norm_tk((fm.get("team") or {}).get("displayName") or "")
                    evs_f = (fm.get("events") or [])[:5]
                    if not evs_f:
                        continue
                    att_t, yed_t, puan, harfler = 0.0, 0.0, 0.0, []
                    for fe in evs_f:
                        hs_f = float(fe.get("homeTeamScore") or 0)
                        as_f = float(fe.get("awayTeamScore") or 0)
                        ev_mi = _norm_tk((fe.get("homeTeam") or {}).get("displayName") or "") == fm_tk
                        att_t += hs_f if ev_mi else as_f
                        yed_t += as_f if ev_mi else hs_f
                        res_c = str(fe.get("gameResult") or "").upper()
                        harfler.append("G" if res_c == "W" else ("B" if res_c == "D" else "M"))
                        puan += 1.0 if res_c == "W" else (0.5 if res_c == "D" else 0.0)
                    n_m = len(evs_f)
                    if ev_u[:5] and ev_u[:5] in fm_tk:
                        form_ev_att, form_ev_yed = round(att_t / n_m, 2), round(yed_t / n_m, 2)
                        form_ev_puan, form_ev_str = round(puan / n_m, 2), "".join(harfler)
                    elif dep_u[:5] and dep_u[:5] in fm_tk:
                        form_dep_att, form_dep_yed = round(att_t / n_m, 2), round(yed_t / n_m, 2)
                        form_dep_puan, form_dep_str = round(puan / n_m, 2), "".join(harfler)

                degisiklik, son_olay = 0, ""
                for ke in (sj.get("keyEvents") or []):
                    if "sub" in str((ke.get("type") or {}).get("text") or "").lower():
                        degisiklik += 1
                    dk_t = str((ke.get("clock") or {}).get("displayValue") or "")
                    txt_t = str(ke.get("shortText") or ke.get("text") or "")[:36]
                    if txt_t:
                        son_olay = f"{dk_t} {txt_t}".strip()

                return {
                    "ev_isabet": s_ev.get("shotsOnTarget", s_ev.get("totalShots", 0.0)),
                    "dep_isabet": s_dep.get("shotsOnTarget", s_dep.get("totalShots", 0.0)),
                    "ev_korner": s_ev.get("wonCorners", 0.0),
                    "dep_korner": s_dep.get("wonCorners", 0.0),
                    "ev_kirmizi": s_ev.get("redCards", 0.0),
                    "dep_kirmizi": s_dep.get("redCards", 0.0),
                    "ev_top": s_ev.get("possessionPct", 50.0),
                    "dep_top": s_dep.get("possessionPct", 50.0),
                    "ev_fg": s_ev.get("fieldGoalPct", 45.0),
                    "dep_fg": s_dep.get("fieldGoalPct", 45.0),
                    "ev_eksik": ev_eksik,
                    "dep_eksik": dep_eksik,
                    "gercek_ms1": gercek_ms1,
                    "gercek_ms2": gercek_ms2,
                    "gercek_msx": gercek_msx,
                    "gercek_barem": gercek_barem,
                    "form_ev_att": form_ev_att,
                    "form_ev_yed": form_ev_yed,
                    "form_ev_puan": form_ev_puan,
                    "form_ev_str": form_ev_str,
                    "form_dep_att": form_dep_att,
                    "form_dep_yed": form_dep_yed,
                    "form_dep_puan": form_dep_puan,
                    "form_dep_str": form_dep_str,
                    "degisiklik": degisiklik,
                    "son_olay": son_olay,
                }
    except Exception:
        pass
    return None


def saha_ve_kadro_etkisi_uygula(deger_rapor, spor, ev_ad, dep_ad, etki_p=0.0, tempo_p=0.0, saha_ozet=""):
    if not isinstance(deger_rapor, dict):
        return deger_rapor
    guven = int(deger_rapor.get("guven", 55))
    ana = str(deger_rapor.get("ana_tercih", ""))
    if "MS 1" in ana or "1X" in ana:
        guven = max(45, min(92, int(round(guven + etki_p * 35))))
    elif "MS 2" in ana or "X2" in ana:
        guven = max(45, min(92, int(round(guven - etki_p * 35))))
    deger_rapor["guven"] = guven
    if saha_ozet and saha_ozet != "Saha & Kadro Dengeli":
        deger_rapor["saha_notu"] = saha_ozet
    return deger_rapor
@st.cache_data(ttl=12, show_spinner=False)
def bes_katman_analiz(spor, lig_adi, ev_ad, dep_ad, ev_rec, dep_rec, state="pre", ev_skor=0, dep_skor=0, durum_detay="", odds_api_key=""):
    if not odds_api_key:
        odds_api_key = os.environ.get("ODDS_API_KEY", "").strip()
        if not odds_api_key:
            try:
                odds_api_key = str(st.secrets.get("ODDS_API_KEY", "")).strip()
            except Exception:
                pass

    tarih_str = datetime.now().strftime("%Y%m%d")
    takim_stats = _espn_takim_hucum_savunma(tarih_str)
    
    piyasa_map = _canli_piyasa_oranlari_cek(odds_api_key)

    ev_u = _norm_tk(ev_ad)
    dep_u = _norm_tk(dep_ad)
    ev_st = next((v for k, v in takim_stats.items() if ev_u and (ev_u in k or k in ev_u)), None)
    dep_st = next((v for k, v in takim_stats.items() if dep_u and (dep_u in k or k in dep_u)), None)
    piyasa = dict(
        next(
            (v for (pe, pd), v in piyasa_map.items() if (ev_u in pe or pe in ev_u) and (dep_u in pd or pd in dep_u)),
            {},
        )
    )
    if not piyasa.get("ms1") and not piyasa.get("ms2"):
        _esp_om = _espn_sinirsiz_oranlar(_LIG_ESLESME.get(lig_adi, ""))
        _bul_o = next((v for (pe, pd), v in _esp_om.items() if (ev_u in pe or pe in ev_u) and (dep_u in pd or pd in dep_u)), None)
        if _bul_o:
            piyasa.update({k: v for k, v in _bul_o.items() if v})

    _sb = _canli_saha_baski_getir(lig_adi, ev_ad, dep_ad, tarih_str) if state == "in" else None
    if _sb:
        if not piyasa.get("ms1") and _sb.get("gercek_ms1", 0) > 1.01:
            piyasa["ms1"] = _sb["gercek_ms1"]
        if not piyasa.get("ms2") and _sb.get("gercek_ms2", 0) > 1.01:
            piyasa["ms2"] = _sb["gercek_ms2"]
        if not piyasa.get("msx") and _sb.get("gercek_msx", 0) > 1.01:
            piyasa["msx"] = _sb["gercek_msx"]
        if not piyasa.get("barem") and _sb.get("gercek_barem", 0) > 0:
            piyasa["barem"] = _sb["gercek_barem"]
        if not ev_st and _sb.get("form_ev_att", 0) > 0:
            ev_st = (_sb["form_ev_att"], max(0.3, _sb["form_ev_yed"]), 1)
        if not dep_st and _sb.get("form_dep_att", 0) > 0:
            dep_st = (_sb["form_dep_att"], max(0.3, _sb["form_dep_yed"]), 1)
    _sak_m = _espn_sakatlik_sayisi(_LIG_ESLESME.get(lig_adi, ""))
    ev_eksik = next((v for k, v in _sak_m.items() if ev_u in k or k in ev_u), 0)
    dep_eksik = next((v for k, v in _sak_m.items() if dep_u in k or k in dep_u), 0)
    _kuresel_sakat = _kuresel_sakatlik_haritasi(tarih_str)
    if ev_eksik == 0:
        ev_eksik = _takim_eksik_sayisi_bul(ev_ad, _kuresel_sakat)
    if dep_eksik == 0:
        dep_eksik = _takim_eksik_sayisi_bul(dep_ad, _kuresel_sakat)
    if ev_st and ev_eksik >= 1:
        _carpan_e = max(0.75, 1.0 - (ev_eksik * 0.045))
        ev_st = (round(ev_st[0] * _carpan_e, 2), round(ev_st[1] / _carpan_e, 2), ev_st[2])
    if dep_st and dep_eksik >= 1:
        _carpan_d = max(0.75, 1.0 - (dep_eksik * 0.045))
        dep_st = (round(dep_st[0] * _carpan_d, 2), round(dep_st[1] / _carpan_d, 2), dep_st[2])

    try:
        from oran_motoru import mac_oran_bul
        _ro = mac_oran_bul(lig_adi, ev_ad, dep_ad, lig_yolu=_LIG_ESLESME.get(lig_adi, ""), ev_skor=ev_skor, dep_skor=dep_skor, state=state)
        if isinstance(_ro, dict):
            if _ro.get("ms1", 0) > 1.01 and (not piyasa.get("ms1") or _ro.get("kaynak") == "TR_Bulten"):
                piyasa["ms1"] = _ro["ms1"]
            if _ro.get("ms2", 0) > 1.01 and (not piyasa.get("ms2") or _ro.get("kaynak") == "TR_Bulten"):
                piyasa["ms2"] = _ro["ms2"]
            if _ro.get("msx", 0) > 1.01 and (not piyasa.get("msx") or _ro.get("kaynak") == "TR_Bulten"):
                piyasa["msx"] = _ro["msx"]
            if _ro.get("barem", 0) > 0 and (not piyasa.get("barem") or _ro.get("kaynak") == "TR_Bulten"):
                piyasa["barem"] = _ro["barem"]
            for _hk in ("acilis_ms1", "acilis_ms2", "acilis_barem", "ms1_fark", "ms2_fark", "barem_fark", "kaynak"):
                if _hk in _ro:
                    piyasa[_hk] = _ro[_hk]
    except Exception:
        pass

    _ms1_f = float(piyasa.get("ms1_fark", 0.0) or 0.0)
    _ms2_f = float(piyasa.get("ms2_fark", 0.0) or 0.0)
    if ev_st and _ms1_f <= -0.10:
        ev_st = (round(ev_st[0] * 1.07, 2), round(ev_st[1] * 0.94, 2), ev_st[2])
    elif ev_st and _ms1_f >= 0.15:
        ev_st = (round(ev_st[0] * 0.93, 2), round(ev_st[1] * 1.06, 2), ev_st[2])
    if dep_st and _ms2_f <= -0.10:
        dep_st = (round(dep_st[0] * 1.07, 2), round(dep_st[1] * 0.94, 2), dep_st[2])
    elif dep_st and _ms2_f >= 0.15:
        dep_st = (round(dep_st[0] * 0.93, 2), round(dep_st[1] * 1.06, 2), dep_st[2])
    ev_guc = _kayit_orani(ev_rec)
    dep_guc = _kayit_orani(dep_rec)
    ana_tercih, barem_tercih = "PAS GEC", "Barem Pas Gec"
    guven, barem_guven, b_oran = 50, 50, 0.0
    _baski_etiket = ""

    _dinamik_esik = 60
    try:
        if os.path.exists("sistem_versiyon.json"):
            with open("sistem_versiyon.json", "r", encoding="utf-8") as _fv:
                _dinamik_esik = int(json.load(_fv).get("esik", 60))
    except Exception:
        pass

    _basket_tk = ("basketball", "basket", "anadolu efes", "fenerbahce", "olympiacos", "panathinaikos", "maccabi", "zalgiris", "virtus bologna", "partizan", "crvena zvezda", "armani", "baskonia", "valencia", "asvel", "monaco", "alba berlin", "paris basketball", "hapoel", "bayern munich")
    _basket_mi = str(spor).lower() in ("basketbol", "basketball") or _LIG_ESLESME.get(lig_adi, "").startswith("basketball") or any(k in str(lig_adi).lower() for k in ("nba", "euroleague", "eurocup", "basket", "acb", "lba", "bbl", "lnb")) or any(t in f"{ev_ad} {dep_ad}".lower() for t in _basket_tk) or ("real madrid" in ev_ad.lower() and "barcelona" in dep_ad.lower() and ("euroleague" in str(lig_adi).lower() or "basket" in str(lig_adi).lower() or ev_ad.isupper()))
    if spor == "Futbol" and not _basket_mi:
        lig_ort_gol = _LIG_GOL_ORT.get(lig_adi, 1.42)
        if ev_st and dep_st:
            ev_att, ev_yed, ev_lvl = ev_st
            dep_att, dep_yed, dep_lvl = dep_st
            _lvl_ev = 1.25 if ev_lvl < dep_lvl else (0.80 if ev_lvl > dep_lvl else 1.0)
            _lvl_dp = 1.25 if dep_lvl < ev_lvl else (0.80 if dep_lvl > ev_lvl else 1.0)
            lam_ev = max(0.45, min(3.6, ((ev_att / lig_ort_gol) * (dep_yed / lig_ort_gol) * lig_ort_gol) * 1.06 * _lvl_ev))
            lam_dep = max(0.40, min(3.2, ((dep_att / lig_ort_gol) * (ev_yed / lig_ort_gol) * lig_ort_gol) * 0.96 * _lvl_dp))
        elif ev_rec and dep_rec and (ev_rec != dep_rec):
            lam_ev = max(0.55, min(2.7, 1.15 + (ev_guc - dep_guc) * 1.25 + 0.14))
            lam_dep = max(0.45, min(2.5, 1.05 + (dep_guc - ev_guc) * 1.20))
        else:
            return {
                "ana_tercih": "PAS GEC (Veri Eksik)",
                "guven": 45,
                "barem_tercih": "Veri Eksik",
                "barem_guven": 45,
                "deger_puani": 3.5,
                "ozet_satir": "⚠️ Veri Eksik (Alt Lig) | PAS GEÇ",
                "karar_etiket": "⚪ PAS GEÇ (Veri Eksik)",
                "oran_sutun": "%45 · Oran Yok",
                "ev_sutun": "—",
                "tuzak_notu": "Alt lig / eksik istatistik verisi.",
            }

        _form_ozet = ""
        if _sb:
            if _sb.get("form_ev_att", 0) > 0 and _sb.get("form_dep_att", 0) > 0:
                form_ort = (_sb["form_ev_att"] + _sb["form_ev_yed"] + _sb["form_dep_att"] + _sb["form_dep_yed"]) / 2.0
                sezon_top = lam_ev + lam_dep
                if sezon_top > 0:
                    denge_carpan = ((sezon_top * 0.60) + (form_ort * 0.40)) / sezon_top
                    lam_ev = round(lam_ev * denge_carpan, 2)
                    lam_dep = round(lam_dep * denge_carpan, 2)
            if _sb.get("form_ev_puan", 0.5) != 0.5 or _sb.get("form_dep_puan", 0.5) != 0.5:
                lam_ev = round(lam_ev * (0.88 + _sb.get("form_ev_puan", 0.5) * 0.24), 2)
                lam_dep = round(lam_dep * (0.88 + _sb.get("form_dep_puan", 0.5) * 0.24), 2)
            if _sb.get("form_ev_str") or _sb.get("form_dep_str"):
                _form_ozet = f"Form:{_sb.get('form_ev_str', '-')}/{_sb.get('form_dep_str', '-')}"

            if _sb.get("ev_eksik", 0) > 0:
                lam_ev = round(lam_ev * max(0.75, 1.0 - (_sb["ev_eksik"] * 0.04)), 2)
            if _sb.get("dep_eksik", 0) > 0:
                lam_dep = round(lam_dep * max(0.75, 1.0 - (_sb["dep_eksik"] * 0.04)), 2)

            if state == "pre":
                _parca_pre = []
                if _form_ozet:
                    _parca_pre.append(_form_ozet)
                if _sb.get("ev_eksik", 0) > 0 or _sb.get("dep_eksik", 0) > 0:
                    _parca_pre.append(f"🩺Eksik:{_sb['ev_eksik']}-{_sb['dep_eksik']}")
                _baski_etiket = " · ".join(_parca_pre)
            elif state == "in":
                _top_fark = (_sb.get("ev_top", 50.0) - 50.0) * 0.004
                _ev_guc = 1.0 + min(0.38, (_sb["ev_isabet"] * 0.04) + (_sb["ev_korner"] * 0.015) + max(0.0, _top_fark))
                _dep_guc = 1.0 + min(0.38, (_sb["dep_isabet"] * 0.04) + (_sb["dep_korner"] * 0.015) + max(0.0, -_top_fark))
                if (_sb["ev_isabet"] + _sb["dep_isabet"]) <= 2:
                    _ev_guc *= 0.80
                    _dep_guc *= 0.80
                if _sb["ev_kirmizi"] > 0:
                    _ev_guc *= 0.65
                    _dep_guc *= 1.25
                if _sb["dep_kirmizi"] > 0:
                    _dep_guc *= 0.65
                    _ev_guc *= 1.25
                lam_ev = round(lam_ev * _ev_guc, 2)
                lam_dep = round(lam_dep * _dep_guc, 2)
                _olay_ek = f" | ⚡ {_sb['son_olay']}" if _sb.get("son_olay") else ""
                _deg_ek = f" | 🔄 {_sb['degisiklik']} Değ." if _sb.get("degisiklik", 0) > 0 else ""
                _baski_etiket = f"Şut:{int(_sb['ev_isabet'])}-{int(_sb['dep_isabet'])} K:{int(_sb['ev_korner'])}-{int(_sb['dep_korner'])}{_deg_ek}{_olay_ek}"

        bek_gol = round(lam_ev + lam_dep, 2)
        _dm_str = str(durum_detay or "")
        _dk_m = re.search(r"([0-9]+)", _dm_str)
        _dk = int(_dk_m.group(1)) if _dk_m else (45 if "HT" in _dm_str.upper() else 30)
        _kalan = max(0.08, min(0.95, (90.0 - min(88, _dk)) / 90.0)) if state == "in" else 1.0
        _c_ev = ev_skor if state == "in" else 0
        _c_dep = dep_skor if state == "in" else 0

        p1, px, p2, p_ust25 = 0.0, 0.0, 0.0, 0.0
        for g_ev in range(9):
            pe = _poisson_olasilik(lam_ev * _kalan, g_ev)
            for g_dep in range(9):
                pd_ = _poisson_olasilik(lam_dep * _kalan, g_dep)
                olas = pe * pd_
                if (_c_ev + g_ev) > (_c_dep + g_dep):
                    p1 += olas
                elif (_c_ev + g_ev) == (_c_dep + g_dep):
                    px += olas
                else:
                    p2 += olas
                if (_c_ev + _c_dep + g_ev + g_dep) >= 3:
                    p_ust25 += olas

        yz1 = int(round(p1 * 100))
        yzx = int(round(px * 100))
        yz2 = int(round(p2 * 100))
        yz_ust = int(round(p_ust25 * 100))
        yz_alt = max(5, 100 - yz_ust)

        _ev_eks = int((_sb or {}).get("ev_eksik", 0))
        _dep_eks = int((_sb or {}).get("dep_eksik", 0))
        _guc_farki_lam = lam_ev - lam_dep

        if yz1 >= max(56, _dinamik_esik - 4) and _guc_farki_lam >= 0.45 and _ev_eks < 3:
            ana_tercih, guven, b_oran = f"{ev_ad} Kazanir (MS 1)", yz1, piyasa.get("ms1", 0.0)
        elif yz2 >= max(56, _dinamik_esik - 4) and _guc_farki_lam <= -0.45 and _dep_eks < 3:
            ana_tercih, guven, b_oran = f"{dep_ad} Kazanir (MS 2)", yz2, piyasa.get("ms2", 0.0)
        elif (yz1 + yzx) >= 77 and yz1 >= 44 and _guc_farki_lam >= 0.25 and _ev_eks < 2:
            _cs1x = (
                round(1.0 / ((1.0 / piyasa["ms1"]) + (1.0 / piyasa["msx"])), 2)
                if piyasa.get("ms1", 0) > 1.01 and piyasa.get("msx", 0) > 1.01
                else 0.0
            )
            ana_tercih, guven, b_oran = f"{ev_ad} Yenilmez (1X)", min(84, yz1 + yzx), _cs1x
        elif (yz2 + yzx) >= 77 and yz2 >= 44 and _guc_farki_lam <= -0.25 and _dep_eks < 2:
            _cs2x = (
                round(1.0 / ((1.0 / piyasa["ms2"]) + (1.0 / piyasa["msx"])), 2)
                if piyasa.get("ms2", 0) > 1.01 and piyasa.get("msx", 0) > 1.01
                else 0.0
            )
            ana_tercih, guven, b_oran = f"{dep_ad} Yenilmez (X2)", min(84, yz2 + yzx), _cs2x
        else:
            ana_tercih, guven, b_oran = f"PAS GEC (MS1:%{yz1} X:%{yzx} MS2:%{yz2})", max(yz1, yzx, yz2), 0.0

        if state == "in" and (ev_skor + dep_skor) >= 2:
            canli_hat = (ev_skor + dep_skor) + 0.5
            _kalan_gol = round(bek_gol * _kalan, 2)
            _p_bir_gol = 1.0 - math.exp(-_kalan_gol)
            _yz_canli_u = int(round(_p_bir_gol * 100))
            _canli_proj = round((ev_skor + dep_skor) + _kalan_gol, 2)
            if _yz_canli_u >= 60:
                barem_tercih, barem_guven = f"Canli {canli_hat} UST (Proj: {_canli_proj})", _yz_canli_u
            elif (100 - _yz_canli_u) >= 60:
                barem_tercih, barem_guven = f"Canli {canli_hat} ALT (Proj: {_canli_proj})", (100 - _yz_canli_u)
            else:
                barem_tercih, barem_guven = f"Canli Barem Pas Gec (Proj: {_canli_proj})", max(_yz_canli_u, 100 - _yz_canli_u)
        elif yz_ust >= 60:
            barem_tercih, barem_guven = f"2.5 UST (Beklenti: {bek_gol} gol)", yz_ust
        elif yz_alt >= 60:
            barem_tercih, barem_guven = f"2.5 ALT (Beklenti: {bek_gol} gol)", yz_alt
        else:
            barem_tercih, barem_guven = f"Barem Pas Gec (Beklenti: {bek_gol} gol)", max(yz_ust, yz_alt)

    else:
        is_nba = "NBA" in str(lig_adi).upper()
        lig_ort = 113.5 if is_nba else 82.5
        sigma_fark = 11.5 if is_nba else 9.5
        sigma_top = 14.5 if is_nba else 11.5

        if ev_st and dep_st and ev_st[0] > 40 and dep_st[0] > 40:
            ev_att, ev_yed, _ = ev_st
            dep_att, dep_yed, _ = dep_st
            bek_ev = ((ev_att + dep_yed) / 2.0) + (2.5 if is_nba else 2.0)
            bek_dep = ((dep_att + ev_yed) / 2.0) - (1.5 if is_nba else 1.0)
            if is_nba and (bek_ev < 95.0 or bek_dep < 95.0):
                bek_ev = max(104.0, lig_ort + ((ev_guc - dep_guc) * 9.0) + 2.5)
                bek_dep = max(102.0, lig_ort - ((ev_guc - dep_guc) * 9.0) - 1.5)
        else:
            return {
                "ana_tercih": "PAS GEC (Veri Eksik)",
                "guven": 45,
                "barem_tercih": "Veri Eksik",
                "barem_guven": 45,
                "ozet_satir": "⚪ PAS GEÇ (Veri Eksik) | Veri Yetersiz | İstatistik Bulunamadı",
                "tuzak_notu": "Takım sezon istatistiği bulunamadı",
            }

        bek_fark = bek_ev - bek_dep
        bek_top = round(bek_ev + bek_dep, 1)

        if state == "in" and (ev_skor + dep_skor) > 0:
            _dm_b = str(durum_detay or "").upper()
            _per_sure = 12.0 if is_nba else 10.0
            _toplam_sure = _per_sure * 4.0
            _p_no = (
                4
                if ("4P" in _dm_b or "4TH" in _dm_b or "Q4" in _dm_b)
                else (
                    3
                    if ("3P" in _dm_b or "3RD" in _dm_b or "Q3" in _dm_b)
                    else (2 if ("2P" in _dm_b or "2ND" in _dm_b or "Q2" in _dm_b or "HALF" in _dm_b or "DEVRE" in _dm_b) else 1)
                )
            )
            _m_saat = re.search(r"(\d{1,2}):(\d{2})", _dm_b)
            _m_sn = re.search(r"(?:^|\s)(\d{1,2}\.\d)\s*-", _dm_b)
            if "HALF" in _dm_b or "DEVRE" in _dm_b:
                _gecen_dk = _per_sure * 2.0
            elif "SONU" in _dm_b or "END" in _dm_b:
                _gecen_dk = _p_no * _per_sure
            elif _m_saat:
                _kalan_per_dk = int(_m_saat.group(1)) + (int(_m_saat.group(2)) / 60.0)
                _gecen_dk = ((_p_no - 1) * _per_sure) + max(0.5, _per_sure - _kalan_per_dk)
            elif _m_sn:
                _kalan_per_dk = float(_m_sn.group(1)) / 60.0
                _gecen_dk = ((_p_no - 1) * _per_sure) + max(0.5, _per_sure - _kalan_per_dk)
            else:
                _ceyrek_skor_sayisi = len(re.findall(r"\d+\s*-\s*\d+", _dm_b))
                if _ceyrek_skor_sayisi >= 2 and _p_no >= 2:
                   _gecen_dk = ((_p_no - 1) * _per_sure) + (_per_sure * 0.45)
            else:
                _tahmini_per_dk = min(_per_sure * 0.95, max(_per_sure * 0.25, ((ev_skor + dep_skor) / max(1.0, bek_ev + bek_dep)) * _toplam_sure))
                _gecen_dk = max((_p_no - 1) * _per_sure + 1.5, _tahmini_per_dk)

        _gecen_dk = max(1.5, min(_toplam_sure - 1.0, _gecen_dk))
        _kalan_dk = max(1.0, _toplam_sure - _gecen_dk)
        _canli_hiz = (ev_skor + dep_skor) / _gecen_dk
        _sezon_hiz = (bek_ev + bek_dep) / _toplam_sure
        _canli_agirlik = min(0.75, max(0.15, (_gecen_dk / _toplam_sure) * 0.85))
        _karma_hiz = (_canli_hiz * _canli_agirlik) + (_sezon_hiz * (1.0 - _canli_agirlik))
        bek_top = round((ev_skor + dep_skor) + (_karma_hiz * _kalan_dk), 1)
            _b_kalan = _kalan_dk / _toplam_sure
            bek_fark = (ev_skor - dep_skor) + ((bek_ev - bek_dep) * _b_kalan)
            sigma_fark = max(4.0, round(sigma_fark * math.sqrt(_b_kalan), 1))
            sigma_top = max(5.0, round(sigma_top * math.sqrt(_b_kalan), 1))
        else:
            _canli_hiz, _sezon_hiz = 0.0, 0.0

        p1 = 1.0 - _normal_cdf(0.0, bek_fark, sigma_fark)
        yz1 = int(round(p1 * 100))
        yz2 = max(5, 100 - yz1)

        if yz1 >= max(60, _dinamik_esik - 2):
            ana_tercih, guven, b_oran = f"{ev_ad} Kazanir (MS 1)", yz1, piyasa.get("ms1", 0.0)
        elif yz2 >= max(60, _dinamik_esik - 2):
            ana_tercih, guven, b_oran = f"{dep_ad} Kazanir (MS 2)", yz2, piyasa.get("ms2", 0.0)
        else:
            ana_tercih, guven, b_oran = f"PAS GEC (MS1:%{yz1} MS2:%{yz2})", max(yz1, yz2), 0.0

        piyasa_hat = float(piyasa.get("barem") or 0.0)
        aktif_hat = (
            piyasa_hat
            if piyasa_hat > 0
            else (
                round(bek_top - 3.5) + 0.5
                if bek_top >= (231.0 if is_nba else 163.0)
                else round(bek_top + 3.5) - 0.5
            )
        )

        if state == "in" and (ev_skor + dep_skor) > 0:
            _canli_piyasa_gecerli = piyasa_hat > 0
            canli_hat = (
                piyasa_hat
                if _canli_piyasa_gecerli
                else (round(bek_top - 4.5) + 0.5 if _canli_hiz > _sezon_hiz else round(bek_top + 4.5) - 0.5)
            )
            _p_cu = 1.0 - _normal_cdf(canli_hat, bek_top, sigma_top)
            _yz_cu = int(round(_p_cu * 100))
            if _yz_cu >= 56:
                barem_tercih, barem_guven = f"Canli {canli_hat} UST (Proj: {bek_top})", _yz_cu
            elif (100 - _yz_cu) >= 56:
                barem_tercih, barem_guven = f"Canli {canli_hat} ALT (Proj: {bek_top})", (100 - _yz_cu)
            else:
                barem_tercih, barem_guven = f"Canli Pas Gec ({canli_hat} | Proj: {bek_top})", max(_yz_cu, 100 - _yz_cu)

        if aktif_hat > 0 and "Canli" not in barem_tercih:
            _b_hedef = (
                (ev_ad if abs(aktif_hat - bek_ev) <= abs(aktif_hat - bek_dep) else dep_ad)
                if (is_nba and aktif_hat < 160.0)
                else "Maç Toplamı"
            )
            _b_proj = bek_ev if _b_hedef == ev_ad else (bek_dep if _b_hedef == dep_ad else bek_top)
            _b_sigma = max(4.0, round(sigma_top * 0.65, 1)) if _b_hedef != "Maç Toplamı" else sigma_top
            p_ust = 1.0 - _normal_cdf(aktif_hat, _b_proj, _b_sigma)
            yz_u = int(round(p_ust * 100))
            if yz_u >= 56:
                barem_tercih, barem_guven = f"{_b_hedef} {aktif_hat} UST (Proj: {_b_proj})", yz_u
            elif (100 - yz_u) >= 56:
                barem_tercih, barem_guven = f"{_b_hedef} {aktif_hat} ALT (Proj: {_b_proj})", (100 - yz_u)
            else:
                barem_tercih, barem_guven = f"Barem Pas Gec ({_b_hedef} {aktif_hat} | Proj: {_b_proj})", max(yz_u, 100 - yz_u)
        elif "Canli" not in barem_tercih:
            barem_tercih = f"Barem Pas Gec (Projeksiyon: {bek_top} sayi)"
            barem_guven = 50

        if _sb:
            if state == "pre" and (_sb.get("ev_eksik", 0) > 0 or _sb.get("dep_eksik", 0) > 0):
                _baski_etiket = f"🩺 Eksik: {_sb['ev_eksik']}-{_sb['dep_eksik']}"
            elif state == "in":
                _olay_b = f" | ⚡ {_sb['son_olay']}" if _sb.get("son_olay") else ""
                _baski_etiket = f"FG: %{_sb.get('ev_fg', 0):.0f}-%{ _sb.get('dep_fg', 0):.0f}{_olay_b}"

    _smart_etiket = ""
    try:
        if os.path.exists("haftalik_arsiv.json"):
            with open("haftalik_arsiv.json", "r", encoding="utf-8") as _fa:
                _ars = json.load(_fa)
            _lig_k = [x for x in _ars[-50:] if x.get("lig") == lig_adi]
            if len(_lig_k) >= 4:
                _isabet = sum(1 for x in _lig_k if x.get("tuttu")) / len(_lig_k)
                guven = min(92, max(45, guven + (2 if _isabet >= 0.68 else (-4 if _isabet < 0.45 else 0))))
        if state == "pre" and b_oran and b_oran > 1.01 and "PAS GEC" not in ana_tercih:
            _oh = {}
            if os.path.exists("oran_hafizasi.json"):
                with open("oran_hafizasi.json", "r", encoding="utf-8") as _fo:
                    _oh = json.load(_fo)
            _mk = f"{tarih_str}_{ev_ad}_{dep_ad}_{ana_tercih}"
            if _mk not in _oh:
                _oh[_mk] = b_oran
                with open("oran_hafizasi.json", "w", encoding="utf-8") as _fo:
                    json.dump(dict(list(_oh.items())[-250:]), _fo)
            else:
                _ilk_or = float(_oh[_mk])
                if _ilk_or > 1.01 and ((_ilk_or - b_oran) / _ilk_or) >= 0.06:
                    guven = min(92, guven + 3)
                    _smart_etiket = f" · 📉 Akıllı Para ({_ilk_or}→{b_oran})"
                elif _ilk_or > 1.01 and ((b_oran - _ilk_or) / _ilk_or) >= 0.08:
                    guven = max(48, guven - 3)
                    _smart_etiket = f" · 📈 Oran Yükseldi ({_ilk_or}→{b_oran})"
    except Exception:
        pass

    canli_mi = state == "in"
    
    pas_mi = "PAS GEC" in ana_tercih
    ev_yuzde = round(((guven / 100.0) * b_oran - 1.0) * 100, 1) if (b_oran and b_oran > 1.01) else 0.0
    askida_mi = bool(b_oran and b_oran > 1.01 and ev_yuzde > 40.0)

    if pas_mi:
        karar_etiket = "⚪ PAS GEÇ (Dengeli)"
    elif canli_mi:
        karar_etiket = "📡 CANLI SAHA ANALİZİ"
    elif askida_mi:
        karar_etiket = "🟠 ORAN ASKIDA (Teyit Et)"
    elif b_oran and b_oran >= 1.35 and ev_yuzde >= 3.0:
        karar_etiket = "🟢 DEĞERLİ FIRSAT"
    elif b_oran and b_oran > 1.01 and ev_yuzde < 0:
        karar_etiket = "🟡 FAVORİ (Oran Düşük)"
    else:
        karar_etiket = "🔵 İSTATİSTİK ÜSTÜN"

    _ok_etiket = ""
    if "MS 1" in str(ana_tercih) and float(piyasa.get("ms1_fark", 0) or 0) != 0:
        _f1 = float(piyasa.get("ms1_fark", 0) or 0)
        _a1 = float(piyasa.get("acilis_ms1", 0) or 0)
        _ok_etiket = f" {'📉' if _f1 < 0 else '📈'} ({_a1}→{b_oran})" if _a1 > 1.01 else ""
    elif "MS 2" in str(ana_tercih) and float(piyasa.get("ms2_fark", 0) or 0) != 0:
        _f2 = float(piyasa.get("ms2_fark", 0) or 0)
        _a2 = float(piyasa.get("acilis_ms2", 0) or 0)
        _ok_etiket = f" {'📉' if _f2 < 0 else '📈'} ({_a2}→{b_oran})" if _a2 > 1.01 else ""

    if b_oran and b_oran > 1.01:
        oran_sutun = f"%{guven} · Büro {b_oran}{_ok_etiket}"
    elif float(piyasa.get("ms1", 0) or 0) > 1.01 or float(piyasa.get("ms2", 0) or 0) > 1.01:
        _m1_g = float(piyasa.get("ms1", 0) or 0)
        _m2_g = float(piyasa.get("ms2", 0) or 0)
        oran_sutun = f"%{guven} · 1:{_m1_g if _m1_g > 1 else '-'} | 2:{_m2_g if _m2_g > 1 else '-'}"
    else:
        oran_sutun = f"%{guven} · Oran Yok"
    ev_sutun = (
        "📡 Canlı Akış"
        if canli_mi
        else ("⚠️ Askıda" if askida_mi else (f"🔥 {ev_yuzde:+.1f}%" if ev_yuzde >= 2.0 else (f"{ev_yuzde:+.1f}%" if (b_oran and b_oran > 1.01) else "—")))
    )
    _kisa_brm = (
        barem_tercih.replace(" (Beklenti:", " (")
        .replace(" gol)", "g)")
        .replace(" sayi)", "s)")
        .replace("Barem Pas Gec", "Pas")
        .replace("Canli Pas Gec", "Pas")
        .replace("Canli ", "")
    )
    _eksik_tag = f" · 🏥 Ev:{ev_eksik} Dep:{dep_eksik} Eksik" if (ev_eksik > 0 or dep_eksik > 0) else ""
    _kisa_saha = _baski_etiket.split(" | ⚡")[0].replace("Sut:", "S:").replace(" K:", " K:") if _baski_etiket else ""
    
    barem_tam = (f"{_kisa_brm} · {_kisa_saha}{_smart_etiket}" if _kisa_saha else f"{_kisa_brm}{_smart_etiket}") + _eksik_tag
    deger_puani = round(min(9.6, max(3.5, (guven / 10.0) - (1.8 if pas_mi else 0.0))), 1)
    ozet_satir = f"{karar_etiket} | {ana_tercih} ({oran_sutun}) | {barem_tam}{_eksik_tag}"
    return {
        "ana_tercih": ana_tercih,
        "guven": guven,
        "barem_tercih": barem_tam,
        "barem_guven": barem_guven,
        "deger_puani": deger_puani,
        "ozet_satir": ozet_satir,
        "karar_etiket": karar_etiket,
        "oran_sutun": oran_sutun,
        "ev_sutun": ev_sutun,
        "tuzak_notu": "",
    }
