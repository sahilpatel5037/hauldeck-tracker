"""Headless tests - run: python tests/test_tracker.py
Verifies simulator job -> SQLite + JSON, embed payload structure,
mock webhook POST, and telemetry struct parsing from a synthetic buffer."""
import json
import os
import sqlite3
import struct
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hauldeck import core, simulator, telemetry

tmp = tempfile.mkdtemp()
db = os.path.join(tmp, "t.db"); js = os.path.join(tmp, "t.json")

# 1) Simulator job -> DB + JSON
job = simulator.fake_job()
job["driver"] = "Test Driver"
saved = core.save_job(job, db_path=db, json_path=js)
assert saved["id"] == 1 and saved["source"] == "simulator"
assert saved["profit"] == round(saved["income"] - saved["fuel_cost"]
                                - saved["tolls"] - saved["fines"], 2)
con = sqlite3.connect(db)
row = con.execute("SELECT driver, city_src, profit, stars, points"
                  " FROM jobs").fetchone(); con.close()
assert row[0] == "Test Driver" and row[3] in range(1, 6) and row[4] > 0
assert json.load(open(js))[0]["id"] == 1
print("PASS 1 simulator -> SQLite + JSON:", row)

# 2) Embed payload structure
payload = core.build_embed(saved)
emb = payload["embeds"][0]
assert payload["username"] == "HaulDeck"
assert emb["color"] == 0xF59E0B and emb["footer"]["text"].startswith("HaulDeck")
names = [f["name"] for f in emb["fields"]]
for need in ("Route", "Cargo", "Truck", "Distance", "Income", "Profit",
             "Profit per km", "damage", "Rating", "Haul Points"):
    assert any(need in n for n in names), need
print("PASS 2 embed fields:", names)

# 3) Mock webhook POST
received = {}
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        received["body"] = json.loads(
            self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204); self.end_headers()
    def log_message(self, *a):
        pass
srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.handle_request, daemon=True).start()
code = core.post_webhook(f"http://127.0.0.1:{srv.server_port}/hook", payload)
assert code == 204 and received["body"]["embeds"][0]["title"] == "Delivery Complete"
print("PASS 3 mock webhook POST -> HTTP 204, embed received")

# 4) Telemetry parser on synthetic Rev-12 buffer
buf = bytearray(32 * 1024)
buf[0] = 1                      # sdkActive
buf[4300] = 1                   # onJob
buf[1564] = 1                   # isCargoLoaded
struct.pack_into("<I", buf, 100, 572)          # plannedDistanceKm
struct.pack_into("<Q", buf, 4000, 2850)        # jobIncome
struct.pack_into("<q", buf, 4208, 2900)        # deliveredRevenue
struct.pack_into("<f", buf, 1460, 565.5)       # deliveredDistanceKm
struct.pack_into("<f", buf, 948, 22.2)         # speed m/s
struct.pack_into("<f", buf, 1000, 412.5)       # fuel litres
struct.pack_into("<f", buf, 704, 600)          # fuel capacity
struct.pack_into("<f", buf, 1056, 125430)      # odometer km
struct.pack_into("<f", buf, 1060, 250000)      # route distance m
struct.pack_into("<f", buf, 1468, 0.012)       # cargo damage
for off, text in [(2364, "Scania"), (2492, "S"), (2620, "Machinery"),
                  (2748, "Warsaw"), (2876, "Agrominta"),
                  (3004, "Berlin"), (3132, "Tradeaux")]:
    buf[off:off + len(text)] = text.encode()
snap = telemetry.parse(bytes(buf))
assert snap["sdk_active"] and snap["on_job"] and snap["cargo"] == "Machinery"
assert snap["city_src"] == "Berlin" and snap["city_dst"] == "Warsaw"
assert snap["planned_distance_km"] == 572 and snap["job_income"] == 2850
assert abs(snap["speed_kmh"] - 79.92) < 0.1
assert snap["fuel_litres"] == 412.5 and snap["fuel_capacity_litres"] == 600
assert snap["odometer_km"] == 125430 and snap["route_distance_km"] == 250
assert abs(snap["cargo_damage"] - 0.012) < 0.0001
print("PASS 4 telemetry parser:", snap["city_src"], "→", snap["city_dst"],
      snap["cargo"], snap["truck_brand"], snap["truck_name"])

