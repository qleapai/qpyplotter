# -*- coding: utf-8 -*-
"""
The layer between the raw readers and the renderer / exporters.

Everything the GUI asks for goes through build_series() so that unit
conversion happens in exactly one place, and so the reproducible script that
the app writes out performs the identical arithmetic.
"""
from __future__ import unicode_literals

import os
import numpy as np

from . import units as U
from . import qatkio, exporters, plotting

_CACHE = {}


def get_source(path):
    path = os.path.abspath(path)
    key = (path, os.path.getmtime(path))
    src = _CACHE.get(path)
    if src is not None and _CACHE.get(("mt", path)) == key[1]:
        return src
    if src is not None:
        try:
            src.close()
        except Exception:
            pass
    src = qatkio.open_source(path)
    _CACHE[path] = src
    _CACHE[("mt", path)] = key[1]
    return src


def close_all():
    for k, v in list(_CACHE.items()):
        if hasattr(v, "close"):
            try:
                v.close()
            except Exception:
                pass
    _CACHE.clear()


# --------------------------------------------------------------------------
# Axis names inferred from the physical dimension, used when the file itself
# carries no name for the quantity (e.g. the NanoLab .txt exports).
DIM_NAME = {
    "energy": "Energy", "length": "Distance", "dos": "DOS",
    "number_density": "Electron density", "charge_density": "Charge density",
    "potential": "Electrostatic potential", "efield": "Electric field",
    "force": "Force", "pressure": "Stress", "time": "Time",
    "wavevector": "Wavevector", "velocity": "Velocity", "mass": "Mass",
    "temperature": "Temperature", "conductance": "Conductance",
    "current": "Current", "magnetic_moment": "Magnetic moment",
    "dipole": "Dipole moment", "angle": "Angle", "volume": "Volume",
    "area": "Area", "charge": "Charge", "transmission": "Transmission",
}
_GENERIC = ("x", "y", "value", "index", "trace")


def _nice_name(name, dim):
    if name and str(name).strip().lower() not in _GENERIC:
        return name
    return DIM_NAME.get(dim, name or "Value")


def gaussian_broaden(x, y, fwhm):
    """Convolve with a Gaussian of the given FWHM (same units as x)."""
    if fwhm <= 0 or x.size < 3:
        return y
    dx = float(np.mean(np.diff(x)))
    sigma = fwhm / 2.3548200450309493
    n = max(3, int(round(6.0 * sigma / abs(dx))))
    if n % 2 == 0:
        n += 1
    t = (np.arange(n) - (n - 1) / 2.0) * dx
    k = np.exp(-0.5 * (t / sigma) ** 2)
    k /= k.sum()
    pad = n // 2
    ext = np.concatenate([np.full(pad, y[0]), y, np.full(pad, y[-1])])
    return np.convolve(ext, k, mode="same")[pad:pad + y.size]


def band_centre(x, y, lo=None, hi=None):
    """First moment of a DOS curve -- the d-band centre when y is the d PDOS."""
    m = np.ones(x.size, dtype=bool)
    if lo is not None:
        m &= x >= float(lo)
    if hi is not None:
        m &= x <= float(hi)
    xx, yy = x[m], y[m]
    if xx.size < 2 or not np.any(np.abs(yy) > 0):
        return None
    n = np.trapz(yy, xx)
    if abs(n) < 1e-30:
        return None
    c = np.trapz(xx * yy, xx) / n
    w2 = np.trapz((xx - c) ** 2 * yy, xx) / n
    return {"centre": float(c), "width_rms": float(np.sqrt(abs(w2))),
            "filling": float(n), "range": [float(xx[0]), float(xx[-1])]}


