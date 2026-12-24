"""Simulator: fake ETS2 snapshots so Discord embed/RPC can be tested
without the game. Clearly labelled source='simulator' in every log."""
import random

ROUTES = [
    ("Hamburg", "Euro Acres", "Kiel", "Nordic Crown", "Cars", 98),
    ("Berlin", "Tradeaux", "Warsaw", "Agrominta", "Machinery", 572),
    ("Prague", "Stokes", "Vienna", "EuroGoodies", "Electronics", 333),
    ("Munich", "ITCC", "Milan", "Transinet", "Furniture", 590),
    ("Rotterdam", "Port of Rotterdam", "Brussels", "EuroGoodies", "Containers", 173),
]
TRUCKS = ["Scania S", "Volvo FH16", "MAN TGX", "DAF XG+", "Mercedes Actros"]


def fake_job(rng=None):
    rng = rng or random
    src, csrc, dst, cdst, cargo, km = rng.choice(ROUTES)
    income = round(km * rng.uniform(3.2, 5.5))
    return {
        "source": "simulator",
        "city_src": src, "comp_src": csrc, "city_dst": dst, "comp_dst": cdst,
        "cargo": cargo, "truck": rng.choice(TRUCKS),
        "distance_km": km, "income": income,
        "fuel_cost": round(km * 0.32), "fuel_litres": round(km * 0.32 / 1.65, 1),
        "tolls": rng.choice([0, 12, 24, 48]),
        "fines": 0, "damage_pct": rng.choice([0, 0, 0.4, 1.2]),
        "cargo_mass_kg": rng.choice([12000, 18000, 22000]),
        "game": "ETS2", "trailer": "Krone Profi Liner",
        "server": "Simulator", "job_market": "cargo_market",
        "country_src": "Czechia", "country_dst": "Austria",
        "map_dlcs": "Base map", "dlc_count": 0,
        "duration_sec": round(km / rng.uniform(62, 78) * 3600),
        "avg_speed_kmh": round(rng.uniform(62, 78), 1),
        "max_speed_kmh": round(rng.uniform(88, 98), 1),
        "status": "delivered",
    }


def fake_snapshot(progress=0.5):
    job = fake_job(random.Random(7))
    return {
        "sdk_active": True, "paused": False, "on_job": True,
        "is_cargo_loaded": True,
        "flags": {"job_finished": False, "job_cancelled": False,
                  "job_delivered": False, "fined": False,
                  "tollgate": False, "refuel": False},
        "truck_brand": job["truck"].split()[0], "truck_name": job["truck"],
        "cargo": job["cargo"], "city_src": job["city_src"],
        "comp_src": job["comp_src"], "city_dst": job["city_dst"],
        "comp_dst": job["comp_dst"],
        "planned_distance_km": job["distance_km"],
        "job_income": job["income"], "cargo_mass_kg": 18000,
        "cargo_damage": 0.012, "speed_kmh": 82, "fuel_litres": 420,
        "fuel_capacity_litres": 600,
        "odometer_km": 125430, "x": 12000.0 + progress * 5000.0,
        "y": 40.0, "z": -8000.0 + progress * 3000.0, "heading": 90.0,
        "route_distance_km": job["distance_km"] * (1 - progress),
        "game": "ETS2", "game_version": "1.50", "plugin_revision": 12,
        "truck_id": "scania.s", "cargo_id": "electronics",
        "city_src_id": "prague", "city_dst_id": "vienna",
        "comp_src_id": "stokes", "comp_dst_id": "eurogoodies",
        "job_market": "cargo_market", "special_job": False,
        "speed_limit_kmh": 90, "engine_rpm": 1250, "gear_dashboard": 12,
        "engine_on": True, "electric_on": True, "park_brake": False,
        "trailer": {"attached": True, "brand": "Krone",
                    "name": "Profi Liner", "body_type": "curtainsider",
                    "chain_type": "single", "license_plate": "HD 2026",
                    "cargo_damage": 0.012, "wear_body": 0.03,
                    "wheel_count": 6},
        "trailers": [], "server": "Simulator",
        "delivered_revenue": 0, "delivered_distance_km": 0,
        "delivered_cargo_damage": 0, "cancelled_penalty": 0,
        "fine_amount": 0, "tollgate_pay_amount": 0,
    }
