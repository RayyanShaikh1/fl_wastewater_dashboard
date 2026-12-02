"""Build compact static data assets for GitHub Pages.

Run after scripts/download_data.py:
    python scripts/build_pages_data.py
"""
import argparse
import csv
import json
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DEFAULT_OUTPUT = DATA / "pages"
FLOOD_RELATED_TYPES = {
    "Hurricane / tropical storm",
    "Flooding",
    "Storm surge",
    "Heavy rainfall",
}
INCIDENT_FIELDS = (
    "OBJECTID",
    "INCIDENT_NUMBER",
    "INCIDENT_NAME",
    "INCIDENT_REPORT",
    "DATE_TIME_OF_REPORT",
    "FACILITY_NAME",
    "AFFECTED_COUNTIES",
    "incident_type",
    "gallons_discharged",
)


def build_pages_data(output_dir=DEFAULT_OUTPUT):
    source_csv = DATA / "fdep_pnp_10y.csv"
    source_facilities = DATA / "fl_wastewater_facilities.geojson"
    if not source_csv.is_file():
        raise FileNotFoundError(
            f"Missing {source_csv}. Run `python scripts/download_data.py` first."
        )
    if not source_facilities.is_file():
        raise FileNotFoundError(
            f"Missing {source_facilities}. Run `python scripts/download_data.py` first."
        )

    with source_facilities.open(encoding="utf-8") as handle:
        facility_data = json.load(handle)
    if not isinstance(facility_data, dict) or not isinstance(
        facility_data.get("features"), list
    ):
        raise ValueError(f"{source_facilities} is not a GeoJSON feature collection.")
    if not facility_data["features"]:
        raise ValueError(f"{source_facilities} contains no facility features.")

    years = defaultdict(lambda: {"incidents": 0, "flooding": 0})
    incidents_by_year = defaultdict(list)
    undated_records = 0
    with source_csv.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                report_ms = int(row["DATE_TIME_OF_REPORT"])
                year = datetime.fromtimestamp(
                    report_ms / 1000, tz=timezone.utc
                ).year
            except (KeyError, TypeError, ValueError, OSError, OverflowError):
                undated_records += 1
                continue

            try:
                object_id = int(float(row["OBJECTID"]))
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                raise ValueError(
                    "An incident record is missing a valid OBJECTID."
                ) from error

            def coordinate(field):
                try:
                    return float(row[field])
                except (KeyError, TypeError, ValueError):
                    return None

            properties = {field: row.get(field) or "" for field in INCIDENT_FIELDS}
            properties["OBJECTID"] = object_id
            properties["DATE_TIME_OF_REPORT"] = report_ms
            properties["year"] = year
            properties["gallons_discharged"] = row.get("gallons_discharged") or ""
            incident = {
                "type": "Feature",
                "properties": properties,
                "geometry": {
                    "type": "Point",
                    "coordinates": [coordinate("longitude"), coordinate("latitude")],
                },
            }
            incidents_by_year[year].append((report_ms, object_id, incident))
            years[year]["incidents"] += 1
            if properties["incident_type"] in FLOOD_RELATED_TYPES:
                years[year]["flooding"] += 1

    if not incidents_by_year:
        raise ValueError(f"{source_csv} contains no dated incidents to publish.")
    for incidents in incidents_by_year.values():
        incidents.sort(key=lambda item: (item[0], item[1]))
    summary = {
        "years": [
            {"year": year, **years[year]} for year in sorted(years)
        ],
        "undated_records": undated_records,
    }

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_facilities, output_dir / "facilities.geojson")
    for year, incidents in incidents_by_year.items():
        (output_dir / f"incidents-{year}.geojson").write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [incident for _, _, incident in incidents],
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, separators=(",", ":")), encoding="utf-8"
    )
    print(
        f"Built static assets in {output_dir}: {len(facility_data['features'])} "
        f"facilities, {sum(map(len, incidents_by_year.values()))} dated incidents, "
        f"{undated_records} undated incidents."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="directory for generated static data files",
    )
    build_pages_data(parser.parse_args().output_dir)
