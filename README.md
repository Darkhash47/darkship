# DarkShip Detector

Finds ships that hide their position by comparing what a ship reports about itself (AIS) with what the **Copernicus Sentinel-1** radar actually sees, then builds verifiable evidence. First region: the Black Sea and the Sea of Azov.

- **Dark vessel** — the ship is on the image, but there is no AIS at that position.
- **AIS spoofing** — AIS reports a large ship at a position where the image shows empty sea.
- **Possible identities** — ships that were silent at image time and could physically have reached the spot (distance, time, speed, length).
- **Evidence card** — PDF/JSON with the source image ID, processing parameters and a SHA-256 hash. Anyone can reproduce the result from open Copernicus data.

Interface: English and Ukrainian.

## Quick start (demo)

Python 3.10+ is required. On Windows: `winget install Python.Python.3.12`, then reopen the terminal.

```bash
python -m pip install -r requirements.txt
python scripts/make_demo.py
python -m uvicorn darkship.api:app --reload
```

Open http://127.0.0.1:8000. On Windows, use `py` instead of `python` if `python` is not found.

The demo image is **synthetic**, with the real coastline (Natural Earth 1:10m) of the Sevastopol approaches. All vessels are **fictional** (MMSI 999000xxx, names DEMO-…) so that no real ship is accused. Scenarios:
1. normal ships with AIS;
2. a dark ship alongside a tanker at sea — possible ship-to-ship transfer;
3. a dark ship in Sevastopol harbour whose AIS reports a fake position at sea;
4. a dark ship with only weak candidates.

## Project layout

```
darkship/
  detector.py   ship detection (CA-CFAR, threshold from false-alarm probability for gamma clutter)
  ais.py        AIS tracks, position at image time
  matching.py   image ↔ AIS matching: matched / dark / spoofing
  identify.py   possible identities by reachability and length
  landmask.py   coastline (Natural Earth 1:10m, Black Sea region)
  ports.py      port areas in occupied territories (approximate)
  evidence.py   evidence card, hash, PDF (EN/UK)
  pipeline.py   full chain from image to database
  db.py         SQLite (PostgreSQL + PostGIS for production)
  api.py        FastAPI: API + web UI
web/            Leaflet map, findings list, cards, EN/UK
scripts/
  make_demo.py      demo data
  process_scene.py  process a numpy array or a Sentinel-1 GRD product
  download_s1.py    search/download images from the Copernicus Data Space Ecosystem
  record_ais.py     record the aisstream.io AIS feed to CSV
  fetch_dma_ais.py  free historical AIS of Danish waters (past passes, full check)
tests/          pytest
```

