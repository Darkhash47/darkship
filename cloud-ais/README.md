# DarkShip · AIS recorder in the cloud (GitHub Actions)

Records AIS while your laptop is off. Free; runs on GitHub's servers.

## Setup (once, ~5 min, everything in the browser)
1. github.com → **New repository** → name `darkship-ais` → Private → Create.
2. **Add file → Upload files** → drop `record_ais.py` → Commit.
3. **Add file → Create new file** → name: `.github/workflows/ais.yml` → paste the content of
   `ais.yml` from this folder (open in Notepad, copy all) → Commit.
4. **Settings → Secrets and variables → Actions → New repository secret**
   Name `AISSTREAM_KEY`, value = your aisstream.io key → Add secret.

## Test now (5 min)
**Actions → Record AIS → Run workflow** → minutes `5` → Run.
When it finishes (green tick), open the run → **Artifacts → ais-live** → download, unzip.
If `ais_live.csv` has rows, coverage works.

## Overnight
Nothing to do: the schedule starts at 03:30 Kyiv time on 29 and 30 Nov and records 3.5 h.
In the morning: Actions → the latest run → Artifacts → `ais-live` → unzip to `darkship/data/ais_live.csv`.
Then: `py scripts/fetch_s1.py --area sevastopol --ais data/ais_live.csv`

Your key stays in GitHub Secrets; it is never printed in logs.
