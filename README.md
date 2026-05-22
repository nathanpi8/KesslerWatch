# KesslerWatch — Satellite Collision Simulator

A real-time 3D simulator for satellite conjunctions, collisions, and Kessler Syndrome cascades. Pulls live orbital data from the N2YO API, propagates every object using SGP4 or RK4+J2, screens for close approaches, and streams everything to a Three.js globe in your browser over WebSocket.

---

## Architecture

![System Architecture](architecture.png)

---

## What It Does

| Feature | Detail |
|---|---|
| **Live Satellite Data** | Fetches up to 200+ real satellites and debris objects from the N2YO REST API at startup, including TLE data for each |
| **Orbital Propagation** | SGP4 for objects with TLEs (accurate to minutes), RK4+J2 numerical integration for custom/fragment objects with no TLE |
| **Conjunction Screening** | Altitude-shell bucketing + pairwise distance checks every tick; computes probability of collision (Pc) for close approaches |
| **Collision & Fragmentation** | When Pc exceeds threshold, objects collide and spawn a cloud of fragments (NASA breakup model approximation) with randomised ΔV |
| **Kessler Cascade Detection** | Checks debris density vs. self-sustaining collision rate each tick; triggers a red alert when the threshold is crossed |
| **3D Visualiser** | Three.js globe with real Earth textures, click-to-select satellites, orbital path overlay, persistent collision site markers, particle burst effects |
| **Custom Satellites** | Add your own satellite via a form (name, altitude, inclination, RAAN, mass) — injected into the live simulation immediately |
| **Delete Satellites** | Click any satellite and delete it from the simulation |
| **SQLite Persistence** | All objects, conjunctions, collisions, and sim state logged to `sim.db` with a 2-hour cache so the API isn't hammered on restart |

---

## How It Works (Pipeline)

```
N2YO API  ──►  Data Fetcher  ──►  SQLite DB  ──►  Orbital Engine (SGP4 / RK4)
                                                          │
                                               Conjunction Screener (Pc)
                                                          │
                                               Collision Engine + Fragmentation
                                                          │
                                               Kessler Threshold Check ◄── RECURSION
                                                          │
                                    ┌──────────┬──────────┴──────────┬──────────┐
                                 3D Globe   Conj Log           Density Stats  Cascade Alert
```

Fragments are fed back into the **data collection layer** (SQLite + objects list), not directly into the collision engine — this is the correct Kessler recursion that allows cascades to self-amplify over simulation time.

---

## Stack

| Layer | Technology |
|---|---|
| Orbital propagation | `sgp4` (SGP4/SDP4), custom RK4+J2 |
| Backend / sim loop | Python 3.x, `asyncio`, `websockets` |
| HTTP server | Flask |
| Database | SQLite (via `sqlite3`) |
| Maths | NumPy, SciPy |
| 3D Frontend | Three.js r128 |
| Satellite data | N2YO REST API |

---

## Setup

```bash
cd satellite_sim
pip install -r requirements.txt
```

**Requirements:**
```
sgp4>=2.22
numpy>=1.24
scipy>=1.10
requests>=2.28
websockets>=11.0
flask>=3.0
```

---

## Running

```bash
# Paste your API key when prompted
python main.py

# Or set it via environment variable / .env file
N2YO_API_KEY=your_key python main.py
```

Get a free API key at **https://www.n2yo.com/login/register/**

Then open **http://localhost:8080** in your browser.

---

## CLI Options

```
--objects 200      Number of satellites to fetch (default: 200)
--timestep 60      Sim seconds per tick (default: 60s)
--collision-sim    Enable collision detection (default: on)
--kessler          Enable Kessler cascade check (default: on)
```

---

## Controls

| Action | How |
|---|---|
| Rotate globe | Click + drag |
| Zoom | Scroll wheel |
| Select satellite | Click on a dot |
| Show orbit path | Select a satellite → Show Orbit |
| Show all orbits | Toggle in sidebar |
| Add satellite | ＋ Add Satellite button |
| Delete satellite | Select → 🗑 Delete |
| Pause simulation | ⏸ Pause button |
| Speed up time | 1× Speed cycles through 1×, 5×, 10×, 50× |

---

## Satellite Types

| Colour | Type |
|---|---|
| **Cyan** | Active satellite |
| **Orange** | Debris |
| **Red** | Collision fragment |
| **Pink** | Collision site (persistent marker) |
| **Teal** | Selected satellite / orbit path |

---

## File Structure

```
satellite_sim/
├── main.py                  Entry point — WebSocket sim loop, API key prompt
├── config.py                All tunable constants (ports, thresholds, limits)
├── requirements.txt
├── .env                     API key (git-ignored)
├── data/
│   ├── fetcher.py           N2YO API calls + catalog builder
│   └── database.py          SQLite schema + all read/write helpers
├── engine/
│   ├── propagator.py        SGP4 + RK4+J2 numerical integrator
│   ├── conjunction.py       Altitude-shell screening + Pc computation
│   └── collision.py         Fragment cloud generation + Kessler rate check
└── visualiser/
    ├── app.py               Flask HTTP server
    └── static/
        └── index.html       Three.js 3D frontend + WebSocket client
```

---

## Key Config Values (`config.py`)

```python
CONJUNCTION_THRESHOLD_KM = 5.0    # Miss distance that triggers screening
COLLISION_PC             = 0.25   # Pc above which a collision is triggered
MAX_FRAGMENTS            = 2000   # Cap on total debris objects
WEBSOCKET_PORT           = 8765
HTTP_PORT                = 8080
CACHE_TTL_HOURS          = 2      # How long before re-fetching from N2YO
```
