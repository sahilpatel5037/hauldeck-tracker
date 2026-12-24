"""HaulDeck core: job scoring, SQLite + JSON storage, Discord embed cards."""
import json
import os
import sqlite3
from datetime import datetime, timezone

from .paths import data_dir
BASE = data_dir()
DB_PATH = os.path.join(BASE, "hauldeck_jobs.db")
JSON_PATH = os.path.join(BASE, "hauldeck_jobs.json")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  driver TEXT, source TEXT DEFAULT 'telemetry',
  city_src TEXT, comp_src TEXT, city_dst TEXT, comp_dst TEXT,
  cargo TEXT, truck TEXT,
  distance_km REAL, income REAL, fuel_cost REAL DEFAULT 0,
  tolls REAL DEFAULT 0, fines REAL DEFAULT 0,
  damage_pct REAL DEFAULT 0, profit REAL, eur_per_km REAL,
  stars INTEGER, points INTEGER, status TEXT DEFAULT 'delivered',
  created_at TEXT, game TEXT, trailer TEXT, server TEXT,
  job_market TEXT, country_src TEXT, country_dst TEXT, map_dlcs TEXT,
  dlc_count INTEGER DEFAULT 0
)"""
EXTRA_COLS = {"game": "TEXT", "trailer": "TEXT", "server": "TEXT",
              "job_market": "TEXT", "country_src": "TEXT",
              "country_dst": "TEXT", "map_dlcs": "TEXT",
              "dlc_count": "INTEGER DEFAULT 0"}


def _ensure_schema(con):
    con.execute(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    for col, kind in EXTRA_COLS.items():
        if col not in have:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {kind}")


def score(distance_km, income, fuel_cost=0, tolls=0, fines=0, damage_pct=0):
    profit = income - fuel_cost - tolls - fines
    eur_km = profit / distance_km if distance_km else 0
    if damage_pct <= 0.5:
        stars = 5
    elif damage_pct <= 2:
        stars = 4
    elif damage_pct <= 5:
        stars = 3
    elif damage_pct <= 10:
        stars = 2
    else:
        stars = 1
    points = int(distance_km * 2 + max(profit, 0) / 10 + stars * 25)
    return {"profit": round(profit, 2), "eur_per_km": round(eur_km, 2),
            "stars": stars, "points": points}


def save_job(job, db_path=DB_PATH, json_path=JSON_PATH):
    job = dict(job)
    job.setdefault("created_at", datetime.now(timezone.utc).isoformat())
    job.update(score(job.get("distance_km") or 0, job.get("income") or 0,
                     job.get("fuel_cost") or 0, job.get("tolls") or 0,
                     job.get("fines") or 0, job.get("damage_pct") or 0))
    cols = ["driver", "source", "city_src", "comp_src", "city_dst", "comp_dst",
            "cargo", "truck", "distance_km", "income", "fuel_cost", "tolls",
            "fines", "damage_pct", "profit", "eur_per_km", "stars", "points",
            "status", "created_at", "game", "trailer", "server",
            "job_market", "country_src", "country_dst", "map_dlcs",
            "dlc_count"]
    con = sqlite3.connect(db_path)
    _ensure_schema(con)
    cur = con.execute(
        f"INSERT INTO jobs ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})",
        [job.get(c) for c in cols])
    job["id"] = cur.lastrowid
    con.commit(); con.close()
    jobs = []
    if os.path.exists(json_path):
        try:
            jobs = json.load(open(json_path, encoding="utf-8"))
        except Exception:
            jobs = []
    jobs.append(job)
    json.dump(jobs, open(json_path, "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    return job


def stats(db_path=DB_PATH):
    if not os.path.exists(db_path):
        return {"jobs": 0, "km": 0, "profit": 0, "points": 0}
    con = sqlite3.connect(db_path); _ensure_schema(con)
    row = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(distance_km),0),"
        " COALESCE(SUM(profit),0), COALESCE(SUM(points),0)"
        " FROM jobs WHERE status='delivered'").fetchone()
    con.close()
    return {"jobs": row[0], "km": round(row[1], 1),
            "profit": round(row[2], 2), "points": row[3]}


def last_job(db_path=DB_PATH):
    if not os.path.exists(db_path):
        return None
    con = sqlite3.connect(db_path); con.row_factory = sqlite3.Row
    _ensure_schema(con)
    row = con.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 1").fetchone()
    con.close()
    return dict(row) if row else None


def build_embed(job):
    """Discord webhook payload with one rich embed card."""
    stars = f"{job['stars']} / 5"
    route = f"{job.get('city_src','?')} → {job.get('city_dst','?')}"
    fields = [
        ("Route", route, False),
        ("Companies", f"{job.get('comp_src','-')} → {job.get('comp_dst','-')}", False),
        ("Cargo", str(job.get("cargo") or "-"), True),
        ("Truck", str(job.get("truck") or "-"), True),
        ("Distance", f"{job.get('distance_km',0):,.0f} km", True),
        ("Income", f"€{job.get('income',0):,.0f}", True),
        ("Profit", f"€{job['profit']:,.0f}", True),
        ("Profit per km", f"€{job['eur_per_km']:.2f}", True),
        ("Cargo damage", f"{job.get('damage_pct',0):.1f}%", True),
        ("Game", str(job.get("game") or "ETS2"), True),
        ("Server", str(job.get("server") or "Single player"), True),
        ("Trailer", str(job.get("trailer") or "-"), True),
        ("Map", str(job.get("map_dlcs") or "-"), True),
        ("Rating", stars, True),
        ("Haul Points", f"+{job['points']}", True),
    ]
    return {
        "username": "HaulDeck",
        "embeds": [{
            "title": "Delivery Complete",
            "description": f"**{job.get('driver','Driver')}** delivered "
                           f"**{job.get('cargo','cargo')}** — {route}",
            "color": 0xF59E0B,
            "fields": [{"name": n, "value": v, "inline": i}
                       for n, v, i in fields],
            "footer": {"text": "HaulDeck | Job Tracker"},
            "timestamp": job.get("created_at") or
                         datetime.now(timezone.utc).isoformat(),
        }],
    }


def post_webhook(url, payload, timeout=15):
    # stdlib only (no requests dependency to bundle/scan)
    import urllib.request
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "User-Agent": "HaulDeck-Tracker/1.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status

def set_autostart(enabled, command=None):
    """Windows HKCU Run key autostart. Returns (ok,msg)."""
    import sys
    if sys.platform!="win32": return False,"Auto-start is Windows-only"
    try:
        import winreg
        cmd=command or (f'"{sys.executable}"' if getattr(sys,"frozen",False) else f'"{sys.executable}" "{os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"main.py")}"')
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run",0,winreg.KEY_SET_VALUE) as k:
            if enabled: winreg.SetValueEx(k,"HaulDeckTracker",0,winreg.REG_SZ,cmd)
            else:
                try: winreg.DeleteValue(k,"HaulDeckTracker")
                except FileNotFoundError: pass
        return True,("Auto-start ON" if enabled else "Auto-start OFF")
    except Exception as e: return False,str(e)
