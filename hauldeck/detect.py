"""Auto-detection of ETS2 / ATS / HaulMP for HaulDeck Tracker.

The tracker should not need a manual "Start" press: when the game (or the
HaulMP launcher/client) appears, tracking, Discord RPC and job logging
start by themselves; when the game closes, tracking stops and the watcher
keeps waiting for the next launch.

Detection is layered, cheapest first:
  1. Process list  - eurotrucks2.exe / amtrucks.exe = game running,
                     any process with "haulmp" in its name = HaulMP online.
  2. Telemetry     - the scs-telemetry shared memory (sdk_active) proves
                     the plugin is installed and the game world is loaded.
Game running + no telemetry after a grace period = plugin missing, which
is surfaced to the user instead of silently doing nothing.
"""
import csv
import io
import os
import subprocess
import sys
import time

GAME_PROCESSES = {
    "eurotrucks2.exe": "ETS2",
    "amtrucks.exe": "ATS",
}
PLUGIN_GRACE_SEC = 25      # game up this long with no telemetry -> warn
CLOSE_GRACE_SEC = 6        # game gone this long -> treat as closed


def classify_processes(names):
    """names: iterable of process image names -> detection dict."""
    from .gameinfo import server_from_processes
    game = None
    haulmp = False
    for raw in names or []:
        name = str(raw or "").replace("\\", "/").rsplit("/", 1)[-1]
        name = name.strip().lower()
        if not name:
            continue
        if name in GAME_PROCESSES:
            game = GAME_PROCESSES[name]
        if "haulmp" in name:
            haulmp = True
    server = server_from_processes(names)
    return {"game": game, "haulmp": haulmp, "server": server,
            "online_label": server}


def parse_tasklist_csv(text):
    """Parse `tasklist /FO CSV /NH` output into image names."""
    names = []
    for row in csv.reader(io.StringIO(text or "")):
        if row and row[0].strip():
            names.append(row[0].strip())
    return names


def list_processes():
    """Best-effort process image names (Windows first, stdlib only)."""
    if sys.platform == "win32":
        try:
            out = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True, text=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return parse_tasklist_csv(out.stdout)
        except Exception:
            return []
    # Linux/macOS fallback (dev + tests): /proc comm names.
    names = []
    try:
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    with open(f"/proc/{pid}/comm", encoding="utf-8",
                              errors="replace") as fh:
                        names.append(fh.read().strip())
                except OSError:
                    pass
    except OSError:
        pass
    return names


def probe_telemetry():
    """True when the SCS telemetry shared memory is live (sdk_active)."""
    if sys.platform != "win32":
        return False
    try:
        from .telemetry import TelemetryReader
        reader = TelemetryReader()
        try:
            return bool(reader.read().get("sdk_active"))
        finally:
            reader.close()
    except Exception:
        return False


def plugin_installed(ets2_folder="", game="ETS2"):
    """(installed: bool|None, path) - None when game folder unknown."""
    try:
        from .installer import find_game
        folder = find_game(game, ets2_folder)
    except Exception:
        folder = None
    if not folder:
        return None, ""
    path = os.path.join(folder, "bin", "win_x64", "plugins",
                        "scs-telemetry.dll")
    return os.path.isfile(path), path


class AutoDetect:
    """Debounced state machine over (game, haulmp, telemetry) polls.

    update() returns a list of event names, each fired once per transition:
      game_started, haulmp_online, telemetry_live, plugin_missing,
      game_closed
    """

    def __init__(self, plugin_grace=PLUGIN_GRACE_SEC,
                 close_grace=CLOSE_GRACE_SEC):
        self.plugin_grace = plugin_grace
        self.close_grace = close_grace
        self.game = None
        self.haulmp = False
        self.server = ""
        self.telemetry = False
        self._game_since = None
        self._gone_since = None
        self._plugin_warned = False

    @property
    def active(self):
        """Tracking should be running."""
        return bool(self.game or self.telemetry)

    @property
    def online_label(self):
        return self.server or ("HaulMP" if self.haulmp else "")

    def status_text(self):
        game = self.game or "ETS2"
        if self.telemetry and self.online_label:
            return f"●  {game} + {self.online_label} — auto tracking"
        if self.telemetry:
            return f"●  {game} connected — auto tracking"
        if self.game and self._plugin_warned:
            return f"●  {game} detected — telemetry plugin missing"
        if self.game and self.online_label:
            return f"●  {self.online_label} — starting tracking…"
        if self.game:
            return f"●  {game} detected — starting tracking…"
        if self.haulmp:
            return "●  HaulMP detected — waiting for ETS2…"
        return "●  Watching for ETS2 / ATS…"

    def update(self, game, haulmp, telemetry, now=None, server=""):
        now = time.time() if now is None else now
        events = []
        present = bool(game or telemetry)

        if present:
            self._gone_since = None
            if not self.active:
                events.append("game_started")
                self._game_since = now
                self._plugin_warned = False
            elif self._game_since is None:
                self._game_since = now
        elif self.active:
            if self._gone_since is None:
                self._gone_since = now
                return events  # hold state through the close grace
            elif now - self._gone_since >= self.close_grace:
                events.append("game_closed")
                self.game = None
                self.telemetry = False
                self._game_since = None
                self._gone_since = None
                self._plugin_warned = False
                # Reset so the next launch re-announces HaulMP online
                # even if its launcher outlived the game.
                self.haulmp = False
                self.server = ""
                return events
            else:
                return events  # brief flicker; hold previous state

        if haulmp and not self.haulmp and present:
            events.append("haulmp_online")
        if telemetry and not self.telemetry:
            events.append("telemetry_live")
        if (game and not telemetry and not self._plugin_warned
                and self._game_since is not None
                and now - self._game_since >= self.plugin_grace):
            self._plugin_warned = True
            events.append("plugin_missing")

        self.game = game or self.game
        self.haulmp = bool(haulmp)
        if server:
            self.server = server
        elif haulmp:
            self.server = "HaulMP"
        self.telemetry = bool(telemetry)
        return events

    def poll(self, now=None):
        """One real detection poll -> events."""
        found = classify_processes(list_processes())
        return self.update(found["game"], found["haulmp"],
                           probe_telemetry(), now=now,
                           server=found.get("server", ""))
