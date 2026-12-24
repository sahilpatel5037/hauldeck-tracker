"""Custom Discord Rich Presence for HaulDeck Tracker (pypresence).

Default application is the HaulDeck Discord app; config.json
``discord_client_id`` overrides it. No bot token is used - Rich Presence
talks to the local Discord desktop client only, and every failure
(Discord closed, pypresence missing, IPC error) is swallowed so tracking
never stops because of Discord.

Art assets (upload in Discord Developer Portal -> HaulDeck app ->
Rich Presence -> Art Assets, exact names):
  hauldeck_logo     - large image (tracker logo.png)
  hauldeck_icon     - fallback small image (tracker hauldeck.ico / favicon)
  hauldeck_driving  - small status image while driving / on a job
  hauldeck_idle     - small status image while in game but idle/paused
  hauldeck_waiting  - small status image while waiting for ETS2
Upload all five names. If the three status assets are not uploaded yet,
set ``rpc_status_icons`` to false in config.json to fall back to
``hauldeck_icon``; Discord cannot tell the tracker whether an asset
exists, it simply omits a missing image.
"""
import hashlib
import math
import string
import time

DEFAULT_CLIENT_ID = "1585518937632673887"  # HaulDeck Discord application
LARGE_IMAGE = "hauldeck_logo"
SMALL_IMAGE = "hauldeck_icon"  # fallback
STATUS_IMAGES = {
    "driving": "hauldeck_driving",
    "idle": "hauldeck_idle",
    "waiting": "hauldeck_waiting",
}
PRIVACY_MODES = ("public", "vtc", "private", "off")
ROTATION_INTERVAL = 15.0  # seconds between the two state lines
BUTTONS = [
    {"label": "HaulDeck Website", "url": "https://hauldeck.pages.dev"},
    {"label": "Join Discord", "url": "https://discord.gg/aH4nV8mwhK"},
]
MIN_UPDATE_INTERVAL = 4.0  # seconds; Discord rate-limits presence updates


