# Brain Explorer

Search brain function across **14,371 neuroimaging studies**: boolean term queries, MNI coordinate queries,
meta-analytic brain maps in a 3-plane viewer, and "what is this location about?" decoding.

Live site: https://athenalin11.github.io/brain-explorer/

Data: [Neurosynth](https://neurosynth.org) (Yarkoni et al., 2011): 14,371 studies, 507,891 peak coordinates, 3,170 terms.

## How it works (static by default)

The whole dataset is about 6 MB once compressed, so the live site has **no server**. The browser downloads the data
files from `public/data/` and answers every query locally (`src/lib/store.js`, `src/lib/localApi.js`).
This hosts for free on GitHub Pages, never sleeps and has no cold start.

| Feature | Notes |
|---|---|
| Term search and boolean queries | `memory AND hippocampus NOT [0,-52,26]`, with `AND`, `OR`, `NOT`, parentheses and `[x,y,z]` |
| Studies and peak-coordinate tables | sortable, paged |
| NIfTI meta-analytic maps | Gaussian or spherical kernel, computed in the browser (about 0.4 s) |
| Location decoding | terms over-represented within 10 mm of the crosshair |

The in-browser engine is a JavaScript port of the Python backend and is checked against it
(see [Verify](#verify)): term lists, study lists, coordinates, decoding and NIfTI voxel values match.

## Run locally

```bash
npm install
npm run dev          # http://localhost:5173/brain-explorer/
npm run build        # static site in dist/
```

## Regenerate the data files

`public/data/` is generated from `backend/data/` (itself built from the raw Neurosynth parquet files with
`backend/prepare_data.py`):

```bash
pip install numpy pandas pyarrow scipy
npm run export-data
```

## Verify

Starts the Python backend, then compares every route against the in-browser implementation:

```bash
(cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python app.py) &
npm run verify       # expects the backend on http://localhost:8000
```

## Deploy (GitHub Pages)

1. Settings -> Pages -> Source: **GitHub Actions**.
2. Add the workflow once: on GitHub choose Add file -> Create new file, name it `.github/workflows/deploy.yml`,
   and paste the contents of [`docs/deploy-pages.yml`](docs/deploy-pages.yml). (It lives in `docs/` so it can be
   pushed without a token that has the `workflow` scope.)
3. Every push to `main` then builds and publishes the site.
4. `base` in `vite.config.js` must equal the repo name (`/brain-explorer/`).

## Optional: Flask backend (`backend/`)

The project originally used a Flask API, and it is kept in [`backend/`](backend/) as a working alternative.
It exposes the same routes (`/terms`, `/query/<q>/studies|locations|nii`, `/locations/decode`, `/dissociate/...`)
and also holds all data in memory, so it needs **no database**. Its `legacy_postgres/` folder has the first
PostgreSQL/PostGIS version for reference.

Use it by setting `VITE_API_BASE` (the frontend then sends requests over the network instead of answering locally):

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python app.py                           # http://localhost:8000
VITE_API_BASE=http://localhost:8000 npm run dev   # in the repo root
```

Hosting options for the backend, from my notes:

| Host | Notes |
|---|---|
| Hugging Face Spaces (Docker, CPU basic) | Free in principle; the Docker SDK was not available to my account, so this was not deployed. `backend/README.md` already has the Space metadata block. |
| Google Cloud Run | Uses `backend/Dockerfile`; needs a billing account, with a monthly free tier. Not deployed. |
| Render (free web service) | What the original course backend used. Sleeps when idle, with a cold start of about a minute. |

For a GitHub Pages deployment against a hosted backend, add a repository variable `VITE_API_BASE`
(Settings -> Secrets and variables -> Actions -> Variables) and set `ALLOWED_ORIGINS=https://athenalin11.github.io`
on the backend. The backend setup and its `smoke_tests.sh` are documented in [`backend/README.md`](backend/README.md).

## Project layout

```
src/                  React app (Terms, Studies, Brain Locations / NiiViewer)
src/lib/store.js      in-browser query engine (port of backend/neurosynth_store.py)
src/lib/localApi.js   fetch()-compatible router over the store
public/data/          compact dataset for the browser
public/static/        MNI152 2 mm template
scripts/              export_web_data.py, verify_local_api.mjs
backend/              optional Flask API + legacy PostgreSQL version
```

## License

MIT. Data belongs to Neurosynth; see its terms of use.
