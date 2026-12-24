"""Game, DLC, map, vehicle and server detection for HaulDeck Tracker.

Honest sources only:
  * Installed DLC  - ``dlc_*.scs`` packages present in the game folder
                     (Steam only downloads DLC content the account owns).
  * Game build     - Steam ``appmanifest_<appid>.acf`` next to the install.
  * Map / country  - route cities matched against a built-in city table;
                     unknown cities are reported as unknown, never guessed.
  * Truck/trailer/cargo/server - live SCS telemetry + process list.
No network calls, no fake ownership claims: a DLC is listed only when its
package file is actually on disk.
"""
import os
import re
import unicodedata

GAMES = {
    "ETS2": {"name": "Euro Truck Simulator 2", "appid": "227300",
             "folder": "Euro Truck Simulator 2", "exe": "eurotrucks2.exe",
             "docs": "Euro Truck Simulator 2"},
    "ATS": {"name": "American Truck Simulator", "appid": "270880",
            "folder": "American Truck Simulator", "exe": "amtrucks.exe",
            "docs": "American Truck Simulator"},
}

# file stem -> (display name, category)  category: map/cargo/trailer/truck/accessory/paint
ETS2_DLC = {
    "dlc_east": ("Going East!", "map"),
    "dlc_north": ("Scandinavia", "map"),
    "dlc_fr": ("Vive la France !", "map"),
    "dlc_it": ("Italia", "map"),
    "dlc_balt": ("Beyond the Baltic Sea", "map"),
    "dlc_balkan_e": ("Road to the Black Sea", "map"),
    "dlc_iberia": ("Iberia", "map"),
    "dlc_west_balkan": ("West Balkans", "map"),
    "dlc_greece": ("Greece", "map"),
    "dlc_nordic_horizons": ("Nordic Horizons", "map"),
    "dlc_heavy_cargo": ("Heavy Cargo Pack", "cargo"),
    "dlc_special": ("Special Transport", "cargo"),
    "dlc_krone": ("Krone Trailer Pack", "trailer"),
    "dlc_schwarzmuller": ("Schwarzmuller Trailer Pack", "trailer"),
    "dlc_feldbinder": ("Feldbinder Trailer Pack", "trailer"),
    "dlc_wielton": ("Wielton Trailer Pack", "trailer"),
    "dlc_tirsan": ("Tirsan Trailer Pack", "trailer"),
    "dlc_kassbohrer": ("Kassbohrer Trailer Pack", "trailer"),
    "dlc_mighty_griffin": ("Mighty Griffin Tuning Pack", "truck"),
    "dlc_toys": ("Cabin Accessories", "accessory"),
    "dlc_window_flags": ("Window Flags", "accessory"),
    "dlc_jcb": ("JCB Equipment Pack", "cargo"),
    "dlc_volvo_construction": ("Volvo Construction Equipment", "cargo"),
}
ATS_DLC = {
    "dlc_nm": ("New Mexico", "map"), "dlc_new_mexico": ("New Mexico", "map"),
    "dlc_or": ("Oregon", "map"), "dlc_oregon": ("Oregon", "map"),
    "dlc_wa": ("Washington", "map"), "dlc_washington": ("Washington", "map"),
    "dlc_ut": ("Utah", "map"), "dlc_utah": ("Utah", "map"),
    "dlc_id": ("Idaho", "map"), "dlc_idaho": ("Idaho", "map"),
    "dlc_co": ("Colorado", "map"), "dlc_colorado": ("Colorado", "map"),
    "dlc_wy": ("Wyoming", "map"), "dlc_wyoming": ("Wyoming", "map"),
    "dlc_mt": ("Montana", "map"), "dlc_montana": ("Montana", "map"),
    "dlc_tx": ("Texas", "map"), "dlc_texas": ("Texas", "map"),
    "dlc_ok": ("Oklahoma", "map"), "dlc_oklahoma": ("Oklahoma", "map"),
    "dlc_ks": ("Kansas", "map"), "dlc_kansas": ("Kansas", "map"),
    "dlc_ne": ("Nebraska", "map"), "dlc_nebraska": ("Nebraska", "map"),
    "dlc_ar": ("Arkansas", "map"), "dlc_arkansas": ("Arkansas", "map"),
    "dlc_mo": ("Missouri", "map"), "dlc_missouri": ("Missouri", "map"),
    "dlc_ia": ("Iowa", "map"), "dlc_iowa": ("Iowa", "map"),
    "dlc_la": ("Louisiana", "map"), "dlc_louisiana": ("Louisiana", "map"),
    "dlc_il": ("Illinois", "map"), "dlc_illinois": ("Illinois", "map"),
    "dlc_heavy_cargo": ("Heavy Cargo Pack", "cargo"),
    "dlc_special": ("Special Transport", "cargo"),
    "dlc_lode_king": ("Lode King and Prestige Trailers", "trailer"),
    "dlc_toys": ("Cabin Accessories", "accessory"),
    "dlc_jcb": ("JCB Equipment Pack", "cargo"),
    "dlc_volvo_construction": ("Volvo Construction Equipment", "cargo"),
}
_CATALOG = {"ETS2": ETS2_DLC, "ATS": ATS_DLC}