# 5) Stats
s = core.stats(db_path=db)
assert s["jobs"] == 1 and s["points"] == saved["points"]
print("PASS 5 stats:", s)
print("\nALL TESTS PASSED")

# 6) Website upload client (mock server, tracker key header)
from hauldeck.client import upload_job, job_payload
received2={}
class H2(BaseHTTPRequestHandler):
    def do_POST(self):
        received2["key"]=self.headers.get("X-Tracker-Key")
        received2["body"]=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        out=json.dumps({"ok":True,"job":{"id":"abc123"}}).encode()
        self.send_response(201); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self,*a): pass
srv2=HTTPServer(("127.0.0.1",0),H2)
threading.Thread(target=srv2.handle_request,daemon=True).start()
code,out=upload_job(saved,"hdtrk_testkey",f"http://127.0.0.1:{srv2.server_port}")
assert code==201 and out["job"]["id"]=="abc123"
assert received2["key"]=="hdtrk_testkey"
assert received2["body"]["from"]==saved["city_src"] and received2["body"]["cargo"]==saved["cargo"]
assert job_payload(saved)["distance"]==saved["distance_km"]
print("PASS 6 website upload mock -> HTTP 201, key header + payload ok")

# 7) Discord Rich Presence (mock pypresence, no Discord needed)
import types
from hauldeck import rpc as rpc_mod

class FakePresence:
    instances = []
    def __init__(self, client_id):
        self.client_id = client_id; self.updates = []; self.connected = False
        self.cleared = False; self.closed = False
        FakePresence.instances.append(self)
    def connect(self): self.connected = True
    def update(self, **kw): self.updates.append(kw)
    def clear(self): self.cleared = True
    def close(self): self.closed = True

fake_pypresence = types.SimpleNamespace(Presence=FakePresence)
sys.modules["pypresence"] = fake_pypresence

# default client ID = HaulDeck app; config override respected
r = rpc_mod.Rpc()
assert r.client_id == "1585518937632673887" == rpc_mod.DEFAULT_CLIENT_ID
assert rpc_mod.Rpc("").client_id == rpc_mod.DEFAULT_CLIENT_ID
assert rpc_mod.Rpc("123456789").client_id == "123456789"
assert r.connect() is True
fp = FakePresence.instances[-1]
assert fp.connected and fp.client_id == "1585518937632673887"

snap = simulator.fake_snapshot(0.25)  # Prague -> Vienna, Electronics, 82 km/h
# Private by default: no route/cargo/buttons until the user opts in.
assert r.privacy == "private" and r.show_website is False
assert r.update_job(snap, force=True) is True
priv = fp.updates[-1]
assert priv["details"] == "Driving in ETS2" and "Electronics" not in priv["state"]
assert "buttons" not in priv
r.close()
r = rpc_mod.Rpc(privacy="public", show_website=True, show_discord=True)
assert r.connect() is True
fp = FakePresence.instances[-1]
assert r.update_job(snap, force=True) is True
p = fp.updates[-1]
assert p["details"] == "Driving in ETS2 • Prague → Vienna", p
# No stats/provider supplied: truck odometer is the mileage preview.
assert p["state"] == ("Electronics • 82 km/h • 250 km left • "
                      "Mileage 125,430 km"), p
assert p["start"] == r.start and isinstance(p["start"], int)  # elapsed timer
assert p["large_image"] == "hauldeck_logo" and p["small_image"] == "hauldeck_driving"
assert p["buttons"] == [
    {"label": "HaulDeck Website", "url": "https://hauldeck.pages.dev"},
    {"label": "Join Discord", "url": "https://discord.gg/aH4nV8mwhK"}]

# simulator presence is labelled; idle/free-roam payloads
assert r.update_job(snap, simulator=True, force=True)
assert fp.updates[-1]["state"].startswith("Simulator • Electronics")
assert r.update_idle(snap, force=True)
assert fp.updates[-1]["details"] == "Driving in ETS2"
assert "Free roam" in fp.updates[-1]["state"]
assert r.update_idle(None, force=True)
assert fp.updates[-1]["state"] == "Waiting for ETS2 / ATS…"

