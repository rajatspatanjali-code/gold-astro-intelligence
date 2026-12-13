import streamlit as st
import swisseph as swe
import pandas as pd
import math
from datetime import datetime, date, time, timedelta
from zoneinfo import ZoneInfo
import json
import urllib.request
from medini_engine import score_transits, directional_windows

TZ = ZoneInfo("Asia/Kolkata")
BIRTH_LOCAL = datetime(2003, 11, 10, 9, 0, 2, tzinfo=TZ)
BIRTH_LAT, BIRTH_LON = 19.4, 72.52

# Sidereal longitudes in degrees, converted from DMS in AstroSage PDF p.3.
# This is a fixed reference chart; do not silently regenerate or alter it.
NATAL = {
    "Ascendant": 233 + 6/60 + 47/3600,
    "Sun": 180 + 23 + 24/60 + 57/3600,
    "Moon": 30 + 5 + 14/60 + 2/3600,
    "Mars": 300 + 17 + 7/60 + 32/3600,
    "Mercury": 210 + 2 + 47/60 + 24/3600,
    "Jupiter": 120 + 20 + 36/60 + 37/3600,
    "Venus": 210 + 15 + 6/60 + 41/3600,
    "Saturn": 60 + 19 + 5/60 + 51/3600,
    "Rahu": 26 + 32/60 + 10/3600,
    "Ketu": 180 + 26 + 32/60 + 10/3600,
    "Uranus": 300 + 5 + 5/60 + 39/3600,
    "Neptune": 270 + 16 + 31/60 + 47/3600,
    "Pluto": 210 + 24 + 36/60 + 34/3600,
}
PLANETS = {
    "Sun": swe.SUN, "Moon": swe.MOON, "Mars": swe.MARS,
    "Mercury": swe.MERCURY, "Jupiter": swe.JUPITER,
    "Venus": swe.VENUS, "Saturn": swe.SATURN,
    "Rahu": swe.MEAN_NODE,
}
SIGNS = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
         "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]
NAKSHATRAS = ["Ashwini","Bharani","Krittika","Rohini","Mrigashira","Ardra",
 "Punarvasu","Pushya","Ashlesha","Magha","Purva Phalguni","Uttara Phalguni",
 "Hasta","Chitra","Swati","Vishakha","Anuradha","Jyeshtha","Mula",
 "Purva Ashadha","Uttara Ashadha","Shravana","Dhanishta","Shatabhisha",
 "Purva Bhadrapada","Uttara Bhadrapada","Revati"]
NAK_LORDS = ["Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury"]
VIM_YEARS = {"Ketu":7,"Venus":20,"Sun":6,"Moon":10,"Mars":7,
             "Rahu":18,"Jupiter":16,"Saturn":19,"Mercury":17}
VIM_ORDER = ["Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury"]
YEAR_DAYS = 365.25636

# The weights below are explicit, experimental astrology hypotheses, not validated market laws.
TRANSIT_WEIGHT = {"Sun":0.8,"Moon":0.7,"Mars":-1.2,"Mercury":0.4,
                  "Jupiter":1.4,"Venus":1.0,"Saturn":-1.5,"Rahu":-0.7,"Ketu":-0.7}
NATAL_WEIGHT = {"Ascendant":1.0,"Sun":1.2,"Moon":1.0,"Mars":0.8,
                "Mercury":0.6,"Jupiter":1.3,"Venus":1.0,"Saturn":0.8,
                "Rahu":0.6,"Ketu":0.6}
ASPECTS = [(0,0.55),(60,0.75),(90,-1.0),(120,1.25),(180,-0.75)]

swe.set_sid_mode(swe.SIDM_LAHIRI)

def norm(x): return x % 360

def jd_ut(dt_local):
    dt = dt_local.astimezone(ZoneInfo("UTC"))
    hour = dt.hour + dt.minute/60 + dt.second/3600 + dt.microsecond/3.6e9
    return swe.julday(dt.year, dt.month, dt.day, hour)

