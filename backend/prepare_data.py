#!/usr/bin/env python3
"""Convert the raw Neurosynth parquet files into compact files under ./data.

Usage:
    python prepare_data.py --src /path/to/parquet_dir [--out data] [--threshold 0.001]

Inputs  : coordinates.parquet, metadata.parquet, annotations.parquet
Outputs : data/studies.parquet   (study_id, authors, journal, year, title)
          data/coords.npz        (study_idx, xyz)
          data/terms.npz         (sparse study x term boolean matrix)
          data/terms.json        (term names, column order of terms.npz)
"""
import argparse
import json
import os
import re

import numpy as np
import pandas as pd
import scipy.sparse as sp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=".", help="directory containing the 3 parquet files")
    ap.add_argument("--out", default="data")
    ap.add_argument("--threshold", type=float, default=0.001,
                    help="tf-idf value above which a term counts as present (Neurosynth default 0.001)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    meta = pd.read_parquet(os.path.join(args.src, "metadata.parquet"))
    coords = pd.read_parquet(os.path.join(args.src, "coordinates.parquet"))
    ann = pd.read_parquet(os.path.join(args.src, "annotations.parquet"))

    # --- studies (one row per study_id) ---
    meta["study_id"] = meta["study_id"].astype(str)
    studies = (meta.drop_duplicates("study_id")
                   [["study_id", "authors", "journal", "year", "title"]]
                   .reset_index(drop=True))
    studies["year"] = pd.to_numeric(studies["year"], errors="coerce").astype("Int64")
    sid_to_idx = {s: i for i, s in enumerate(studies["study_id"])}
    studies.to_parquet(os.path.join(args.out, "studies.parquet"), index=False)

    # --- coordinates ---
    coords["study_id"] = coords["study_id"].astype(str)
    coords = coords[coords["study_id"].isin(sid_to_idx)]
    coords = coords.dropna(subset=["x", "y", "z"])
    study_idx = coords["study_id"].map(sid_to_idx).to_numpy(np.int32)
    xyz = coords[["x", "y", "z"]].to_numpy(np.float32)
    np.savez_compressed(os.path.join(args.out, "coords.npz"), study_idx=study_idx, xyz=xyz)

    # --- terms (sparse, boolean) ---
    ann["study_id"] = ann["study_id"].astype(str)
    ann = ann.drop_duplicates("study_id")
    ann = ann[ann["study_id"].isin(sid_to_idx)]
    rows_idx = ann["study_id"].map(sid_to_idx).to_numpy(np.int64)
    term_cols = [c for c in ann.columns if c.startswith("terms_")]
    names = [re.sub(r"^terms_[^_]*(?:_[a-z]+)*?__", "", c).strip().lower() for c in term_cols]

    vals = ann[term_cols].to_numpy(np.float32)
    present = vals > args.threshold
    r, c = np.nonzero(present)
    mat = sp.csr_matrix((np.ones(len(r), dtype=bool), (rows_idx[r], c)),
                        shape=(len(studies), len(term_cols)))
    # drop terms that appear in no study, and tokens that are not real concepts:
    # bare numbers ("001", "2014", ...) and sample-size phrases ("12 healthy")
    def is_noise(name):
        return all(t.isdigit() for t in name.split()) or re.fullmatch(r"\d+ healthy", name) is not None

    keep = (np.asarray(mat.sum(axis=0)).ravel() > 0) & np.array([not is_noise(n) for n in names])
    mat = mat[:, np.nonzero(keep)[0]]
    names = [n for n, k in zip(names, keep) if k]
    sp.save_npz(os.path.join(args.out, "terms.npz"), mat.tocsr())
    with open(os.path.join(args.out, "terms.json"), "w") as f:
        json.dump(names, f)

    print(f"studies: {len(studies):,}  coords: {len(xyz):,}  terms: {len(names):,}  nnz: {mat.nnz:,}")


if __name__ == "__main__":
    main()
