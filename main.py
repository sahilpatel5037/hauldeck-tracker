#!/usr/bin/env python3
"""HaulDeck Tracker - ETS2 auto job logger + Discord embed + Rich Presence.

Run:
  python main.py                  GUI (tkinter)
  python main.py --console        console dashboard
  python main.py --simulate       one fake delivered job (test embed/DB)
  python main.py --test-embed     send a test embed card to your webhook
  python main.py --install-plugin copy scs-telemetry.dll into ETS2
"""
import argparse
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hauldeck import core, simulator
from hauldeck.client import (upload_job, upload_position, test_key,
                             check_update, TRACKER_VERSION, DEFAULT_API)
from hauldeck.installer import install_plugin, auto_install_plugin
from hauldeck.paths import data_dir, resource_path

BASE = data_dir()  # %APPDATA%\HaulDeck Tracker when frozen/installed
CONFIG_PATH = os.path.join(BASE, "config.json")
DEFAULTS = {"driver_name": "", "discord_webhook_url": "",
            "discord_rpc": False,  # private by default: no social live status
            "discord_client_id": "1585518937632673887", "ets2_folder": "",
            "simulator_mode": False, "fuel_price_per_litre": 1.65,
            "starting_mileage_km": 0,
            "rpc_privacy": "private", "details_template": "",
            "state_template": "", "rpc_button_website": False,
            "rpc_button_discord": False, "rpc_status_icons": True,
            "party_current": 0, "party_max": 0, "party_id": "",
            "tracker_api_key": "", "api_base": DEFAULT_API, "auto_start": False,
            "auto_detect": True, "auto_start_tracking": True,
            "live_map_privacy": "private", "live_map_server": "",
            "ats_folder": "", "detect_dlc": True, "detect_mods": True,
            "server_mode": "auto", "units": "metric",
            "auto_upload": True, "live_map_interval_sec": 5,
            "speed_limit_warning": True, "job_alerts": True,
            "rpc_show_server": False,
            "rpc_show_trailer": False, "show_dlc_in_job_card": True}


def load_config():
    cfg = dict(DEFAULTS)
    saved = {}
    if os.path.exists(CONFIG_PATH):
        saved = json.load(open(CONFIG_PATH, encoding="utf-8"))
        cfg.update(saved)
    # One-time privacy migration: live status is private by default.
    # Older configs defaulted to public Discord RPC + public live map;
    # turn both private once, then respect whatever the user chooses
    # in Settings afterwards (the flag records that choice was offered).
    changed = False
    if not saved.get("live_status_privacy_v1"):
        cfg.update({"discord_rpc": False, "rpc_privacy": "private",
                    "live_map_privacy": "private",
                    "rpc_button_website": True,
                    "rpc_button_discord": True,
                    "rpc_show_server": False, "rpc_show_trailer": False,
                    "live_status_privacy_v1": True})
        changed = True
    # One-time real-time sync migration: old default was 10 seconds.
    # Move it to 5 once, then respect the user's Settings choice.
    if not saved.get("realtime_sync_v1"):
        if cfg.get("live_map_interval_sec") in (None, 10, "10"):
            cfg["live_map_interval_sec"] = 5
        cfg["realtime_sync_v1"] = True
        changed = True
    # One-time RPC buttons migration: buttons were off by default and
    # never showed on Discord. Turn both on once, then respect choice.
    if not saved.get("rpc_buttons_v1"):
        cfg["rpc_button_website"] = True
        cfg["rpc_button_discord"] = True
        cfg["rpc_buttons_v1"] = True
        changed = True
    if changed:
        try:
            save_config(cfg)
        except Exception:
            pass
    return cfg


def save_config(cfg):
    json.dump(cfg, open(CONFIG_PATH,"w",encoding="utf-8"), indent=2)


PENDING_PATH = os.path.join(BASE, "pending_uploads.json")
_flush_lock = threading.Lock()