# mileage: completed tracker stats/config mileage + current job distance.
# Snapshot planned 333 km, 249.75 km left => 83.25 km driven so far.
assert abs(rpc_mod.current_job_distance_km(snap) - 83.25) < 0.001
assert abs(rpc_mod.mileage_total_km(snap, 1000) - 1083.25) < 0.001
r_mileage = rpc_mod.Rpc(presence_factory=FakePresence, privacy="public",
                        mileage_provider=lambda: {"km": 1000})
assert r_mileage.connect() is True
fp_mileage = FakePresence.instances[-1]
assert r_mileage.update_job(snap, force=True)
assert fp_mileage.updates[-1]["state"] == (
    "Electronics • 82 km/h • 250 km left • Mileage 1,083 km")
# Explicit completed mileage overrides the provider.
assert r_mileage.update_job(snap, force=True, mileage_total_km=2000)
assert fp_mileage.updates[-1]["state"].endswith("Mileage 2,083 km")
# Idle/free-roam shows completed mileage without adding current job again.
assert r_mileage.update_idle(snap, force=True)
assert fp_mileage.updates[-1]["state"] == (
    "Free roam • 82 km/h • Mileage 1,000 km")
assert r_mileage.update_idle(None, force=True)
assert fp_mileage.updates[-1]["state"] == (
    "Waiting for ETS2 / ATS… • Mileage 1,000 km")
r_mileage.close()
# No stats/config/odometer available: omit mileage instead of faking it.
snap_no_mileage = dict(snap); snap_no_mileage.pop("odometer_km")
assert rpc_mod.job_payload(snap_no_mileage, r.start, privacy="public")["state"] == (
    "Electronics • 82 km/h • 250 km left")

# throttling: rapid non-forced updates are coalesced
n = len(fp.updates)
r.update_job(snap); r.update_job(snap)
assert len(fp.updates) == n
r.close(); assert fp.cleared and fp.closed and r.presence is None

# graceful when Discord is closed (connect raises) and mid-session failure
class DeadPresence:
    def __init__(self, cid): pass
    def connect(self): raise RuntimeError("Discord not found")
r2 = rpc_mod.Rpc(presence_factory=DeadPresence)
assert r2.connect() is False and r2.presence is None and r2.last_error
assert r2.update_job(snap) is False and r2.update_idle() is False
r2.close()  # must not raise

class FlakyPresence(FakePresence):
    def update(self, **kw): raise RuntimeError("IPC pipe closed")
r3 = rpc_mod.Rpc(presence_factory=FlakyPresence)
assert r3.connect() is True
assert r3.update_job(snap, force=True) is False and r3.presence is None
print("PASS 7 Discord RPC mock pypresence: default app id, job/idle/simulator "
      "payloads, mileage stats+current/odometer, buttons, images, timer, "
      "throttle, graceful Discord-closed")

# 8) Tracker mileage provider: config starting mileage + local stats
import main as tracker_main
original_stats = tracker_main.core.stats
try:
    tracker_main.core.stats = lambda: {"jobs": 2, "km": 250.5,
                                       "profit": 0, "points": 0}
    tracker = tracker_main.Tracker({"starting_mileage_km": 1000},
                                   log=lambda *a: None)
    assert tracker._completed_mileage_km() == 1250.5
    # Cached until delivery refresh invalidates it.
    tracker_main.core.stats = lambda: {"jobs": 3, "km": 300,
                                       "profit": 0, "points": 0}
    assert tracker._completed_mileage_km() == 1250.5
    tracker._refresh_mileage()
    assert tracker._completed_mileage_km() == 1300
finally:
    tracker_main.core.stats = original_stats
print("PASS 8 tracker mileage provider: starting config + stats, cache refresh")

# 9) Advanced RPC: privacy, templates, rotation, party, icons, buttons
snap_adv = dict(snap)
snap_adv.update({"truck": "Scania S", "fuel_litres": 420,
                 "fuel_capacity_litres": 600, "cargo_damage": 0.012,
                 "route_time_s": 3 * 3600 + 25 * 60, "job_income": 2850})
