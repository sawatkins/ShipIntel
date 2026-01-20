import math
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from shapely.geometry import Point
from shapely.prepared import prep

from .models import Position, Alert, AlertType


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    lat1_rad, lon1_rad = math.radians(lat1), math.radians(lon1)
    lat2_rad, lon2_rad = math.radians(lat2), math.radians(lon2)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def calculate_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1_rad, lon1_rad = math.radians(lat1), math.radians(lon1)
    lat2_rad, lon2_rad = math.radians(lat2), math.radians(lon2)
    dlon = lon2_rad - lon1_rad
    x = math.sin(dlon) * math.cos(lat2_rad)
    y = math.cos(lat1_rad) * math.sin(lat2_rad) - math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(dlon)
    bearing = math.atan2(x, y)
    return (math.degrees(bearing) + 360) % 360


def angular_difference(angle1: float, angle2: float) -> float:
    diff = abs(angle1 - angle2) % 360
    return min(diff, 360 - diff)


class Detector(ABC):
    @abstractmethod
    def check(self, current: Position, history: list[Position]) -> Alert | None:
        pass


class ImpossibleSpeedDetector(Detector):
    MAX_SPEED_KNOTS = 50.0
    MIN_TIME_GAP_SECONDS = 30

    def check(self, current: Position, history: list[Position]) -> Alert | None:
        if not history:
            return None

        previous = history[-1]
        time_diff = (current.timestamp - previous.timestamp).total_seconds()

        if time_diff < self.MIN_TIME_GAP_SECONDS:
            return None

        distance_km = haversine_distance(
            previous.latitude, previous.longitude,
            current.latitude, current.longitude
        )
        distance_nm = distance_km / 1.852
        hours = time_diff / 3600
        calculated_speed = distance_nm / hours if hours > 0 else 0

        if calculated_speed > self.MAX_SPEED_KNOTS:
            return Alert(
                mmsi=current.mmsi,
                alert_type=AlertType.IMPOSSIBLE_SPEED,
                timestamp=current.timestamp,
                description=f"Impossible speed detected: {calculated_speed:.1f} knots (max {self.MAX_SPEED_KNOTS})",
                latitude=current.latitude,
                longitude=current.longitude,
                severity="high",
                metadata={
                    "calculated_speed": round(calculated_speed, 2),
                    "distance_nm": round(distance_nm, 2),
                    "time_gap_seconds": round(time_diff, 2),
                    "previous_lat": previous.latitude,
                    "previous_lon": previous.longitude,
                },
            )
        return None


class LandDetector(Detector):
    LAND_POLYGONS = [
        [(49, -6), (49, 2), (59, 2), (59, -6)],
        [(36, -10), (36, 4), (44, 4), (44, -10)],
        [(35, 12), (35, 35), (72, 35), (72, 12)],
        [(50, -1), (50, 1), (53, 1), (53, -1)],
    ]

    def __init__(self):
        from shapely.geometry import Polygon
        self.land_shapes = [prep(Polygon(coords)) for coords in self.LAND_POLYGONS]

    def check(self, current: Position, history: list[Position]) -> Alert | None:
        point = Point(current.latitude, current.longitude)

        for land in self.land_shapes:
            if land.contains(point):
                return Alert(
                    mmsi=current.mmsi,
                    alert_type=AlertType.POSITION_ON_LAND,
                    timestamp=current.timestamp,
                    description=f"Position reported on land at ({current.latitude:.4f}, {current.longitude:.4f})",
                    latitude=current.latitude,
                    longitude=current.longitude,
                    severity="high",
                    metadata={
                        "reported_lat": current.latitude,
                        "reported_lon": current.longitude,
                    },
                )
        return None


class HeadingInconsistencyDetector(Detector):
    MAX_HEADING_DEVIATION = 45.0
    MIN_SPEED_KNOTS = 2.0
    REQUIRED_SAMPLES = 3

    def check(self, current: Position, history: list[Position]) -> Alert | None:
        if len(history) < self.REQUIRED_SAMPLES:
            return None

        if current.heading is None:
            return None

        if current.speed is not None and current.speed < self.MIN_SPEED_KNOTS:
            return None

        recent = history[-self.REQUIRED_SAMPLES:]
        deviations = []

        for i in range(1, len(recent)):
            prev, curr = recent[i - 1], recent[i]
            calculated_bearing = calculate_bearing(
                prev.latitude, prev.longitude,
                curr.latitude, curr.longitude
            )
            if curr.heading is not None:
                deviation = angular_difference(curr.heading, calculated_bearing)
                deviations.append(deviation)

        if not deviations:
            return None

        prev = recent[-1]
        calculated_bearing = calculate_bearing(
            prev.latitude, prev.longitude,
            current.latitude, current.longitude
        )
        current_deviation = angular_difference(current.heading, calculated_bearing)
        deviations.append(current_deviation)

        avg_deviation = sum(deviations) / len(deviations)

        if avg_deviation > self.MAX_HEADING_DEVIATION:
            return Alert(
                mmsi=current.mmsi,
                alert_type=AlertType.HEADING_INCONSISTENCY,
                timestamp=current.timestamp,
                description=f"Heading inconsistency: avg {avg_deviation:.1f}° deviation from movement direction",
                latitude=current.latitude,
                longitude=current.longitude,
                severity="medium",
                metadata={
                    "reported_heading": current.heading,
                    "calculated_bearing": round(calculated_bearing, 2),
                    "average_deviation": round(avg_deviation, 2),
                    "deviations": [round(d, 2) for d in deviations],
                },
            )
        return None


class SpoofingDetector:
    def __init__(self):
        self.detectors: list[Detector] = [
            ImpossibleSpeedDetector(),
            LandDetector(),
            HeadingInconsistencyDetector(),
        ]

    def analyze(self, current: Position, history: list[Position]) -> list[Alert]:
        alerts = []
        for detector in self.detectors:
            alert = detector.check(current, history)
            if alert:
                alerts.append(alert)
        return alerts
