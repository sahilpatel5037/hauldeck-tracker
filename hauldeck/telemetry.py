"""HaulDeck Tracker - ETS2 telemetry reader (RenCloud scs-sdk-plugin, Rev 12).

Reads the Windows memory-mapped file "Local\\SCSTelemetry" (32 KB) written by
scs-telemetry.dll. Offsets below are derived from the plugin's public header
scs-telemetry-common.hpp (PLUGIN_REVID 12, zones documented in the header):

  Zone 1  offset 0     sdkActive(0), paused(4), time(8, u64)...
  Zone 2  offset 40    uints: plannedDistanceKm(100), job times(440..)
  Zone 4  offset 700   floats: cargoMass(748), speed(948), fuel(1000),
                       odometer(1056), routeDistance(1060),
                       jobDeliveredCargoDamage(1456),
                       jobDeliveredDistanceKm(1460), cargoDamage(1468)
                       (verified field-by-field against the V.1.12.1
                       scs-telemetry-common.hpp struct layout)
  Zone 5  offset 1500  bools: isCargoLoaded(1564)
  Zone 9  offset 2300  strings (64 bytes each): truckBrand(2364),
                       truckName(2492), cargo(2620), cityDst(2748),
                       compDst(2876), citySrc(3004), compSrc(3132)
  Zone 10 offset 4000  jobIncome (u64)
  Zone 11 offset 4200  jobCancelledPenalty, jobDeliveredRevenue,
                       fineAmount, tollgatePayAmount (i64 each)
  Zone 12 offset 4300  special flags: onJob, jobFinished, jobCancelled,
                       jobDelivered, fined, tollgate, ferry, train,
                       refuel, refuelPayed
                       NOTE: event flags are FLIP indicators - they toggle
                       state on each event (onJob is a plain state flag).
"""
import struct

MMF_NAME = r"Local\SCSTelemetry"
MMF_SIZE = 32 * 1024

OFF = {
    "sdk_active": 0, "paused": 4,
    "plugin_revision": 40, "version_major": 44, "version_minor": 48,
    "game_id": 52, "telemetry_major": 56, "telemetry_minor": 60,
    "time_abs": 64, "gears": 68, "time_abs_delivery": 88,
    "max_trailer_count": 92, "unit_count": 96,
    "planned_distance_km": 100,
    "rest_stop": 500, "gear": 504, "gear_dashboard": 508,
    "job_delivered_xp": 640, "scale": 700, "fuel_capacity": 704,
    "adblue_capacity": 712, "engine_rpm_max": 740,
    "job_delivered_delivery_time": 440,
    "job_starting_time": 444, "job_finished_time": 448,
    "cargo_mass": 748,
    "speed_ms": 948, "engine_rpm": 952, "cruise_speed_ms": 988,
    "fuel": 1000, "fuel_avg_consumption": 1004, "fuel_range": 1008,
    "adblue": 1012, "wear_engine": 1036, "wear_transmission": 1040,
    "wear_cabin": 1044, "wear_chassis": 1048, "wear_wheels": 1052,
    "speed_limit_ms": 1068,
    "odometer": 1056, "route_distance_m": 1060, "route_time_s": 1064,
    "job_delivered_cargo_damage": 1456,
    "job_delivered_distance_km": 1460,
    "cargo_damage": 1468,
    "is_cargo_loaded": 1564, "special_job": 1565, "park_brake": 1566,
    "motor_brake": 1567, "fuel_warning": 1570, "electric": 1575,
    "engine_on": 1576, "wipers": 1577, "lights_parking": 1582,
    "lights_low": 1583, "lights_high": 1584, "lights_beacon": 1585,
    "cruise_control": 1589, "autopark_used": 1613, "autoload_used": 1614,
    "truck_brand_id": 2300, "truck_brand": 2364, "truck_id": 2428,
    "truck_name": 2492, "cargo_id": 2556, "cargo": 2620,
    "city_dst_id": 2684, "city_dst": 2748, "comp_dst_id": 2812,
    "comp_dst": 2876, "city_src_id": 2940, "city_src": 3004,
    "comp_src_id": 3068, "comp_src": 3132, "shifter_type": 3196,
    "truck_plate": 3212, "truck_plate_country_id": 3276,
    "truck_plate_country": 3340, "job_market": 3404, "fine_offence": 3436,
    "ferry_src": 3468, "ferry_dst": 3532, "train_src": 3724,
    "train_dst": 3788,
    "job_income": 4000,
    "job_cancelled_penalty": 4200, "job_delivered_revenue": 4208,
    "fine_amount": 4216, "tollgate_pay_amount": 4224,
    "ferry_pay_amount": 4232, "train_pay_amount": 4240,
    "coordinate_x": 2200, "coordinate_y": 2208, "coordinate_z": 2216,
    "rotation_x": 2224, "rotation_y": 2232, "rotation_z": 2240,
    "on_job": 4300, "job_finished": 4301, "job_cancelled": 4302,
    "job_delivered": 4303, "fined": 4304, "tollgate": 4305,
    "ferry": 4306, "train": 4307, "refuel": 4308, "refuel_payed": 4309,
}
STRING_SIZE = 64


