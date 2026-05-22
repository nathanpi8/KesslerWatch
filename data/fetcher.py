import requests
import time
import math
import config


def fetch_satellites_above(lat=0.0, lon=0.0, alt=0, radius=90, category=0):
    url = (f"https://api.n2yo.com/rest/v1/satellite/above/"
           f"{lat}/{lon}/{alt}/{radius}/{category}"
           f"&apiKey={config.N2YO_API_KEY}")
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    data = r.json()
    return data.get("above", [])


def fetch_tle(norad_id):
    url = f"https://api.n2yo.com/rest/v1/satellite/tle/{norad_id}&apiKey={config.N2YO_API_KEY}"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    tle_raw = data.get("tle", "")
    lines = [l.strip() for l in tle_raw.replace("\r\n", "\n").split("\n") if l.strip()]
    if len(lines) >= 2:
        return lines[0], lines[1]
    return None, None


def fetch_positions(norad_id, lat=0, lon=0, alt=0, seconds=1):
    url = (f"https://api.n2yo.com/rest/v1/satellite/positions/"
           f"{norad_id}/{lat}/{lon}/{alt}/{seconds}"
           f"&apiKey={config.N2YO_API_KEY}")
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    return data.get("positions", [])


def build_catalog(max_objects=300):
    seen = {}

    for lon in [0, 90, 180, -90]:
        try:
            sats = fetch_satellites_above(lat=0, lon=lon, alt=0, radius=90, category=0)
            for s in sats:
                nid = int(s["satid"])
                if nid not in seen:
                    seen[nid] = {
                        "norad_id": nid,
                        "name": s.get("satname", f"SAT-{nid}"),
                        "lat": float(s.get("satlat", 0)),
                        "lon": float(s.get("satlng", 0)),
                        "alt_km": float(s.get("satalt", 400)),
                        "tle_line1": "",
                        "tle_line2": "",
                        "is_debris": 0,
                        "is_fragment": 0,
                        "mass_kg": 100.0,
                        "radius_m": 1.0,
                    }
            time.sleep(0.5)
            if len(seen) >= max_objects:
                break
        except Exception as e:
            print(f"  Warning: above sweep lon={lon} failed: {e}")

    try:
        debris = fetch_satellites_above(lat=0, lon=45, alt=0, radius=90, category=6)
        for s in debris:
            nid = int(s["satid"])
            if nid not in seen and len(seen) < max_objects + 100:
                seen[nid] = {
                    "norad_id": nid,
                    "name": s.get("satname", f"DEB-{nid}"),
                    "lat": 0, "lon": 0, "alt_km": float(s.get("satalt", 800)),
                    "tle_line1": "", "tle_line2": "",
                    "is_debris": 1, "is_fragment": 0,
                    "mass_kg": 5.0, "radius_m": 0.5,
                }
    except Exception as e:
        print(f"  Warning: debris sweep failed: {e}")

    objects = list(seen.values())[:max_objects]

    print(f"Fetching TLEs for {len(objects)} objects (this takes ~{len(objects)//10}s)...")
    for i, obj in enumerate(objects):
        try:
            l1, l2 = fetch_tle(obj["norad_id"])
            if l1 and l2:
                obj["tle_line1"] = l1
                obj["tle_line2"] = l2
            time.sleep(0.05)
        except Exception:
            pass
        if i % 50 == 0 and i > 0:
            print(f"  {i}/{len(objects)} TLEs fetched...")

    for obj in objects:
        if not obj["tle_line1"]:
            obj["is_fragment"] = 1
            r = 6378.137 + obj["alt_km"]
            lat_r = math.radians(obj["lat"])
            lon_r = math.radians(obj["lon"])
            obj["pos_x"] = r * math.cos(lat_r) * math.cos(lon_r)
            obj["pos_y"] = r * math.cos(lat_r) * math.sin(lon_r)
            obj["pos_z"] = r * math.sin(lat_r)
            v = math.sqrt(398600.4418 / r)
            obj["vel_x"] = -v * math.sin(lon_r)
            obj["vel_y"] =  v * math.cos(lon_r)
            obj["vel_z"] = 0.0
        else:
            obj["pos_x"] = obj["pos_y"] = obj["pos_z"] = 0.0
            obj["vel_x"] = obj["vel_y"] = obj["vel_z"] = 0.0

    print(f"Catalog ready: {len(objects)} objects "
          f"({sum(1 for o in objects if o['tle_line1'])} with TLE, "
          f"{sum(1 for o in objects if not o['tle_line1'])} RK4 fallback)")
    return objects