def _prettify(stem):
    words = stem[4:] if stem.startswith("dlc_") else stem
    return " ".join(w.capitalize() for w in words.split("_") if w) or stem


def _category(stem, known):
    if known:
        return known
    if stem.endswith("_map") or "_map_" in stem:
        return "map"
    if "paint" in stem:
        return "paint"
    if "tuning" in stem or "truck" in stem:
        return "truck"
    if "trailer" in stem:
        return "trailer"
    if "cargo" in stem or "transport" in stem:
        return "cargo"
    if "accessor" in stem or "cabin" in stem or "flags" in stem:
        return "accessory"
    return "content"


def scan_dlc(folder, game="ETS2"):
    """Installed DLC packages in a game folder (dlc_*.scs on disk)."""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    catalog = _CATALOG.get(game, {})
    for name in sorted(names):
        low = name.lower()
        if not (low.startswith("dlc_") and low.endswith(".scs")):
            continue
        stem = low[:-4]
        display, category = catalog.get(stem, (_prettify(stem), ""))
        out.append({"id": stem, "name": display,
                    "category": _category(stem, category),
                    "file": name})
    order = {"map": 0, "cargo": 1, "trailer": 2, "truck": 3,
              "accessory": 4, "paint": 5, "content": 6}
    out.sort(key=lambda d: (order.get(d["category"], 9), d["name"]))
    return out


def parse_appmanifest(text):
    """Steam appmanifest .acf -> build id / size / depot count."""
    def grab(key):
        m = re.search(r'"%s"\s+"([^"]*)"' % key, text or "")
        return m.group(1) if m else ""
    depots = len(re.findall(r'"\d+"\s*\{\s*"manifest"', text or ""))
    return {"build_id": grab("buildid"), "name": grab("name"),
            "size_on_disk": grab("SizeOnDisk"),
            "last_updated": grab("LastUpdated"), "depots": depots}


def scan_mods(game="ETS2", documents=None):
    """Mod packages in Documents/<game>/mod (names only, capped)."""
    docs = documents or os.path.join(os.path.expanduser("~"), "Documents")
    folder = os.path.join(docs, GAMES.get(game, GAMES["ETS2"])["docs"], "mod")
    try:
        names = sorted(n for n in os.listdir(folder)
                       if n.lower().endswith((".scs", ".zip")))
    except OSError:
        return {"count": 0, "names": [], "folder": folder}
    return {"count": len(names), "names": names[:50], "folder": folder}