def _s(buf, off, size=STRING_SIZE):
    raw = bytes(buf[off:off + size])
    return raw.split(b"\x00", 1)[0].decode("utf-8", "replace").strip()


def _f(buf, off):
    value = struct.unpack_from("<f", buf, off)[0]
    # Shared memory can briefly hold NaN/inf while the game loads;
    # never let that reach the UI, RPC or website sync.
    return value if value == value and abs(value) != float("inf") else 0.0


def _u(buf, off):
    return struct.unpack_from("<I", buf, off)[0]


def _q(buf, off):
    return struct.unpack_from("<q", buf, off)[0]


def _d(buf, off):
    return struct.unpack_from("<d", buf, off)[0]


def _uq(buf, off):
    return struct.unpack_from("<Q", buf, off)[0]


TRAILER_BASE = 6000
TRAILER_SIZE = 1560


def _trailer(buf, index):
    """One scsTrailer_t (1560 bytes) from zone 14 at offset 6000."""
    base = TRAILER_BASE + index * TRAILER_SIZE
    if len(buf) < base + TRAILER_SIZE:
        return None
    s = lambda off: _s(buf, base + off)
    return {
        "index": index,
        "attached": bool(buf[base + 80]),
        "wheel_count": _u(buf, base + 148),
        "cargo_damage": _f(buf, base + 152),
        "wear_chassis": _f(buf, base + 156),
        "wear_wheels": _f(buf, base + 160),
        "wear_body": _f(buf, base + 164),
        "id": s(920), "cargo_accessory_id": s(984), "body_type": s(1048),
        "brand_id": s(1112), "brand": s(1176), "name": s(1240),
        "chain_type": s(1304), "license_plate": s(1368),
        "license_plate_country": s(1432),
        "license_plate_country_id": s(1496),
    }


