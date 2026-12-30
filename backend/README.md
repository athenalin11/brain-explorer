---
title: Brain Explorer API
emoji: 🧠
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# Brain Explorer API

Backend for **Brain Explorer**. A small Flask API over the [Neurosynth](https://neurosynth.org) dataset (14,371 studies, 507,891 peak coordinates, 3,170 terms).
All data is loaded in memory from `data/` (~6 MB), so **no database is required**. That makes it cheap to host on free tiers.

## Endpoints

| Endpoint | Description |
|---|---|
| `GET /health` | Dataset sizes |
| `GET /terms?search=&limit=` | List / search terms |
| `GET /terms/<term>/studies` | Study IDs mentioning a term |
| `GET /locations/<x_y_z>/studies?r=6` | Study IDs with a peak within `r` mm of an MNI point |
| `GET /locations/decode?x&y&z&r=10&limit=20` | Terms over-represented around a point |
| `GET /query/<q>/studies` | Studies matching a boolean query |
| `GET /query/<q>/locations?limit&offset&r` | Peak coordinates of matching studies |
| `GET /query/<q>/nii?kernel=gauss\|sphere&fwhm=10&r=6&stat=association\|density` | Meta-analytic map (`.nii.gz`, MNI 2 mm) |
| `GET /dissociate/terms/<a>/<b>` | Studies with A but not B (and B but not A) |
| `GET /dissociate/locations/<x_y_z>/<x_y_z>?r=8` | Same, for two coordinates |

Query language: `term`, `[x,y,z]`, `AND`, `OR`, `NOT`, parentheses. Example: `memory AND hippocampus NOT [0,-52,26]`.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py              # http://localhost:8000
./smoke_tests.sh           # exercises every endpoint
```

## Rebuild `data/` from the raw parquet files

```bash
python prepare_data.py --src /path/to/dir_with_parquet_files
```

## Deploy for free (no sleeping): Hugging Face Spaces

1. Create a new Space, SDK **Docker**, visibility Public.
2. Push this folder to the Space repo (the `Dockerfile` listens on port 7860).
3. Set `ALLOWED_ORIGINS` (Space settings -> Variables) to your frontend origin, e.g. `https://<user>.github.io`.
4. Spaces sleep after ~48 h with no traffic. A free uptime monitor (e.g. UptimeRobot hitting `/health` every 30 min) keeps it awake.

The same Docker image also runs on Google Cloud Run, Koyeb, or any container host (`PORT` env var is respected).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `8000` (`7860` in Docker) | Listen port |
| `ALLOWED_ORIGINS` | `*` | Comma-separated CORS origins |
| `DATA_DIR` | `./data` | Location of the data files |

## Layout

```
app.py              Flask routes
neurosynth_store.py in-memory store, query parser, NIfTI map generation
prepare_data.py     parquet -> data/ converter
data/               compact dataset used at runtime
legacy_postgres/    original PostgreSQL/PostGIS version (reference only)
```

## License

MIT
