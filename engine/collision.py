import numpy as np
import math

_frag_id = 900000


def generate_fragments(s1, s2, m1, m2):
    global _frag_id
    mass = m1.get("mass_kg", 100) + m2.get("mass_kg", 100)
    n    = max(10, min(int(0.1 * mass ** 0.75), 150))
    cpos = (s1["pos"] + s2["pos"]) / 2
    pvel = (s1["vel"] + s2["vel"]) / 2
    frags = []
    for i in range(n):
        dv  = np.random.lognormal(3.5, 1.2) / 1000.0
        dv  = np.clip(dv, 0.01, 2.0)
        phi = math.acos(np.random.uniform(-1, 1))
        th  = np.random.uniform(0, 2 * math.pi)
        dvv = dv * np.array([math.sin(phi) * math.cos(th),
                              math.sin(phi) * math.sin(th),
                              math.cos(phi)])
        fv = pvel + dvv
        _frag_id += 1
        frags.append({
            "norad_id":  _frag_id,
            "name":      f"FRAG-{m1['norad_id']}-{i}",
            "tle_line1": "", "tle_line2": "",
            "alt_km":    float(np.linalg.norm(cpos) - 6378.137),
            "is_debris": 1, "is_fragment": 1,
            "mass_kg":   mass / n, "radius_m": 0.05,
            "pos_x": cpos[0], "pos_y": cpos[1], "pos_z": cpos[2],
            "vel_x": fv[0],   "vel_y": fv[1],   "vel_z": fv[2],
        })
    return frags


def check_kessler(db):
    N = db.count_objects_in_shell(200, 2000)
    if N < 2:
        return False
    vol  = (4 / 3) * math.pi * ((6378 + 2000) ** 3 - (6378 + 200) ** 3)
    rho  = N / vol
    rate = math.pi * (0.001) ** 2 * 7.5 * N * rho
    decay = N / (5 * 365.25 * 86400)
    return rate > decay