def parse(buf):
    """Parse one snapshot (bytes-like, >= 4400 bytes) into a dict."""
    game_id = _u(buf, OFF["game_id"])
    trailers = []
    count = min(max(_u(buf, OFF["unit_count"]), 0), 10)
    for i in range(count):
        t = _trailer(buf, i)
        if t and (t["attached"] or t["brand"] or t["name"] or t["body_type"]):
            trailers.append(t)
    primary = next((t for t in trailers if t["attached"]),
                   trailers[0] if trailers else {})
    substances = []
    if len(buf) >= 6000:
        for i in range(25):
            name = _s(buf, 4400 + i * STRING_SIZE)
            if name:
                substances.append(name)
    return {
        "game": {1: "ETS2", 2: "ATS"}.get(game_id, ""),
        "game_id": game_id,
        "game_version": (f"{_u(buf, OFF['version_major'])}."
                         f"{_u(buf, OFF['version_minor'])}")
                        if _u(buf, OFF["version_major"]) else "",
        "plugin_revision": _u(buf, OFF["plugin_revision"]),
        "telemetry_version": (f"{_u(buf, OFF['telemetry_major'])}."
                              f"{_u(buf, OFF['telemetry_minor'])}"),
        "time_abs_min": _u(buf, OFF["time_abs"]),
        "delivery_time_abs_min": _u(buf, OFF["time_abs_delivery"]),
        "rest_stop_min": struct.unpack_from("<i", buf, OFF["rest_stop"])[0],
        "gear": struct.unpack_from("<i", buf, OFF["gear"])[0],
        "gear_dashboard": struct.unpack_from(
            "<i", buf, OFF["gear_dashboard"])[0],
        "gears_total": _u(buf, OFF["gears"]),
        "max_trailer_count": _u(buf, OFF["max_trailer_count"]),
        "unit_count": count,
        "map_scale": _f(buf, OFF["scale"]),
        "fuel_capacity_litres": _f(buf, OFF["fuel_capacity"]),
        "adblue_capacity_litres": _f(buf, OFF["adblue_capacity"]),
        "adblue_litres": _f(buf, OFF["adblue"]),
        "engine_rpm": _f(buf, OFF["engine_rpm"]),
        "engine_rpm_max": _f(buf, OFF["engine_rpm_max"]),
        "cruise_speed_kmh": _f(buf, OFF["cruise_speed_ms"]) * 3.6,
        "speed_limit_kmh": _f(buf, OFF["speed_limit_ms"]) * 3.6,
        "fuel_range_km": _f(buf, OFF["fuel_range"]),
        "fuel_avg_consumption": _f(buf, OFF["fuel_avg_consumption"]),
        "wear": {"engine": _f(buf, OFF["wear_engine"]),
                 "transmission": _f(buf, OFF["wear_transmission"]),
                 "cabin": _f(buf, OFF["wear_cabin"]),
                 "chassis": _f(buf, OFF["wear_chassis"]),
                 "wheels": _f(buf, OFF["wear_wheels"])},
        "special_job": bool(buf[OFF["special_job"]]),
        "park_brake": bool(buf[OFF["park_brake"]]),
        "engine_on": bool(buf[OFF["engine_on"]]),
        "electric_on": bool(buf[OFF["electric"]]),
        "cruise_control": bool(buf[OFF["cruise_control"]]),
        "lights": {"parking": bool(buf[OFF["lights_parking"]]),
                   "low_beam": bool(buf[OFF["lights_low"]]),
                   "high_beam": bool(buf[OFF["lights_high"]]),
                   "beacon": bool(buf[OFF["lights_beacon"]])},
        "truck_brand_id": _s(buf, OFF["truck_brand_id"]),
        "truck_id": _s(buf, OFF["truck_id"]),
        "cargo_id": _s(buf, OFF["cargo_id"]),
        "city_src_id": _s(buf, OFF["city_src_id"]),
        "city_dst_id": _s(buf, OFF["city_dst_id"]),
        "comp_src_id": _s(buf, OFF["comp_src_id"]),
        "comp_dst_id": _s(buf, OFF["comp_dst_id"]),
        "shifter_type": _s(buf, OFF["shifter_type"], 16),
        "truck_plate": _s(buf, OFF["truck_plate"]),
        "truck_plate_country": _s(buf, OFF["truck_plate_country"]),
        "job_market": _s(buf, OFF["job_market"], 32),
        "fine_offence": _s(buf, OFF["fine_offence"], 32),
        "ferry_src": _s(buf, OFF["ferry_src"]),
        "ferry_dst": _s(buf, OFF["ferry_dst"]),
        "train_src": _s(buf, OFF["train_src"]),
        "train_dst": _s(buf, OFF["train_dst"]),
        "ferry_pay_amount": _q(buf, OFF["ferry_pay_amount"]),
        "train_pay_amount": _q(buf, OFF["train_pay_amount"]),
        "delivered_xp": struct.unpack_from(
            "<i", buf, OFF["job_delivered_xp"])[0],
        "trailers": trailers,
        "trailer": primary,
        "substances": substances,
        "sdk_active": bool(buf[OFF["sdk_active"]]),
        "paused": bool(buf[OFF["paused"]]),
        "on_job": bool(buf[OFF["on_job"]]),
        "is_cargo_loaded": bool(buf[OFF["is_cargo_loaded"]]),
        "flags": {k: bool(buf[OFF[k]]) for k in
                  ("job_finished", "job_cancelled", "job_delivered",
                   "fined", "tollgate", "ferry", "train", "refuel")},
        "truck_brand": _s(buf, OFF["truck_brand"]),
        "truck_name": _s(buf, OFF["truck_name"]),
        "cargo": _s(buf, OFF["cargo"]),
        "city_src": _s(buf, OFF["city_src"]),
        "comp_src": _s(buf, OFF["comp_src"]),
        "city_dst": _s(buf, OFF["city_dst"]),
        "comp_dst": _s(buf, OFF["comp_dst"]),
        "planned_distance_km": _u(buf, OFF["planned_distance_km"]),
        "job_income": _uq(buf, OFF["job_income"]),
        "cargo_mass_kg": _f(buf, OFF["cargo_mass"]),
        "cargo_damage": _f(buf, OFF["cargo_damage"]),
        "speed_kmh": _f(buf, OFF["speed_ms"]) * 3.6,
        "x": _d(buf, OFF["coordinate_x"]), "y": _d(buf, OFF["coordinate_y"]),
        "z": _d(buf, OFF["coordinate_z"]),
        "heading": (_d(buf, OFF["rotation_x"]) * 360.0) % 360.0,
        "fuel_litres": _f(buf, OFF["fuel"]),
        "odometer_km": _f(buf, OFF["odometer"]),
        "route_distance_km": _f(buf, OFF["route_distance_m"]) / 1000.0,
        "route_time_s": _f(buf, OFF["route_time_s"]),
        "delivered_revenue": _q(buf, OFF["job_delivered_revenue"]),
        "delivered_distance_km": _f(buf, OFF["job_delivered_distance_km"]),
        "delivered_cargo_damage": _f(buf, OFF["job_delivered_cargo_damage"]),
        "cancelled_penalty": _q(buf, OFF["job_cancelled_penalty"]),
        "fine_amount": _q(buf, OFF["fine_amount"]),
        "tollgate_pay_amount": _q(buf, OFF["tollgate_pay_amount"]),
    }


class TelemetryReader:
    """Windows shared-memory reader. Raises RuntimeError off Windows /
    when the game (with plugin) is not running."""

    def __init__(self):
        import mmap
        # tagname opens the existing named mapping created by the DLL.
        self._mm = mmap.mmap(-1, MMF_SIZE, tagname=MMF_NAME,
                             access=mmap.ACCESS_READ)

    def read(self):
        self._mm.seek(0)
        return parse(self._mm.read(MMF_SIZE))

    def close(self):
        self._mm.close()
