"""Telemetry plugin auto-installer.

HaulDeck Tracker bundles the open-source RenCloud scs-sdk-plugin
(scs-telemetry.dll Win64 V.1.12.1, MIT licensed - see
THIRD_PARTY_LICENSES.txt) and copies it into
<game>/bin/win_x64/plugins/ for every detected ETS2/ATS install.

An existing scs-telemetry.dll is never overwritten: other trackers and
dashboards share the same standard plugin, so if one is already there
it is left exactly as it is.
"""
import hashlib
import os
import shutil

PLUGIN_NAME = "scs-telemetry.dll"
PLUGIN_VERSION = "1.12.1"
# SHA-256 of the bundled Win64 DLL from RenCloud release V.1.12.1.
PLUGIN_SHA256 = ("1d03dbc7a975e72203c60a7b9998021ceb8800b836bf28a"
                 "131279979ad386cd4")

COMMON = [
    r"C:\Program Files (x86)\Steam\steamapps\common\Euro Truck Simulator 2",
    r"C:\Program Files\Steam\steamapps\common\Euro Truck Simulator 2",
    r"D:\SteamLibrary\steamapps\common\Euro Truck Simulator 2",
    r"E:\SteamLibrary\steamapps\common\Euro Truck Simulator 2",
]


def bundled_dll_path():
    """Path of the DLL bundled with the tracker (exe or source)."""
    from .paths import resource_path
    candidates = [resource_path(PLUGIN_NAME),
                  os.path.join(os.path.dirname(
                      os.path.dirname(os.path.abspath(__file__))),
                      PLUGIN_NAME)]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def find_game(game="ETS2", configured=""):
    """Install folder for ETS2 or ATS: configured first, then every
    Steam library (libraryfolders.vdf included)."""
    from .gameinfo import GAMES, steam_libraries
    info = GAMES.get(game, GAMES["ETS2"])
    candidates = [configured] if configured else []
    for lib in steam_libraries():
        candidates.append(os.path.join(lib, "steamapps", "common",
                                       info["folder"]))
        candidates.append(os.path.join(lib, "common", info["folder"]))
    if game == "ETS2":
        candidates += COMMON
    for path in candidates:
        if path and os.path.isfile(os.path.join(
                path, "bin", "win_x64", info["exe"])):
            return path
    return None


def find_ets2(configured=""):
    return find_game("ETS2", configured)


def install_plugin(ets2_folder="", dll_path=None, ats_folder=""):
    """Auto-install the bundled telemetry DLL into ETS2 + ATS.

    Returns (ok, message). Existing DLLs are kept, missing ones are
    copied after verifying the bundled file's SHA-256.
    """
    dll_path = dll_path or bundled_dll_path()
    if not os.path.isfile(dll_path):
        return False, ("Bundled scs-telemetry.dll is missing from this "
                       "tracker build. Download the tracker again from "
                       "hauldeck.pages.dev.")
    try:
        digest = _sha256(dll_path)
    except OSError as e:
        return False, f"Could not read bundled telemetry plugin: {e}"
    if digest != PLUGIN_SHA256:
        return False, ("Bundled scs-telemetry.dll failed its integrity "
                       "check and was not installed. Download the "
                       "tracker again from hauldeck.pages.dev.")
    targets = []
    for game, configured in (("ETS2", ets2_folder), ("ATS", ats_folder)):
        folder = find_game(game, configured)
        if folder:
            targets.append((game, folder))
    if not targets:
        return False, ("ETS2/ATS folder not found yet. Install the game "
                       "through Steam or set its folder in Settings; "
                       "the plugin installs automatically after that.")
    installed, already, errors = [], [], []
    for game, folder in targets:
        dest_dir = os.path.join(folder, "bin", "win_x64", "plugins")
        dest = os.path.join(dest_dir, PLUGIN_NAME)
        if os.path.isfile(dest):
            already.append(game)
            continue
        try:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copy2(dll_path, dest)
            if _sha256(dest) != PLUGIN_SHA256:
                errors.append(f"{game}: copied file failed verification")
            else:
                installed.append(game)
        except OSError as e:
            errors.append(f"{game}: {e}")
    parts = []
    if installed:
        parts.append("Telemetry plugin auto-installed for "
                     + ", ".join(installed)
                     + ". Restart ETS2 once if it is already running.")
    if already:
        parts.append("Telemetry plugin already installed for "
                     + ", ".join(already) + " (left unchanged).")
    if errors:
        parts.append("Could not install for " + "; ".join(errors)
                     + ". Try running the tracker as administrator "
                       "once, or set the game folder in Settings.")
    return bool(installed or already) and not errors, " ".join(parts)


def auto_install_plugin(cfg, log=print):
    """Startup hook: install/check the plugin and log one clear line."""
    try:
        ok, msg = install_plugin(cfg.get("ets2_folder", ""),
                                 ats_folder=cfg.get("ats_folder", ""))
        log(("Plugin: " if ok else "Plugin: ") + msg)
        return ok
    except Exception as e:
        log(f"Plugin auto-install failed: {e}")
        return False
