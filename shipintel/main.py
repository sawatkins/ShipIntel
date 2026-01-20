import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.live import Live
from rich.panel import Panel

from .ais_client import AISClient, AISHubClient, MockAISClient
from .database import Database
from .detectors import SpoofingDetector
from .models import Alert

console = Console()


class ShipIntel:
    def __init__(self, client: AISClient, db: Database, alert_log: Path | None = None):
        self.client = client
        self.db = db
        self.detector = SpoofingDetector()
        self.alert_log = alert_log
        self.stats = {"positions": 0, "alerts": 0}

    async def poll(self) -> list[Alert]:
        positions = await self.client.fetch_positions()
        alerts = []

        for position in positions:
            history = self.db.get_recent_positions(position.mmsi, limit=10)
            self.db.save_position(position)
            self.stats["positions"] += 1

            position_alerts = self.detector.analyze(position, history)
            for alert in position_alerts:
                self.db.save_alert(alert)
                self._log_alert(alert)
                alerts.append(alert)
                self.stats["alerts"] += 1

        return alerts

    def _log_alert(self, alert: Alert):
        if self.alert_log:
            with open(self.alert_log, "a") as f:
                f.write(json.dumps(alert.model_dump(), default=str) + "\n")

    def display_alert(self, alert: Alert):
        color = "red" if alert.severity == "high" else "yellow"
        ship = self.db.get_ship(alert.mmsi)
        ship_name = ship.name if ship and ship.name else alert.mmsi

        console.print(Panel(
            f"[bold]{alert.alert_type.value.upper()}[/bold]\n"
            f"Ship: {ship_name} ({alert.mmsi})\n"
            f"Location: {alert.latitude:.4f}, {alert.longitude:.4f}\n"
            f"Time: {alert.timestamp.isoformat()}\n"
            f"{alert.description}",
            title=f"[{color}]ALERT[/{color}]",
            border_style=color,
        ))

    def display_stats(self):
        table = Table(title="ShipIntel Status")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="green")
        table.add_row("Positions Processed", str(self.stats["positions"]))
        table.add_row("Alerts Generated", str(self.stats["alerts"]))
        table.add_row("Ships Tracked", str(len(self.db.get_tracked_mmsis())))
        console.print(table)


async def run(api_key: str | None, poll_interval: int, use_mock: bool, alert_log: Path | None):
    if use_mock:
        client: AISClient = MockAISClient(inject_anomalies=True)
        console.print("[yellow]Running with mock data (anomalies injected)[/yellow]")
    elif api_key:
        client = AISHubClient(api_key)
        console.print("[green]Connected to AISHub API[/green]")
    else:
        console.print("[red]No API key provided. Use --mock for demo mode or set AISHUB_API_KEY[/red]")
        sys.exit(1)

    db = Database()
    intel = ShipIntel(client, db, alert_log)

    console.print(f"[bold blue]ShipIntel[/bold blue] - Cargo Ship Tracking & Spoofing Detection")
    console.print(f"Polling every {poll_interval} seconds. Press Ctrl+C to stop.\n")

    try:
        while True:
            alerts = await intel.poll()
            for alert in alerts:
                intel.display_alert(alert)
            intel.display_stats()
            console.print(f"[dim]Next poll in {poll_interval}s...[/dim]\n")
            await asyncio.sleep(poll_interval)
    except KeyboardInterrupt:
        console.print("\n[yellow]Shutting down...[/yellow]")
    finally:
        await client.close()
        db.close()


def main():
    import argparse

    parser = argparse.ArgumentParser(description="ShipIntel: Cargo Ship Tracking & Spoofing Detection")
    parser.add_argument("--api-key", default=os.environ.get("AISHUB_API_KEY"), help="AISHub API key")
    parser.add_argument("--interval", type=int, default=60, help="Poll interval in seconds")
    parser.add_argument("--mock", action="store_true", help="Use mock data with injected anomalies")
    parser.add_argument("--alert-log", type=Path, help="Path to JSON alert log file")
    args = parser.parse_args()

    asyncio.run(run(args.api_key, args.interval, args.mock, args.alert_log))


if __name__ == "__main__":
    main()
