import sqlite3
from datetime import datetime, timedelta
import config


class Database:
    def __init__(self, path=None):
        self.path = path or config.DB_PATH
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS objects (
            norad_id     INTEGER PRIMARY KEY,
            name         TEXT,
            tle_line1    TEXT DEFAULT '',
            tle_line2    TEXT DEFAULT '',
            alt_km       REAL DEFAULT 400,
            is_debris    INTEGER DEFAULT 0,
            is_fragment  INTEGER DEFAULT 0,
            mass_kg      REAL DEFAULT 100.0,
            radius_m     REAL DEFAULT 1.0,
            pos_x        REAL DEFAULT 0,
            pos_y        REAL DEFAULT 0,
            pos_z        REAL DEFAULT 0,
            vel_x        REAL DEFAULT 0,
            vel_y        REAL DEFAULT 0,
            vel_z        REAL DEFAULT 0,
            fetched_at   TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS conjunctions (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            sim_time_s   REAL,
            obj1_id      INTEGER,
            obj2_id      INTEGER,
            miss_dist_km REAL,
            pc           REAL
        );

        CREATE TABLE IF NOT EXISTS collision_events (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            sim_time_s        REAL,
            obj1_id           INTEGER,
            obj2_id           INTEGER,
            fragments_created INTEGER,
            cascade_triggered INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS sim_state (
            timestep      INTEGER PRIMARY KEY,
            sim_time_s    REAL,
            total_objects INTEGER,
            total_debris  INTEGER,
            kessler_flag  INTEGER DEFAULT 0
        );
        """)
        self.conn.commit()

    def cache_valid(self):
        row = self.conn.execute(
            "SELECT fetched_at FROM objects LIMIT 1").fetchone()
        if not row:
            return False
        fetched = datetime.fromisoformat(row["fetched_at"])
        return datetime.utcnow() - fetched < timedelta(hours=config.CACHE_TTL_HOURS)

    def get_all_objects(self):
        return [dict(r) for r in
                self.conn.execute("SELECT * FROM objects WHERE is_fragment=0").fetchall()]

    def get_active_objects(self):
        return [dict(r) for r in
                self.conn.execute("SELECT * FROM objects").fetchall()]

    def insert_objects(self, objects):
        self.conn.executemany("""
            INSERT OR REPLACE INTO objects
            (norad_id,name,tle_line1,tle_line2,alt_km,is_debris,is_fragment,
             mass_kg,radius_m,pos_x,pos_y,pos_z,vel_x,vel_y,vel_z)
            VALUES
            (:norad_id,:name,:tle_line1,:tle_line2,:alt_km,:is_debris,:is_fragment,
             :mass_kg,:radius_m,:pos_x,:pos_y,:pos_z,:vel_x,:vel_y,:vel_z)
        """, objects)
        self.conn.commit()

    def update_positions(self, positions):
        self.conn.executemany(
            "UPDATE objects SET pos_x=?,pos_y=?,pos_z=?,vel_x=?,vel_y=?,vel_z=? WHERE norad_id=?",
            [(p["pos"][0], p["pos"][1], p["pos"][2],
              p["vel"][0], p["vel"][1], p["vel"][2], nid)
             for nid, p in positions.items()])
        self.conn.commit()

    def log_conjunction(self, t, id1, id2, miss, pc):
        self.conn.execute(
            "INSERT INTO conjunctions(sim_time_s,obj1_id,obj2_id,miss_dist_km,pc) VALUES(?,?,?,?,?)",
            (t, id1, id2, miss, pc))
        self.conn.commit()

    def log_collision(self, t, id1, id2, n_frags, cascade):
        self.conn.execute(
            "INSERT INTO collision_events(sim_time_s,obj1_id,obj2_id,fragments_created,cascade_triggered) VALUES(?,?,?,?,?)",
            (t, id1, id2, n_frags, int(cascade)))
        self.conn.commit()

    def log_state(self, step, t, total, debris, kessler):
        self.conn.execute(
            "INSERT OR REPLACE INTO sim_state VALUES(?,?,?,?,?)",
            (step, t, total, debris, int(kessler)))
        self.conn.commit()

    def count_objects_in_shell(self, min_alt, max_alt):
        r = self.conn.execute(
            "SELECT COUNT(*) FROM objects WHERE alt_km>=? AND alt_km<=?",
            (min_alt, max_alt)).fetchone()
        return r[0]