# Public rotation phase 0 / 1
p0 = rpc_mod.job_payload(snap_adv, r.start, mileage_total_km=1000, phase=0, privacy="public")
assert p0["details"] == "Driving in ETS2 • Prague → Vienna"
assert p0["state"] == "Electronics • 82 km/h • 250 km left • Mileage 1,083 km"
assert p0["small_image"] == "hauldeck_driving"
p1 = rpc_mod.job_payload(snap_adv, r.start, mileage_total_km=1000, phase=1, privacy="public")
assert p1["state"] == "Scania S • Fuel 70% • Damage 1.2% • ETA 3h 25m • €2,850", p1
# VTC label
pv = rpc_mod.job_payload(snap_adv, r.start, privacy="vtc")
assert pv["details"].endswith("• VTC only") and "Prague" in pv["details"]
# Private hides route/cargo/truck/income in both phases and templates
for phase in (0, 1):
    pp = rpc_mod.job_payload(snap_adv, r.start, privacy="private", phase=phase)
    blob = pp["details"] + pp["state"]
    for secret in ("Prague", "Vienna", "Electronics", "Scania", "2,850"):
        assert secret not in blob, (phase, pp)
pt = rpc_mod.job_payload(
    snap_adv, r.start, privacy="private",
    details_template="{from} → {to} • {cargo}",
    state_template="{truck} • {speed} • {km_left} • {mileage}",
    mileage_total_km=1000)
assert "Prague" not in pt["details"] + pt["state"]
assert "Electronics" not in pt["details"] + pt["state"]
assert "82 km/h" in pt["state"] and "1,083 km" in pt["state"]
# Off
assert rpc_mod.job_payload(snap_adv, r.start, privacy="off") == {}
r_off = rpc_mod.Rpc(presence_factory=FakePresence, privacy="off")
assert r_off.connect() is False and r_off.update_job(snap_adv) is False
# Custom templates all placeholders
pc = rpc_mod.job_payload(
    snap_adv, r.start, mileage_total_km=1000, privacy="public",
    details_template="{from} to {to} in {truck}",
    state_template="{cargo} at {speed}, {km_left} left, total {mileage}")
assert pc["details"] == "Prague to Vienna in Scania S", pc
assert pc["state"] == "Electronics at 82 km/h, 250 km left, total 1,083 km", pc
# Buttons toggle + party hash/size + fallback icon
pb = rpc_mod.job_payload(snap_adv, r.start, show_website=False,
                         show_discord=True, party_current=3, party_max=8,
                         party_id="convoy-secret-name", status_icons=False)
assert pb["buttons"] == [{"label": "Join Discord",
                          "url": "https://discord.gg/aH4nV8mwhK"}]
assert pb["party_size"] == [3, 8] and len(pb["party_id"]) == 32
assert "convoy-secret-name" not in pb["party_id"]
assert pb["small_image"] == "hauldeck_icon"
assert "buttons" not in rpc_mod.job_payload(
    snap_adv, r.start, show_website=False, show_discord=False)
assert "party_size" not in rpc_mod.job_payload(
    snap_adv, r.start, party_current=9, party_max=8)
# Status icons idle/waiting
assert rpc_mod.idle_payload(dict(snap_adv, paused=True),
                            r.start)["small_image"] == "hauldeck_idle"
assert rpc_mod.idle_payload(None, r.start)["small_image"] == "hauldeck_waiting"
# Rpc clock rotation: phase flips after 15s, throttle still coalesces <4s
clock = [1000.0]
r_rot = rpc_mod.Rpc(presence_factory=FakePresence, clock=lambda: clock[0],
                    config={"rpc_privacy": "public", "party_current": 2,
                            "party_max": 6, "party_id": "convoy-1"})
assert r_rot.connect() is True
fp_rot = FakePresence.instances[-1]
assert r_rot.update_job(snap_adv, force=True)
assert "Mileage" in fp_rot.updates[-1]["state"]
clock[0] += 15
assert r_rot.update_job(snap_adv)  # 15s later: rotation sends phase 1
assert "Fuel 70%" in fp_rot.updates[-1]["state"]
assert fp_rot.updates[-1]["party_size"] == [2, 6]
n_rot = len(fp_rot.updates)
clock[0] += 1
r_rot.update_job(snap_adv)
assert len(fp_rot.updates) == n_rot  # throttled
print("PASS 9 advanced RPC: privacy public/vtc/private/off, templates, "
      "15s rotation truck/fuel/damage/ETA/income, party hash, "
      "status icons + fallback, button toggles")

