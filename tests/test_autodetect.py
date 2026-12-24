"""Auto-detect tests - run: python tests/test_autodetect.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hauldeck import detect

# 1) Process classification: ETS2 + HaulMP, ATS, unrelated
c = detect.classify_processes(
    ["explorer.exe", "eurotrucks2.exe", "HaulMP.exe", "Discord.exe"])
assert c == {"game": "ETS2", "haulmp": True, "server": "HaulMP", "online_label": "HaulMP"}, c
c = detect.classify_processes([r"C:\Games\amtrucks.exe"])
assert c["game"] == "ATS" and not c["haulmp"], c
c = detect.classify_processes(["chrome.exe", ""])
assert c["game"] is None and not c["haulmp"], c
print("PASS 1 classify ETS2/HaulMP/ATS")

# 2) tasklist CSV parsing
names = detect.parse_tasklist_csv(
    '"eurotrucks2.exe","1234","Console","1","2,000 K"\n'
    '"HaulMP Launcher.exe","99","Console","1","10,000 K"\n')
assert names == ["eurotrucks2.exe", "HaulMP Launcher.exe"], names
assert detect.classify_processes(names)["haulmp"]
print("PASS 2 tasklist CSV parse")

# 3) State machine: launch -> HaulMP -> telemetry -> close (debounced)
st = detect.AutoDetect(plugin_grace=25, close_grace=6)
assert st.update(None, False, False, now=0) == []
assert not st.active and "Watching" in st.status_text()
ev = st.update("ETS2", False, False, now=10)
assert ev == ["game_started"] and st.active, ev
ev = st.update("ETS2", True, False, now=13)
assert ev == ["haulmp_online"] and st.online_label == "HaulMP", ev
ev = st.update("ETS2", True, True, now=16)
assert ev == ["telemetry_live"], ev
assert "HaulMP" in st.status_text()
# brief flicker does not close
assert st.update(None, True, False, now=20) == [] and st.active
assert st.update("ETS2", True, True, now=22) == []
# real close after grace
assert st.update(None, True, False, now=30) == []
ev = st.update(None, True, False, now=37)
assert ev == ["game_closed"] and not st.active, ev
# relaunch fires again
assert st.update("ETS2", True, True, now=50) == [
    "game_started", "haulmp_online", "telemetry_live"]
print("PASS 3 launch/HaulMP/telemetry/close/relaunch")

# 4) Plugin missing: game running, no telemetry past grace -> warn once
st = detect.AutoDetect(plugin_grace=25, close_grace=6)
st.update("ETS2", True, False, now=0)
assert st.update("ETS2", True, False, now=20) == []
assert st.update("ETS2", True, False, now=26) == ["plugin_missing"]
assert st.update("ETS2", True, False, now=40) == []  # once only
assert "plugin missing" in st.status_text()
# telemetry arriving later clears into live
assert st.update("ETS2", True, True, now=45) == ["telemetry_live"]
print("PASS 4 plugin-missing warning once")

# 5) Telemetry alone (plugin live, process name unseen) still activates
st = detect.AutoDetect()
assert st.update(None, False, True, now=0) == [
    "game_started", "telemetry_live"] and st.active
print("PASS 5 telemetry-only activation")

print("\nALL AUTODETECT TESTS PASSED")