@st.cache_data(ttl=86400, show_spinner=False)
def sunrise_sunset(day, lat=BIRTH_LAT, lon=BIRTH_LON):
    """Return local sunrise/sunset using Swiss Ephemeris for the selected location."""
    geopos = (lon, lat, 0.0)
    midnight = datetime.combine(day, time(0, 0), TZ)
    jd = jd_ut(midnight)
    flags = swe.FLG_MOSEPH
    rise_status, rise_time = swe.rise_trans(jd, swe.SUN, swe.CALC_RISE, geopos, 0, 0, flags)
    set_status, set_time = swe.rise_trans(jd, swe.SUN, swe.CALC_SET, geopos, 0, 0, flags)
    if rise_status < 0 or set_status < 0:
        return None, None
    def to_local(jd_value):
        year, month, day_num, hour = swe.revjul(jd_value, swe.GREG_CAL)
        # Convert the fractional hour as total seconds so rounding at a minute/day
        # boundary safely carries into the next minute/day (never creates second=60).
        total_seconds = round(hour * 3600)
        utc_value = datetime(year, month, day_num, tzinfo=ZoneInfo("UTC")) + timedelta(seconds=total_seconds)
        return utc_value.astimezone(TZ)
    return to_local(rise_time[0]), to_local(set_time[0])


@st.cache_data(ttl=21600, show_spinner=False)
def planet_positions(dt_local):
    jd = jd_ut(dt_local)
    flags = swe.FLG_MOSEPH | swe.FLG_SPEED | swe.FLG_SIDEREAL
    out = {}
    for name, body in PLANETS.items():
        xx, ret = swe.calc_ut(jd, body, flags)
        out[name] = {"lon": norm(xx[0]), "speed": xx[3], "retro": xx[3] < 0}
    out["Ketu"] = {"lon": norm(out["Rahu"]["lon"] + 180),
                   "speed": out["Rahu"]["speed"], "retro": out["Rahu"]["retro"]}
    return out

