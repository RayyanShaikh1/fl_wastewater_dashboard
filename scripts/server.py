"""Serve the dashboard and query incident data through SQLite.

Run from the repository root with: python scripts/server.py
"""
import csv
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB = DATA / "incidents.sqlite3"
DB_VERSION = 4
FLOOD_RELATED_TYPES = (
    "Hurricane / tropical storm",
    "Flooding",
    "Storm surge",
    "Heavy rainfall",
)


def county_key(value):
    cleaned = re.sub(r"\s+County$", "", str(value or "").strip(), flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]", "", cleaned.lower())


def county_name_map():
    source = DATA / "fl_wastewater_facilities.geojson"
    with source.open(encoding="utf-8") as handle:
        features = json.load(handle).get("features", [])
    return {
        county_key(properties.get("COUNTY_NAME")): str(
            properties.get("COUNTY_NAME")
        ).strip()
        for feature in features
        if (properties := feature.get("properties") or {}).get("COUNTY_NAME")
    }


def affected_counties(value, canonical_names):
    counties = {}
    for part in re.split(r"[,;]", str(value or "")):
        cleaned = " ".join(part.strip().split())
        key = county_key(cleaned)
        if key and key not in counties:
            counties[key] = canonical_names.get(key, cleaned)
    return counties.values()


def build_database():
    source = DATA / "fdep_pnp_10y.csv"
    if not source.exists():
        raise FileNotFoundError(
            f"Missing {source}. Run `python scripts\\download_data.py` first."
        )
    if DB.exists() and DB.stat().st_mtime >= source.stat().st_mtime:
        connection = sqlite3.connect(DB)
        try:
            if connection.execute("PRAGMA user_version").fetchone()[0] == DB_VERSION:
                return
        finally:
            connection.close()
    with source.open(encoding="utf-8-sig", newline="") as handle:
        records = list(csv.DictReader(handle))
    connection = sqlite3.connect(DB)
    try:
        connection.executescript(
            """
            DROP TABLE IF EXISTS incidents;
            CREATE TABLE incidents (
                object_id INTEGER PRIMARY KEY,
                year INTEGER,
                report_ms INTEGER,
                county TEXT,
                latitude REAL,
                longitude REAL,
                incident_type TEXT,
                gallons_discharged REAL,
                properties TEXT NOT NULL
            );
            CREATE INDEX incidents_year_idx ON incidents(year);
            CREATE INDEX incidents_county_idx ON incidents(county);
            """
        )
        rows = []
        for properties in records:
            report_ms = properties.get("DATE_TIME_OF_REPORT")
            try:
                report_ms = int(report_ms)
                year = datetime.fromtimestamp(
                    report_ms / 1000, tz=timezone.utc
                ).year
            except (TypeError, ValueError, OSError, OverflowError):
                report_ms = None
                year = None
            object_id = properties.get("OBJECTID")
            if object_id is None:
                raise ValueError("An incident record is missing its source OBJECTID.")
            object_id = int(object_id)
            county = str(properties.get("AFFECTED_COUNTIES") or "")
            try:
                longitude = float(properties["longitude"])
                latitude = float(properties["latitude"])
            except (KeyError, TypeError, ValueError):
                longitude = None
                latitude = None
            rows.append(
                (
                    object_id,
                    year,
                    report_ms,
                    county,
                    latitude,
                    longitude,
                    properties.get("incident_type"),
                    properties.get("gallons_discharged"),
                    json.dumps(properties, ensure_ascii=False),
                )
            )
        connection.executemany(
            "INSERT INTO incidents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows
        )
        connection.execute(f"PRAGMA user_version = {DB_VERSION}")
        connection.commit()
    finally:
        connection.close()


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/years":
            self.send_json(
                {
                    "years": [
                        row[0]
                        for row in self.query(
                            "SELECT DISTINCT year FROM incidents "
                            "WHERE year IS NOT NULL ORDER BY year"
                        )
                    ]
                }
            )
            return
        if parsed.path == "/api/summary":
            county_counts = {}
            canonical_names = county_name_map()
            for (properties_json,) in self.query("SELECT properties FROM incidents"):
                properties = json.loads(properties_json)
                for county in affected_counties(
                    properties.get("AFFECTED_COUNTIES"), canonical_names
                ):
                    county_counts[county] = county_counts.get(county, 0) + 1
            self.send_json(
                {
                    "years": [
                        {"year": row[0], "incidents": row[1], "flooding": row[2]}
                        for row in self.query(
                            "SELECT year, COUNT(*), SUM(CASE WHEN incident_type IN "
                            "(?, ?, ?, ?) THEN 1 ELSE 0 END) "
                            "FROM incidents WHERE year IS NOT NULL "
                            "GROUP BY year ORDER BY year",
                            FLOOD_RELATED_TYPES,
                        )
                    ],
                    "counties": [
                        {"county": county, "incidents": count}
                        for county, count in sorted(
                            county_counts.items(), key=lambda item: (-item[1], item[0])
                        )
                    ],
                    "undated_records": self.query(
                        "SELECT COUNT(*) FROM incidents WHERE year IS NULL"
                    )[0][0],
                }
            )
            return
        if parsed.path == "/api/incidents":
            query = parse_qs(parsed.query)
            try:
                start = int(query.get("start", ["1900"])[0])
                end = int(query.get("end", ["2100"])[0])
            except ValueError:
                self.send_error(400, "start and end must be years")
                return
            if start > end:
                start, end = end, start
            rows = self.query(
                "SELECT object_id, properties, latitude, longitude "
                "FROM incidents WHERE year BETWEEN ? AND ? ORDER BY report_ms",
                (start, end),
            )
            features = []
            for object_id, properties, latitude, longitude in rows:
                source = json.loads(properties)
                feature_properties = {
                    "OBJECTID": object_id,
                    "INCIDENT_NUMBER": source.get("INCIDENT_NUMBER"),
                    "INCIDENT_NAME": source.get("INCIDENT_NAME"),
                    "INCIDENT_REPORT": source.get("INCIDENT_REPORT"),
                    "incident_type": source.get("incident_type"),
                    "gallons_discharged": source.get("gallons_discharged"),
                    "FACILITY_NAME": source.get("FACILITY_NAME"),
                    "AFFECTED_COUNTIES": source.get("AFFECTED_COUNTIES"),
                    "DATE_TIME_OF_REPORT": source.get("DATE_TIME_OF_REPORT"),
                }
                features.append(
                    {
                        "type": "Feature",
                        "properties": feature_properties,
                        "geometry": {
                            "type": "Point",
                            "coordinates": [longitude, latitude],
                        },
                    }
                )
            self.send_json({"type": "FeatureCollection", "features": features})
            return
        super().do_GET()

    @staticmethod
    def query(statement, parameters=()):
        connection = sqlite3.connect(DB)
        try:
            return connection.execute(statement, parameters).fetchall()
        finally:
            connection.close()

    def send_json(self, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    try:
        build_database()
        port = int(os.environ.get("DASHBOARD_PORT", "8000"))
        server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
        print(f"Dashboard: http://127.0.0.1:{port}")
        print("Keep this terminal open while using the dashboard. Press Ctrl+C to stop.")
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    except OSError as error:
        print(
            f"Could not start the dashboard server: {error}\n"
            "Try another port, for example: $env:DASHBOARD_PORT='8001'; "
            "python scripts\\server.py",
            file=sys.stderr,
        )
        raise SystemExit(1)
