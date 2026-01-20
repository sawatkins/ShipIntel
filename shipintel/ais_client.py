import random
from datetime import datetime, timezone
from abc import ABC, abstractmethod

import httpx

from .models import Position, Ship


class AISClient(ABC):
    @abstractmethod
    async def fetch_positions(self) -> list[Position]:
        pass

    @abstractmethod
    async def fetch_ship_info(self, mmsi: str) -> Ship | None:
        pass


class AISHubClient(AISClient):
    BASE_URL = "https://data.aishub.net/ws.php"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=30)

    async def fetch_positions(self) -> list[Position]:
        params = {
            "username": self.api_key,
            "format": "1",
            "output": "json",
            "compress": "0",
        }
        response = await self.client.get(self.BASE_URL, params=params)
        response.raise_for_status()
        data = response.json()

        positions = []
        for record in data.get("records", []):
            try:
                positions.append(Position(
                    mmsi=str(record["MMSI"]),
                    timestamp=datetime.fromtimestamp(record["TIME"], tz=timezone.utc),
                    latitude=float(record["LATITUDE"]),
                    longitude=float(record["LONGITUDE"]),
                    speed=float(record["SPEED"]) / 10.0 if record.get("SPEED") else None,
                    heading=float(record["HEADING"]) if record.get("HEADING") != 511 else None,
                    course=float(record["COURSE"]) / 10.0 if record.get("COURSE") else None,
                ))
            except (KeyError, ValueError):
                continue
        return positions

    async def fetch_ship_info(self, mmsi: str) -> Ship | None:
        return Ship(mmsi=mmsi)

    async def close(self):
        await self.client.aclose()


class MockAISClient(AISClient):
    SAMPLE_SHIPS = [
        ("211234567", "ATLANTIC VOYAGER", "cargo"),
        ("212345678", "PACIFIC TRADER", "cargo"),
        ("213456789", "NORTHERN STAR", "tanker"),
        ("214567890", "SOUTHERN WIND", "cargo"),
        ("215678901", "EASTERN SPIRIT", "container"),
    ]

    def __init__(self, inject_anomalies: bool = True):
        self.inject_anomalies = inject_anomalies
        self.ship_positions: dict[str, tuple[float, float]] = {
            mmsi: (random.uniform(30, 60), random.uniform(-10, 30))
            for mmsi, _, _ in self.SAMPLE_SHIPS
        }

    async def fetch_positions(self) -> list[Position]:
        positions = []
        now = datetime.now(timezone.utc)

        for mmsi, name, ship_type in self.SAMPLE_SHIPS:
            lat, lon = self.ship_positions[mmsi]

            if self.inject_anomalies and mmsi == "211234567" and random.random() < 0.3:
                lat += random.uniform(5, 10)
                lon += random.uniform(5, 10)
            elif self.inject_anomalies and mmsi == "212345678" and random.random() < 0.2:
                lat, lon = 51.5074, -0.1278
            else:
                lat += random.uniform(-0.01, 0.01)
                lon += random.uniform(-0.01, 0.01)

            self.ship_positions[mmsi] = (lat, lon)

            heading = random.uniform(0, 360)
            course = heading + random.uniform(-10, 10)
            if self.inject_anomalies and mmsi == "213456789" and random.random() < 0.25:
                course = (heading + random.uniform(90, 180)) % 360

            positions.append(Position(
                mmsi=mmsi,
                timestamp=now,
                latitude=lat,
                longitude=lon,
                speed=random.uniform(5, 20),
                heading=heading,
                course=course,
            ))

        return positions

    async def fetch_ship_info(self, mmsi: str) -> Ship | None:
        for ship_mmsi, name, ship_type in self.SAMPLE_SHIPS:
            if ship_mmsi == mmsi:
                return Ship(mmsi=mmsi, name=name, ship_type=ship_type)
        return None

    async def close(self):
        pass
