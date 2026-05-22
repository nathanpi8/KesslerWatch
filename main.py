import sys
import os
import math
from pathlib import Path

# Load .env if present
_env = Path(__file__).parent / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        if "=" in _line and not _line.startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

# ── API key prompt (must be first) ───────────────────────────────────────────
import config
API_KEY = os.environ.get("N2YO_API_KEY", "")
if not API_KEY:
    API_KEY = input(
        "\nPaste your N2YO API key (free from https://www.n2yo.com/login/register/)\n> "
    ).strip()
if not API_KEY:
    print("ERROR: API key required. Exiting.")
    sys.exit(1)
config.N2YO_API_KEY = API_KEY

import asyncio
import json
import argparse
import logging
import threading
from datetime import datetime

logging.getLogger('websockets').setLevel(logging.ERROR)

import numpy as np
import websockets
from data.fetcher  import build_catalog
from data.database import Database
from engine.propagator  import propagate_all
from engine.conjunction import screen_conjunctions
from engine.collision   import generate_fragments, check_kessler
from visualiser.app     import start_http

_custom_id = 700000


def orbital_elements_to_eci(alt_km, inc_deg, raan_deg):
    r     = 6378.137 + alt_km
    inc   = math.radians(inc_deg)
    raan  = math.radians(raan_deg)
    v_mag = math.sqrt(398600.4418 / r)

    def Rz(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)

    def Rx(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)

    R = Rz(-raan) @ Rx(-inc)
    return R @ np.array([r, 0.0, 0.0]), R @ np.array([0.0, v_mag, 0.0])


def create_custom_satellite(data):
    global _custom_id
    alt_km    = float(data.get("alt_km",   550))
    inc_deg   = float(data.get("inc_deg",  0))
    raan_deg  = float(data.get("raan_deg", 0))
    mass_kg   = float(data.get("mass_kg",  100))
    is_debris = int(data.get("is_debris",  0))
    name      = str(data.get("name", f"CUSTOM-{_custom_id}"))

    pos, vel = orbital_elements_to_eci(alt_km, inc_deg, raan_deg)
    _custom_id += 1
    return {
        "norad_id":   _custom_id,
        "name":       name,
        "tle_line1":  "", "tle_line2": "",
        "alt_km":     alt_km,
        "is_debris":  is_debris,
        "is_fragment": 1,
        "mass_kg":    mass_kg,
        "radius_m":   1.0,
        "pos_x": float(pos[0]), "pos_y": float(pos[1]), "pos_z": float(pos[2]),
        "vel_x": float(vel[0]), "vel_y": float(vel[1]), "vel_z": float(vel[2]),
    }