def sign_name(lon): return SIGNS[int(norm(lon)//30)]

def nak_info(lon):
    span = 360/27
    idx = min(26, int(norm(lon)//span))
    within = norm(lon) - idx*span
    pada = min(4, int(within/(span/4))+1)
    return NAKSHATRAS[idx], pada, NAK_LORDS[idx % 9], within/(span/4)

def dms(lon):
    x = norm(lon) % 30
    deg = int(x); m = int((x-deg)*60); s = round((((x-deg)*60)-m)*60)
    if s == 60: s=0; m+=1
    if m == 60: m=0; deg+=1
    return f"{deg:02d}°{m:02d}'{s:02d}\""

def astro_score(dt_local):
    # Medini-inspired feature score from timestamp-specific Lahiri transits.
    score, _details = score_transits(planet_positions(dt_local), NATAL)
    return score

def tithi_yoga_karana(pos):
    sun, moon = pos["Sun"]["lon"], pos["Moon"]["lon"]
    elong = norm(moon-sun)
    tithi_num = int(elong//12)+1
    paksha = "Shukla" if tithi_num <= 15 else "Krishna"
    tithi = (tithi_num-1)%15+1
    yoga_num = int(norm(sun+moon)//(360/27))
    yoga_names = ["Vishkumbha","Priti","Ayushman","Saubhagya","Shobhana","Atiganda",
      "Sukarma","Dhriti","Shoola","Ganda","Vriddhi","Dhruva","Vyaghata","Harshana",
      "Vajra","Siddhi","Vyatipata","Variyana","Parigha","Shiva","Siddha",
      "Sadhya","Shubha","Shukla","Brahma","Indra","Vaidhriti"]
    karana_names = ["Kimstughna","Bava","Balava","Kaulava","Taitila","Garaja","Vanija","Vishti"]
    half = min(59, int(elong//6))
    # 60 half-tithis: Kimstughna first, 7 movable karanas repeated
    # through index 56, then the 3 fixed karanas at the month's end.
    fixed_karanas = ["Shakuni", "Chatushpada", "Naga"]
    if half == 0:
        karana = "Kimstughna"
    elif half <= 56:
        karana = karana_names[1 + (half-1)%7]
    else:
        karana = fixed_karanas[half-57]
    return paksha, tithi, yoga_names[yoga_num], karana

def vimshottari_at(dt_local):
    moon_lon = NATAL["Moon"]
    span = 360/27
    nak_index = int(moon_lon//span)
    first_lord = NAK_LORDS[nak_index%9]
    elapsed_fraction = (moon_lon - nak_index*span)/span
    remaining_days = VIM_YEARS[first_lord]*YEAR_DAYS*(1-elapsed_fraction)
    birth_utc = BIRTH_LOCAL.astimezone(ZoneInfo("UTC"))
    birth_jd = jd_ut(BIRTH_LOCAL)
    birth_start = BIRTH_LOCAL - timedelta(days=VIM_YEARS[first_lord]*YEAR_DAYS*elapsed_fraction)
    # Build mahadasha sequence around birth, then locate active MD and AD.
    start_idx = VIM_ORDER.index(first_lord)
    md_start = birth_start
    periods = []
    for k in range(18):
        lord = VIM_ORDER[(start_idx+k)%9]
        dur = timedelta(days=VIM_YEARS[lord]*YEAR_DAYS)
        periods.append((lord,md_start,md_start+dur))
        md_start += dur
    target = dt_local
    # Extend before/after if date lies outside first two cycles.
    if target >= periods[0][1] and target >= periods[-1][2]:
        cur = periods[-1][2]
        for k in range(18,45):
            lord = VIM_ORDER[(start_idx+k)%9]
            end = cur+timedelta(days=VIM_YEARS[lord]*YEAR_DAYS)
            periods.append((lord,cur,end)); cur=end
    active = next((p for p in periods if p[1] <= target < p[2]), None)
    if active is None:
        return "Unavailable","Unavailable"
    md, md_s, md_e = active
    ad_order = [VIM_ORDER[(VIM_ORDER.index(md)+i)%9] for i in range(9)]
    cursor = md_s
    ad = "Unavailable"
    for sub in ad_order:
        dur_days = VIM_YEARS[md]*YEAR_DAYS*VIM_YEARS[sub]/120
        end = cursor+timedelta(days=dur_days)
        if cursor <= target < end:
            ad = sub; break
        cursor = end
    return md, ad

@st.cache_data(ttl=21600, show_spinner=False)
def daily_report(day, close_hour=23, close_minute=55):
    # Recalculate actual transit positions every 15 minutes; no top/bottom cherry-picking.
    start = datetime.combine(day, time(9, 0), TZ)
    end = datetime.combine(day, time(close_hour, close_minute), TZ)
    points = []
    t = start
    while t <= end:
        points.append((t, astro_score(t)))
        t += timedelta(minutes=15)
    vals = [x[1] for x in points]
    avg = sum(vals) / len(vals) if vals else 0.0
    buy, sell = directional_windows(points, threshold=0.35)
    noon = datetime.combine(day, time(12), TZ)
    pos = planet_positions(noon)
    sunrise, sunset = sunrise_sunset(day)
    panchang_time = sunrise if sunrise is not None else noon
    panchang_pos = planet_positions(panchang_time)
    paksha, tithi, yoga, karana = tithi_yoga_karana(panchang_pos)
    moon_nak, pada, _, _ = nak_info(panchang_pos["Moon"]["lon"])
    md, ad = vimshottari_at(noon)
    return {"date": day, "score": avg,
            "direction": "Bullish bias" if avg > 0.35 else "Bearish bias" if avg < -0.35 else "Neutral / mixed",
            "moon_sign": sign_name(pos["Moon"]["lon"]), "moon_nak": moon_nak, "pada": pada,
            "paksha": paksha, "tithi": tithi, "yoga": yoga, "karana": karana,
            "panchang_time": panchang_time, "sunrise": sunrise, "sunset": sunset,
            "md": md, "ad": ad, "positions": pos, "panchang_positions": panchang_pos,
            "buy": buy, "sell": sell, "series": points}

def fmt_time(dt): return dt.strftime("%I:%M %p")

API_BASE = "https://jagannatha-hora-359167915530.europe-west1.run.app"

@st.cache_data(ttl=21600, show_spinner=False)
def external_api(endpoint, day):
    if endpoint == "/gochara":
        payload = {
            "date": "2003-11-10", "time": "09:00:02", "place": "Mumbai",
            "latitude": BIRTH_LAT, "longitude": BIRTH_LON, "timezone": 5.5,
            "target_date": day.isoformat(), "target_time": "12:00:00",
            "ayanamsa_mode": "LAHIRI", "node_type": "mean"
        }
    else:
        payload = {"date": day.isoformat(), "latitude": BIRTH_LAT, "longitude": BIRTH_LON, "timezone": 5.5, "place": "Mumbai", "ayanamsa_mode": "LAHIRI"}
    request = urllib.request.Request(API_BASE + endpoint, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "User-Agent": "GoldAstroIntelligence/1.1"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            return {"ok": True, "data": json.loads(response.read().decode("utf-8"))}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


st.set_page_config(page_title="Gold Astro Intelligence",page_icon="🪙",layout="wide",initial_sidebar_state="collapsed")
st.markdown("""
<style>
/* Mobile-first layout refinements; Streamlit remains the application host. */
.block-container {padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1200px;}
[data-testid="stMetric"] {background: rgba(128,128,128,.08); padding: .65rem .75rem; border-radius: .7rem;}
[data-testid="stDataFrame"] {width: 100%;}
@media (max-width: 700px) {
  .block-container {padding-left: .8rem; padding-right: .8rem;}
  h1 {font-size: 1.55rem !important; line-height: 1.2 !important;}
  h2 {font-size: 1.25rem !important;}
  h3 {font-size: 1.08rem !important;}
  [data-testid="stMetric"] {padding: .55rem; margin-bottom: .25rem;}
  [data-testid="stMetricValue"] {font-size: 1.15rem !important;}
  [data-testid="stMetricLabel"] {font-size: .78rem !important;}
  [data-testid="stSidebar"] {min-width: 80vw;}
  [data-testid="stHorizontalBlock"] {gap: .55rem;}
  .stButton button, .stDownloadButton button {width: 100%;}
}
</style>
""", unsafe_allow_html=True)
st.title("🪙 Gold Astro Intelligence — MCX")
st.caption("Fixed Gold MCX natal chart + date-wise Medini-inspired features (Swiss Ephemeris Moshier, Lahiri sidereal). Directional weights are research hypotheses, not validated forecasts.")
with st.sidebar:
    st.header("Settings")
    chosen=st.date_input("Report date (India)",value=datetime.now(TZ).date())
    days=st.slider("Forward calendar (days)",7,45,30)
    threshold=st.slider("Major-day score threshold",1.0,8.0,3.0,0.5)
    st.markdown("**Reference chart**")
    st.write("10-Nov-2003, 09:00:02 IST")
    st.write("Mumbai • Scorpio Lagna • Taurus Moon • Krittika 3")
    st.markdown("**Trading session**")
    close_choice=st.selectbox("MCX Gold session close (verify official notice)",["11:55 PM","11:30 PM"],index=0)
    close_hour,close_minute=(23,55) if close_choice=="11:55 PM" else (23,30)
    st.caption("Winter schedule is commonly 09:00–23:55; US-DST schedule commonly ends 23:30. Verify MCX notice for the selected date.")

report=daily_report(chosen,close_hour,close_minute)
col1,col2,col3,col4=st.columns(4)
col1.metric("Astro bias",report["direction"])
col2.metric("Daily score",f'{report["score"]:+.2f}')
col3.metric("Moon",f'{report["moon_sign"]} / {report["moon_nak"]}')
col4.metric("Vimshottari",f'{report["md"]} / {report["ad"]}')

st.subheader(f"Daily Panchang & Gochar — {chosen.strftime('%d %B %Y')}")
sun_col1,sun_col2,sun_col3=st.columns(3)
sun_col1.metric("Sunrise (Mumbai)", fmt_time(report["sunrise"]) if report["sunrise"] else "Unavailable")
sun_col2.metric("Sunset (Mumbai)", fmt_time(report["sunset"]) if report["sunset"] else "Unavailable")
sun_col3.metric("Panchang calculated at", fmt_time(report["panchang_time"]))
st.caption("Tithi, Yoga, Karana and Moon Nakshatra are evaluated at local sunrise (traditional sunrise-based Panchang). Planetary transit table below is evaluated at 12:00 IST.")
p1,p2,p3,p4=st.columns(4)
p1.write(f"**Tithi:** {report['paksha']} {report['tithi']}")
p2.write(f"**Nakshatra:** {report['moon_nak']} Pada {report['pada']}")
p3.write(f"**Yoga:** {report['yoga']}")
p4.write(f"**Karana:** {report['karana']}")

def flatten_api_json(value, prefix=""):
    """Turn nested API JSON into a readable two-column table."""
    rows = []
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix} › {key}" if prefix else str(key)
            rows.extend(flatten_api_json(child, path))
    elif isinstance(value, list):
        if not value:
            rows.append({"Field": prefix, "Value": "[]"})
        else:
            for index, child in enumerate(value):
                rows.extend(flatten_api_json(child, f"{prefix} [{index}]"))
    else:
        rows.append({"Field": prefix, "Value": str(value)})
    return rows

st.subheader("Independent online Astro-data cross-check")
st.caption("Selected date ke liye Jagannatha Hora endpoint se second-source data manga jaata hai. Yeh fixed Gold natal chart ko replace nahi karta. Connection successful hone ka matlab data ki accuracy independently prove hona nahi hai.")
with st.spinner("Online date-specific Gochar aur Panchang verify ho raha hai..."):
    api_gochar = external_api("/gochara", chosen)
    api_panchang = external_api("/panchang", chosen)
api_c1, api_c2 = st.columns(2)
with api_c1:
    st.markdown("**External natal-based Gochara**")
    if api_gochar["ok"]:
        st.success("API response received")
        gochar_data = api_gochar["data"].get("gochara", api_gochar["data"])
        gochar_rows = flatten_api_json(gochar_data)
        st.dataframe(pd.DataFrame(gochar_rows), use_container_width=True, hide_index=True)
        natal_ref = gochar_data.get("natal_ref", {}) if isinstance(gochar_data, dict) else {}
        api_lagna = natal_ref.get("lagna_degree") if isinstance(natal_ref, dict) else None
        if isinstance(api_lagna, (int, float)):
            app_lagna = NATAL["Ascendant"] % 30
            difference = abs(float(api_lagna) - app_lagna)
            st.metric("API natal Lagna degree", f"{float(api_lagna):.4f}°")
            if difference > 0.10:
                st.warning(f"Natal Lagna mismatch: fixed chart {app_lagna:.4f}° vs API {float(api_lagna):.4f}°. Is cross-check ko abhi verified na maanein.")
    else:
        st.warning("External Gochar API abhi available nahi: " + api_gochar["error"])
with api_c2:
    st.markdown("**External Panchang**")
    if api_panchang["ok"]:
        st.success("API response received")
        panchang_data = api_panchang["data"].get("panchang", api_panchang["data"])
        panchang_rows = flatten_api_json(panchang_data)
        st.dataframe(pd.DataFrame(panchang_rows), use_container_width=True, hide_index=True)
    else:
        st.warning("External Panchang API abhi available nahi: " + api_panchang["error"])
st.caption("Endpoint host: jagannatha-hora-359167915530.europe-west1.run.app. External response sirf comparison ke liye hai; main report Swiss Ephemeris se banti hai. Panchang comparison karte waqt dono sources ka calculation time aur location same hona zaroori hai.")

st.subheader("Graha positions (sidereal Lahiri)")
st.caption("Transit house is counted from the fixed Scorpio natal Lagna in the uploaded chart; planetary longitude is geocentric. Positions shown for 12:00 IST on the selected date.")
rows=[]
for name,p in report["positions"].items():
    nak,pada,lord,_=nak_info(p["lon"])
    natal_lagna_sign = int(NATAL["Ascendant"] // 30)
    transit_house = (int(p["lon"] // 30) - natal_lagna_sign) % 12 + 1
    rows.append({"Graha":name,"Rashi":sign_name(p["lon"]),"Degree":dms(p["lon"]),
                 "Natal house":transit_house,"Nakshatra":nak,"Pada":pada,"Speed °/day":round(p["speed"],5),
                 "Retrograde": "Yes" if p["retro"] else "No"})
st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)

st.subheader("Intraday candidate windows — IST")
st.caption("Continuous BUY/SELL bias intervals from 15-minute transit calculations; neutral intervals are omitted. Not execution signals. Confirm with price action, volume, volatility and risk controls.")
a,b=st.columns(2)
with a:
    st.markdown("**Potential BUY-bias windows**")
    for score,s,e in report["buy"]:
        st.write(f"{fmt_time(s)} – {fmt_time(e)}  | score {score:+.2f}")
with b:
    st.markdown("**Potential SELL-bias windows**")
    for score,s,e in report["sell"]:
        st.write(f"{fmt_time(s)} – {fmt_time(e)}  | score {score:+.2f}")

st.subheader("Intraday score curve")
chart=pd.DataFrame({"Time":[x[0].strftime("%H:%M") for x in report["series"]],
                    "Astro score":[x[1] for x in report["series"]]})
st.line_chart(chart.set_index("Time"))

st.subheader("Back-date history — date-wise reports")
st.caption("Kisi bhi purani date ka report upar Report date se khol sakte ho. Neeche selected end-date se pichhle dino ka date-wise record aur CSV export hai.")
history_end = st.date_input("History end date", value=chosen, key="history_end_date")
history_days = st.slider("Pichhle kitne din ka record", 7, 90, 30, key="history_days")
history_start = history_end - timedelta(days=history_days - 1)
history_rows = []
history_progress = st.progress(0, text="Historical reports calculate ho rahe hain...")
history_dates = [history_start + timedelta(days=i) for i in range(history_days)]
for idx, hist_day in enumerate(history_dates):
    if hist_day.weekday() < 5:
        hist = daily_report(hist_day, close_hour, close_minute)
        history_rows.append({
            "Date": hist_day.isoformat(),
            "Day": hist_day.strftime("%A"),
            "Score": round(hist["score"], 2),
            "Trend": hist["direction"],
            "Tithi": f'{hist["paksha"]} {hist["tithi"]}',
            "Nakshatra": f'{hist["moon_nak"]} Pada {hist["pada"]}',
            "Yoga": hist["yoga"],
            "Karana": hist["karana"],
            "MD/AD": hist["md"] + "/" + hist["ad"],
            "BUY windows (IST)": "; ".join(f"{fmt_time(s)}-{fmt_time(e)}" for _, s, e in hist["buy"]),
            "SELL windows (IST)": "; ".join(f"{fmt_time(s)}-{fmt_time(e)}" for _, s, e in hist["sell"]),
        })
    history_progress.progress((idx + 1) / history_days, text=f"Historical reports: {idx + 1}/{history_days}")
history_progress.empty()
history_df = pd.DataFrame(history_rows)
st.caption(f"Showing {history_start.strftime('%d-%m-%Y')} to {history_end.strftime('%d-%m-%Y')}. Weekend dates are skipped; MCX holidays are not automatically detected.")
st.dataframe(history_df, use_container_width=True, hide_index=True)
st.download_button("Download back-date history CSV", history_df.to_csv(index=False).encode("utf-8"),
                   file_name=f"gold_astro_history_{history_start.isoformat()}_to_{history_end.isoformat()}.csv",
                   mime="text/csv", key="download_history_csv")

st.subheader(f"Major-day calendar — next {days} days")
future=[]
for i in range(days):
    d=chosen+timedelta(days=i)
    if d.weekday()>=5: continue
    r=daily_report(d,close_hour,close_minute)
    tag="MAJOR BUY BIAS" if r["score"]>=threshold else "MAJOR SELL BIAS" if r["score"]<=-threshold else "Normal / mixed"
    future.append({"Date":d.isoformat(),"Score":round(r["score"],2),"Astro classification":tag,
                   "Moon Nakshatra":r["moon_nak"],"MD/AD":r["md"]+"/"+r["ad"]})
future_df=pd.DataFrame(future)
st.dataframe(future_df,use_container_width=True,hide_index=True)
st.download_button("Download calendar CSV",future_df.to_csv(index=False).encode("utf-8"),
                   file_name=f"gold_astro_calendar_{chosen.isoformat()}.csv",mime="text/csv")

st.subheader("Historical MCX price validation — CSV backtest")
st.caption("Upload actual MCX GOLD futures OHLCV data. Timestamps must be IST bar-start times. One-minute bars are aggregated to 15-minute bars. This measures directional alignment only; it is not a broker-executable strategy and excludes fees, slippage and stop-loss/target rules.")
market_file = st.file_uploader("Upload MCX Gold OHLCV CSV", type=["csv"], key="mcx_backtest_csv")
if market_file is not None:
    try:
        market = pd.read_csv(market_file)
        market.columns = [str(c).strip().lower() for c in market.columns]
        time_col = next((c for c in ("datetime", "timestamp", "date_time", "time") if c in market.columns), None)
        required = {"open", "high", "low", "close"}
        missing = sorted(required - set(market.columns))
        if time_col is None or missing:
            st.error("CSV mein datetime/timestamp aur open, high, low, close columns zaroori hain. Volume optional hai.")
        else:
            parsed = pd.to_datetime(market[time_col], errors="coerce")
            if parsed.isna().any():
                raise ValueError("Datetime column mein invalid values hain.")
            if parsed.dt.tz is None:
                parsed = parsed.dt.tz_localize(TZ)
            else:
                parsed = parsed.dt.tz_convert(TZ)
            market["datetime_ist"] = parsed
            for col in ("open", "high", "low", "close"):
                market[col] = pd.to_numeric(market[col], errors="coerce")
            if market[list(required)].isna().any().any():
                raise ValueError("OHLC columns mein blank ya non-numeric values hain.")
            if "volume" in market.columns:
                market["volume"] = pd.to_numeric(market["volume"], errors="coerce").fillna(0)
            else:
                market["volume"] = 0
            market = market.sort_values("datetime_ist").drop_duplicates("datetime_ist")
            market = market.set_index("datetime_ist")
            bars15 = market.resample("15min", origin="start_day", offset="9h", label="left", closed="left").agg(
                {"open":"first", "high":"max", "low":"min", "close":"last", "volume":"sum"}
            ).dropna(subset=["open", "high", "low", "close"])
            bars15 = bars15[(bars15.index.time >= time(9, 0)) & (bars15.index.time <= time(close_hour, close_minute))]
            if len(bars15) > 10000:
                st.error("Ek upload mein 10,000 se zyada 15-minute bars hain. Chhoti date range ki CSV upload karein.")
            elif bars15.empty:
                st.warning("09:00 IST ke baad valid MCX session bars nahi mile.")
            else:
                result_rows = []
                with st.spinner(f"{len(bars15)} 15-minute market bars par astro score calculate ho raha hai..."):
                    for stamp, bar in bars15.iterrows():
                        score_value = astro_score(stamp.to_pydatetime())
                        side = "BUY" if score_value >= 0.35 else "SELL" if score_value <= -0.35 else "NEUTRAL"
                        move = float(bar["close"] - bar["open"])
                        if side != "NEUTRAL" and abs(move) > 1e-9:
                            signed_move = move if side == "BUY" else -move
                            result_rows.append({
                                "Date": stamp.date().isoformat(),
                                "Time IST": stamp.strftime("%H:%M"),
                                "Signal": side,
                                "Astro score": round(score_value, 3),
                                "Open": float(bar["open"]),
                                "Close": float(bar["close"]),
                                "Move (points)": round(move, 2),
                                "Directional points": round(signed_move, 2),
                                "Correct direction": signed_move > 0,
                                "Volume": int(bar["volume"]),
                            })
                if result_rows:
                    bt = pd.DataFrame(result_rows)
                    wins = int(bt["Correct direction"].sum())
                    trades = len(bt)
                    accuracy = wins / trades * 100
                    total_points = float(bt["Directional points"].sum())
                    avg_points = total_points / trades
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Directional samples", trades)
                    m2.metric("Direction match", f"{accuracy:.1f}%")
                    m3.metric("Net directional points", f"{total_points:+.2f}")
                    m4.metric("Average / sample", f"{avg_points:+.2f}")
                    st.dataframe(bt, use_container_width=True, hide_index=True)
                    daily_bt = bt.groupby("Date").agg(
                        Samples=("Signal", "count"),
                        Correct=("Correct direction", "sum"),
                        Directional_points=("Directional points", "sum")
                    ).reset_index()
                    daily_bt["Accuracy %"] = (daily_bt["Correct"] / daily_bt["Samples"] * 100).round(1)
                    st.markdown("**Date-wise backtest summary**")
                    st.dataframe(daily_bt, use_container_width=True, hide_index=True)
                    st.download_button("Download backtest results CSV", bt.to_csv(index=False).encode("utf-8"),
                                       file_name="gold_astro_directional_backtest.csv", mime="text/csv")
                else:
                    st.warning("Is CSV mein threshold ±0.35 par koi non-neutral, non-doji sample nahi mila.")
    except Exception as exc:
        st.error(f"CSV validation/backtest error: {type(exc).__name__}: {exc}")

with st.expander("Fixed birth chart — source transcription"):
    natal_rows=[]
    for n,lon in NATAL.items():
        nk,pd_,lord,_=nak_info(lon)
        natal_rows.append({"Point":n,"Longitude":round(lon,6),"Rashi":sign_name(lon),
                           "Degree":dms(lon),"Nakshatra":nk,"Pada":pd_})
    st.dataframe(pd.DataFrame(natal_rows),use_container_width=True,hide_index=True)
    st.write("Source: uploaded AstroSage 'Gold Mcx' PDF, page 3 (birth chart and graha sthiti).")

with st.expander("How the score works / limitations"):
    st.markdown("""
- Swiss Ephemeris Moshier calculations produce geocentric sidereal longitudes; Lahiri ayanamsa is selected.
- Medini-inspired features include graha drishti, transit-to-fixed-natal-chart contacts, sign dignity, retrograde status and orb strength. Directional weights and 3° orb are explicit in medini_engine.py.
- Transit positions are recalculated every 15 minutes. BUY/SELL windows are contiguous threshold crossings; arbitrary top-three/bottom-three overlapping blocks are removed.
- This remains a heuristic research model, not a validated predictive edge. Validate against historical MCX OHLCV before using.
- The software does **not** fetch MCX live prices, volume, news, contract expiry, exchange holidays or broker data.
- It does **not** generate price targets, stop-losses or position sizes. Do not trade solely on this score.
- A serious validation phase needs several years of MCX Gold OHLCV data, walk-forward testing, slippage/brokerage and out-of-sample results. Thresholds should be calibrated only on past data and tested on unseen data.
""")
st.info("For correct use, run this report after checking the official MCX holiday/special-session notice. Weekend rows are excluded; exchange holidays are not automatically detected.")
