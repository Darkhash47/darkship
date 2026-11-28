"""Ports in temporarily occupied territories of Ukraine (approximate harbour centres).

Coordinates are indicative and only used to flag "detection in a port area".
Check harbour limits against official sources before operational use.
"""
from __future__ import annotations

from .geo import haversine_m

# key → English / Ukrainian names, centre, radius
OCCUPIED_PORTS = [
    {"key": "sevastopol", "en": "Sevastopol", "uk": "Севастополь", "lat": 44.618, "lon": 33.525, "radius_m": 6000,
     "naval": True},
    {"key": "feodosia", "en": "Feodosia", "uk": "Феодосія", "lat": 45.030, "lon": 35.395, "radius_m": 5000},
    {"key": "kerch", "en": "Kerch", "uk": "Керч", "lat": 45.345, "lon": 36.475, "radius_m": 6000},
    {"key": "berdiansk", "en": "Berdiansk", "uk": "Бердянськ", "lat": 46.750, "lon": 36.790, "radius_m": 5000},
    {"key": "mariupol", "en": "Mariupol", "uk": "Маріуполь", "lat": 47.060, "lon": 37.500, "radius_m": 5000},
    {"key": "skadovsk", "en": "Skadovsk", "uk": "Скадовськ", "lat": 46.115, "lon": 32.910, "radius_m": 4000},
]
PORT_NAMES = {p["key"]: {"en": p["en"], "uk": p["uk"]} for p in OCCUPIED_PORTS}
# Naval bases: warships are not required to transmit AIS, so silence there is not suspicious by itself.
NAVAL_PORTS = {p["key"] for p in OCCUPIED_PORTS if p.get("naval")}


def occupied_port_at(lat: float, lon: float) -> str | None:
    """Key of the occupied port whose area contains the point, or None."""
    for p in OCCUPIED_PORTS:
        if haversine_m(lat, lon, p["lat"], p["lon"]) <= p["radius_m"]:
            return p["key"]
    return None
