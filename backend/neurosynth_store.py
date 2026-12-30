"""In-memory Neurosynth store: terms, coordinates, boolean query language, NIfTI maps."""
import gzip
import json
import os
import re
from functools import lru_cache

import nibabel as nib
import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.ndimage import gaussian_filter, convolve
from scipy.spatial import cKDTree

# MNI152 2mm grid, identical to the frontend background image (static/mni_2mm.nii.gz)
SHAPE = (91, 109, 91)
AFFINE = np.array([[-2, 0, 0, 90], [0, 2, 0, -126], [0, 0, 2, -72], [0, 0, 0, 1]], dtype=float)
BASE_VOXEL = 2.0


class QueryError(ValueError):
    pass


class Store:
    def __init__(self, data_dir="data"):
        self.studies = pd.read_parquet(os.path.join(data_dir, "studies.parquet"))
        self.study_ids = self.studies["study_id"].astype(str).to_numpy()
        self.n = len(self.studies)
        self.matrix = sp.load_npz(os.path.join(data_dir, "terms.npz")).tocsc()
        with open(os.path.join(data_dir, "terms.json")) as f:
            self.terms = json.load(f)
        self.term_index = {t: i for i, t in enumerate(self.terms)}
        self.term_df = np.asarray(self.matrix.sum(axis=0)).ravel()
        z = np.load(os.path.join(data_dir, "coords.npz"))
        self.coord_study = z["study_idx"]
        self.xyz = z["xyz"]
        self.tree = cKDTree(self.xyz)
        self._all_map = None

    # ---------- basic lookups ----------
    def search_terms(self, q=None, limit=None):
        out = self.terms
        if q:
            q = q.strip().lower()
            out = [t for t in out if q in t]
            out.sort(key=lambda t: (not t.startswith(q), t))
        return out[:limit] if limit else out

    def term_mask(self, term):
        t = term.strip().lower().replace("_", " ")
        i = self.term_index.get(t)
        if i is None:
            raise QueryError(f"Unknown term: {term}")
        mask = np.zeros(self.n, dtype=bool)
        mask[self.matrix.indices[self.matrix.indptr[i]:self.matrix.indptr[i + 1]]] = True
        return mask

    def coord_mask(self, x, y, z, r=6.0):
        idx = self.tree.query_ball_point([x, y, z], r)
        mask = np.zeros(self.n, dtype=bool)
        if idx:
            mask[self.coord_study[np.asarray(idx)]] = True
        return mask

    # ---------- query language ----------
    # term | [x,y,z] | ( expr ) | expr AND expr | expr OR expr | expr NOT expr | NOT expr
    def evaluate(self, query, r=6.0):
        toks = self._tokenize(query)
        if not toks:
            raise QueryError("Empty query")
        pos = 0

        def peek():
            return toks[pos] if pos < len(toks) else None

        def take():
            nonlocal pos
            pos += 1
            return toks[pos - 1]

        def primary():
            t = peek()
            if t is None:
                raise QueryError("Unexpected end of query")
            if t == "NOT":
                take()
                return ~primary()
            if t == "(":
                take()
                v = expr_or()
                if peek() != ")":
                    raise QueryError("Missing )")
                take()
                return v
            if t in ("AND", "OR", ")"):
                raise QueryError(f"Unexpected '{t}'")
            take()
            if t.startswith("["):
                try:
                    x, y, z = [float(s) for s in t[1:-1].split(",")]
                except ValueError:
                    raise QueryError(f"Bad coordinate: {t}")
                return self.coord_mask(x, y, z, r)
            return self.term_mask(t)

        def expr_and():
            v = primary()
            while peek() in ("AND", "NOT"):
                op = take()
                rhs = primary()
                v = (v & rhs) if op == "AND" else (v & ~rhs)
            return v

        def expr_or():
            v = expr_and()
            while peek() == "OR":
                take()
                v = v | expr_and()
            return v

        out = expr_or()
        if pos != len(toks):
            raise QueryError(f"Unexpected '{toks[pos]}'")
        return out

    @staticmethod
    def _tokenize(q):
        raw = re.findall(r"\[[^\]]*\]|\(|\)|[^\s()\[\]]+", q or "")
        toks, words = [], []
        for t in raw:
            if t in ("AND", "OR", "NOT", "(", ")") or t.startswith("["):
                if words:
                    toks.append(" ".join(words))
                    words = []
                toks.append(t)
            else:
                words.append(t)
        if words:
            toks.append(" ".join(words))
        return toks

    # ---------- results ----------
    def studies_for(self, mask):
        df = self.studies[mask]
        return [
            {"study_id": r.study_id, "year": None if pd.isna(r.year) else int(r.year),
             "journal": r.journal or "", "title": r.title or "", "authors": r.authors or ""}
            for r in df.itertuples(index=False)
        ]

    def locations_for(self, mask, limit=200, offset=0):
        rows = np.nonzero(mask[self.coord_study])[0]
        total = len(rows)
        rows = rows[offset:offset + limit] if limit and limit > 0 else rows[offset:]
        return total, [
            {"study_id": self.study_ids[self.coord_study[i]],
             "x": float(self.xyz[i, 0]), "y": float(self.xyz[i, 1]), "z": float(self.xyz[i, 2])}
            for i in rows
        ]

    def decode_location(self, x, y, z, r=10.0, limit=20, min_studies=5):
        """Terms over-represented among studies reporting activation near (x,y,z)."""
        mask = self.coord_mask(x, y, z, r)
        n = int(mask.sum())
        if n == 0:
            return n, []
        k = np.asarray(self.matrix[np.nonzero(mask)[0], :].sum(axis=0)).ravel()
        p = self.term_df / self.n
        exp = n * p
        sd = np.sqrt(np.maximum(n * p * (1 - p), 1e-9))
        z_score = (k - exp) / sd
        order = np.argsort(-z_score)
        out = []
        for i in order:
            if k[i] >= min_studies and self.term_df[i] >= min_studies:
                out.append({"term": self.terms[i], "studies": int(k[i]), "z": float(z_score[i]),
                            "lift": float(k[i] / exp[i]) if exp[i] else None})
                if len(out) >= limit:
                    break
        return n, out

    # ---------- NIfTI maps ----------
    def _grid_counts(self, mask):
        """Study-level activation counts per 2mm voxel (each study counts once per voxel)."""
        sel = mask[self.coord_study]
        xyz = self.xyz[sel].astype(float)
        sid = self.coord_study[sel].astype(np.int64)
        i = np.rint((AFFINE[0, 3] - xyz[:, 0]) / 2.0).astype(int)
        j = np.rint((xyz[:, 1] - AFFINE[1, 3]) / 2.0).astype(int)
        k = np.rint((xyz[:, 2] - AFFINE[2, 3]) / 2.0).astype(int)
        ok = (i >= 0) & (i < SHAPE[0]) & (j >= 0) & (j < SHAPE[1]) & (k >= 0) & (k < SHAPE[2])
        flat = np.ravel_multi_index((i[ok], j[ok], k[ok]), SHAPE)
        key = np.unique(sid[ok] * int(np.prod(SHAPE)) + flat)
        counts = np.bincount(key % int(np.prod(SHAPE)), minlength=int(np.prod(SHAPE)))
        return counts.reshape(SHAPE).astype(np.float32)

    @staticmethod
    def _smooth(grid, kernel, fwhm, r):
        if kernel == "sphere":
            rad = max(r / BASE_VOXEL, 0.5)
            m = int(np.ceil(rad))
            gx, gy, gz = np.mgrid[-m:m + 1, -m:m + 1, -m:m + 1]
            ball = ((gx ** 2 + gy ** 2 + gz ** 2) <= rad ** 2).astype(np.float32)
            return convolve(grid, ball / ball.sum(), mode="constant")
        sigma = max(fwhm, 0.1) / 2.3548 / BASE_VOXEL
        return gaussian_filter(grid, sigma=sigma, mode="constant")

    def _all_smoothed(self, kernel, fwhm, r):
        key = (kernel, round(fwhm, 2), round(r, 2))
        if self._all_map is None:
            self._all_map = {}
        if key not in self._all_map:
            allgrid = self._grid_counts(np.ones(self.n, dtype=bool))
            self._all_map[key] = self._smooth(allgrid, kernel, fwhm, r) / self.n
        return self._all_map[key]

    def nii_bytes(self, mask, kernel="gauss", fwhm=10.0, r=6.0, stat="association"):
        nq = int(mask.sum())
        if nq == 0:
            raise QueryError("No studies match this query")
        dens = self._smooth(self._grid_counts(mask), kernel, fwhm, r) / nq
        if stat == "association":
            dens = dens - self._all_smoothed(kernel, fwhm, r)
        img = nib.Nifti1Image(dens.astype(np.float32), AFFINE)
        img.header.set_data_dtype(np.float32)
        return gzip.compress(img.to_bytes(), compresslevel=6)
