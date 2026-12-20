import json
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta

LK_TZ = timezone(timedelta(hours=5, minutes=30))

DISTRICTS = [
    {"name": "Colombo", "si": "කොළඹ", "lat": 6.9271, "lon": 79.8612},
    {"name": "Kandy", "si": "මහනුවර", "lat": 7.2906, "lon": 80.6337},
    {"name": "Galle", "si": "ගාල්ල", "lat": 6.0535, "lon": 80.2210},
    {"name": "Jaffna", "si": "යාපනය", "lat": 9.6615, "lon": 80.0255},
    {"name": "Trincomalee", "si": "ත්‍රිකුණාමලය", "lat": 8.5874, "lon": 81.2152},
    {"name": "Batticaloa", "si": "මඩකලපුව", "lat": 7.7310, "lon": 81.6747},
    {"name": "Ampara", "si": "අම්පාර", "lat": 7.2975, "lon": 81.6747},
    {"name": "Hambantota", "si": "හම්බන්තොට", "lat": 6.1429, "lon": 81.1212},
    {"name": "Badulla", "si": "බදුල්ල", "lat": 6.9934, "lon": 81.0550},
    {"name": "Nuwara Eliya", "si": "නුවරඑළිය", "lat": 6.9497, "lon": 80.7891},
    {"name": "Ratnapura", "si": "රත්නපුර", "lat": 6.6828, "lon": 80.3992},
    {"name": "Anuradhapura", "si": "අනුරාධපුර", "lat": 8.3114, "lon": 80.4037},
    {"name": "Polonnaruwa", "si": "පොළොන්නරුව", "lat": 7.9403, "lon": 81.0188},
    {"name": "Kurunegala", "si": "කුරුණෑගල", "lat": 7.4863, "lon": 80.3623},
]


def fetch_forecast(lat, lon):
    params = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
        "timezone": "Asia/Colombo",
        "forecast_days": 1,
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    daily = data.get("daily", {})
    return {
        "temp_max_c": (daily.get("temperature_2m_max") or [None])[0],
        "temp_min_c": (daily.get("temperature_2m_min") or [None])[0],
        "rain_prob_pct": (daily.get("precipitation_probability_max") or [None])[0],
        "rain_mm": (daily.get("precipitation_sum") or [None])[0],
    }


def build_draft_summaries(rows, stamp_str):
    # Rank highest rainfall first, falling back to rain probability
    ranked = sorted(
        rows,
        key=lambda r: (
            r.get("rain_mm") if r.get("rain_mm") is not None else -1,
            r.get("rain_prob_pct") if r.get("rain_prob_pct") is not None else -1,
        ),
        reverse=True,
    )

    heavy_si = [
        f"{r['district_si']} ({r['rain_mm']} මි.මී.)"
        for r in ranked
        if (r.get("rain_mm") is not None and r["rain_mm"] >= 20)
    ]
    top_si = [
        f"{r['district_si']} {r['rain_prob_pct'] if r.get('rain_prob_pct') is not None else '—'}%"
        for r in ranked[:4]
    ]

    if heavy_si:
        si_body = "ඉහළ වැසි අපේක්ෂිත (ආදර්ශ): " + ", ".join(heavy_si[:5])
    else:
        si_body = "ප්‍රධාන වැසි අවස්ථා (ආදර්ශ): " + ", ".join(top_si)

    draft_si = (
        f"📊 දිස්ත්‍රික් ආදර්ශ දැක්ම ({stamp_str}): {si_body}. "
        "නිල අනතුරු meteo.gov.lk සහ DMC 117 හි තහවුරු කරන්න."
    )

    top_en = [
        f"{r['district']} {r['rain_mm'] if r.get('rain_mm') is not None else '—'}mm"
        for r in ranked[:4]
    ]
    draft_en = (
        f"District model guidance ({stamp_str}): "
        + ", ".join(top_en)
        + ". Verify official alerts on meteo.gov.lk."
    )
    return draft_si, draft_en


def main():
    path = "data/latest.json"
    with open(path, "r", encoding="utf-8") as f:
        bulletin = json.load(f)

    # Preserve manual top-level alert fields and bilingual bulletin blocks
    preserved_severity = bulletin.get("severity")
    preserved_sources = bulletin.get("sources")
    preserved_si = dict(bulletin.get("si") or {})
    preserved_en = dict(bulletin.get("en") or {})

    rows = []
    for d in DISTRICTS:
        fc = fetch_forecast(d["lat"], d["lon"])
        rows.append({
            "district": d["name"],
            "district_si": d["si"],
            **fc,
        })

    now_lk = datetime.now(LK_TZ)
    now_iso = now_lk.isoformat(timespec="seconds")
    stamp_short = now_lk.strftime("%d/%m %H:%M")

    draft_si, draft_en = build_draft_summaries(rows, stamp_short)

    bulletin["districts"] = rows
    bulletin["districts_updated_at_lk"] = now_iso
    bulletin["forecast_model_source"] = "Open-Meteo (model guidance; verify warnings on meteo.gov.lk)"
    bulletin["draft_si_district_summary"] = draft_si
    bulletin["draft_en_district_summary"] = draft_en

    # Explicit guard: never overwrite manual severity, sources, or published FB captions
    if preserved_severity is not None:
        bulletin["severity"] = preserved_severity
    if preserved_sources is not None:
        bulletin["sources"] = preserved_sources
    bulletin["si"] = preserved_si
    bulletin["en"] = preserved_en

    with open(path, "w", encoding="utf-8") as f:
        json.dump(bulletin, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"Updated {len(rows)} districts at {now_iso}")


if __name__ == "__main__":
    main()
