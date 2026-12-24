"""Plugin installer helper: find ETS2/ATS (Steam) and copy
scs-telemetry.dll into <game>/bin/win_x64/plugins/. The DLL is NOT
bundled - download it from RenCloud scs-sdk-plugin GitHub releases
(see README) and place it next to main.py, then run:
  python main.py --install-plugin
"""
import os
import shutil

COMMON = [
    r"C:\Program Files (x86)\Steam\steamapps\common\Euro Truck Simulator 2",
    r"C:\Program Files\Steam\steamapps\common\Euro Truck Simulator 2",
    r"D:\SteamLibrary\steamapps\common\Euro Truck Simulator 2",
    r"E:\SteamLibrary\steamapps\common\Euro Truck Simulator 2",
]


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
    """Install the telemetry DLL into every detected game (ETS2 + ATS)."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dll_path = dll_path or os.path.join(base, "scs-telemetry.dll")
    if not os.path.isfile(dll_path):
        return False, ("scs-telemetry.dll not found. Download the DLL from "
                       "README step 3 and put it next to main.py.")
    targets = []
    for game, configured in (("ETS2", ets2_folder), ("ATS", ats_folder)):
        folder = find_game(game, configured)
        if folder:
            targets.append((game, folder))
    if not targets:
        return False, ("ETS2/ATS folder not found. Put your game path in "
                       "Settings, then try again.")
    done = []
    for game, folder in targets:
        dest_dir = os.path.join(folder, "bin", "win_x64", "plugins")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, "scs-telemetry.dll")
        shutil.copy2(dll_path, dest)
        done.append(f"{game}: {dest}")
    return True, "Telemetry plugin installed. " + " | ".join(done)
