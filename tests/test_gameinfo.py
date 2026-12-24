"""Game/DLC/map/trailer/server detection tests."""
import os, struct, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hauldeck import gameinfo, telemetry, simulator
from hauldeck.client import job_payload

tmp = tempfile.mkdtemp()
ets2 = os.path.join(tmp, "steamapps", "common", "Euro Truck Simulator 2")
os.makedirs(os.path.join(ets2, "bin", "win_x64", "plugins"))
open(os.path.join(ets2, "bin", "win_x64", "eurotrucks2.exe"), "w").close()
open(os.path.join(ets2, "bin", "win_x64", "plugins", "scs-telemetry.dll"), "w").close()
for f in ("dlc_east.scs", "dlc_iberia.scs", "dlc_heavy_cargo.scs",
          "dlc_krone.scs", "dlc_paint_jobs_metallic.scs", "base.scs",
          "dlc_future_map.scs"):
    open(os.path.join(ets2, f), "w").close()
with open(os.path.join(tmp, "steamapps", "appmanifest_227300.acf"), "w") as fh:
    fh.write('"AppState" { "appid" "227300" "name" "Euro Truck Simulator 2"'
             ' "buildid" "12345678" "SizeOnDisk" "999"'
             ' "InstalledDepots" { "227301" { "manifest" "1" } } }')
docs = os.path.join(tmp, "Documents")
moddir = os.path.join(docs, "Euro Truck Simulator 2", "mod")
os.makedirs(moddir)
open(os.path.join(moddir, "promods.scs"), "w").close()

info = gameinfo.scan_install(ets2, "ETS2", documents=docs)
assert info["installed"] and info["plugin_installed"]
assert info["build_id"] == "12345678" and info["depots"] == 1
assert info["map_dlcs"] == ["Future Map", "Going East!", "Iberia"], info["map_dlcs"]
assert info["cargo_dlcs"] == ["Heavy Cargo Pack"]
assert info["trailer_dlcs"] == ["Krone Trailer Pack"]
assert info["accessory_dlcs"] == ["Paint Jobs Metallic"]
assert info["dlc_count"] == 6 and info["mods"]["count"] == 1
print("PASS 1 install scan: DLC by category, build, plugin, mods")

assert gameinfo.city_info("Prague", "prague") == ("Czechia", "Base map")
assert gameinfo.city_info("Madrid") == ("Spain", "Iberia")
assert gameinfo.city_info("Nowhere City") == ("", "")
route = gameinfo.route_map_info({"city_src": "Berlin", "city_dst": "Warsaw"})
assert route["international"] and route["map_dlcs_route"] == ["Base map", "Going East!"]
print("PASS 2 city/country/map-DLC route inference, unknown stays unknown")

assert gameinfo.server_from_processes(["eurotrucks2.exe", "HaulMP.exe"]) == "HaulMP"
assert gameinfo.server_from_processes(["eurotrucks2.exe"]) == ""
assert gameinfo.server_from_processes([], "haulmp_europe_1") == "HaulMP Europe 1"
assert gameinfo.server_from_processes(["HaulMP.exe"], "auto", "Custom") == "Custom"
print("PASS 3 server detection + settings override")

# Telemetry: game/version/ids/trailer/market/speed limit
buf = bytearray(32 * 1024)
buf[0] = 1; buf[4300] = 1; buf[1565] = 1; buf[1576] = 1
struct.pack_into("<I", buf, 40, 12)      # plugin revision
struct.pack_into("<I", buf, 44, 1); struct.pack_into("<I", buf, 48, 50)
struct.pack_into("<I", buf, 52, 1)       # ETS2
struct.pack_into("<I", buf, 96, 1)       # unit count
struct.pack_into("<f", buf, 704, 700)    # fuel capacity
struct.pack_into("<f", buf, 1084, 25)    # speed limit m/s = 90 km/h
for off, text in [(2300, "scania"), (2364, "Scania"), (2428, "scania.s"),
                  (2492, "S"), (2556, "electronics"), (2620, "Electronics"),
                  (2940, "prague"), (3004, "Prague"), (2684, "vienna"),
                  (2748, "Vienna"), (3212, "HD 2026")]:
    buf[off:off + len(text)] = text.encode()
buf[3404:3404 + 12] = b"cargo_market"
base = 6000
buf[base + 80] = 1
struct.pack_into("<I", buf, base + 148, 6)
for off, text in [(1048, "curtainsider"), (1112, "krone"),
                  (1176, "Krone"), (1240, "Profi Liner"), (1304, "single")]:
    buf[base + off:base + off + len(text)] = text.encode()
snap = telemetry.parse(bytes(buf))
assert snap["game"] == "ETS2" and snap["game_version"] == "1.50"
assert snap["plugin_revision"] == 12 and snap["special_job"] and snap["engine_on"]
assert snap["fuel_capacity_litres"] == 700
assert abs(snap["speed_limit_kmh"] - 90) < 0.1
assert snap["cargo_id"] == "electronics" and snap["job_market"] == "cargo_market"
assert snap["trailer"]["attached"] and snap["trailer"]["brand"] == "Krone"
gameinfo.enrich_snapshot(snap, info, "HaulMP")
assert snap["trailer_label"] == "Krone Profi Liner"
assert snap["server"] == "HaulMP" and snap["dlc_count"] == 6
assert snap["country_src"] == "Czechia" and snap["international"]
print("PASS 4 telemetry game/trailer/cargo/market + enrichment")

job = simulator.fake_job()
payload = job_payload(job)
assert payload["game"] == "ETS2" and payload["trailer"]
assert payload["mapDlcs"] == "Base map"
print("PASS 5 website payload carries game/trailer/map fields")
print("\nALL GAMEINFO TESTS PASSED")