def _load_pending():
    try:
        data = json.load(open(PENDING_PATH, encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_pending(items):
    tmp = PENDING_PATH + ".tmp"
    json.dump(items, open(tmp, "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    os.replace(tmp, PENDING_PATH)


def _pending_key(job):
    return (job.get("client_job_id") or
            f"local-{job.get('id')}-{job.get('created_at') or ''}")


def queue_pending_job(job):
    """Queue a completed job for automatic website sync retry."""
    items = _load_pending()
    key = _pending_key(job)
    if any(_pending_key(item) == key for item in items
           if isinstance(item, dict)):
        return False
    items.append(dict(job))
    _save_pending(items)
    return True


def flush_pending_uploads(cfg, log=print):
    """Retry queued completed-job uploads. Safe to call repeatedly:
    the website dedupes by clientJobId, so a lost response cannot
    create a duplicate job or Discord card."""
    if cfg.get("auto_upload", True) is False:
        return 0
    key = (cfg.get("tracker_api_key") or "").strip()
    if not key or key.startswith("PASTE"):
        return 0
    if not _flush_lock.acquire(blocking=False):
        return 0
    try:
        items = _load_pending()
        if not items:
            return 0
        remaining, synced = [], 0
        for job in items:
            if not isinstance(job, dict):
                continue
            try:
                upload_job(job, key, cfg.get("api_base") or DEFAULT_API)
                synced += 1
            except Exception:
                remaining.append(job)
        _save_pending(remaining)
        if synced:
            log(f"Real-time sync: {synced} queued job(s) uploaded "
                f"to HaulDeck website.")
        return synced
    finally:
        _flush_lock.release()


def deliver(job, cfg, log=print):
    job["driver"] = cfg["driver_name"]
    saved = core.save_job(job)
    log(f"Job saved: {saved['city_src']} → {saved['city_dst']} "
        f"profit €{saved['profit']:,.0f} ({saved['stars']}/5 stars, "
        f"+{saved['points']} pts) [{saved['source']}]")
    key=(cfg.get("tracker_api_key") or "").strip()
    if cfg.get("auto_upload", True) is False:
        log("Auto-upload is off in Settings - job saved locally only")
    elif key and not key.startswith("PASTE"):
        try:
            code,out=upload_job(saved,key,cfg.get("api_base") or DEFAULT_API)
            log(f"Uploaded to HaulDeck website (HTTP {code}) job {(out.get('job') or {}).get('id','')}")
        except Exception as e:
            queue_pending_job(saved)
            log(f"Website upload failed: {e} (job saved locally and queued for automatic retry)")
    else:
        queue_pending_job(saved)
        log("No tracker API key - job saved locally and queued; it will sync after you add your key")
    url = cfg.get("discord_webhook_url", "").strip()
    if url and not url.startswith("PASTE"):
        try:
            code = core.post_webhook(url, core.build_embed(saved))
            log(f"Discord job card sent (HTTP {code})")
        except Exception as e:
            log(f"Discord job card failed: {e}")
    else:
        log("No webhook URL in config - skipping Discord card "
            "(see README)")
    return saved


class Tracker:
    """Polls telemetry, detects job start/delivery via flip flags."""

    def __init__(self, cfg, log=print, on_status=None, on_snapshot=None):
        self.cfg, self.log, self.on_status, self.on_snapshot = cfg, log, on_status, on_snapshot
        self.stop_flag = threading.Event()
        self.current = None
        self.rpc = None
        self._mileage_cache = (0.0, None)
        self._last_position_at = 0.0
        self._last_flush_at = 0.0
        self._server_cache = (0.0, "")
        self.online_label = ""  # e.g. HaulMP, set by auto-detect
        self.installs = {}
        self._speed_warned_at = 0.0
        try:
            from hauldeck.gameinfo import find_installs
            self.installs = find_installs(
                cfg.get("ets2_folder", ""), cfg.get("ats_folder", ""),
                include_mods=bool(cfg.get("detect_mods", True)))
            for game, info in self.installs.items():
                if info.get("installed"):
                    log(f"{game} detected: {info['dlc_count']} DLC "
                        f"({len(info['map_dlcs'])} map), "
                        f"{info['mods']['count']} mods, plugin "
                        f"{'installed' if info['plugin_installed'] else 'missing'}")
        except Exception as e:
            log(f"Game/DLC detection skipped: {e}")

    def _enrich(self, snap):
        if not snap:
            return snap
        try:
            from hauldeck.gameinfo import enrich_snapshot, server_from_processes
            from hauldeck import detect as _detect
            game = snap.get("game") or "ETS2"
            # tasklist is slow on Windows; scanning it every telemetry
            # poll starved live speed/fuel updates. Cache for 15s.
            cached_at, server = self._server_cache
            if time.time() - cached_at >= 15:
                server = server_from_processes(
                    _detect.list_processes(),
                    self.cfg.get("server_mode", "auto"),
                    self.cfg.get("live_map_server", "")
                    or self.online_label)
                self._server_cache = (time.time(), server)
            enrich_snapshot(snap, self.installs.get(game), server)
            brand = str(snap.get("truck_brand") or "").strip()
            name = str(snap.get("truck_name") or "").strip()
            snap["truck_label"] = name if brand and name.lower().startswith(
                brand.lower()) else f"{brand} {name}".strip()
        except Exception:
            pass
        return snap

    def _completed_mileage_km(self):
        """Completed mileage for Discord RPC preview.

        Optional configured starting mileage (mileage driven before this
        tracker/local database) plus delivered distance in local tracker
        stats. RPC adds the current job distance driven so far. Cached
        briefly so the 1-second telemetry loop does not query SQLite
        every poll; invalidated after a delivery is saved.
        """
        cached_at, cached = self._mileage_cache
        now = time.time()
        if cached is not None and now - cached_at < 15:
            return cached
        starting = 0.0
        for key in ("starting_mileage_km", "total_mileage_km",
                    "mileage_total_km"):
            try:
                value = float(self.cfg.get(key) or 0)
            except (TypeError, ValueError):
                continue
            if value > 0:
                starting = value
                break
        try:
            stats_km = float(core.stats().get("km") or 0)
        except Exception:
            stats_km = 0.0
        total = max(starting, 0.0) + max(stats_km, 0.0)
        self._mileage_cache = (now, total)
        return total

    def _refresh_mileage(self):
        self._mileage_cache = (0.0, None)
        self._last_position_at = 0.0

    def _send_position(self, snap, simulator=False, force=False):
        """Live position + current job sync (default every 5s)."""
        privacy = str(self.cfg.get("live_map_privacy", "private")).lower()
        if privacy not in ("public", "vtc", "private", "off"):
            privacy = "private"
        if privacy == "off" and not force:
            return
        now = time.time()
        interval = max(int(self.cfg.get("live_map_interval_sec") or 5), 5)
        if not force and now - self._last_position_at < interval:
            return
        key = (self.cfg.get("tracker_api_key") or "").strip()
        if not key or key.startswith("PASTE") or not snap:
            return
        self._last_position_at = now
        def run():
            try:
                upload_position(snap, key, self.cfg.get("api_base") or DEFAULT_API,
                                privacy=privacy,
                                server=self.cfg.get("live_map_server", "") or self.online_label,
                                simulator=simulator)
            except Exception as e:
                self.log(f"Live-map position failed: {e}")
        threading.Thread(target=run, daemon=True).start()

    def _clear_position(self):
        if str(self.cfg.get("live_map_privacy", "private")).lower() == "off":
            return
        key = (self.cfg.get("tracker_api_key") or "").strip()
        if not key or key.startswith("PASTE"):
            return
        try:
            upload_position({"x": 0, "z": 0}, key,
                            self.cfg.get("api_base") or DEFAULT_API,
                            privacy="off", timeout=5)
        except Exception:
            pass

    def _status(self, text):
        if self.on_status:
            self.on_status(text)
        self.log(text)

    def _check_update_async(self):
        def run():
            try:
                found = check_update(self.cfg.get("api_base") or DEFAULT_API)
                if found:
                    latest, url = found
                    self.log(f"Update available: HaulDeck Tracker "
                             f"{latest} (you have {TRACKER_VERSION}). "
                             f"Download: {url}")
            except Exception:
                pass  # offline is fine; never block tracking
        threading.Thread(target=run, daemon=True).start()

    def _flush_pending_async(self):
        threading.Thread(target=flush_pending_uploads,
                         args=(self.cfg, self.log), daemon=True).start()

    def run(self):
        auto_install_plugin(self.cfg, self.log)
        pending = _load_pending()
        if pending:
            self.log(f"Real-time sync: {len(pending)} queued job(s) "
                     f"waiting to upload.")
        self._flush_pending_async()
        self._check_update_async()
        from hauldeck.rpc import Rpc
        if self.cfg.get("discord_rpc", False) and \
                str(self.cfg.get("rpc_privacy", "private")).lower() != "off":
            self.rpc = Rpc(self.cfg.get("discord_client_id"),
                           mileage_provider=self._completed_mileage_km,
                           config=self.cfg)
            if self.rpc.connect():
                self.log(f"Discord presence connected. Rich Presence is on "
                         f"(privacy: {self.rpc.privacy})")
                self.rpc.update_idle(simulator=bool(self.cfg.get("simulator_mode")), force=True)
            else:
                self.log(f"Discord presence off - Discord not reachable "
                         f"({self.rpc.last_error}); tracking continues without it")
                self.rpc = None
        else:
            self.log("Discord presence disabled in settings.")
        try:
            if self.cfg.get("simulator_mode"):
                return self._run_simulator()
            return self._run_telemetry()
        finally:
            self._clear_position()
            if self.rpc:
                self.rpc.close(); self.rpc = None

    def _run_simulator(self):
        self._status("Simulator mode - running a labelled test job (no game).")
        snap = self._enrich(simulator.fake_snapshot(0.2))
        snap["server"] = "Simulator"
        if self.on_snapshot: self.on_snapshot(snap, True)
        if self.rpc:
            self.rpc.update_job(snap, simulator=True, force=True)
            self.log("Discord presence showing simulator job.")
        self._send_position(snap, simulator=True, force=True)
        self.log("Live-map simulator position sent (labelled Simulator).")
        time.sleep(3)
        job = simulator.fake_job()
        deliver(job, self.cfg, self.log)
        self._refresh_mileage()
        if self.rpc:
            self.rpc.update_idle(simulator=True, force=True)
        self._status("Simulator job complete. Check your Discord channel.")

    def _run_telemetry(self):
        """Track until stopped or the game closes (auto-detect mode).

        Starts even before telemetry exists: if ETS2/HaulMP is running but
        the scs-telemetry plugin is missing, say so clearly (and try to
        install a bundled DLL) instead of waiting silently forever.
        """
        from hauldeck import detect
        from hauldeck.telemetry import TelemetryReader
        state = detect.AutoDetect()
        reader = None
        warned_plugin = False
        last_poll = 0.0
        while not self.stop_flag.is_set() and reader is None:
            now = time.time()
            if now - last_poll >= 3:
                last_poll = now
                events = state.poll(now)
                self.online_label = state.online_label
                if "haulmp_online" in events:
                    self._status("HaulMP online detected. Tracking, Discord "
                                 "presence and job logging are automatic.")
                if "plugin_missing" in events and not warned_plugin:
                    warned_plugin = True
                    installed, path = detect.plugin_installed(
                        self.cfg.get("ets2_folder", ""))
                    if installed is False:
                        ok, msg = install_plugin(
                            self.cfg.get("ets2_folder", ""),
                            ats_folder=self.cfg.get("ats_folder", ""))
                        self._status(("Telemetry plugin installed. Restart ETS2 "
                                      "once; everything is automatic after that."
                                      if ok else
                                      "Warning: ETS2 is running but telemetry "
                                      "plugin is missing. Place scs-telemetry.dll "
                                      f"in {path}, then restart ETS2."))
                    else:
                        self._status("Warning: ETS2 detected but no telemetry "
                                     "is arriving. Load into the game world or "
                                     "check the plugin.")
                if "game_closed" in events:
                    self._status("ETS2 closed. Tracking stopped; "
                                 "waiting for the next launch.")
                    if self.on_snapshot: self.on_snapshot(None, False)
                    return
                if not state.active and not getattr(self, "_watch_logged", False):
                    self._watch_logged = True
                    self._status("Watching for ETS2 / HaulMP - "
                                 "tracking starts automatically with the game.")
            try:
                reader = TelemetryReader()
                if not reader.read().get("sdk_active"):
                    reader.close(); reader = None
                    raise RuntimeError("sdk inactive")
            except Exception:
                if self.rpc: self.rpc.update_idle()
                if self.on_snapshot: self.on_snapshot(None, False)
                self.stop_flag.wait(3)
        if reader is None: return
        self._status("ETS2 connected - waiting for a job."
                     + (" (HaulMP online)" if self.online_label else ""))
        prev_flags, fuel_start, fines, tolls = None, None, 0, 0
        low_fuel_warned = False
        eta_warned_for = None
        job_started, speed_sum, speed_n, speed_max = None, 0.0, 0, 0.0
        while not self.stop_flag.is_set():
            try:
                snap = reader.read()
            except Exception as e:
                self._status(f"Telemetry read failed: {e}")
                break
            snap = self._enrich(snap)
            if self.on_snapshot: self.on_snapshot(snap, bool(snap.get("sdk_active")))
            limit = float(snap.get("speed_limit_kmh") or 0)
            if (self.cfg.get("speed_limit_warning", True) and limit > 0
                    and abs(float(snap.get("speed_kmh") or 0)) > limit + 5
                    and time.time() - self._speed_warned_at > 60):
                self._speed_warned_at = time.time()
                self.log(f"Speed warning: {abs(snap['speed_kmh']):.0f} km/h "
                         f"in a {limit:.0f} km/h limit.")
            if self.cfg.get("job_alerts", True) and snap.get("sdk_active"):
                cap = float(snap.get("fuel_capacity_litres") or 0)
                fuel = float(snap.get("fuel_litres") or 0)
                if cap > 0 and fuel / cap < 0.15 and not low_fuel_warned:
                    low_fuel_warned = True
                    self.log(f"Low fuel warning: {fuel:.0f} L left "
                             f"({fuel / cap * 100:.0f}%). Plan a fuel stop.")
                elif cap > 0 and fuel / cap > 0.25:
                    low_fuel_warned = False
                eta = float(snap.get("route_time_s") or 0)
                job_key = (snap.get("city_src"), snap.get("city_dst"),
                           snap.get("cargo"))
                if (snap.get("on_job") and 0 < eta <= 600
                        and eta_warned_for != job_key):
                    eta_warned_for = job_key
                    self.log(f"Delivery soon: about "
                             f"{max(round(eta / 60), 1)} minutes to "
                             f"{snap.get('city_dst') or 'destination'}.")
            # Game closed? sdk drops + process gone (debounced) -> exit so
            # the watcher can auto-start again on next launch.
            now = time.time()
            if now - last_poll >= 5:
                last_poll = now
                events = state.poll(now)
                self.online_label = state.online_label or self.online_label
                if "haulmp_online" in events:
                    self._status("HaulMP online detected.")
                if "game_closed" in events:
                    self._status("ETS2 closed. Tracking stopped; "
                                 "waiting for the next launch.")
                    if self.on_snapshot: self.on_snapshot(None, False)
                    break
            if snap.get("sdk_active"):
                self._send_position(snap)
            if now - self._last_flush_at >= 30:
                self._last_flush_at = now
                self._flush_pending_async()
            flags = snap["flags"]
            if prev_flags is None:
                prev_flags = flags
            # Flip-flag events
            if flags["fined"] != prev_flags["fined"]:
                fines += max(snap["fine_amount"], 0)
            if flags["tollgate"] != prev_flags["tollgate"]:
                tolls += max(snap["tollgate_pay_amount"], 0)
            if snap["on_job"] and self.current is None and snap["cargo"]:
                self.current = dict(snap)
                fuel_start, fines, tolls = snap["fuel_litres"], 0, 0
                job_started, speed_sum, speed_n, speed_max = time.time(), 0.0, 0, 0.0
                self._status(f"Job started: {snap['city_src']} → "
                             f"{snap['city_dst']} ({snap['cargo']})")
            if self.current and snap.get("sdk_active"):
                spd = abs(float(snap.get("speed_kmh") or 0))
                if spd > 1:  # moving samples only, for a real average
                    speed_sum += spd; speed_n += 1; speed_max = max(speed_max, spd)
            if self.rpc:
                if self.current:
                    self.rpc.update_job(snap)
                else:
                    self.rpc.update_idle(snap)
            if flags["job_delivered"] != prev_flags["job_delivered"] \
                    and self.current:
                c = self.current
                fuel_used = max((fuel_start or 0) - snap["fuel_litres"], 0)
                deliver({
                    "source": "telemetry",
                    "city_src": c["city_src"], "comp_src": c["comp_src"],
                    "city_dst": c["city_dst"], "comp_dst": c["comp_dst"],
                    "cargo": c["cargo"],
                    "truck": f"{c['truck_brand']} {c['truck_name']}".strip(),
                    "distance_km": snap["delivered_distance_km"] or
                                   c["planned_distance_km"],
                    "income": snap["delivered_revenue"] or c["job_income"],
                    "fuel_cost": round(fuel_used *
                                       self.cfg["fuel_price_per_litre"], 2),
                    "tolls": tolls, "fines": fines,
                    "damage_pct": snap["delivered_cargo_damage"] * 100,
                    "cargo_mass_kg": c.get("cargo_mass_kg") or 0,
                    "fuel_litres": round(fuel_used, 1),
                    "duration_sec": round(time.time() - job_started) if job_started else 0,
                    "started_at": round(job_started * 1000) if job_started else 0,
                    "avg_speed_kmh": round(speed_sum / speed_n, 1) if speed_n else 0,
                    "max_speed_kmh": round(speed_max, 1),
                    "server": snap.get("server") or self.online_label,
                    "game": c.get("game") or "ETS2",
                    "trailer": c.get("trailer_label") or "",
                    "job_market": c.get("job_market") or "",
                    "cargo_id": c.get("cargo_id") or "",
                    "country_src": c.get("country_src") or "",
                    "country_dst": c.get("country_dst") or "",
                    "map_dlcs": ", ".join(c.get("map_dlcs_route") or []),
                    "dlc_count": c.get("dlc_count") or 0,
                    "status": "delivered",
                }, self.cfg, self.log)
                self._refresh_mileage()
                self.current = None
                if self.rpc:
                    self.rpc.update_idle(snap, force=True)
            if flags["job_cancelled"] != prev_flags["job_cancelled"] \
                    and self.current:
                self._status("Job cancelled - not logged.")
                self.current = None
            prev_flags = flags
            time.sleep(0.25)  # 4 Hz live speed/fuel
        reader.close()


def gui(cfg):
    from hauldeck.ui import launch
    launch(cfg, core=core, Tracker=Tracker, test_key=test_key,
           default_api=DEFAULT_API, save_config=save_config,
           resource_path=resource_path)

def main():
    ap = argparse.ArgumentParser(description="HaulDeck Tracker")
    ap.add_argument("--console", action="store_true")
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--test-embed", action="store_true")
    ap.add_argument("--install-plugin", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    if args.install_plugin:
        ok, msg = install_plugin(cfg.get("ets2_folder", ""), ats_folder=cfg.get("ats_folder", ""))
        print(("OK: " if ok else "Failed: ") + msg)
        return 0 if ok else 1
    if args.simulate:
        cfg["simulator_mode"] = True
        Tracker(cfg).run()
        return 0
    if args.test_embed:
        cfg["simulator_mode"] = True
        deliver(simulator.fake_job(), cfg)
        return 0
    if args.console:
        # Auto-detect console: wait for ETS2/HaulMP, track, repeat on
        # every launch until Ctrl+C. No manual start needed.
        try:
            while True:
                Tracker(cfg).run()
                if not cfg.get("auto_detect", True):
                    break
                time.sleep(3)
        except KeyboardInterrupt:
            print("HaulDeck Tracker stopped.")
        return 0
    gui(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