def _clip(text, limit=128):
    text = str(text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _number(value):
    """Return a finite, non-negative float, or None when unavailable."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _first_number(mapping, keys):
    if not isinstance(mapping, dict):
        return None
    for key in keys:
        number = _number(mapping.get(key))
        if number is not None:
            return number
    return None


def current_job_distance_km(snap):
    """Distance already driven on the current job, in km.

    Telemetry does not expose this directly, so derive it from the planned
    job distance minus the route distance remaining. Explicit snapshot
    values win when a caller/simulator provides them.
    """
    snap = snap or {}
    explicit = _first_number(snap, (
        "current_job_distance_km", "job_distance_km",
        "distance_driven_km", "driven_km",
    ))
    if explicit is not None:
        return explicit
    planned = _number(snap.get("planned_distance_km"))
    km_left = _number(snap.get("route_distance_km"))
    if planned is None or km_left is None:
        return 0.0
    return max(planned - km_left, 0.0)


def mileage_total_km(snap, completed_mileage_km=None, include_current=True):
    """Total mileage to preview in Discord.

    ``completed_mileage_km`` is mileage already completed before the
    current job (tracker stats and/or a configured starting mileage).
    The distance already driven on the current job is added to it. When
    no completed mileage is available, the truck odometer is used as-is
    because it already includes the current job. Returns None rather
    than inventing a mileage when neither source is available.
    """
    snap = snap or {}
    completed = _number(completed_mileage_km)
    if completed is None:
        completed = _first_number(snap, (
            "completed_mileage_km", "mileage_total_km",
            "total_mileage_km", "stats_km", "total_km",
        ))
    if completed is not None:
        current = current_job_distance_km(snap) if include_current else 0.0
        return completed + current
    return _first_number(snap, ("odometer_km", "odometer"))


def _mileage_segment(snap, completed_mileage_km=None, include_current=True):
    mileage = mileage_total_km(
        snap, completed_mileage_km, include_current=include_current)
    if mileage is None:
        return ""
    return f" • Mileage {mileage:,.0f} km"



def normalize_privacy(value):
    mode = str(value or "private").strip().lower().replace("-", "_")
    aliases = {"vtc_only": "vtc", "vtconly": "vtc", "hidden": "private",
               "disabled": "off", "none": "off"}
    mode = aliases.get(mode, mode)
    return mode if mode in PRIVACY_MODES else "private"


def truck_name(snap):
    snap = snap or {}
    truck = str(snap.get("truck") or "").strip()
    if truck:
        return truck
    brand = str(snap.get("truck_brand") or "").strip()
    name = str(snap.get("truck_name") or "").strip()
    if brand and name and not name.lower().startswith(brand.lower()):
        return f"{brand} {name}"
    return name or brand


def _eta_text(snap, km_left, speed):
    seconds = _first_number(snap, ("route_time_s", "eta_seconds",
                                   "navigation_time_s"))
    if seconds is None:
        minutes = _first_number(snap, ("eta_minutes", "route_time_min"))
        seconds = minutes * 60 if minutes is not None else None
    if seconds is None and km_left and speed:
        seconds = km_left / speed * 3600
    if seconds is None:
        return ""
    total_min = int(round(seconds / 60))
    if total_min < 60:
        return f"ETA {total_min} min"
    return f"ETA {total_min // 60}h {total_min % 60:02d}m"


def _fuel_percent(snap):
    pct = _first_number(snap, ("fuel_percent", "fuel_pct"))
    if pct is not None:
        return min(pct, 100.0)
    litres = _number((snap or {}).get("fuel_litres"))
    capacity = _first_number(snap, ("fuel_capacity_litres",
                                    "fuel_capacity", "fuel_tank_litres"))
    if litres is not None and capacity:
        return min(litres / capacity * 100, 100.0)
    return None


def _damage_percent(snap):
    pct = _first_number(snap, ("damage_pct", "cargo_damage_pct",
                               "damage_percent"))
    if pct is not None:
        return min(pct, 100.0)
    frac = _first_number(snap, ("cargo_damage", "damage"))
    if frac is not None:
        return min(frac * 100 if frac <= 1 else frac, 100.0)
    return None


def template_values(snap, completed_mileage_km=None, privacy="private",
                    include_current=True):
    snap = snap or {}
    privacy = normalize_privacy(privacy)
    private = privacy == "private"
    speed = abs(_number(snap.get("speed_kmh")) or 0)
    km_left = _number(snap.get("route_distance_km")) or 0
    mileage = mileage_total_km(snap, completed_mileage_km,
                               include_current=include_current)
    return {
        "from": "" if private else str(snap.get("city_src") or "?"),
        "to": "" if private else str(snap.get("city_dst") or "?"),
        "cargo": "" if private else str(snap.get("cargo") or "Cargo"),
        "speed": f"{speed:.0f} km/h",
        "km_left": f"{km_left:,.0f} km",
        "mileage": f"{mileage:,.0f} km" if mileage is not None else "",
        "truck": "" if private else truck_name(snap),
        "trailer": "" if private else str(snap.get("trailer_label") or ""),
        "server": str(snap.get("server") or ""),
        "game": str(snap.get("game") or "ETS2"),
        "city_src": "" if private else str(snap.get("city_src") or "?"),
        "city_dst": "" if private else str(snap.get("city_dst") or "?"),
    }


def render_template(template, values):
    """Render only documented placeholders; unknown ones stay literal.

    Empty private/missing values are removed along with dangling
    separators/arrows so Private mode never leaks route/cargo via a
    custom template.
    """
    out = []
    for literal, field, spec, conversion in string.Formatter().parse(template):
        out.append(literal)
        if field is None:
            continue
        if field in values:
            out.append(str(values[field]))
        else:
            out.append("{" + field + "}")
    text = "".join(out)
    # Clean separators left by empty values, repeatedly.
    for _ in range(4):
        cleaned = (text.replace("→  ", "→ ").replace(" •  • ", " • ")
                   .replace(" • • ", " • ").strip(" •→-"))
        cleaned = cleaned.replace("→ •", "•").replace("• →", "•")
        if cleaned == text.strip():
            text = cleaned
            break
        text = cleaned
    return " ".join(text.split()) if text else ""


def _buttons(show_website=True, show_discord=True):
    buttons = []
    if show_website:
        buttons.append(dict(BUTTONS[0]))
    if show_discord:
        buttons.append(dict(BUTTONS[1]))
    return buttons


def _party_fields(party_current=None, party_max=None, party_id=None):
    try:
        current = int(party_current or 0)
        maximum = int(party_max or 0)
    except (TypeError, ValueError):
        return {}
    if current < 1 or maximum < current:
        return {}
    raw = str(party_id or "hauldeck-convoy")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return {"party_id": digest, "party_size": [current, maximum]}


def _base_payload(details, state, start, status, simulator=False,
                  show_website=True, show_discord=True,
                  party_current=None, party_max=None, party_id=None,
                  status_icons=True):
    if simulator:
        state = f"Simulator • {state}" if state else "Simulator"
    payload = {
        "details": _clip(details),
        "state": _clip(state),
        "start": int(start),
        "large_image": LARGE_IMAGE,
        "large_text": "HaulDeck — Every haul. One deck.",
        "small_image": STATUS_IMAGES.get(status, SMALL_IMAGE)
                       if status_icons else SMALL_IMAGE,
        "small_text": {"driving": "Driving", "idle": "Idle",
                       "waiting": "Waiting for ETS2"}.get(
                           status, "HaulDeck Tracker"),
    }
    buttons = _buttons(show_website, show_discord)
    if buttons:
        payload["buttons"] = buttons
    payload.update(_party_fields(party_current, party_max, party_id))
    return payload


def job_payload(snap, start, simulator=False, mileage_total_km=None,
                privacy="private", details_template="", state_template="",
                phase=0, show_website=False, show_discord=False,
                party_current=None, party_max=None, party_id=None,
                status_icons=True, show_server=False, show_trailer=False):
    """Presence payload while on a job.

    Privacy: public = full route/cargo; vtc = full plus a "VTC only"
    label; private = route/cargo/truck/income hidden; off = {} (the
    Rpc class clears presence instead of sending).
    State rotates every ROTATION_INTERVAL seconds (phase 0/1):
      0: Cargo • speed • km left • Mileage total
      1: Truck • Fuel % • Damage % • ETA • job income
    A custom state_template replaces the rotating state.
    """
    privacy = normalize_privacy(privacy)
    if privacy == "off":
        return {}
    snap = snap or {}
    values = template_values(snap, mileage_total_km, privacy)
    speed = abs(_number(snap.get("speed_kmh")) or 0)
    km_left = _number(snap.get("route_distance_km")) or 0
    if details_template:
        details = render_template(details_template, values)
    elif privacy == "private":
        details = f"Driving in {values['game']}"
    else:
        details = (f"Driving in {values['game']} • "
                   f"{values['from']} → {values['to']}")
    if privacy == "vtc" and "VTC only" not in details:
        details = f"{details} • VTC only" if details else "VTC only"
    server = values["server"]
    if show_server and server and server != "Simulator" \
            and server not in details and not details_template:
        details = f"{details} • {server}"
    if state_template:
        state = render_template(state_template, values)
    elif int(phase or 0) % 2 == 1:
        parts = []
        if privacy != "private" and values["truck"]:
            parts.append(values["truck"])
        if show_trailer and privacy != "private" and values["trailer"]:
            parts.append(values["trailer"])
        fuel = _fuel_percent(snap)
        if fuel is not None:
            parts.append(f"Fuel {fuel:.0f}%")
        damage = _damage_percent(snap)
        if damage is not None:
            parts.append(f"Damage {damage:.1f}%".replace(".0%", "%"))
        eta = _eta_text(snap, km_left, speed)
        if eta:
            parts.append(eta)
        income = _first_number(snap, ("job_income", "income"))
        if privacy != "private" and income:
            parts.append(f"€{income:,.0f}")
        state = " • ".join(parts) or (
            f"{speed:.0f} km/h • {km_left:,.0f} km left")
    else:
        cargo_part = "" if privacy == "private" else f"{values['cargo']} • "
        state = (f"{cargo_part}{speed:.0f} km/h • {km_left:,.0f} km left"
                 f"{_mileage_segment(snap, mileage_total_km)}")
    return _base_payload(details, state, start, "driving", simulator,
                         show_website, show_discord, party_current,
                         party_max, party_id, status_icons)


def idle_payload(snap, start, simulator=False, mileage_total_km=None,
                 privacy="private", details_template="", state_template="",
                 phase=0, show_website=False, show_discord=False,
                 party_current=None, party_max=None, party_id=None,
                 status_icons=True, show_server=False, show_trailer=False):
    """Presence payload while tracking but not on a job."""
    privacy = normalize_privacy(privacy)
    if privacy == "off":
        return {}
    snap = snap or {}
    values = template_values(snap, mileage_total_km, privacy,
                             include_current=False)
    if snap.get("sdk_active"):
        status = "idle" if snap.get("paused") else "driving"
        speed = abs(_number(snap.get("speed_kmh")) or 0)
        details = f"Driving in {values['game']}"
        state = (f"Free roam • {speed:.0f} km/h"
                 f"{_mileage_segment(snap, mileage_total_km, include_current=False)}")
        if int(phase or 0) % 2 == 1 and not state_template:
            parts = []
            if privacy != "private" and values["truck"]:
                parts.append(values["truck"])
            fuel = _fuel_percent(snap)
            if fuel is not None:
                parts.append(f"Fuel {fuel:.0f}%")
            damage = _damage_percent(snap)
            if damage is not None:
                parts.append(f"Damage {damage:.1f}%".replace(".0%", "%"))
            state = " • ".join(parts) or state
    else:
        status = "waiting"
        details = "HaulDeck Tracker"
        state = (f"Waiting for ETS2 / ATS…"
                 f"{_mileage_segment(snap, mileage_total_km, include_current=False)}")
    if details_template:
        details = render_template(details_template, values) or details
    if state_template:
        state = render_template(state_template, values) or state
    if privacy == "vtc" and "VTC only" not in details:
        details = f"{details} • VTC only"
    return _base_payload(details, state, start, status, simulator,
                         show_website, show_discord, party_current,
                         party_max, party_id, status_icons)

class Rpc:
    """Best-effort Rich Presence; never raises into the tracker loop."""

    def __init__(self, client_id=None, presence_factory=None, clock=time.time,
                 mileage_total_km=None, mileage_provider=None, config=None,
                 privacy=None, details_template=None, state_template=None,
                 show_website=None, show_discord=None,
                 party_current=None, party_max=None, party_id=None,
                 status_icons=None, rotation_interval=ROTATION_INTERVAL):
        cid = str(client_id or "").strip()
        if not cid or cid.startswith("PASTE"):
            cid = DEFAULT_CLIENT_ID
        self.client_id = cid
        self._factory = presence_factory
        self._clock = clock
        # Completed mileage before the current job. A provider lets the
        # tracker refresh this from local stats/config after deliveries.
        self.mileage_total_km = mileage_total_km
        self.mileage_provider = mileage_provider
        cfg = dict(config or {})
        self.privacy = normalize_privacy(
            privacy if privacy is not None else cfg.get(
                "rpc_privacy", cfg.get("discord_rpc_privacy", "private")))
        self.details_template = str(
            details_template if details_template is not None else
            cfg.get("details_template", "") or "")
        self.state_template = str(
            state_template if state_template is not None else
            cfg.get("state_template", "") or "")
        self.show_website = bool(
            show_website if show_website is not None else
            cfg.get("rpc_button_website", False))
        self.show_discord = bool(
            show_discord if show_discord is not None else
            cfg.get("rpc_button_discord", False))
        self.party_current = (party_current if party_current is not None
                              else cfg.get("party_current"))
        self.party_max = party_max if party_max is not None else cfg.get("party_max")
        self.party_id = party_id if party_id is not None else cfg.get("party_id")
        self.status_icons = bool(
            status_icons if status_icons is not None else
            cfg.get("rpc_status_icons", True))
        self.show_server = bool(cfg.get("rpc_show_server", False))
        self.show_trailer = bool(cfg.get("rpc_show_trailer", False))
        self.rotation_interval = max(float(rotation_interval or ROTATION_INTERVAL), 1.0)
        self._cleared_for_off = False
        self.presence = None
        self.start = int(clock())
        self._last_update = 0.0
        self._last_payload = None
        self.last_error = None

    def connect(self):
        """Connect to local Discord. Returns True/False, never raises."""
        if self.privacy == "off":
            self.presence = None
            self.last_error = None
            return False
        try:
            if self._factory is not None:
                self.presence = self._factory(self.client_id)
            else:
                from pypresence import Presence
                self.presence = Presence(self.client_id)
            self.presence.connect()
            self.last_error = None
            return True
        except Exception as e:  # Discord closed / not installed / no pypresence
            self.presence = None
            self.last_error = e
            return False

    def _send(self, payload, force=False):
        if not self.presence:
            return False
        now = self._clock()
        if not force and payload == self._last_payload:
            return True
        if not force and now - self._last_update < MIN_UPDATE_INTERVAL:
            return True  # throttled; next poll sends the fresh values
        try:
            self.presence.update(**payload)
        except Exception as e:
            self.last_error = e
            self.presence = None  # Discord went away; stay graceful
            return False
        self._last_update = now
        self._last_payload = payload
        self.last_error = None
        return True

    def _completed_mileage_km(self, override=None):
        if override is not None:
            return override
        if self.mileage_provider is not None:
            try:
                provided = self.mileage_provider()
            except Exception:
                provided = None
            if isinstance(provided, dict):
                provided = _first_number(provided, (
                    "completed_mileage_km", "mileage_total_km",
                    "total_mileage_km", "km", "total_km",
                ))
            if provided is not None:
                return provided
        return self.mileage_total_km

    def _phase(self):
        elapsed = max(self._clock() - self.start, 0)
        return int(elapsed // self.rotation_interval) % 2

    def _options(self):
        return {
            "privacy": self.privacy,
            "details_template": self.details_template,
            "state_template": self.state_template,
            "phase": self._phase(),
            "show_website": self.show_website,
            "show_discord": self.show_discord,
            "party_current": self.party_current,
            "party_max": self.party_max,
            "party_id": self.party_id,
            "status_icons": self.status_icons,
            "show_server": self.show_server,
            "show_trailer": self.show_trailer,
        }

    def _send_payload(self, payload, force=False):
        if self.privacy == "off" or not payload:
            if self.presence and not self._cleared_for_off:
                try:
                    self.presence.clear()
                except Exception:
                    pass
                self._cleared_for_off = True
            return False
        return self._send(payload, force)

    def update_job(self, snap, simulator=False, force=False,
                   mileage_total_km=None):
        completed = self._completed_mileage_km(mileage_total_km)
        return self._send_payload(
            job_payload(snap, self.start, simulator,
                        mileage_total_km=completed, **self._options()), force)

    def update_idle(self, snap=None, simulator=False, force=False,
                    mileage_total_km=None):
        completed = self._completed_mileage_km(mileage_total_km)
        return self._send_payload(
            idle_payload(snap, self.start, simulator,
                         mileage_total_km=completed, **self._options()), force)

    def close(self):
        if self.presence:
            try:
                self.presence.clear()
            except Exception:
                pass
            try:
                self.presence.close()
            except Exception:
                pass
            self.presence = None
