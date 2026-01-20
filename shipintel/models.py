from datetime import datetime
from enum import Enum
from pydantic import BaseModel


class AlertType(str, Enum):
    IMPOSSIBLE_SPEED = "impossible_speed"
    POSITION_ON_LAND = "position_on_land"
    HEADING_INCONSISTENCY = "heading_inconsistency"


class Position(BaseModel):
    mmsi: str
    timestamp: datetime
    latitude: float
    longitude: float
    speed: float | None = None
    heading: float | None = None
    course: float | None = None

    class Config:
        frozen = True


class Ship(BaseModel):
    mmsi: str
    name: str | None = None
    ship_type: str | None = None
    flag: str | None = None
    imo: str | None = None


class Alert(BaseModel):
    mmsi: str
    alert_type: AlertType
    timestamp: datetime
    description: str
    latitude: float
    longitude: float
    severity: str = "medium"
    metadata: dict = {}
