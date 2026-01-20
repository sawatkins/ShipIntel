import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import Position, Ship, Alert


class Database:
    def __init__(self, db_path: str | Path = "shipintel.db"):
        self.db_path = Path(db_path)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mmsi TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                speed REAL,
                heading REAL,
                course REAL,
                UNIQUE(mmsi, timestamp)
            );

            CREATE TABLE IF NOT EXISTS ships (
                mmsi TEXT PRIMARY KEY,
                name TEXT,
                ship_type TEXT,
                flag TEXT,
                imo TEXT
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mmsi TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                description TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                severity TEXT DEFAULT 'medium',
                metadata TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_positions_mmsi ON positions(mmsi);
            CREATE INDEX IF NOT EXISTS idx_positions_timestamp ON positions(timestamp);
            CREATE INDEX IF NOT EXISTS idx_alerts_mmsi ON alerts(mmsi);
        """)
        self.conn.commit()

    def save_position(self, position: Position) -> bool:
        try:
            self.conn.execute("""
                INSERT OR IGNORE INTO positions (mmsi, timestamp, latitude, longitude, speed, heading, course)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                position.mmsi,
                position.timestamp.isoformat(),
                position.latitude,
                position.longitude,
                position.speed,
                position.heading,
                position.course,
            ))
            self.conn.commit()
            return True
        except sqlite3.Error:
            return False

    def save_ship(self, ship: Ship):
        self.conn.execute("""
            INSERT OR REPLACE INTO ships (mmsi, name, ship_type, flag, imo)
            VALUES (?, ?, ?, ?, ?)
        """, (ship.mmsi, ship.name, ship.ship_type, ship.flag, ship.imo))
        self.conn.commit()

    def save_alert(self, alert: Alert):
        import json
        self.conn.execute("""
            INSERT INTO alerts (mmsi, alert_type, timestamp, description, latitude, longitude, severity, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            alert.mmsi,
            alert.alert_type.value,
            alert.timestamp.isoformat(),
            alert.description,
            alert.latitude,
            alert.longitude,
            alert.severity,
            json.dumps(alert.metadata),
        ))
        self.conn.commit()

    def get_recent_positions(self, mmsi: str, limit: int = 10) -> list[Position]:
        cursor = self.conn.execute("""
            SELECT * FROM positions WHERE mmsi = ? ORDER BY timestamp DESC LIMIT ?
        """, (mmsi, limit))
        positions = []
        for row in cursor.fetchall():
            positions.append(Position(
                mmsi=row["mmsi"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                latitude=row["latitude"],
                longitude=row["longitude"],
                speed=row["speed"],
                heading=row["heading"],
                course=row["course"],
            ))
        return list(reversed(positions))

    def get_last_position(self, mmsi: str) -> Position | None:
        cursor = self.conn.execute("""
            SELECT * FROM positions WHERE mmsi = ? ORDER BY timestamp DESC LIMIT 1
        """, (mmsi,))
        row = cursor.fetchone()
        if not row:
            return None
        return Position(
            mmsi=row["mmsi"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            latitude=row["latitude"],
            longitude=row["longitude"],
            speed=row["speed"],
            heading=row["heading"],
            course=row["course"],
        )

    def get_ship(self, mmsi: str) -> Ship | None:
        cursor = self.conn.execute("SELECT * FROM ships WHERE mmsi = ?", (mmsi,))
        row = cursor.fetchone()
        if not row:
            return None
        return Ship(
            mmsi=row["mmsi"],
            name=row["name"],
            ship_type=row["ship_type"],
            flag=row["flag"],
            imo=row["imo"],
        )

    def get_tracked_mmsis(self) -> set[str]:
        cursor = self.conn.execute("SELECT DISTINCT mmsi FROM positions")
        return {row["mmsi"] for row in cursor.fetchall()}

    def close(self):
        self.conn.close()