## API

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/api/scenes` | processed images |
| GET | `/api/scenes/{id}` | image, detections, spoofing suspects |
| GET | `/api/scenes/{id}/preview.png` | map preview |
| GET | `/api/detections/{id}` | detection with candidates and neighbours |
| GET | `/api/detections/{id}/chip.png` | image chip |
| GET | `/api/detections/{id}/evidence.json` | evidence card |
| GET | `/api/detections/{id}/evidence.pdf?lang=en\|uk` | evidence card as PDF |
| POST | `/api/verify` | checks that a card has not been modified |
| GET | `/api/vessels/{mmsi}` | vessel history |

## Real Sentinel-1 images — one command

`scripts/fetch_s1.py` finds the latest Sentinel-1 image over an area, downloads it already orthorectified and cropped (EPSG:4326, ~20 m) from the Copernicus Data Space Ecosystem Sentinel Hub API, and processes it. Only a few MB are downloaded.

1. Register at https://dataspace.copernicus.eu (free).
2. Create an OAuth client: https://shapps.dataspace.copernicus.eu/dashboard/ → User settings → OAuth clients → Create.
3. Copy `cdse.example.json` to `cdse.json` and paste the client id and secret (the file is git-ignored).
4. Run:
   ```bash
   python scripts/fetch_s1.py --bbox 32.9 44.3 33.9 44.9 --list          # images available in the last 12 days
   python scripts/fetch_s1.py --bbox 32.9 44.3 33.9 44.9                 # latest image
   python scripts/fetch_s1.py --bbox 32.9 44.3 33.9 44.9 --ais data/ais.csv
   ```
   Refresh the web page and pick the new image in the selector.

   Downloaded images are kept in `data/real/`; re-run detection without downloading: `python scripts/fetch_s1.py --reprocess`.
   Near the coast the built-in Natural Earth coastline is refined with the radar image itself (land is bright, water dark).

Without `--ais`, ships are detected but not checked against AIS (blue "Ship" markers); dark vessels need AIS for the image time.

## Real data (full GRD products)

1. **Sentinel-1 image.** Register at https://dataspace.copernicus.eu (free):
   ```bash
   export CDSE_USER="..."; export CDSE_PASSWORD="..."      # PowerShell: $env:CDSE_USER="..."
   python scripts/download_s1.py search --bbox 32.9 44.3 33.9 44.9 --days 7
   python scripts/download_s1.py download --id <Id> --out data/raw
   ```
2. **AIS for the image time.** Record aisstream.io in advance (`scripts/record_ais.py`), take a past day of Danish waters from the Danish Maritime Authority archive (`scripts/fetch_dma_ais.py`, areas `skagen`, `oresund`, `storebaelt`), or use a provider export. CSV: `mmsi,timestamp,lat,lon,sog,cog,name,length_m,imo,flag`.
3. **Process:**
   ```bash
   python -m pip install rasterio
   python scripts/process_scene.py safe --safe data/raw/S1A_IW_GRDH_....zip --ais data/ais.csv --bbox 32.9 44.3 33.9 44.9 --downsample 2
   ```
   Outside the Black Sea also install `global-land-mask`.

## Limits

- CFAR: false-alarm probability 1e-9 per pixel, ENL 4.4 (IW GRDH); objects under 25 m are ignored.
- Match tolerance 1.5 km: moving ships are displaced along the orbit on radar images, and AIS updates with gaps.
- Spoofing is only flagged for ships over 50 m (registry length).
- "No AIS" is a measured fact, not an accusation. Possible identities are a shortlist for an analyst, not a verdict.
- Sentinel-1 revisits an area every few days: an investigation tool, not real-time tracking.
- Port coordinates in `ports.py` are approximate.

## Security

The prototype has no authentication. Do not expose it to the public internet, and do not publish an open map of all vessels.

## Licences and attribution

- Contains modified Copernicus Sentinel data.
- Coastline: Natural Earth (public domain), via world-atlas (ISC, `darkship/geodata/LICENSE-world-atlas.txt`).
- Leaflet — BSD-2-Clause (`web/vendor/leaflet/LICENSE`). DejaVu fonts (`darkship/fonts/LICENSE-DejaVu.txt`).
- Base map © OpenStreetMap contributors.

---

## Українською

DarkShip Detector порівнює, що судно повідомляє про себе (AIS), з тим, що бачить радар **Copernicus Sentinel-1**, і формує картки доказів, які можна перевірити на відкритих даних.

**Запуск демо:**
```bash
python -m pip install -r requirements.txt
python scripts/make_demo.py
python -m uvicorn darkship.api:app --reload
```
Відкрийте http://127.0.0.1:8000 і перемкніть мову кнопкою **УКР** угорі праворуч. На Windows, якщо `python` не знаходиться, встановіть його (`winget install Python.Python.3.12`) або використовуйте `py`.

Демо-знімок синтетичний (берегова лінія справжня), усі судна вигадані (DEMO-…). Для реальних знімків і AIS — розділ *Real data* вище.

## Sanctions and shadow-fleet check

`py scripts/update_sanctions.py` downloads the OpenSanctions maritime list (sanctioned, shadow-fleet and
port-detained vessels; CC BY-NC 4.0) into `data/sanctions/`. Vessels with AIS and every possible identity of a
dark vessel are then checked by IMO (MMSI only as a fallback). A match is marked in the list, the card and the
evidence PDF as a lead to check, not a verdict. Restart the server after updating.