async def simulate(ws, args, pending_adds, pending_deletes=None):
    db      = Database()
    epoch   = datetime.utcnow()
    sim_t   = 0
    step    = 0
    kessler = False
    sent_names = set()

    if db.cache_valid():
        objects = db.get_all_objects()
        print(f"Loaded {len(objects)} cached objects.")
    else:
        objects = build_catalog(args.objects)
        db.insert_objects(objects)

    first_tick = True
    while True:
        # Delete satellites requested from frontend
        if pending_deletes:
            for nid in pending_deletes:
                objects = [o for o in objects if o["norad_id"] != nid]
                db.conn.execute("DELETE FROM objects WHERE norad_id=?", (nid,))
                db.conn.commit()
                print(f"Deleted: {nid}")
            pending_deletes.clear()

        # Inject custom satellites from frontend
        while pending_adds:
            sat = create_custom_satellite(pending_adds.pop(0))
            db.insert_objects([sat])
            objects.append(sat)
            print(f"Added: {sat['name']} at {sat['alt_km']:.0f} km")

        positions = propagate_all(objects, sim_t, epoch)
        if first_tick:
            print(f"First tick: {len(positions)} objects propagated successfully.")
            first_tick = False
        db.update_positions(positions)

        # Sync RK4 objects back into the in-memory list so next tick starts from the new position
        for obj in objects:
            if obj.get("is_fragment") or not obj.get("tle_line1"):
                st = positions.get(obj["norad_id"])
                if st:
                    obj["pos_x"] = float(st["pos"][0])
                    obj["pos_y"] = float(st["pos"][1])
                    obj["pos_z"] = float(st["pos"][2])
                    obj["vel_x"] = float(st["vel"][0])
                    obj["vel_y"] = float(st["vel"][1])
                    obj["vel_z"] = float(st["vel"][2])

        conj_out = []
        coll_out = []

        if args.collision_sim:
            events = screen_conjunctions(positions, objects,
                                         threshold_km=config.CONJUNCTION_THRESHOLD_KM)
            for ev in events:
                db.log_conjunction(sim_t, ev.obj1_id, ev.obj2_id, ev.miss_km, ev.pc)
                conj_out.append([ev.obj1_id, ev.obj2_id, round(ev.pc, 8)])

                if ev.pc > config.COLLISION_PC and len(objects) < config.MAX_FRAGMENTS:
                    s1 = positions.get(ev.obj1_id)
                    s2 = positions.get(ev.obj2_id)
                    m1 = next((o for o in objects if o["norad_id"] == ev.obj1_id), None)
                    m2 = next((o for o in objects if o["norad_id"] == ev.obj2_id), None)
                    if s1 and s2 and m1 and m2:
                        cpos = ((s1["pos"] + s2["pos"]) / 2).tolist()
                        frags = generate_fragments(s1, s2, m1, m2)
                        db.insert_objects(frags)
                        objects.extend(frags)
                        objects = [o for o in objects
                                   if o["norad_id"] not in (ev.obj1_id, ev.obj2_id)]
                        coll_out.append([ev.obj1_id, ev.obj2_id, len(frags),
                                         round(cpos[0], 2), round(cpos[1], 2), round(cpos[2], 2)])
                        db.log_collision(sim_t, ev.obj1_id, ev.obj2_id, len(frags), kessler)

            if args.kessler and not kessler:
                kessler = check_kessler(db)
                if kessler:
                    print(f"\n⚠  KESSLER CASCADE TRIGGERED at t={sim_t}s\n")

        # Only send names for objects the frontend hasn't seen yet
        name_lookup = {o["norad_id"]: o["name"] for o in objects}
        new_names = {}
        for nid in positions:
            if nid not in sent_names:
                new_names[str(nid)] = name_lookup.get(nid, f"SAT-{nid}")
                sent_names.add(nid)

        obj_list = []
        for nid, st in positions.items():
            p = st["pos"]
            v = st["vel"]
            m = next((o for o in objects if o["norad_id"] == nid), {})
            t = 2 if m.get("is_fragment") else (1 if m.get("is_debris") else 0)
            obj_list.append([nid,
                              round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 2),
                              round(float(v[0]), 4), round(float(v[1]), 4), round(float(v[2]), 4),
                              t])

        payload = {
            "t":            sim_t,
            "objects":      obj_list,
            "names":        new_names,
            "conjunctions": conj_out[:20],
            "collisions":   coll_out,
            "kessler":      kessler,
            "stats": {
                "total":     len(objects),
                "debris":    sum(1 for o in objects if o.get("is_debris")),
                "fragments": sum(1 for o in objects if o.get("is_fragment")),
            }
        }
        try:
            await ws.send(json.dumps(payload))
        except websockets.exceptions.ConnectionClosed:
            break

        db.log_state(step, sim_t,
                     payload["stats"]["total"],
                     payload["stats"]["debris"], kessler)
        sim_t += args.timestep
        step  += 1
        await asyncio.sleep(0.05)


async def handler(ws):
    args = parse_args()
    pending_adds = []

    async def recv_loop():
        try:
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "add_satellite":
                    pending_adds.append(msg["data"])
                elif msg.get("type") == "delete_satellite":
                    pending_deletes.append(int(msg["id"]))
        except Exception:
            pass

    pending_deletes = []
    recv_task = asyncio.create_task(recv_loop())
    try:
        await simulate(ws, args, pending_adds, pending_deletes)
    finally:
        recv_task.cancel()


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--objects",       type=int,  default=200)
    p.add_argument("--timestep",      type=int,  default=60)
    p.add_argument("--collision-sim", action="store_true", default=True)
    p.add_argument("--kessler",       action="store_true", default=True)
    return p.parse_args()


async def main():
    threading.Thread(target=start_http, daemon=True).start()
    print(f"\nSimulator running  →  open http://localhost:{config.HTTP_PORT}\n")
    async with websockets.serve(handler, "localhost", config.WEBSOCKET_PORT):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
