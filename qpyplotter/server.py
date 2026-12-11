# -*- coding: utf-8 -*-
"""
Local web server for qpyplotter.

Standard library only (http.server) so the app runs in any Python that has
numpy / h5py / matplotlib, with no pip install and no internet access.
Binds to 127.0.0.1: nothing is exposed off this machine.
"""
from __future__ import unicode_literals

import io
import json
import os
import string
import sys
import traceback

import numpy as np

try:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
except ImportError:                                   # pragma: no cover
    from BaseHTTPServer import BaseHTTPRequestHandler
    from SocketServer import ThreadingMixIn
    from BaseHTTPServer import HTTPServer

    class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
        daemon_threads = True

from . import units as U
from . import qatkio, exporters, plotting, pipeline, scriptgen

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(os.path.dirname(HERE), "static")

MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
        ".ico": "image/x-icon", ".json": "application/json"}

IMG_MIME = {"png": "image/png", "svg": "image/svg+xml", "pdf": "application/pdf",
            "eps": "application/postscript", "jpg": "image/jpeg", "tif": "image/tiff"}


def _target(axis):
    """Recommended publication unit for an axis descriptor, or its own unit."""
    dim = (axis or {}).get("dim")
    unit = (axis or {}).get("unit")
    if not dim:
        return unit
    return U.NATIVE_DEFAULTS.get(dim, (unit, unit))[1]


def _jsonable(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, dict):
        return dict((k, _jsonable(v)) for k, v in o.items())
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    return o


