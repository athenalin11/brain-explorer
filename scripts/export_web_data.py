#!/usr/bin/env python3
"""Export backend/data into compact binary files the browser can load directly.

Usage (from the repo root):
    python3 scripts/export_web_data.py            # backend/data -> public/data

Outputs (all little-endian):
    terms.json           list[str]                      term names
    study_ids.json       list[str]                      study id per study index
    studies.json.gz      list[[year, journal, title, authors]]  aligned with study_ids
    term_matrix.bin.gz   int32 [nterms, nnz] + indptr[nterms+1] + indices[nnz]   (CSC: studies per term)
    coords.bin.gz        int32 [n] + study_idx int32[n] + xyz float32[3n]
"""
import argparse
import gzip
import json
import os

import numpy as np
import pandas as pd
import scipy.sparse as sp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def write_gz(path, payload: bytes):
    with gzip.GzipFile(path, "wb", compresslevel=9, mtime=0) as f:
        f.write(payload)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "backend", "data"))
    ap.add_argument("--out", default=os.path.join(ROOT, "public", "data"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    studies = pd.read_parquet(os.path.join(args.src, "studies.parquet"))
    ids = studies["study_id"].astype(str).tolist()
    with open(os.path.join(args.out, "study_ids.json"), "w") as f:
        json.dump(ids, f, separators=(",", ":"))

    def clean(v):
        return "" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)

    rows = []
    for r in studies.itertuples(index=False):
        year = None if pd.isna(r.year) else int(r.year)
        rows.append([year, clean(r.journal), clean(r.title), clean(r.authors)])
    write_gz(os.path.join(args.out, "studies.json.gz"),
             json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    with open(os.path.join(args.src, "terms.json")) as f:
        terms = json.load(f)
    with open(os.path.join(args.out, "terms.json"), "w") as f:
        json.dump(terms, f, separators=(",", ":"))

    m = sp.load_npz(os.path.join(args.src, "terms.npz")).tocsc()
    m.sort_indices()
    assert m.shape == (len(ids), len(terms)), (m.shape, len(ids), len(terms))
    payload = (np.array([len(terms), m.nnz], dtype="<i4").tobytes()
               + m.indptr.astype("<i4").tobytes()
               + m.indices.astype("<i4").tobytes())
    write_gz(os.path.join(args.out, "term_matrix.bin.gz"), payload)

    z = np.load(os.path.join(args.src, "coords.npz"))
    si, xyz = z["study_idx"].astype("<i4"), z["xyz"].astype("<f4")
    payload = np.array([len(si)], dtype="<i4").tobytes() + si.tobytes() + xyz.tobytes()
    write_gz(os.path.join(args.out, "coords.bin.gz"), payload)

    for name in sorted(os.listdir(args.out)):
        print(f"{name:22s} {os.path.getsize(os.path.join(args.out, name)) / 1024:9.1f} KiB")


if __name__ == "__main__":
    main()
