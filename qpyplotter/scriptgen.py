# -*- coding: utf-8 -*-
"""
Emit a standalone Python script that rebuilds the current figure.

Two flavours, both written into the same file:
  * the exact request, replayed through qpyplotter (one function call), and
  * the explicit numbers -- source unit, target unit, conversion factor --
    written into the header as a comment, so a reader of the paper's SI can
    check the arithmetic without running anything.
"""
from __future__ import unicode_literals

import json
import os

from . import units as U
from . import pipeline

TEMPLATE = '''# -*- coding: utf-8 -*-
"""
Reproduces a qpyplotter figure.

{provenance}

Requires: numpy, matplotlib (+ h5py if reading the HDF5 directly), and the
qpyplotter package on sys.path.
"""
import sys
import json

sys.path.insert(0, r"{pkg_root}")

from qpyplotter import pipeline, plotting

REQUEST = json.loads(r"""
{request}
""")

if __name__ == "__main__":
    spec = pipeline.build_spec(REQUEST)
    png = plotting.render(spec, "{fmt}", {dpi})
    out = "{out}"
    with open(out, "wb") as fh:
        fh.write(png)
    print("wrote", out)
'''


def _conversion_notes(req):
    lines = []
    src = req.get("source") or {}
    kind = src.get("kind", "xy")
    try:
        if kind in ("planar", "line"):
            d = pipeline.grid_curves(src)
        elif kind == "slice":
            s = pipeline.grid_slice(src)
            d = {"x_dim": "length", "x_src": "Bohr", "x_unit": s["length_unit"],
                 "y_dim": s["dim"], "y_src": None, "y_unit": s["unit"]}
        else:
            d = pipeline.build_series(src)
    except Exception as exc:
        return ["could not re-derive units: %s" % exc]
    for axis in ("x", "y"):
        dim, s_u, t_u = d.get(axis + "_dim"), d.get(axis + "_src"), d.get(axis + "_unit")
        if not dim or not s_u or not t_u:
            continue
        try:
            f = U.convert(1.0, dim, s_u, t_u)
            lines.append("%s: %s -> %s   (multiply by %.12g)" % (axis.upper(), s_u, t_u, f))
        except Exception:
            lines.append("%s: %s -> %s" % (axis.upper(), s_u, t_u))
    if d.get("shift"):
        lines.append("X shifted by %.12g %s (Fermi reference)" % (d["shift"], d.get("x_unit")))
    return lines


def make_script(req):
    src = req.get("source") or {}
    prov = ["source file : %s" % src.get("path", ""),
            "item        : %s" % (src.get("item_id") or src.get("object", ""))]
    prov += _conversion_notes(req)
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    payload = dict(req)
    payload.pop("out_dir", None)
    payload.pop("filename", None)
    fmt = req.get("fmt", "png")
    out = (req.get("filename") or "figure")
    if not out.lower().endswith("." + fmt):
        out = out + "." + fmt
    return TEMPLATE.format(
        provenance="\n".join(prov),
        pkg_root=pkg_root.replace("\\", "/"),
        request=json.dumps(payload, indent=2),
        fmt=fmt,
        dpi=repr(req.get("dpi")),
        out=out.replace("\\", "/"),
    )