# --------------------------------------------------------------------------
def build_series(req):
    """Turn a data request into converted numpy series + axis metadata.

    req keys:
        path, item_id, traces (list of int), x_unit, y_unit,
        x_shift ('none'|'fermi'|number), y_scale, normalize_by (int),
        broaden_fwhm, spin_mirror (list of trace indices to negate),
        sum_traces (bool), sum_label, swap_xy
    """
    src = get_source(req["path"])
    item_id = req["item_id"]
    x, ymat, item, xpq, ypq = src.xy(item_id)
    x = np.asarray(x, dtype=float)
    ymat = np.atleast_2d(np.asarray(ymat, dtype=float))

    x_dim = item["x"].get("dim") or xpq.dim
    x_src = item["x"].get("unit") or xpq.unit
    y_dim = item["y"].get("dim") or ypq.dim
    y_src = item["y"].get("unit") or ypq.unit

    x_unit = req.get("x_unit") or x_src
    y_unit = req.get("y_unit") or y_src
    if x_dim:
        x = U.convert(x, x_dim, x_src, x_unit)
    if y_dim:
        ymat = U.convert(ymat, y_dim, y_src, y_unit)

    meta = item.get("meta", {})
    shift = req.get("x_shift", "none")
    shift_value = 0.0
    if shift == "fermi" and "fermi_level" in meta:
        f = meta["fermi_level"]
        shift_value = float(U.convert(f["value"], f["dim"], f["unit"], x_unit)) \
            if f.get("dim") else float(f["value"])
    elif shift not in ("none", "", None):
        try:
            shift_value = float(shift)
        except (TypeError, ValueError):
            shift_value = 0.0
    if shift_value:
        x = x - shift_value

    norm = float(req.get("normalize_by", 1) or 1)
    if norm != 1.0:
        ymat = ymat / norm

    fwhm = float(req.get("broaden_fwhm", 0) or 0)
    if fwhm > 0:
        ymat = np.array([gaussian_broaden(x, row, fwhm) for row in ymat])

    idx = req.get("traces")
    if not idx:
        idx = list(range(min(ymat.shape[0], 12)))
    idx = [int(i) for i in idx if 0 <= int(i) < ymat.shape[0]]
    labels = {t["index"]: t["label"] for t in item.get("traces", [])}

    mirror = set(int(i) for i in (req.get("spin_mirror") or []))
    rows, names = [], []
    for i in idx:
        row = ymat[i] * (-1.0 if i in mirror else 1.0)
        rows.append(row)
        names.append(labels.get(i, "trace %d" % i))

    if req.get("sum_traces") and rows:
        rows = [np.sum(rows, axis=0)]
        names = [req.get("sum_label") or " + ".join(names)]

    x_name = req.get("x_name") or _nice_name(item["x"].get("name", "X"), x_dim)
    y_name = req.get("y_name") or _nice_name(item["y"].get("name", "Y"), y_dim)
    if shift_value and x_dim == "energy":
        x_name = "E - E$_F$"
    return {
        "x": x, "rows": rows, "labels": names,
        "x_label": U.axis_label(x_name, x_dim, x_unit),
        "y_label": U.axis_label(y_name, y_dim, y_unit),
        "x_dim": x_dim, "y_dim": y_dim, "x_unit": x_unit, "y_unit": y_unit,
        "x_src": x_src, "y_src": y_src, "shift": shift_value,
        "item": item, "meta": meta, "trace_indices": idx,
    }


def build_grid_data(req):
    """Grid-derived data: 2D slice, planar average, macroscopic average, line."""
    src = get_source(req["path"])
    obj = req["object"]
    comp = req.get("component", 0)
    g = src.grid(obj, 0)
    vals = g["values"]
    if comp in ("sum", "difference", "diff", 1, "1") and \
            len(src._by_id("grid:" + obj)["components"]) > 1:
        g1 = src.grid(obj, 1)
        if comp == "sum":
            vals = g["values"] + g1["values"]
        elif comp in ("difference", "diff"):
            vals = g["values"] - g1["values"]
        else:
            vals = g1["values"]
    elif isinstance(comp, int) and comp > 0:
        vals = src.grid(obj, comp)["values"]
    unit = req.get("unit") or g["unit"]
    vals = exporters.convert_values(vals, g["dim"], g["unit"], unit)
    return g, vals, unit


