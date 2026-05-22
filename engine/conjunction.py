import numpy as np
import math
from dataclasses import dataclass


@dataclass
class ConjunctionEvent:
    obj1_id: int
    obj2_id: int
    miss_km: float
    pc: float


def screen_conjunctions(positions, objects_meta, threshold_km=5.0):
    shells = {"a": [], "b": [], "c": [], "d": [], "e": []}
    for nid, s in positions.items():
        a = s["alt_km"]
        if   a < 500:    shells["a"].append(nid)
        elif a < 1000:   shells["b"].append(nid)
        elif a < 2000:   shells["c"].append(nid)
        elif a < 20000:  shells["d"].append(nid)
        else:            shells["e"].append(nid)

    meta   = {o["norad_id"]: o for o in objects_meta}
    events = []

    for ids in shells.values():
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                id1, id2 = ids[i], ids[j]
                if id1 not in positions or id2 not in positions:
                    continue
                miss = float(np.linalg.norm(
                    positions[id1]["pos"] - positions[id2]["pos"]))
                if miss < threshold_km:
                    m1  = meta.get(id1, {})
                    m2  = meta.get(id2, {})
                    hbr = (m1.get("radius_m", 1.0) + m2.get("radius_m", 1.0)) / 1000.0
                    pc  = _compute_pc(miss, 1.0, hbr)
                    events.append(ConjunctionEvent(id1, id2, miss, pc))
    return events


def _compute_pc(miss_km, sigma_km, hbr_km):
    A    = math.pi * hbr_km ** 2
    peak = 1.0 / (2 * math.pi * sigma_km ** 2)
    return min(1.0, A * peak * math.exp(-0.5 * (miss_km / sigma_km) ** 2))
