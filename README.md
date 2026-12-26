# HaulDeck Tracker — Windows desktop tracker

Automatic ETS2 job logging for https://hauldeck.pages.dev — Every haul. One deck.

## Install (5 minutes)
1. Download `HaulDeck-Tracker.exe` from the website Download page and run it.
2. **Telemetry plugin (automatic):** the open-source `scs-telemetry.dll`
   (RenCloud scs-sdk-plugin V.1.12.1, MIT licensed, see
   THIRD_PARTY_LICENSES.txt) is bundled with the tracker and auto-installs
   into every detected ETS2/ATS `bin\win_x64\plugins\` folder on first
   start. An existing plugin is left unchanged. If ETS2 was already
   running, restart it once after the first install and accept the plugin
   prompt if the game shows one.
3. **Tracker key:** log in at https://hauldeck.pages.dev → Settings →
   Desktop tracker → Generate tracker key. Copy it (shown once).
4. Run the tracker: double-click `run-hauldeck.bat` (needs Python 3 from
   python.org, tick "Add to PATH"), or build the .exe (below). Paste the key,
   click **Test key** once. After that nothing to press: **auto-detect is
   ON by default** — open ETS2 (single player, SCS online or HaulMP) and
   tracking, Discord RPC, live map and job logging start automatically;
   close the game and tracking stops and waits for the next launch.
   Completed deliveries upload to your HaulDeck profile/VTC and post to
   Discord #job-logs automatically. Position and current job sync to the
   website every 5 seconds; failed job uploads queue and retry
   automatically. The tracker also checks for updates on start and warns
   about low fuel and delivery-soon in the activity log. Toggle in Settings → Auto Detection (`auto_detect`).
5. **Game and DLC page (new in v10):** the tracker detects everything
   automatically - ETS2 and ATS installs (every Steam library), game
   version and Steam build, telemetry plugin status, installed DLC by
   category (map, cargo, trailer, truck/tuning, accessory/paint - read
   from the `dlc_*.scs` packages actually on disk, never guessed), mods
   in your Documents mod folder, current truck and plate, attached
   trailer (brand, model, body, chain type), cargo and cargo ID, job
   market, special-job flag, route countries and which map DLC the
   route uses, and the server/mode (HaulMP auto-detected, or pick
   HaulMP Europe 1/2, SCS Convoy or single player in Settings).
   Completed jobs now carry game, trailer, server, countries and map
   DLC to the website, local database and Discord job card.
6. **Settings** includes everything in one place: auto-detection and
   Windows auto-start, ETS2 and ATS folders with one-click telemetry
   plugin install for both games, DLC/mod detection toggles, server
   detection mode, units, account, fuel price and starting mileage,
   tracking and uploads (auto-upload, live-map interval, speed limit
   warning), Discord presence (privacy, buttons, status icons, server
   and trailer display, text templates with `{trailer}` `{server}`
   `{game}` placeholders, convoy party), live-map privacy and server
   label, optional Discord webhook for job cards, and the simulator
   test. The interface is clean and professional with no emoji.
7. Optional: tick **Auto-start with Windows**. **Live status is private
   by default**: Discord Rich Presence is **off** and live-map privacy is
   **private** until you turn sharing on yourself in Settings - nothing
   about your live driving is posted to social media automatically.
   (Existing installs are migrated to private once on first run of this
   version; after that, your Settings choice is respected.)
   If you enable **Discord Rich Presence** (GUI toggle), while tracking
   your Discord
   profile shows "Driving in ETS2 • From → To" and a state rotating every
   15 seconds between "Cargo • 82 km/h • 250 km left • Mileage 12,345 km"
   and "Truck • Fuel 70% • Damage 1.2% • ETA 3h 25m • €2,850", an elapsed
   timer, the HaulDeck logo, and **HaulDeck Website** / **Join Discord**
   buttons (each toggleable in the GUI / `rpc_button_website`,
   `rpc_button_discord`). Mileage is delivered distance in local tracker
   stats plus distance already driven on the current job; set
   `"starting_mileage_km"` in `config.json` to include earlier mileage.
   Fuel % needs a tank capacity from telemetry/simulator; when unavailable
   it is omitted rather than invented. It uses the HaulDeck Discord
   application (`1585518937632673887`) by default — override with
   `discord_client_id`, or set `"discord_rpc": false` to disable. No bot
   token is used; if Discord is closed tracking continues. Simulator mode
   shows the presence too (labelled Simulator).

   **RPC privacy (GUI dropdown / `"rpc_privacy"`, default `private`):**
   `public` full
   route/cargo; `vtc` full plus a "VTC only" label (Discord itself cannot
   restrict who sees a presence — it is a label, not access control);
   `private` hides route, cargo, truck and income (including inside
   custom templates); `off` sends no presence.

   **Custom templates (`config.json`):** `"details_template"` and
   `"state_template"` support `{from}` `{to}` `{cargo}` `{speed}`
   `{km_left}` `{mileage}` `{truck}`. Example:
   `"details_template": "{from} to {to} in {truck}"`,
   `"state_template": "{cargo} at {speed}, {km_left} left"`.
   A state template replaces the rotating state.

   **Convoy party:** set `"party_current"` / `"party_max"` (GUI fields)
   and optional `"party_id"`; Discord shows party size, and only a
   SHA-256 hash of the party id is sent.

   **Logo/status art assets (app owner, one time):** Discord Developer
   Portal → HaulDeck app → Rich Presence → Art Assets → upload exact
   names **`hauldeck_logo`** (large), **`hauldeck_icon`** (fallback
   small), **`hauldeck_driving`**, **`hauldeck_idle`** and
   **`hauldeck_waiting`** (small status images). Until the status assets
   are uploaded/propagated, set `"rpc_status_icons": false` to fall back
   to `hauldeck_icon`; missing assets are simply omitted by Discord.

## Test without the game
Tick **Simulator mode** (or click Simulator job) — a clearly-labelled fake
delivery is saved locally and uploaded if a key is set, so you can verify the
whole pipeline before driving.

## Windows installer (.exe) — build status, honest
A proper installer is prepared but **must be built on Windows** (PyInstaller
and Inno Setup cannot cross-build a Windows .exe from Linux):

- `HaulDeck-Tracker.spec` — PyInstaller one-file, windowed, amber-H
  `logo.ico`, version info Company **HaulDeck** / Product **HaulDeck
  Tracker** (no personal name), UPX off.
- `installer/HaulDeck-Tracker-Setup.iss` — Inno Setup: installs to
  Program Files, Start Menu + optional Desktop shortcut with the HaulDeck
  logo, uninstaller, optional "start with Windows" task. Your config and
  local jobs live in `%APPDATA%\HaulDeck Tracker` and survive uninstall.
- `.github/workflows/build-tracker.yml` — GitHub Actions `windows-latest`
  builds exe + installer, runs tests, writes `SHA256SUMS.txt`, runs a
  Windows Defender scan step, uploads artifacts. Push this folder to a
  GitHub repo and run the workflow (or run `build-installer.bat` on a
  Windows PC with Python 3.12 + Inno Setup 6).

Until that Windows build is published, use the zip + `run-hauldeck.bat`
above — it is the same tracker code.

## Is it a virus? Safety, honestly
- Source is plain readable Python, **no obfuscation/packing** (UPX off).
- Runtime dependencies: Python standard library + `pypresence` only
  (Discord Rich Presence). No `requests`.
- It reads ETS2 telemetry shared memory, saves jobs locally, and uploads
  only to `hauldeck.pages.dev` with your tracker key (plus your optional
  Discord webhook / Rich Presence). No keylogging, no screen capture.
- **SmartScreen warning:** the exe/installer are not code-signed yet,
  so Windows may show
  "Windows protected your PC" on first run (More info → Run anyway).
  That warning means "unknown publisher", not "virus found" — but only
  run builds whose SHA256 matches the published `SHA256SUMS.txt`, and
  feel free to scan the file with Windows Defender / VirusTotal first.
  We will not fake a publisher name to hide the warning.

## Code signing policy
Code signing is planned as the project grows; releases are built in public on GitHub Actions with published SHA256 checksums.

HaulDeck Tracker is open source (MIT, see LICENSE) and built automatically
by GitHub Actions from this public repository. Only binaries built by that
CI from this source are submitted for signing and published on
hauldeck.pages.dev; locally built binaries are never distributed.

- Committers and reviewers: repository owner (sole maintainer)
- Approvers: repository owner

Privacy policy: this program transfers data only to hauldeck.pages.dev
using the tracker key the user enters, and optionally to a Discord webhook
or Discord Rich Presence if the user enables them. It does not transfer
any other information to other networked systems.
- Verify a download: `certutil -hashfile HaulDeck-Tracker-Setup.exe SHA256`
  and compare with `SHA256SUMS.txt`.

## What it reads
Via the SCS SDK shared memory (`Local\SCSTelemetry`): game and version,
job route/cargo (with IDs), truck, attached trailer, job market, planned
+ delivered distance, income/revenue, fuel and tank capacity, cargo
damage, speed and speed limit, gear, engine state, wear, fines/tolls,
ferry/train. Installed DLC and mods are read from your game folder and
Documents mod folder on your PC. Jobs are also saved locally (`hauldeck_jobs.db/.json`) so nothing
is lost if an upload fails. Your tracker key is stored only in `config.json`
on your PC — never share it; regenerate it in Settings if it leaks.

## Limits (honest v1)
- Windows only for live telemetry (shared memory). Simulator works anywhere.
- Fuel cost is estimated from litres used × `fuel_price_per_litre`.
- If the plugin DLL is missing/wrong version, the tracker shows
  "ETS2 not detected" and keeps waiting.

## Live map (HaulDeck own API)

While tracking, the tracker sends your ETS2 position (x/z, heading, speed,
route, cargo, current-job progress, fuel and damage) to `POST /api/tracker/position` every 5 seconds using your
tracker key. You appear in amber, first, on the website Live Map while the
position is fresh (< 2 minutes). Stopping tracking removes you.

Privacy (GUI "Live map privacy" or `live_map_privacy` in config,
**default `private`**): `public` = everyone, `vtc` = only your VTC
members, `private` = stored but never shown, `off` = nothing sent.
You only appear on the public Live Map if you choose `public`/`vtc`. Optional `live_map_server` labels your
server (e.g. "Europe 1"). Simulator mode sends a labelled Simulator position.

Completed jobs that cannot upload (offline, website error, or no tracker key yet) are queued locally and retried automatically. The website dedupes retries by client job ID, so a lost response does not create a duplicate job.
