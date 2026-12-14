# CivicPulse AI — Civic Issue Intelligence Platform

A Flask + SQLite hackathon MVP for citizen issue reporting, explainable rule-based categorization, priority scoring, sanitation/dirty-place flagging, location-aware mapping and administrative status tracking.

## Features
- Citizen issue submission with title, description, locality, landmark and optional reporter name.
- Browser GPS capture (permission-based) with latitude/longitude saved to each report.
- Optional photo evidence upload (JPG, PNG, WEBP; maximum 5 MB).
- Rule-based issue classification: road damage, waste & sanitation, water leakage, streetlight, drainage and other.
- Explainable priority score from 0–100 using category and urgency keywords.
- Dirty-place flag for sanitation/waste reports; this is a text-rule flag, not AI image recognition.
- Interactive OpenStreetMap view with colored issue markers and popup details.
- Search and filters by keyword, category, status and dirty-place flag.
- Admin-style status workflow: Received → In progress → Resolved.
- Category distribution, operational summary cards and CSV export.
- SQLite persistence and `/health` endpoint.

## Run on Ubuntu / Linux
```bash
cd CivicPulseAI
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open **http://127.0.0.1:5000**.

## Location and map notes
- Click **Capture my location** on the report form and allow browser location access. Localhost is treated as a secure context by modern browsers.
- Users can still enter area and landmark manually if GPS is unavailable or permission is denied.
- The map uses OpenStreetMap tiles and Leaflet from public CDNs; an internet connection is needed for map tiles and map library loading.
- Seeded Bengaluru records contain approximate demonstration coordinates. They are illustrative sample points, not verified live reports.

## Important MVP limitations
- Dirty-place identification is based on report text/category rules. Uploaded photos are stored for human review; no computer-vision model analyses them.
- Classification and priority are transparent heuristics, not a trained machine-learning model.
- This is a local demonstration app. It is not connected to BBMP or another municipal authority and does not automatically dispatch field staff.
- The status update screen is a demonstration admin workflow and currently has no login/role-based access control. Add authentication, CSRF protection, production secret management, moderation and deployment hardening before public use.
- GPS requires user permission; location is not collected in the background.

## Stack
Python, Flask, SQLite, HTML, CSS, JavaScript, Leaflet and OpenStreetMap.
