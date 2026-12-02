# Florida Wastewater Facilities and Flood-Related Incident Explorer

An interactive dashboard for exploring wastewater facility locations and recent Florida Department of Environmental Protection (FDEP) Public Notice of Pollution (PNP) reports. The project brings together a facility inventory, incident reports, and exploratory county-level summaries in a local web application.

## Introduction

Wastewater facilities and public incident reports are published in separate datasets and do not always share consistent names, identifiers, or locations. This project provides a way to examine those sources together, explore reported incidents over time, and identify possible facility-to-incident matches for further investigation.

The dashboard is descriptive and exploratory. PNP records are not a complete spill archive, text labels are not verified causes, and a nearby or matched report does not establish that a facility caused an incident or was affected by flooding.

## Objectives

- Map Florida wastewater facilities alongside geocoded PNP records.
- Explore incident counts by year, report type, county, and selected time period.
- Summarize facility inventory characteristics and exploratory county groups.
- Make potential facility-to-incident matches easier to inspect without presenting them as confirmed impacts.
- Keep the dashboard usable with a local data snapshot rather than loading the full incident archive in the browser.

## Findings

The current local snapshot contains **16,677 PNP records** and **2,713 wastewater facility records**. The facility inventory contains 2,706 distinct facility IDs; some IDs appear in more than one county in the source data.

Incident categories are assigned from report text using an ordered, single-label keyword classifier. In this snapshot, it assigns 2,905 records to Sewer overflow, 997 to Wastewater spill, 1,548 to Hurricane / tropical storm, 1,350 to Flooding, 5 to Storm surge, and 454 to Heavy rainfall. The dashboard's broader text-derived filters therefore include 3,902 wastewater-specific records and 3,357 flood-related records. These are counts of assigned labels, not confirmed wastewater or flood impacts.

County summaries and clusters are exploratory. Each incident is attributed to each distinct county named in its `AFFECTED_COUNTIES` field, so summing county totals can count the same record more than once. Facility totals are based on distinct IDs within each source-listed county. K-means groups eligible counties using standardized incident counts, facility counts, and incidents per facility; the groups describe patterns in these measures and do not predict risk or establish causation.

## Approach and workflow

1. **Collect source data.** `scripts/download_data.py` downloads the FDEP WAFR wastewater facility inventory and PNP reports from the rolling ten-year period at download time. It saves GeoJSON layers and a CSV export of the incident records.
2. **Prepare records.** The downloader adds a text-derived primary incident type and an estimated discharged-gallons value when the report text supports one. The gallon estimate can be missing and should not be treated as a verified measurement.
3. **Build static assets.** `scripts/build_pages_data.py` creates the compact GeoJSON and summary JSON files the dashboard loads. The same script runs during GitHub Pages deployment; no Python API or server-side database is needed by the published site.
4. **Explore the dashboard.** `index.html` displays the facility and incident map, filters, charts, county summaries, and preliminary facility-to-incident matches.
5. **Generate exploratory figures.** `scripts/make_plots.py` creates facility location, status, and type charts from the downloaded facility inventory.

## Getting started

### Requirements

- Python 3.10 or newer
- Internet access to download source data and load OpenStreetMap tiles

### Install dependencies

From the project directory:

```powershell
python -m pip install -r requirements.txt
```

### Download data and start the dashboard

```powershell
python scripts/download_data.py
python scripts/build_pages_data.py
python -m http.server 8000
```

Open <http://localhost:8000>. Keep the terminal open while using the dashboard; stop the server with Ctrl+C. The dashboard is static and can be served by any web server. Opening `index.html` directly with a `file://` URL is not supported because browsers restrict local data requests.

Run `python scripts/make_plots.py` if you also want the exploratory PNG charts. `scripts/server.py` remains available for the local SQLite API, but the dashboard does not depend on it.

## Publish on GitHub Pages

The workflow in `.github/workflows/pages.yml` builds and deploys the site when changes are pushed to `main`, or when started manually from the Actions tab. It downloads the current public FDEP datasets, creates static data assets, and publishes them with `index.html`; the downloaded source data and generated assets remain out of Git.

To enable deployment, open the repository's **Settings → Pages** and set **Build and deployment → Source** to **GitHub Actions**. After the first successful workflow run, the Pages URL appears in the workflow's deployment environment. The dashboard uses relative asset paths, so it works at the repository's `github.io` project URL as well as a local static server.

## Repository structure

```text
fl_wastewater_dashboard/
├── data/                 # Downloaded data and generated SQLite database
├── plots/                # Exploratory facility charts
├── scripts/
│   ├── download_data.py  # FDEP data downloader and text enrichment
│   ├── build_pages_data.py  # Static GeoJSON and summary generation
│   ├── make_plots.py     # Static facility plots
│   └── server.py         # Optional local SQLite API
├── .github/workflows/
│   └── pages.yml         # GitHub Pages build and deployment
├── index.html            # Interactive Leaflet dashboard
├── requirements.txt      # Python dependencies
└── README.md
```

Downloaded datasets, generated static assets, and generated plots are excluded from Git. Run the downloader and `build_pages_data.py` after cloning to create the local files needed by the dashboard. The Pages workflow generates and publishes these assets during deployment.

## Dashboard features

- Facility and incident mapping with filters for year, report type, and county cluster.
- Incident totals by year and text-classified flood-related totals.
- Facility-to-incident matching by shared facility/permit identifier, normalized name, or proximity within 0.5 km, in that order.
- County summaries and exploratory K-means clusters based on incident count, facility count, and incidents per facility.
- Facility inventory charts for location, status, and type.

Matches are candidates for review, not confirmed facility impacts. County cluster membership is descriptive and depends on the selected incident scope and period.

## Limitations

- PNP records are public notices and should not be treated as a complete record of wastewater spills or sanitary sewer overflows.
- The downloaded PNP data is a rolling snapshot. Rerun the downloader periodically to refresh it.
- The incident classifier checks keyword rules in a fixed order and saves only the first matching type. A report that mentions multiple conditions will not necessarily appear in every related filter.
- County attribution follows names in the source report and may assign a single record to multiple counties.
- Facility and incident names, identifiers, and coordinates can differ. Approximate matches need manual validation.
- The data does not reliably establish flood exposure, duration, magnitude, facility capacity impacts, or verified facility-impact outcomes. The project does not make causal claims or provide a validated prediction model.
- Static facility location plots are coordinate scatter plots, not county boundary maps.

## Conclusion and next steps

The dashboard combines two public FDEP data sources in a practical local interface for examining wastewater facility locations and reported incidents. Its counts, text categories, matches, and county clusters can help guide investigation, but they are not evidence of causation or confirmed flood damage.

Further analysis would benefit from validated incident labels, consistent facility identifiers, and reliable measures of flood exposure and facility impact. Those data should be established before attempting predictive modeling.

## Data sources and acknowledgements

- [FDEP WAFR wastewater facility metadata](https://geodata.dep.state.fl.us/datasets/FDEP::wastewater-facility-regulation-wafr-wastewater-facilities/about)
- [FDEP WAFR ArcGIS layer](https://ags.dep.state.fl.us/arcgis/rest/services/OpenData/WAFR/MapServer/3)
- [FDEP Public Notice of Pollution information](https://floridadep.gov/water/industrial-wastewater/content/public-notice-pollution)
- Map tiles © OpenStreetMap contributors. Follow the [OpenStreetMap tile usage policy](https://operations.osmfoundation.org/policies/tiles/) when deploying or scaling the dashboard.