def grid_curves(req):
    g, vals, unit = build_grid_data(req)
    mode = req.get("mode", "planar")
    lu = req.get("length_unit", "Angstrom")
    axis = req.get("axis", "c")
    if mode == "line":
        d, y = exporters.line_profile(vals, g["cell_bohr"], axis,
                                      req.get("i"), req.get("j"), lu)
    else:
        d, y = exporters.planar_average(vals, g["cell_bohr"], axis, lu)
    rows, labels = [y], [req.get("label") or ("planar average" if mode == "planar" else "line profile")]
    per = float(req.get("macro_period", 0) or 0)
    if per > 0:
        rows.append(exporters.macroscopic_average(d, y, per))
        labels.append("macroscopic average (%.3g %s)" % (per, lu))
    label_name = {"number_density": "Electron density",
                  "charge_density": "Charge density",
                  "potential": "Electrostatic potential"}.get(g["dim"], "Value")
    return {"x": d, "rows": rows, "labels": labels,
            "x_label": U.axis_label("Distance along %s" % axis, "length", lu),
            "y_label": U.axis_label(label_name, g["dim"], unit),
            "x_dim": "length", "y_dim": g["dim"], "x_unit": lu, "y_unit": unit,
            "x_src": "Bohr", "y_src": g["unit"], "shift": 0.0,
            "item": {"x": {"name": "Distance"}, "y": {"name": label_name}},
            "meta": {}, "trace_indices": list(range(len(rows)))}


def grid_slice(req):
    g, vals, unit = build_grid_data(req)
    lu = req.get("length_unit", "Angstrom")
    X, Y, Z, index = exporters.slice_2d(vals, g["cell_bohr"], req.get("normal", "c"),
                                        req.get("index"), req.get("fraction"), lu)
    return {"X": X, "Y": Y, "Z": Z, "index": index, "unit": unit, "dim": g["dim"],
            "length_unit": lu, "structure": g["structure"], "cell_bohr": g["cell_bohr"],
            "shape": g["shape"]}


# --------------------------------------------------------------------------
def build_spec(req):
    """Assemble the full matplotlib spec from a GUI request."""
    style = req.get("style") or {}
    source = req.get("source") or {}
    kind = source.get("kind", "xy")
    spec = {"figure": style.get("figure", {}), "axes": dict(style.get("axes", {})),
            "legend": style.get("legend", {}), "lines": list(style.get("lines", [])),
            "texts": list(style.get("texts", [])), "spans": list(style.get("spans", [])),
            "mode": "xy"}

    if kind == "slice":
        s = grid_slice(source)
        hm = dict(style.get("heatmap", {}))
        hm.setdefault("cbar_label",
                      U.axis_label({"number_density": "Electron density",
                                    "charge_density": "Charge density",
                                    "potential": "Potential"}.get(s["dim"], "Value"),
                                   s["dim"], s["unit"]))
        hm["X"], hm["Y"], hm["Z"] = s["X"], s["Y"], s["Z"]
        spec["mode"] = "heatmap"
        spec["heatmap"] = hm
        spec["axes"].setdefault("xlabel", U.axis_label("x", "length", s["length_unit"]))
        spec["axes"].setdefault("ylabel", U.axis_label("y", "length", s["length_unit"]))
        spec["_info"] = {"slice_index": s["index"], "shape": list(s["shape"])}
        return spec

    data = grid_curves(source) if kind in ("planar", "line") else build_series(source)
    spec["axes"].setdefault("xlabel", data["x_label"])
    spec["axes"].setdefault("ylabel", data["y_label"])

    overrides = style.get("series", {}) or {}
    defaults = style.get("series_defaults", {}) or {}
    series = []
    palette = style.get("palette") or plotting.DEFAULT_COLORS
    for n, (row, lab) in enumerate(zip(data["rows"], data["labels"])):
        s = dict(defaults)
        s.update(overrides.get(str(n), {}) or {})
        s.setdefault("color", palette[n % len(palette)])
        s.setdefault("label", lab)
        s["x"] = data["x"].tolist()
        s["y"] = np.asarray(row).tolist()
        series.append(s)
    spec["series"] = series

    meta = data.get("meta", {})
    if source.get("fermi_line", True) and data.get("x_dim") == "energy":
        val = 0.0 if data.get("shift") or _fermi_is_zero(meta) else None
        if val is None and "fermi_level" in meta:
            f = meta["fermi_level"]
            val = float(U.convert(f["value"], f["dim"], f["unit"], data["x_unit"]))
        if val is not None:
            spec["lines"].append({"type": "v", "value": val, "color": "0.4",
                                  "linestyle": "--", "linewidth": 0.8,
                                  "label": source.get("fermi_label") or None})
    if kind in ("xy",) and data.get("y_dim") == "dos" and source.get("zero_line", True):
        spec["lines"].append({"type": "h", "value": 0.0, "color": "0.7",
                              "linestyle": "-", "linewidth": 0.6})
    spec["_info"] = {"n_series": len(series), "n_points": int(data["x"].size),
                     "x_unit": data["x_unit"], "y_unit": data["y_unit"],
                     "x_src": data["x_src"], "y_src": data["y_src"]}
    return spec


