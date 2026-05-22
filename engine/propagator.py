from sgp4.api import Satrec, jday
import numpy as np
from datetime import datetime, timedelta

MU      = 398600.4418
J2      = 1.08263e-3
R_EARTH = 6378.137


def propagate_all(objects, sim_time_s, epoch_dt):
    target = epoch_dt + timedelta(seconds=sim_time_s)
    jd, fr = jday(target.year, target.month, target.day,
                  target.hour, target.minute, target.second)
    results = {}
    for obj in objects:
        try:
            if obj.get("is_fragment") or not obj.get("tle_line1"):
                pos = np.array([obj["pos_x"], obj["pos_y"], obj["pos_z"]])
                vel = np.array([obj["vel_x"], obj["vel_y"], obj["vel_z"]])
                pos, vel = rk4_step(pos, vel, dt=60.0)
            else:
                sat = Satrec.twoline2rv(obj["tle_line1"], obj["tle_line2"])
                e, r, v = sat.sgp4(jd, fr)
                if e != 0:
                    continue
                pos = np.array(r)
                vel = np.array(v)
            alt = float(np.linalg.norm(pos) - R_EARTH)
            if alt < 80:
                continue
            results[obj["norad_id"]] = {"pos": pos, "vel": vel, "alt_km": alt}
        except Exception:
            continue
    return results


def rk4_step(pos, vel, dt=60.0):
    def accel(p):
        r    = np.linalg.norm(p)
        r3   = r ** 3
        r5   = r ** 5
        a    = -MU / r3 * p
        z2r2 = (p[2] / r) ** 2
        f    = (3 / 2) * J2 * MU * R_EARTH ** 2 / r5
        a_j2 = f * np.array([p[0] * (5 * z2r2 - 1),
                              p[1] * (5 * z2r2 - 1),
                              p[2] * (5 * z2r2 - 3)])
        return a + a_j2

    k1v = accel(pos);               k1p = vel
    k2v = accel(pos + .5*dt*k1p);   k2p = vel + .5*dt*k1v
    k3v = accel(pos + .5*dt*k2p);   k3p = vel + .5*dt*k2v
    k4v = accel(pos + dt*k3p);      k4p = vel + dt*k3v
    return (pos + dt / 6 * (k1p + 2*k2p + 2*k3p + k4p),
            vel + dt / 6 * (k1v + 2*k2v + 2*k3v + k4v))
