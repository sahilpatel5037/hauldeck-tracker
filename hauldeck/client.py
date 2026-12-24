"""HaulDeck website API client (tracker key auth, stdlib only)."""
import json, urllib.request, urllib.error
DEFAULT_API="https://hauldeck.pages.dev"
def job_payload(job):
    return {"from":job.get("city_src") or job.get("from") or "","to":job.get("city_dst") or job.get("to") or "",
      "cargo":job.get("cargo") or "","distance":round(float(job.get("distance_km") or job.get("distance") or 0),1),
      "income":round(float(job.get("income") or 0),2),"fuel":round(float(job.get("fuel_cost") or job.get("fuel") or 0),2),
      "damage":round(float(job.get("damage_pct") or job.get("damage") or 0),2),
      "truck":job.get("truck") or "","source":job.get("source") or "tracker",
      "simulator":job.get("source")=="simulator",
      "compSrc":job.get("comp_src") or "","compDst":job.get("comp_dst") or "",
      "cargoMassKg":round(float(job.get("cargo_mass_kg") or 0),1),
      "fuelCost":round(float(job.get("fuel_cost") or job.get("fuel") or 0),2),
      "fuelLitres":round(float(job.get("fuel_litres") or 0),1),
      "durationSec":round(float(job.get("duration_sec") or 0)),
      "startedAt":round(float(job.get("started_at") or 0)),
      "avgSpeed":round(float(job.get("avg_speed_kmh") or 0),1),
      "maxSpeed":round(float(job.get("max_speed_kmh") or 0),1),
      "server":job.get("server") or "",
      "tolls":round(float(job.get("tolls") or 0),2),"fines":round(float(job.get("fines") or 0),2),
      "game":job.get("game") or "ETS2","trailer":job.get("trailer") or "",
      "jobMarket":job.get("job_market") or "","cargoId":job.get("cargo_id") or "",
      "countrySrc":job.get("country_src") or "","countryDst":job.get("country_dst") or "",
      "mapDlcs":job.get("map_dlcs") or "","dlcCount":int(job.get("dlc_count") or 0)}
def upload_job(job, api_key, api_base=DEFAULT_API, opener=None, timeout=20):
    if not api_key or api_key.startswith("PASTE"): raise RuntimeError("Add your tracker API key (website Settings > Desktop tracker)")
    req=urllib.request.Request(api_base.rstrip("/")+"/api/tracker/jobs",data=json.dumps(job_payload(job)).encode(),
      headers={"Content-Type":"application/json","X-Tracker-Key":api_key,"User-Agent":"HaulDeck-Tracker/1.0"},method="POST")
    open_fn=opener or urllib.request.urlopen
    try:
        with open_fn(req,timeout=timeout) as r: return r.status,json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        body=e.read().decode(errors="replace")
        try: msg=json.loads(body).get("error",body)
        except Exception: msg=body
        raise RuntimeError(f"Upload failed HTTP {e.code}: {msg}") from e
def test_key(api_key,api_base=DEFAULT_API,opener=None,timeout=15):
    req=urllib.request.Request(api_base.rstrip("/")+"/api/tracker/ping",headers={"X-Tracker-Key":api_key,"User-Agent":"HaulDeck-Tracker/1.0"})
    open_fn=opener or urllib.request.urlopen
    try:
        with open_fn(req,timeout=timeout) as r: return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e: raise RuntimeError(f"Key test failed HTTP {e.code}") from e

def position_payload(snap, privacy="private", server="", simulator=False):
    route = ""
    if snap.get("city_src") or snap.get("city_dst"):
        route = f"{snap.get('city_src','')} → {snap.get('city_dst','')}".strip(" →")
    return {"x": float(snap.get("x") or 0), "z": float(snap.get("z") or 0),
      "heading": float(snap.get("heading") or 0),
      "speed": round(abs(float(snap.get("speed_kmh") or 0)), 1),
      "route": route, "cargo": snap.get("cargo") or "",
      "game": snap.get("game") or "", "truck": snap.get("truck_label") or "",
      "trailer": snap.get("trailer_label") or "",
      "server": server or snap.get("server") or "",
      "privacy": (str(privacy or "private").lower() if str(privacy or "private").lower() in ("public","vtc","private","off") else "private"), "simulator": bool(simulator)}
def upload_position(snap, api_key, api_base=DEFAULT_API, privacy="private",
                    server="", simulator=False, opener=None, timeout=10):
    if not api_key or api_key.startswith("PASTE"):
        raise RuntimeError("Add your tracker API key (website Settings > Desktop tracker)")
    req = urllib.request.Request(api_base.rstrip("/") + "/api/tracker/position",
      data=json.dumps(position_payload(snap, privacy, server, simulator)).encode(),
      headers={"Content-Type": "application/json", "X-Tracker-Key": api_key,
               "User-Agent": "HaulDeck-Tracker/1.0"}, method="POST")
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try: msg = json.loads(body).get("error", body)
        except Exception: msg = body
        raise RuntimeError(f"Position upload failed HTTP {e.code}: {msg}") from e