def scan_install(folder, game="ETS2", documents=None, include_mods=True):
    """Full detection report for one game install folder."""
    info = GAMES.get(game, GAMES["ETS2"])
    folder = str(folder or "")
    exe = os.path.join(folder, "bin", "win_x64", info["exe"])
    plugin = os.path.join(folder, "bin", "win_x64", "plugins",
                          "scs-telemetry.dll")
    dlcs = scan_dlc(folder, game) if folder else []
    manifest = {}
    # appmanifest lives in steamapps/, two levels above common/<game>
    steamapps = os.path.dirname(os.path.dirname(folder)) if folder else ""
    acf = os.path.join(steamapps, "appmanifest_%s.acf" % info["appid"])
    try:
        with open(acf, encoding="utf-8", errors="replace") as fh:
            manifest = parse_appmanifest(fh.read())
    except OSError:
        manifest = {}
    by_cat = {}
    for d in dlcs:
        by_cat.setdefault(d["category"], []).append(d["name"])
    return {
        "game": game, "game_name": info["name"], "folder": folder,
        "installed": bool(folder and os.path.isfile(exe)),
        "plugin_installed": bool(folder and os.path.isfile(plugin)),
        "plugin_path": plugin if folder else "",
        "dlcs": dlcs, "dlc_count": len(dlcs),
        "map_dlcs": by_cat.get("map", []),
        "cargo_dlcs": by_cat.get("cargo", []),
        "trailer_dlcs": by_cat.get("trailer", []),
        "truck_dlcs": by_cat.get("truck", []),
        "accessory_dlcs": by_cat.get("accessory", []) + by_cat.get("paint", []),
        "build_id": manifest.get("build_id", ""),
        "depots": manifest.get("depots", 0),
        "mods": scan_mods(game, documents) if include_mods
                else {"count": 0, "names": [], "folder": ""},
    }