class Handler(BaseHTTPRequestHandler):
    server_version = "QuantumATKStudio/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("QATK_VERBOSE"):
            sys.stderr.write("%s\n" % (fmt % args))

    # -- plumbing ----------------------------------------------------------
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(_jsonable(obj)))

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    # -- routes ------------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            path = "/index.html"
        if path == "/api/units":
            return self._json({"registry": U.registry_payload(),
                               "constants": [{"name": k, "value": v}
                                             for k, v in U.CONSTANTS.items()],
                               "presets": plotting.PRESETS,
                               "palette": plotting.DEFAULT_COLORS})
        if path == "/api/ping":
            return self._json({"ok": True, "cwd": os.getcwd()})
        fn = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        if fn.startswith(STATIC) and os.path.isfile(fn):
            with open(fn, "rb") as fh:
                data = fh.read()
            return self._send(200, data, MIME.get(os.path.splitext(fn)[1], "text/plain"))
        return self._send(404, "not found", "text/plain")

    def do_POST(self):
        route = self.path.split("?", 1)[0]
        try:
            req = self._body()
            fn = getattr(self, "api_" + route.replace("/api/", "").replace("/", "_"), None)
            if fn is None:
                return self._send(404, "no such endpoint", "text/plain")
            return fn(req)
        except Exception as exc:
            tb = traceback.format_exc()
            sys.stderr.write(tb + "\n")
            return self._json({"error": str(exc), "traceback": tb}, 400)

    # -- filesystem --------------------------------------------------------
    def api_browse(self, req):
        d = req.get("dir") or os.path.expanduser("~")
        if d == "@drives":
            drives = []
            for L in string.ascii_uppercase:
                p = "%s:\\" % L
                if os.path.exists(p):
                    drives.append({"name": p, "path": p, "type": "dir"})
            return self._json({"dir": "@drives", "parent": None, "entries": drives})
        d = os.path.abspath(d)
        entries = []
        try:
            names = sorted(os.listdir(d), key=lambda s: s.lower())
        except OSError as exc:
            return self._json({"error": str(exc)}, 400)
        for n in names:
            p = os.path.join(d, n)
            try:
                if os.path.isdir(p):
                    entries.append({"name": n, "path": p, "type": "dir"})
                else:
                    ext = os.path.splitext(n)[1].lower()
                    if ext in (".hdf5", ".h5", ".txt", ".dat", ".csv", ".xy", ".nc"):
                        entries.append({"name": n, "path": p, "type": "file",
                                        "size": os.path.getsize(p), "ext": ext})
            except OSError:
                continue
        parent = os.path.dirname(d.rstrip("\\/")) or None
        if parent == d:
            parent = "@drives"
        return self._json({"dir": d, "parent": parent, "entries": entries})

    def api_open(self, req):
        src = pipeline.get_source(req["path"])
        return self._json(src.describe())

    # -- data --------------------------------------------------------------
    def api_series(self, req):
        d = pipeline.build_series(req)
        return self._json({"x": d["x"], "rows": [np.asarray(r) for r in d["rows"]],
                           "labels": d["labels"], "x_label": d["x_label"],
                           "y_label": d["y_label"], "x_unit": d["x_unit"],
                           "y_unit": d["y_unit"], "x_src": d["x_src"],
                           "y_src": d["y_src"], "meta": d["meta"]})

    def api_analysis(self, req):
        return self._json(pipeline.analysis(req))

    def api_grid_info(self, req):
        src = pipeline.get_source(req["path"])
        g, vals, unit = pipeline.build_grid_data(req)
        stats = exporters.grid_stats(vals, g["cell_bohr"], g["dim"], unit, unit)
        st = g["structure"]
        return self._json({"shape": list(g["shape"]), "unit": unit, "dim": g["dim"],
                           "unit_raw": g["unit_raw"], "stats": stats,
                           "cell_bohr": g["cell_bohr"],
                           "cell_ang": exporters.cell_in(g["cell_bohr"], "Angstrom"),
                           "formula": st["formula"] if st else "",
                           "n_atoms": st["n_atoms"] if st else 0})

    def api_convert(self, req):
        v = req.get("value", 1.0)
        try:
            v = float(v)
        except (TypeError, ValueError):
            return self._json({"error": "value must be a number"}, 400)
        out = U.convert(v, req["dim"], req["from"], req["to"])
        return self._json({"result": float(out),
                           "factor": float(U.convert(1.0, req["dim"], req["from"], req["to"])),
                           "label": U.unit_label(req["dim"], req["to"], False)})

    # -- rendering ---------------------------------------------------------
    def api_render(self, req):
        spec = pipeline.build_spec(req)
        fmt = req.get("fmt", "png")
        data = plotting.render(spec, fmt, req.get("dpi"))
        info = json.dumps(_jsonable(spec.get("_info", {})))
        return self._send(200, data, IMG_MIME.get(fmt, "application/octet-stream"),
                          {"X-Plot-Info": info})

    # -- exports -----------------------------------------------------------
    def _outpath(self, req, default_name, ext):
        out_dir = req.get("out_dir") or os.path.join(os.path.expanduser("~"), "qpyplotter_exports")
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)
        name = req.get("filename") or default_name
        if ext and not name.lower().endswith(ext.lower()):
            name = "%s%s" % (name, ext)
        return os.path.join(out_dir, name)

    def api_export_figure(self, req):
        spec = pipeline.build_spec(req)
        fmt = req.get("fmt", "png")
        path = self._outpath(req, "figure", "." + fmt)
        data = plotting.render(spec, fmt, req.get("dpi"))
        with open(path, "wb") as fh:
            fh.write(data)
        return self._json({"path": path, "bytes": len(data)})

    def api_export_data(self, req):
        header, cols, d = pipeline.data_table(req)
        fmt = req.get("fmt", "csv")
        comment = req.get("comment") or self._provenance(req, d)
        if fmt == "json":
            payload = {"provenance": comment.splitlines(),
                       "x_unit": d.get("x_unit"), "y_unit": d.get("y_unit"),
                       "x_unit_native": d.get("x_src"), "y_unit_native": d.get("y_src"),
                       "x_label": d.get("x_label"), "y_label": d.get("y_label"),
                       "x": _jsonable(cols[0]),
                       "series": [{"label": lab, "y": _jsonable(col)}
                                  for lab, col in zip(header[1:], cols[1:])]}
            text = json.dumps(payload, indent=1)
            ext = ".json"
        else:
            delim = {"csv": ",", "tsv": "\t", "dat": " "}.get(fmt, ",")
            text = pipeline.table_text(header, cols, delim, comment,
                                       comment_header=(fmt in ("dat", "txt")))
            ext = {"csv": ".csv", "tsv": ".tsv", "dat": ".dat"}.get(fmt, ".csv")
        path = self._outpath(req, "data", ext)
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return self._json({"path": path, "rows": int(len(cols[0])),
                           "columns": len(cols), "preview": text[:1200]})

    def _provenance(self, req, d):
        s = req.get("source") or req
        lines = ["Converted by qpyplotter",
                 "source file : %s" % s.get("path", ""),
                 "item        : %s" % (s.get("item_id") or s.get("object", "")),
                 "x unit      : %s  (native %s)" % (d.get("x_unit"), d.get("x_src")),
                 "y unit      : %s  (native %s)" % (d.get("y_unit"), d.get("y_src"))]
        if d.get("shift"):
            lines.append("x shifted by: %.10g %s" % (d["shift"], d.get("x_unit")))
        return "\n".join(lines)

    def api_export_script(self, req):
        code = scriptgen.make_script(req)
        path = self._outpath(req, "replot", ".py")
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(code)
        return self._json({"path": path, "preview": code})

    def api_export_grid(self, req):
        src = pipeline.get_source(req["path"])
        obj = req["object"]
        g, vals, unit = pipeline.build_grid_data(req)
        st = g["structure"]
        fmt = req.get("format", "cube")
        names = {"cube": ".cube", "chgcar": "", "xsf": ".xsf", "grd": ".grd"}
        default = {"cube": obj, "chgcar": "CHGCAR_" + obj, "xsf": obj, "grd": obj}[fmt]
        path = self._outpath(req, default, names[fmt])
        with io.open(path, "w", encoding="utf-8") as fh:
            if fmt == "cube":
                exporters.write_cube(fh, vals, g["cell_bohr"], st, g["origin_bohr"],
                                     "%s from %s" % (obj, os.path.basename(req["path"])),
                                     "values in %s" % unit)
            elif fmt == "chgcar":
                exporters.write_chgcar(fh, vals, g["cell_bohr"], st,
                                       "%s (%s)" % (obj, unit),
                                       bool(req.get("multiply_by_volume", True)))
            elif fmt == "xsf":
                exporters.write_xsf(fh, vals, g["cell_bohr"], st, g["origin_bohr"],
                                    data_name=obj)
            elif fmt == "grd":
                exporters.write_grd(fh, vals, g["cell_bohr"], "%s (%s)" % (obj, unit))
            else:
                raise ValueError("unknown grid format %s" % fmt)
        return self._json({"path": path, "bytes": os.path.getsize(path), "unit": unit,
                           "stats": exporters.grid_stats(vals, g["cell_bohr"],
                                                         g["dim"], unit, unit)})

    def api_export_structure(self, req):
        src = pipeline.get_source(req["path"])
        st = src.structure(req["object"])
        if st is None:
            return self._json({"error": "no structure in %s" % req["object"]}, 400)
        fmt = req.get("format", "poscar")
        default = {"poscar": "POSCAR", "cif": req["object"] + ".cif",
                   "xyz": req["object"] + ".xyz", "xsf": req["object"] + ".xsf"}[fmt]
        path = self._outpath(req, default, "")
        with io.open(path, "w", encoding="utf-8") as fh:
            if fmt == "poscar":
                exporters.write_poscar(fh, st, req.get("title"),
                                       bool(req.get("direct", True)))
            elif fmt == "cif":
                exporters.write_cif(fh, st, req.get("title") or req["object"])
            elif fmt == "xyz":
                exporters.write_xyz(fh, st)
            elif fmt == "xsf":
                exporters.write_xsf_structure(fh, st)
        return self._json({"path": path, "bytes": os.path.getsize(path),
                           "formula": st["formula"], "n_atoms": st["n_atoms"]})

    # -- batch -------------------------------------------------------------
    def api_batch(self, req):
        """Convert everything in one file to conventional units in one go."""
        path = req["path"]
        src = pipeline.get_source(path)
        out_dir = req.get("out_dir") or os.path.join(
            os.path.dirname(path),
            os.path.splitext(os.path.basename(path))[0] + "_converted")
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)
        want_grids = bool(req.get("grids", True))
        grid_fmt = req.get("grid_format", "cube")
        written, skipped = [], []
        for item in src.describe()["items"]:
            try:
                if item["kind"] == "xy":
                    name = item["id"].replace(":", "_").replace("/", "_")
                    header, cols, d = pipeline.data_table({"source": {
                        "path": path, "item_id": item["id"],
                        "traces": [t["index"] for t in item["traces"]],
                        "x_unit": req.get("x_unit") or _target(item["x"]),
                        "y_unit": req.get("y_unit") or _target(item["y"])}})
                    fp = os.path.join(out_dir, name + ".csv")
                    with io.open(fp, "w", encoding="utf-8") as fh:
                        fh.write(pipeline.table_text(header, cols, ",",
                                                     self._provenance({"source": {
                                                         "path": path,
                                                         "item_id": item["id"]}}, d)))
                    written.append(fp)
                elif item["kind"] == "structure":
                    obj = item["object"]
                    st = src.structure(obj)
                    if st is None or st.get("cell") is None:
                        skipped.append(item["id"])
                        continue
                    for fmt, fn in (("poscar", "POSCAR_" + obj), ("cif", obj + ".cif"),
                                    ("xyz", obj + ".xyz")):
                        fp = os.path.join(out_dir, fn)
                        with io.open(fp, "w", encoding="utf-8") as fh:
                            if fmt == "poscar":
                                exporters.write_poscar(fh, st, obj)
                            elif fmt == "cif":
                                exporters.write_cif(fh, st, obj)
                            else:
                                exporters.write_xyz(fh, st)
                        written.append(fp)
                elif item["kind"] == "grid" and want_grids:
                    obj = item["object"]
                    comps = item.get("components") or ["all"]
                    todo = ["sum"] if len(comps) > 1 else [0]
                    if len(comps) > 1 and req.get("all_spins", True):
                        todo = ["sum", 0, 1]
                    for comp in todo:
                        g, vals, unit = pipeline.build_grid_data({
                            "path": path, "object": obj, "component": comp,
                            "unit": req.get("grid_unit") or item.get("target")})
                        tag = {0: "up", 1: "down"}.get(comp, str(comp))
                        base = "%s_%s" % (obj, tag)
                        if grid_fmt == "chgcar":
                            fp = os.path.join(out_dir, "CHGCAR_" + base)
                        else:
                            fp = os.path.join(out_dir, base + "." + grid_fmt)
                        with io.open(fp, "w", encoding="utf-8") as fh:
                            if grid_fmt == "cube":
                                exporters.write_cube(fh, vals, g["cell_bohr"],
                                                     g["structure"], g["origin_bohr"],
                                                     "%s (%s)" % (obj, tag),
                                                     "values in %s" % unit)
                            elif grid_fmt == "chgcar":
                                exporters.write_chgcar(fh, vals, g["cell_bohr"],
                                                       g["structure"], base)
                            elif grid_fmt == "xsf":
                                exporters.write_xsf(fh, vals, g["cell_bohr"],
                                                    g["structure"], g["origin_bohr"],
                                                    data_name=base)
                            elif grid_fmt == "grd":
                                exporters.write_grd(fh, vals, g["cell_bohr"], base)
                        written.append(fp)
            except Exception as exc:
                skipped.append("%s (%s)" % (item["id"], exc))
        return self._json({"out_dir": out_dir, "written": written,
                           "n_written": len(written), "skipped": skipped})


def serve(host="127.0.0.1", port=8765, open_browser=True):
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = "http://%s:%d/" % (host, port)
    sys.stderr.write("qpyplotter running at %s\n(Ctrl-C to stop)\n" % url)
    if open_browser:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("\nshutting down\n")
    finally:
        pipeline.close_all()
        httpd.server_close()
