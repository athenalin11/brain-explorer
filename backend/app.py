"""Neurosynth backend (Flask). All data lives in memory -> no database needed.

Run locally:  python app.py          (http://localhost:8000)
Production:   gunicorn app:app --bind 0.0.0.0:$PORT
"""
import os
from collections import OrderedDict

from flask import Flask, Response, jsonify, request, send_file
from flask_cors import CORS

from neurosynth_store import QueryError, Store

HERE = os.path.dirname(os.path.abspath(__file__))


def _float(name, default):
    try:
        return float(request.args.get(name, default))
    except ValueError:
        raise QueryError(f"Bad number for '{name}'")


def _int(name, default):
    try:
        return int(float(request.args.get(name, default)))
    except ValueError:
        raise QueryError(f"Bad number for '{name}'")


def _coords(s):
    try:
        x, y, z = (float(v) for v in s.split("_"))
        return x, y, z
    except ValueError:
        raise QueryError("Invalid coordinate format. Use x_y_z (e.g. 0_-52_26)")


def create_app():
    app = Flask(__name__)
    origins = os.getenv("ALLOWED_ORIGINS", "*")
    CORS(app, origins="*" if origins == "*" else [o.strip() for o in origins.split(",")])

    store = Store(os.getenv("DATA_DIR", os.path.join(HERE, "data")))
    nii_cache = OrderedDict()  # tiny LRU for generated maps

    @app.errorhandler(QueryError)
    def bad_query(e):
        return jsonify({"error": str(e)}), 400

    @app.get("/")
    def health():
        return "<p>Server working!</p>"

    @app.get("/health")
    @app.get("/test_db")  # kept for backwards-compatible smoke tests
    def info():
        return jsonify({"ok": True, "studies": store.n, "terms": len(store.terms),
                        "coordinates": int(len(store.xyz))})

    @app.get("/img")
    def show_img():
        return send_file(os.path.join(HERE, "amygdala.gif"), mimetype="image/gif")

    # ---------- terms ----------
    @app.get("/terms")
    def terms():
        return jsonify({"terms": store.search_terms(request.args.get("search"),
                                                   _int("limit", 0) or None)})

    @app.get("/terms/<term>/studies")
    def studies_by_term(term):
        mask = store.term_mask(term)
        return jsonify({"term": term, "count": int(mask.sum()),
                        "studies": store.study_ids[mask].tolist()})

    @app.get("/locations/<coords>/studies")
    def studies_by_location(coords):
        x, y, z = _coords(coords)
        r = _float("r", 6.0)
        mask = store.coord_mask(x, y, z, r)
        return jsonify({"coordinates": [x, y, z], "r": r, "count": int(mask.sum()),
                        "studies": store.study_ids[mask].tolist()})

    @app.get("/locations/decode")
    def decode():
        x, y, z = _float("x", 0), _float("y", 0), _float("z", 0)
        n, rows = store.decode_location(x, y, z, _float("r", 10.0), _int("limit", 20))
        return jsonify({"coordinates": [x, y, z], "n_studies": n, "results": rows})

    # ---------- query language ----------
    @app.get("/query/<path:q>/studies")
    def query_studies(q):
        mask = store.evaluate(q, _float("r", 6.0))
        return jsonify({"query": q, "count": int(mask.sum()), "results": store.studies_for(mask)})

    @app.get("/query/<path:q>/locations")
    def query_locations(q):
        mask = store.evaluate(q, _float("r", 6.0))
        total, rows = store.locations_for(mask, _int("limit", 200), _int("offset", 0))
        return jsonify({"query": q, "studies": int(mask.sum()), "total": total, "results": rows})

    @app.get("/query/<path:q>/nii")
    def query_nii(q):
        kernel = request.args.get("kernel", "gauss")
        if kernel not in ("gauss", "sphere"):
            raise QueryError("kernel must be 'gauss' or 'sphere'")
        fwhm, r = _float("fwhm", 10.0), _float("r", 6.0)
        stat = request.args.get("stat", "association")
        key = (q, kernel, fwhm, r, stat)
        if key not in nii_cache:
            mask = store.evaluate(q, r)
            nii_cache[key] = store.nii_bytes(mask, kernel, fwhm, r, stat)
            while len(nii_cache) > 32:
                nii_cache.popitem(last=False)
        return Response(nii_cache[key], mimetype="application/octet-stream",
                        headers={"Content-Disposition": "attachment; filename=map.nii.gz"})

    # ---------- dissociation ----------
    @app.get("/dissociate/terms/<term_a>/<term_b>")
    def dissociate_terms(term_a, term_b):
        a, b = store.term_mask(term_a), store.term_mask(term_b)
        ab, ba = a & ~b, b & ~a
        return jsonify({
            "query": {"term_a": term_a.replace("_", " "), "term_b": term_b.replace("_", " ")},
            "results": {
                f"{term_a}_not_{term_b}": {"count": int(ab.sum()), "studies": store.study_ids[ab].tolist()},
                f"{term_b}_not_{term_a}": {"count": int(ba.sum()), "studies": store.study_ids[ba].tolist()},
            }})

    @app.get("/dissociate/locations/<coords_a>/<coords_b>")
    def dissociate_locations(coords_a, coords_b):
        pa, pb = _coords(coords_a), _coords(coords_b)
        tol = _float("r", 8.0)
        a, b = store.coord_mask(*pa, tol), store.coord_mask(*pb, tol)
        ab, ba = a & ~b, b & ~a
        return jsonify({
            "query": {"coords_a": list(pa), "coords_b": list(pb), "tolerance_mm": tol},
            "results": {
                "coords_a_not_b": {"coordinates": list(pa), "count": int(ab.sum()),
                                   "studies": store.study_ids[ab].tolist()},
                "coords_b_not_a": {"coordinates": list(pb), "count": int(ba.sum()),
                                   "studies": store.study_ids[ba].tolist()},
            }})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 8000)), debug=os.getenv("FLASK_DEBUG") == "1")