def steam_libraries(extra_roots=None):
    """Steam library roots from common locations + libraryfolders.vdf."""
    roots = [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam",
             r"D:\SteamLibrary", r"E:\SteamLibrary", r"F:\SteamLibrary"]
    roots += list(extra_roots or [])
    found = []
    for root in roots:
        if root and root not in found:
            found.append(root)
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        try:
            text = open(vdf, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for path in re.findall(r'"path"\s+"([^"]+)"', text):
            path = path.replace("\\\\", "\\")
            if path not in found:
                found.append(path)
    return found


def find_installs(ets2_folder="", ats_folder="", documents=None,
                  include_mods=True):
    """Detect ETS2 + ATS installs: configured folders first, then Steam."""
    configured = {"ETS2": ets2_folder, "ATS": ats_folder}
    result = {}
    libraries = steam_libraries()
    for game, info in GAMES.items():
        candidates = []
        if configured.get(game):
            candidates.append(configured[game])
        for lib in libraries:
            candidates.append(os.path.join(lib, "steamapps", "common",
                                           info["folder"]))
            candidates.append(os.path.join(lib, "common", info["folder"]))
        chosen = ""
        for cand in candidates:
            if cand and os.path.isfile(os.path.join(
                    cand, "bin", "win_x64", info["exe"])):
                chosen = cand
                break
        result[game] = scan_install(chosen, game, documents, include_mods)
    return result


# ---- city -> (country, map DLC or "Base map") ---------------------------
_CITIES = {}
def _add(country, dlc, cities):
    for city in cities.split(","):
        _CITIES[city.strip().lower()] = (country, dlc)

_add("Germany", "Base map", "Berlin,Hamburg,Munich,Frankfurt,Cologne,Stuttgart,Dortmund,Essen,Leipzig,Bremen,Hannover,Nuremberg,Duisburg,Dresden,Kiel,Rostock,Magdeburg,Kassel,Osnabruck,Erfurt")
_add("United Kingdom", "Base map", "London,Manchester,Birmingham,Leeds,Glasgow,Edinburgh,Liverpool,Sheffield,Newcastle,Cardiff,Swansea,Plymouth,Southampton,Dover,Cambridge,Oxford,Carlisle,Aberdeen,Inverness")
_add("Netherlands", "Base map", "Amsterdam,Rotterdam,Europoort,Groningen,Utrecht,Eindhoven")
_add("Belgium", "Base map", "Brussels,Liege,Antwerp")
_add("Luxembourg", "Base map", "Luxembourg")
_add("Austria", "Base map", "Vienna,Graz,Salzburg,Innsbruck,Linz,Klagenfurt")
_add("Switzerland", "Base map", "Zurich,Bern,Geneva")
_add("Czechia", "Base map", "Prague,Brno,Ostrava,Ceske Budejovice,Plzen")
_add("Poland", "Going East!", "Warsaw,Krakow,Gdansk,Poznan,Wroclaw,Lodz,Katowice,Szczecin,Lublin,Bialystok,Olsztyn,Rzeszow")
_add("Slovakia", "Going East!", "Bratislava,Kosice,Banska Bystrica")
_add("Hungary", "Going East!", "Budapest,Debrecen,Szeged,Pecs")
_add("Denmark", "Scandinavia", "Copenhagen,Aalborg,Aarhus,Odense,Esbjerg,Frederikshavn,Gedser")
_add("Sweden", "Scandinavia", "Stockholm,Gothenburg,Malmo,Uppsala,Vasteras,Orebro,Linkoping,Helsingborg,Jonkoping,Norrkoping,umea")
_add("Norway", "Scandinavia", "Oslo,Bergen,Stavanger,Kristiansand")
_add("France", "Vive la France !", "Paris,Lyon,Marseille,Toulouse,Nice,Nantes,Strasbourg,Montpellier,Bordeaux,Lille,Rennes,Reims,Le Havre,Toulon,Grenoble,Dijon,Angers,Nimes,Clermont-Ferrand,Le Mans,Brest,Tours,Amiens,Metz,Besancon,Perpignan,Orleans,Rouen,Caen,Nancy,Calais,La Rochelle,Bourges")
_add("Italy", "Italia", "Rome,Milan,Naples,Turin,Palermo,Genoa,Bologna,Florence,Bari,Catania,Venice,Verona,Messina,Padua,Trieste,Taranto,Brescia,Parma,Modena,Reggio Calabria,Perugia,Ravenna,Livorno,Cagliari,Foggia,Rimini,Salerno,Ferrara,Sassari,Syracuse,Pescara,Bergamo,Forli,Trento,Vicenza,Terni,Bolzano,Novara,Piacenza,Ancona,Udine,Arezzo,Cesena,La Spezia")
_add("Finland", "Beyond the Baltic Sea", "Helsinki,Tampere,Turku,Oulu,Jyvaskyla,Lahti,Kuopio,Kouvola,Pori,Joensuu,Lappeenranta,Hameenlinna,Vaasa,Seinajoki,Rovaniemi,Mikkeli,Kotka,Salo,Porvoo")
_add("Estonia", "Beyond the Baltic Sea", "Tallinn,Tartu,Narva,Parnu")
_add("Latvia", "Beyond the Baltic Sea", "Riga,Daugavpils,Liepaja,Ventspils,Rezekne")
_add("Lithuania", "Beyond the Baltic Sea", "Vilnius,Kaunas,Klaipeda,Siauliai,Panevezys,Utena")
_add("Russia", "Beyond the Baltic Sea", "Saint Petersburg,Kaliningrad,Pskov,Vyborg,Luga,Sosnovy Bor")
_add("Romania", "Road to the Black Sea", "Bucharest,Cluj-Napoca,Timisoara,Iasi,Constanta,Craiova,Brasov,Galati,Ploiesti,Oradea,Braila,Arad,Pitesti,Sibiu,Bacau,Targu Mures,Baia Mare,Buzau,Botosani,Satu Mare")
_add("Bulgaria", "Road to the Black Sea", "Sofia,Plovdiv,Varna,Burgas,Ruse,Stara Zagora,Pleven,Sliven,Dobrich,Shumen,Pernik,Haskovo,Yambol,Pazardzhik,Blagoevgrad,Veliko Tarnovo,Vratsa,Gabrovo")
_add("Turkiye", "Road to the Black Sea", "Istanbul,Edirne,Tekirdag")
_add("Spain", "Iberia", "Madrid,Barcelona,Valencia,Seville,Zaragoza,Malaga,Murcia,Palma,Bilbao,Alicante,Cordoba,Valladolid,Vigo,Gijon,L'Hospitalet,Coruna,Vitoria,Granada,Elche,Oviedo,Badalona,Cartagena,Terrassa,Jerez,Sabadell,Mostoles,Santa Cruz,Pamplona,Almeria,Alcala,Fuenlabrada,Leganes,Donostia,Burgos,Santander,Castellon,Getafe,Alcorcon,Logrono,Badajoz,Salamanca,Huelva,Marbella,Lleida,Tarragona,Leon,Cadiz")
_add("Portugal", "Iberia", "Lisbon,Porto,Vila Nova de Gaia,Amadora,Braga,Coimbra,Funchal,Setubal,Almada,Agualva-Cacem,Queluz,Evora,Faro")
_add("Serbia", "West Balkans", "Belgrade,Novi Sad,Nis,Kragujevac,Subotica")
_add("Croatia", "West Balkans", "Zagreb,Split,Rijeka,Osijek,Zadar")
_add("Bosnia and Herzegovina", "West Balkans", "Sarajevo,Banja Luka,Tuzla,Zenica,Mostar")
_add("Montenegro", "West Balkans", "Podgorica,Niksic")
_add("North Macedonia", "West Balkans", "Skopje,Bitola")
_add("Albania", "West Balkans", "Tirana,Durres,Vlore,Elbasan")
_add("Slovenia", "West Balkans", "Ljubljana,Maribor")
_add("Greece", "Greece", "Athens,Thessaloniki,Patras,Heraklion,Larissa,Volos,Ioannina,Chania,Kavala,Serres,Alexandroupoli,Xanthi,Komotini,Kalamata,Kozani,Agrinio,Katerini,Trikala,Lamia,Chalkis")
# ATS (state DLCs; California/Nevada/Arizona are base map)
_add("California, USA", "Base map", "Los Angeles,San Francisco,San Diego,Sacramento,Fresno,Bakersfield,Oakland,Stockton,Redding,Eureka,Santa Cruz,San Jose,Barstow,Oxnard,Carlsbad,El Centro,Huron,Modesto,Santa Maria,San Rafael,Ukiah")
_add("Nevada, USA", "Base map", "Las Vegas,Reno,Carson City,Elko,Ely,Pioche,Winnemucca,Tonopah,Jackpot")
_add("Arizona, USA", "Base map", "Phoenix,Tucson,Flagstaff,Yuma,Kingman,Nogales,Sierra Vista,Holbrook,Show Low,Camp Verde,Page")
_add("New Mexico, USA", "New Mexico", "Albuquerque,Las Cruces,Roswell,Santa Fe,Farmington,Hobbs,Clovis,Alamogordo,Carlsbad NM,Artesia,Gallup,Las Vegas NM,Raton,Socorro,Tucumcari")
_add("Oregon, USA", "Oregon", "Portland,Eugene,Salem,Bend,Medford,Astoria,Burns,Coos Bay,The Dalles,Klamath Falls,Ontario,Pendleton,Newport,Lakeview")
_add("Washington, USA", "Washington", "Seattle,Spokane,Tacoma,Vancouver WA,Bellingham,Yakima,Olympia,Port Angeles,Aberdeen WA,Kennewick,Longview,Wenatchee,Grand Coulee,Colville,Omak")
_add("Utah, USA", "Utah", "Salt Lake City,Ogden,Provo,St. George,Logan,Moab,Price,Vernal,Cedar City,Salina")
_add("Idaho, USA", "Idaho", "Boise,Idaho Falls,Twin Falls,Pocatello,Nampa,Coeur d'Alene,Lewiston,Sandpoint,Salmon,Ketchum,Grangeville")
_add("Colorado, USA", "Colorado", "Denver,Colorado Springs,Grand Junction,Pueblo,Fort Collins,Durango,Alamosa,Lamar,Montrose,Steamboat Springs,Sterling,Burlington,Wray,Colby")
_add("Wyoming, USA", "Wyoming", "Cheyenne,Casper,Laramie,Gillette,Rock Springs,Sheridan,Jackson,Riverton,Rawlins,Evanston,Buffalo,Cody")
_add("Montana, USA", "Montana", "Billings,Missoula,Great Falls,Bozeman,Helena,Butte,Kalispell,Havre,Glasgow,Glendive,Miles City,Sidney")
_add("Texas, USA", "Texas", "Houston,Dallas,San Antonio,Austin,Fort Worth,El Paso,Arlington,Corpus Christi,Plano,Lubbock,Laredo,Irving,Garland,Frisco,McKinney,Pasadena,Killeen,McAllen,Waco,Denton,Midland,Amarillo,Abilene,Beaumont,Odessa,Wichita Falls,Tyler,College Station,Pearland,Longview,San Angelo,Conroe")
_add("Oklahoma, USA", "Oklahoma", "Oklahoma City,Tulsa,Norman,Broken Arrow,Lawton,Edmond,Moore,Midwest City,Enid,Stillwater,Muskogee,Bartlesville,Shawnee,Ardmore,Duncan,McAlester")
_add("Kansas, USA", "Kansas", "Wichita,Overland Park,Kansas City,Topeka,Olathe,Lawrence,Shawnee,Manhattan,Lenexa,Salina,Hutchinson,Leavenworth,Leawood,Dodge City,Garden City,Emporia,Derby")
_add("Nebraska, USA", "Nebraska", "Omaha,Lincoln,Bellevue,Grand Island,Kearney,Fremont,Hastings,North Platte,Norfolk,Columbus,Scottsbluff,South Sioux City,Chadron,Sidney NE,McCook,Valentine")
_add("Arkansas, USA", "Arkansas", "Little Rock,Fayetteville,Fort Smith,Springdale,Jonesboro,Conway,Rogers,Pine Bluff,Bentonville,Hot Springs,Texarkana,El Dorado")
_add("Missouri, USA", "Missouri", "Kansas City MO,St. Louis,Springfield MO,Columbia,Independence,Lee's Summit,O'Fallon,St. Joseph,St. Charles,Blue Springs,Joplin,Florissant,Chesterfield,Jefferson City,Cape Girardeau")


def _norm(city):
    text = unicodedata.normalize("NFKD", str(city or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.strip().lower().replace("_", " ")


def city_info(city, city_id=""):
    """(country, map DLC) for a city, or ('', '') when unknown."""
    for key in (_norm(city), _norm(city_id)):
        if key in _CITIES:
            return _CITIES[key]
    return "", ""


def route_map_info(snap):
    """Countries + map DLCs involved in the current route."""
    src_c, src_d = city_info(snap.get("city_src"), snap.get("city_src_id"))
    dst_c, dst_d = city_info(snap.get("city_dst"), snap.get("city_dst_id"))
    dlcs = []
    for d in (src_d, dst_d):
        if d and d not in dlcs:
            dlcs.append(d)
    return {"country_src": src_c, "country_dst": dst_c,
            "map_dlcs_route": dlcs,
            "international": bool(src_c and dst_c and src_c != dst_c)}


def server_from_processes(names, configured_mode="auto", custom_label=""):
    """Server/mode label. HaulMP is named; other multiplayer stays generic
    unless the user picks a label in Settings."""
    mode = str(configured_mode or "auto").lower()
    if custom_label:
        return custom_label
    if mode not in ("auto", ""):
        return {"haulmp": "HaulMP", "haulmp_europe_1": "HaulMP Europe 1",
                "haulmp_europe_2": "HaulMP Europe 2",
                "convoy": "SCS Convoy", "single": "Single player",
                "online": "Online multiplayer"}.get(mode, mode)
    lowered = [str(n or "").lower() for n in names or []]
    if any("haulmp" in n for n in lowered):
        return "HaulMP"
    if any("truckersmp" in n or "ets2mp" in n or "atsmp" in n
           for n in lowered):
        return "Online multiplayer"
    return ""


def trailer_label(snap):
    trailer = snap.get("trailer") or {}
    brand = str(trailer.get("brand") or "").strip()
    name = str(trailer.get("name") or "").strip()
    body = str(trailer.get("body_type") or "").strip()
    label = name if name.lower().startswith(brand.lower()) and brand \
        else f"{brand} {name}".strip()
    if not label:
        label = body
    return label


def enrich_snapshot(snap, install=None, server=""):
    """Add detection fields to a telemetry snapshot (in place, returned)."""
    if not snap:
        return snap
    game = snap.get("game") or (install or {}).get("game") or "ETS2"
    snap["game"] = game
    snap["game_name"] = GAMES.get(game, GAMES["ETS2"])["name"]
    version = snap.get("game_version") or ""
    snap["game_version_label"] = version
    if install:
        snap["installed_dlcs"] = install.get("dlcs", [])
        snap["map_dlcs_installed"] = install.get("map_dlcs", [])
        snap["dlc_count"] = install.get("dlc_count", 0)
        snap["mods_count"] = (install.get("mods") or {}).get("count", 0)
        snap["install_folder"] = install.get("folder", "")
        snap["build_id"] = install.get("build_id", "")
    snap.update(route_map_info(snap))
    snap["trailer_label"] = trailer_label(snap)
    if server:
        snap["server"] = server
    elif not snap.get("server"):
        snap["server"] = "Single player / not detected" \
            if snap.get("sdk_active") else ""
    return snap