def _fermi_is_zero(meta):
    f, z = meta.get("fermi_level"), meta.get("energy_zero")
    if not f or not z:
        return False
    return abs(float(f["value"]) - float(z["value"])) < 1e-12


# --------------------------------------------------------------------------
def data_table(req):
    """Converted data as (header, columns) ready for CSV/TXT export."""
    source = req.get("source") or req
    kind = source.get("kind", "xy")
    data = grid_curves(source) if kind in ("planar", "line") else build_series(source)
    header = [data["x_label"].replace("$", "").replace("\\", "")]
    cols = [data["x"]]
    for row, lab in zip(data["rows"], data["labels"]):
        header.append("%s [%s]" % (lab, data["y_unit"]))
        cols.append(np.asarray(row))
    return header, cols, data


def table_text(header, cols, delimiter=",", comment="", comment_header=False):
    """Render columns as a text table.

    ``comment_header`` prefixes the column-name row with '#' as well, which is
    what space-delimited .dat files need so that numpy.loadtxt and gnuplot can
    read them without being told to skip a row.
    """
    out = []
    if comment:
        for line in comment.splitlines():
            out.append("# " + line)
    out.append(("# " if comment_header else "") + delimiter.join(header))
    m = np.column_stack(cols)
    for row in m:
        out.append(delimiter.join("%.10g" % v for v in row))
    return "\n".join(out) + "\n"


def analysis(req):
    """Numbers worth quoting: band centres, integrals, gaps, extrema."""
    data = build_series(req)
    x = data["x"]
    lo, hi = req.get("range_lo"), req.get("range_hi")
    out = {"x_unit": data["x_unit"], "y_unit": data["y_unit"], "curves": []}
    for row, lab in zip(data["rows"], data["labels"]):
        y = np.asarray(row)
        c = band_centre(x, np.abs(y), lo, hi)
        entry = {"label": lab, "max": float(np.max(y)), "min": float(np.min(y)),
                 "x_at_max": float(x[int(np.argmax(y))]),
                 "integral": float(np.trapz(y, x))}
        if c:
            entry.update({"band_centre": c["centre"], "band_width_rms": c["width_rms"],
                          "integrated_states": c["filling"]})
        out["curves"].append(entry)
    meta = data.get("meta", {})
    for k in ("fermi_level", "direct_band_gap", "indirect_band_gap", "energy_zero"):
        if k in meta:
            m = meta[k]
            out[k] = {"value_native": m["value"], "unit_native": m["unit"],
                      "value": float(U.convert(m["value"], m["dim"], m["unit"],
                                               data["x_unit"])) if m.get("dim") else m["value"],
                      "unit": data["x_unit"]}
    return out