# 10) Live-map position: telemetry coords, payload, mock upload, simulator
struct.pack_into("<d", buf, 2200, 12345.5)   # coordinateX
struct.pack_into("<d", buf, 2208, 42.0)      # coordinateY
struct.pack_into("<d", buf, 2216, -6789.25)  # coordinateZ
struct.pack_into("<d", buf, 2224, 0.25)      # rotationX (heading turns)
snap_pos = telemetry.parse(bytes(buf))
assert snap_pos["x"] == 12345.5 and snap_pos["z"] == -6789.25
assert abs(snap_pos["heading"] - 90.0) < 0.001
from hauldeck.client import position_payload, upload_position
assert position_payload(snap_pos)["privacy"] == "private"  # default
assert position_payload(snap_pos, privacy="bogus")["privacy"] == "private"
snap_pos["on_job"] = True
pp = position_payload(snap_pos, privacy="vtc", server="Europe 1")
assert pp["x"] == 12345.5 and pp["z"] == -6789.25 and pp["heading"] == 90.0
assert pp["route"] == "Berlin → Warsaw" and pp["cargo"] == "Machinery"
assert pp["onJob"] is True and pp["from"] == "Berlin" and pp["to"] == "Warsaw"
assert pp["server"] == "Europe 1" and pp["privacy"] == "vtc"
assert pp["simulator"] is False
sim_snap = simulator.fake_snapshot(0.5)
assert sim_snap["x"] and sim_snap["z"] and sim_snap["heading"] == 90.0
received_pos = {}
class HP(BaseHTTPRequestHandler):
    def do_POST(self):
        received_pos["path"] = self.path
        received_pos["key"] = self.headers.get("X-Tracker-Key")
        received_pos["body"] = json.loads(
            self.rfile.read(int(self.headers["Content-Length"])))
        body = b'{"ok":true,"visible":true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def log_message(self, *a):
        pass
srv2 = HTTPServer(("127.0.0.1", 0), HP)
threading.Thread(target=srv2.handle_request, daemon=True).start()
code, out = upload_position(sim_snap, "hdtrk_testkey",
                            f"http://127.0.0.1:{srv2.server_port}",
                            privacy="public", simulator=True)
assert code == 200 and out["visible"] is True
assert received_pos["path"] == "/api/tracker/position"
assert received_pos["key"] == "hdtrk_testkey"
assert received_pos["body"]["simulator"] is True
assert received_pos["body"]["privacy"] == "public"
print("PASS 10 live-map position: telemetry x/z/heading, payload, "
      "mock upload, simulator position")


# 11) Live status private by default + one-time migration of old configs
import tempfile, os as _os
assert tracker_main.DEFAULTS["discord_rpc"] is False
assert tracker_main.DEFAULTS["rpc_privacy"] == "private"
assert tracker_main.DEFAULTS["live_map_privacy"] == "private"
_old_path = tracker_main.CONFIG_PATH
try:
    with tempfile.TemporaryDirectory() as _td:
        tracker_main.CONFIG_PATH = _os.path.join(_td, "config.json")
        json.dump({"discord_rpc": True, "rpc_privacy": "public",
                   "live_map_privacy": "public", "driver_name": "Keep"},
                  open(tracker_main.CONFIG_PATH, "w"))
        _cfg = tracker_main.load_config()
        assert _cfg["discord_rpc"] is False
        assert _cfg["rpc_privacy"] == "private"
        assert _cfg["live_map_privacy"] == "private"
        assert _cfg["driver_name"] == "Keep"
        # After migration the user's own choice is respected.
        _cfg["discord_rpc"] = True; _cfg["rpc_privacy"] = "public"
        tracker_main.save_config(_cfg)
        _cfg2 = tracker_main.load_config()
        assert _cfg2["discord_rpc"] is True and _cfg2["rpc_privacy"] == "public"
finally:
    tracker_main.CONFIG_PATH = _old_path
print("PASS 11 live status private by default: RPC off, RPC/live-map "
      "private, old public config migrated once, user choice respected")


# 12) Real-time sync: 5s default, migration, retry queue + dedupe key
assert tracker_main.DEFAULTS["live_map_interval_sec"] == 5
_old_cfg, _old_pending = tracker_main.CONFIG_PATH, tracker_main.PENDING_PATH
try:
    with tempfile.TemporaryDirectory() as _td:
        tracker_main.CONFIG_PATH = _os.path.join(_td, "config.json")
        tracker_main.PENDING_PATH = _os.path.join(_td, "pending.json")
        json.dump({"live_map_interval_sec": 10,
                   "live_status_privacy_v1": True},
                  open(tracker_main.CONFIG_PATH, "w"))
        _cfg = tracker_main.load_config()
        assert _cfg["live_map_interval_sec"] == 5
        _cfg["live_map_interval_sec"] = 10
        tracker_main.save_config(_cfg)
        assert tracker_main.load_config()["live_map_interval_sec"] == 10
        _job = {"id": 99, "created_at": "2026-12-25T00:00:00+00:00",
                "city_src": "Berlin", "city_dst": "Warsaw",
                "cargo": "Machinery", "distance_km": 565,
                "income": 2900}
        assert tracker_main.queue_pending_job(_job) is True
        assert tracker_main.queue_pending_job(_job) is False
        _sent = []
        _orig_upload = tracker_main.upload_job
        tracker_main.upload_job = lambda job, key, base: (
            _sent.append(job) or (201, {"ok": True}))
        try:
            assert tracker_main.flush_pending_uploads(
                {"tracker_api_key": "hdtrk_test", "auto_upload": True},
                log=lambda *a: None) == 1
        finally:
            tracker_main.upload_job = _orig_upload
        assert tracker_main._load_pending() == []
        from hauldeck.client import job_payload as _jp
        assert _jp(_job)["clientJobId"].startswith("local-99-")
finally:
    tracker_main.CONFIG_PATH, tracker_main.PENDING_PATH = _old_cfg, _old_pending
print("PASS 12 real-time sync: 5s default + one-time migration, "
      "retry queue dedupes and flushes, clientJobId stable")

# 13) Bundled SCS plugin auto-install + update check
from hauldeck import installer as _installer
assert _installer._sha256(_installer.bundled_dll_path()) == \
    _installer.PLUGIN_SHA256
with tempfile.TemporaryDirectory() as _td:
    _game = _os.path.join(_td, "Euro Truck Simulator 2")
    _os.makedirs(_os.path.join(_game, "bin", "win_x64"))
    open(_os.path.join(_game, "bin", "win_x64", "eurotrucks2.exe"),
         "wb").close()
    _ok, _msg = _installer.install_plugin(_game)
    assert _ok and "auto-installed" in _msg, _msg
    _dest = _os.path.join(_game, "bin", "win_x64", "plugins",
                          "scs-telemetry.dll")
    assert _installer._sha256(_dest) == _installer.PLUGIN_SHA256
    # Existing plugin is never overwritten.
    open(_dest, "wb").write(b"existing-plugin")
    _ok, _msg = _installer.install_plugin(_game)
    assert _ok and "already installed" in _msg, _msg
    assert open(_dest, "rb").read() == b"existing-plugin"
from hauldeck.client import check_update, TRACKER_VERSION
assert TRACKER_VERSION == "1.8"
class _Resp:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return json.dumps(
        {"version": "9.9", "download": "https://example.test/x.exe"}
    ).encode()
assert check_update(opener=lambda req, timeout=10: _Resp()) == \
    ("9.9", "https://example.test/x.exe")
print("PASS 13 bundled SCS plugin auto-install (hash verified, existing "
      "plugin kept) + update check")

# 14) RPC buttons on by default + one-time migration
import main as _main
_cfg = _main.load_config()
assert _cfg["rpc_button_website"] is True
assert _cfg["rpc_button_discord"] is True
print("PASS 14 RPC website/Discord buttons on")
