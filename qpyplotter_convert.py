#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
qpyplotter_convert -- turn a QuantumATK text export into conventional units.

QuantumATK writes its plot exports in atomic units and mixes conventions in
one file: the x column may be Bohr or eV while the y column is 1/Bohr**3 or
1/Hartree. The unit of every column is named in the file header, so this tool
reads it, converts, and writes a plain data file for whatever plotter you use.

    python qpyplotter_convert.py "EDD 1d.txt"
        -> EDD 1d_converted.csv        Bohr -> Angstrom, 1/Bohr**3 -> e/Angstrom^3

    python qpyplotter_convert.py *.txt --outdir converted
    python qpyplotter_convert.py PDOS_Fe.txt --y-unit states/eV --format dat
    python qpyplotter_convert.py file.txt --split          one file per curve
    python qpyplotter_convert.py --serve                   drag-and-drop page
    python qpyplotter_convert.py --list-units energy

Standalone by design: standard library only, no numpy, single file.
Constants are CODATA 2018.
"""
from __future__ import print_function

import argparse
import glob
import io
import os
import re
import sys

__version__ = "1.0"

# ---------------------------------------------------------------------------
# constants (CODATA 2018)
# ---------------------------------------------------------------------------
E_CHARGE = 1.602176634e-19
H_PLANCK = 6.62607015e-34
HBAR = 1.054571817e-34
C_LIGHT = 299792458.0
K_BOLTZ = 1.380649e-23
N_A = 6.02214076e23
HARTREE_J = 4.3597447222071e-18
BOHR_M = 5.29177210903e-11
AMU_KG = 1.66053906660e-27
MU_B = 9.2740100783e-24
DEBYE = 3.33564095198e-30
G0 = 7.748091729e-5
PI = 3.141592653589793

RYDBERG_J = HARTREE_J / 2.0
BOHR3 = BOHR_M ** 3
AU_TIME = HBAR / HARTREE_J
AU_PRESS = HARTREE_J / BOHR3
AU_EFIELD = HARTREE_J / (E_CHARGE * BOHR_M)

# unit name -> (dimension, factor to SI)
UNITS = {
    # energy -> J
    "Hartree": ("energy", HARTREE_J),
    "mHartree": ("energy", HARTREE_J * 1e-3),
    "Rydberg": ("energy", RYDBERG_J),
    "eV": ("energy", E_CHARGE),
    "meV": ("energy", E_CHARGE * 1e-3),
    "keV": ("energy", E_CHARGE * 1e3),
    "J": ("energy", 1.0),
    "kJ/mol": ("energy", 1000.0 / N_A),
    "kcal/mol": ("energy", 4184.0 / N_A),
    "cm^-1": ("energy", H_PLANCK * C_LIGHT * 100.0),
    "THz": ("energy", H_PLANCK * 1e12),
    "Hz": ("energy", H_PLANCK),
    "K": ("energy", K_BOLTZ),
    # length -> m
    "Bohr": ("length", BOHR_M),
    "Angstrom": ("length", 1e-10),
    "nm": ("length", 1e-9),
    "pm": ("length", 1e-12),
    "um": ("length", 1e-6),
    "m": ("length", 1.0),
    # density of states -> states/J
    "states/Hartree": ("dos", 1.0 / HARTREE_J),
    "states/Rydberg": ("dos", 1.0 / RYDBERG_J),
    "states/eV": ("dos", 1.0 / E_CHARGE),
    "states/meV": ("dos", 1e3 / E_CHARGE),
    # electron / number density -> 1/m^3   ("e/x" is the same number)
    "1/Bohr^3": ("number_density", 1.0 / BOHR3),
    "1/Angstrom^3": ("number_density", 1e30),
    "1/nm^3": ("number_density", 1e27),
    "1/cm^3": ("number_density", 1e6),
    "1/m^3": ("number_density", 1.0),
    "e/Bohr^3": ("number_density", 1.0 / BOHR3),
    "e/Angstrom^3": ("number_density", 1e30),
    "e/nm^3": ("number_density", 1e27),
    # charge density -> C/m^3
    "C/m^3": ("charge_density", 1.0),
    "C/cm^3": ("charge_density", 1e6),
    # force -> N
    "Hartree/Bohr": ("force", HARTREE_J / BOHR_M),
    "Rydberg/Bohr": ("force", RYDBERG_J / BOHR_M),
    "eV/Angstrom": ("force", E_CHARGE / 1e-10),
    "meV/Angstrom": ("force", E_CHARGE * 1e-3 / 1e-10),
    "eV/Bohr": ("force", E_CHARGE / BOHR_M),
    "nN": ("force", 1e-9),
    "N": ("force", 1.0),
    # pressure -> Pa
    "Hartree/Bohr^3": ("pressure", AU_PRESS),
    "Rydberg/Bohr^3": ("pressure", AU_PRESS / 2.0),
    "eV/Angstrom^3": ("pressure", E_CHARGE / 1e-30),
    "GPa": ("pressure", 1e9),
    "MPa": ("pressure", 1e6),
    "kbar": ("pressure", 1e8),
    "bar": ("pressure", 1e5),
    "Pa": ("pressure", 1.0),
    # time -> s
    "au_time": ("time", AU_TIME),
    "fs": ("time", 1e-15),
    "ps": ("time", 1e-12),
    "ns": ("time", 1e-9),
    "s": ("time", 1.0),
    # velocity -> m/s
    "Bohr/au_time": ("velocity", BOHR_M / AU_TIME),
    "Angstrom/fs": ("velocity", 1e5),
    "Angstrom/ps": ("velocity", 1e2),
    "m/s": ("velocity", 1.0),
    # wavevector -> 1/m
    "1/Bohr": ("wavevector", 1.0 / BOHR_M),
    "1/Angstrom": ("wavevector", 1e10),
    "1/nm": ("wavevector", 1e9),
    "1/m": ("wavevector", 1.0),
    # electrostatic potential -> V
    "Hartree/e": ("potential", HARTREE_J / E_CHARGE),
    "Rydberg/e": ("potential", RYDBERG_J / E_CHARGE),
    "V": ("potential", 1.0),
    "mV": ("potential", 1e-3),
    # electric field -> V/m
    "Hartree/(e*Bohr)": ("efield", AU_EFIELD),
    "V/Angstrom": ("efield", 1e10),
    "V/nm": ("efield", 1e9),
    "MV/cm": ("efield", 1e8),
    "V/m": ("efield", 1.0),
    # mass -> kg
    "amu": ("mass", AMU_KG),
    "kg": ("mass", 1.0),
    # charge -> C
    "e": ("charge", E_CHARGE),
    "C": ("charge", 1.0),
    # dipole -> C m
    "e*Bohr": ("dipole", E_CHARGE * BOHR_M),
    "e*Angstrom": ("dipole", E_CHARGE * 1e-10),
    "Debye": ("dipole", DEBYE),
    # conductance -> S
    "G0": ("conductance", G0),
    "S": ("conductance", 1.0),
    "uS": ("conductance", 1e-6),
    # current -> A
    "au_current": ("current", E_CHARGE / AU_TIME),
    "A": ("current", 1.0),
    "uA": ("current", 1e-6),
    "nA": ("current", 1e-9),
    # magnetic moment -> J/T
    "mu_B": ("magnetic_moment", MU_B),
    # angle -> rad
    "deg": ("angle", PI / 180.0),
    "rad": ("angle", 1.0),
    # area / volume
    "Bohr^2": ("area", BOHR_M ** 2), "Angstrom^2": ("area", 1e-20),
    "Bohr^3": ("volume", BOHR3), "Angstrom^3": ("volume", 1e-30),
    # dimensionless
    "-": ("dimensionless", 1.0),
}

# QuantumATK spellings and other common ones -> canonical key above
ALIASES = {
    "ha": "Hartree", "hartree": "Hartree", "ry": "Rydberg", "rydberg": "Rydberg",
    "ev": "eV", "mev": "meV", "kev": "keV", "j": "J", "joule": "J",
    "kj/mol": "kJ/mol", "kcal/mol": "kcal/mol", "1/cm": "cm^-1", "cm-1": "cm^-1",
    "thz": "THz", "hz": "Hz", "kelvin": "K",
    "ang": "Angstrom", "a": "Angstrom", "angstrom": "Angstrom", "bohr": "Bohr",
    "a0": "Bohr", "nm": "nm", "pm": "pm", "meter": "m",
    "1/hartree": "states/Hartree", "1/ha": "states/Hartree",
    "1/rydberg": "states/Rydberg", "1/ry": "states/Rydberg",
    "1/ev": "states/eV", "1/mev": "states/meV",
    "1/bohr^3": "1/Bohr^3", "1/ang^3": "1/Angstrom^3", "1/angstrom^3": "1/Angstrom^3",
    "e/bohr^3": "e/Bohr^3", "e/ang^3": "e/Angstrom^3",
    "bohr^3": "Bohr^3", "ang^3": "Angstrom^3",
    "bohr^2": "Bohr^2", "ang^2": "Angstrom^2",
    "1/bohr": "1/Bohr", "1/ang": "1/Angstrom",
    "hartree/bohr": "Hartree/Bohr", "rydberg/bohr": "Rydberg/Bohr",
    "ev/ang": "eV/Angstrom", "mev/ang": "meV/Angstrom", "ev/bohr": "eV/Bohr",
    "hartree/bohr^3": "Hartree/Bohr^3", "ev/ang^3": "eV/Angstrom^3",
    "gpa": "GPa", "mpa": "MPa", "kbar": "kbar", "bar": "bar", "pa": "Pa",
    "fs": "fs", "ps": "ps", "ns": "ns", "second": "s",
    "ang/fs": "Angstrom/fs", "ang/ps": "Angstrom/ps", "m/s": "m/s",
    "volt": "V", "v": "V", "ev/e": "V", "hartree/e": "Hartree/e",
    "v/ang": "V/Angstrom", "v/nm": "V/nm", "v/m": "V/m",
    "amu": "amu", "kg": "kg", "e": "e", "coulomb": "C", "c": "C",
    "debye": "Debye", "e*bohr": "e*Bohr", "e*ang": "e*Angstrom",
    "siemens": "S", "ampere": "A", "au_current": "au_current",
    "bohr_magneton": "mu_B", "degrees": "deg", "radians": "rad",
    "": "-", "none": "-", "1": "-",
}

# what "conventional" means, per dimension
CONVENTIONAL = {
    "energy": "eV",
    "length": "Angstrom",
    "dos": "states/eV",
    "number_density": "e/Angstrom^3",
    "charge_density": "C/m^3",
    "force": "eV/Angstrom",
    "pressure": "GPa",
    "time": "fs",
    "velocity": "Angstrom/fs",
    "wavevector": "1/Angstrom",
    "potential": "V",
    "efield": "V/Angstrom",
    "mass": "amu",
    "charge": "e",
    "dipole": "Debye",
    "conductance": "G0",
    "current": "uA",
    "magnetic_moment": "mu_B",
    "angle": "deg",
    "area": "Angstrom^2",
    "volume": "Angstrom^3",
    "dimensionless": "-",
}

# electron density <-> charge density differ by the elementary charge
BRIDGE = {("number_density", "charge_density"): E_CHARGE,
          ("charge_density", "number_density"): 1.0 / E_CHARGE}


class UnitError(Exception):
    pass


def norm(name):
    return str(name).strip().replace("**", "^").replace(" ", "").lower()


def resolve(name):
    """QuantumATK unit string -> canonical key. Raises UnitError if unknown."""
    if name in UNITS:
        return name
    key = norm(name)
    for k in UNITS:
        if norm(k) == key:
            return k
    if key in ALIASES:
        return ALIASES[key]
    raise UnitError("unknown unit %r" % (name,))


def try_resolve(name):
    try:
        return resolve(name)
    except UnitError:
        return None


def factor(src, dst):
    """Multiplicative factor to go from unit src to unit dst."""
    s, d = resolve(src), resolve(dst)
    sd, sf = UNITS[s]
    dd, df = UNITS[d]
    if sd == dd:
        return sf / df
    b = BRIDGE.get((sd, dd))
    if b is None:
        raise UnitError("cannot convert %s (%s) to %s (%s)" % (s, sd, d, dd))
    return sf * b / df


def conventional_for(unit):
    """The publication unit for whatever dimension this unit belongs to."""
    key = try_resolve(unit)
    if key is None:
        return None
    return CONVENTIONAL.get(UNITS[key][0], key)


# ---------------------------------------------------------------------------
# parser for the QuantumATK plot export
# ---------------------------------------------------------------------------
BLOCK_RE = re.compile(r"^\s*(\w+)\((.*)\)\s*$")
COUNT_RE = re.compile(r"^\s*xData\s*\[(\d+)\]\s*,\s*yData\s*\[(\d+)\]")
SINGLE_RE = re.compile(r"^\s*([xy])Data\s*=\s*(-?[\d.eE+-]+)\s*(\S*)\s*$")


class Curve(object):
    def __init__(self, label, kind, xunit, yunit):
        self.label = label
        self.kind = kind
        self.xunit = xunit
        self.yunit = yunit
        self.x = []
        self.y = []


class Export(object):
    """One parsed QuantumATK .txt export."""

    def __init__(self, path):
        self.path = path
        self.title = ""
        self.curves = []
        self.markers = []
        self._parse()

    def _parse(self):
        with io.open(self.path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
        i = 0
        while i < len(lines) and lines[i].strip() and set(lines[i].strip()) <= set("-"):
            i += 1
        if i < len(lines) and not BLOCK_RE.match(lines[i]):
            self.title = lines[i].strip()
            i += 1
        cur = None
        while i < len(lines):
            line = lines[i]
            m = BLOCK_RE.match(line)
            if m:
                kind, label = m.group(1), m.group(2)
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                sm = SINGLE_RE.match(nxt)
                if sm:
                    self.markers.append({"label": label, "kind": kind,
                                         "axis": sm.group(1),
                                         "value": float(sm.group(2)),
                                         "unit": sm.group(3)})
                    i += 2
                    continue
                if COUNT_RE.match(nxt):
                    units = lines[i + 2] if i + 2 < len(lines) else ""
                    parts = [p.strip() for p in units.split(",")]
                    cur = Curve(label, kind,
                                parts[0] if parts else "",
                                parts[1] if len(parts) > 1 else "")
                    self.curves.append(cur)
                    i += 3
                    continue
                cur = None
                i += 1
                continue
            if cur is not None and "," in line:
                parts = line.split(",")
                try:
                    cur.x.append(float(parts[0]))
                    cur.y.append(float(parts[1]))
                except (ValueError, IndexError):
                    cur = None
                i += 1
                continue
            i += 1

    @property
    def ok(self):
        return bool(self.curves)

    def shared_x(self):
        """True when every curve is sampled on the same x grid."""
        if len(self.curves) < 2:
            return True
        ref = self.curves[0].x
        for c in self.curves[1:]:
            if len(c.x) != len(ref):
                return False
            for a, b in zip(c.x, ref):
                if abs(a - b) > 1e-9 * max(1.0, abs(a)):
                    return False
        return True


# ---------------------------------------------------------------------------
# conversion + writing
# ---------------------------------------------------------------------------
DELIMS = {"csv": ",", "tsv": "\t", "dat": " ", "txt": " "}


def convert_export(exp, x_unit=None, y_unit=None, keep=False):
    """Decide the target unit for each axis and scale every curve in place.

    Returns (x_from, x_to, y_from, y_to, notes).
    """
    notes = []
    xf = exp.curves[0].xunit
    yf = exp.curves[0].yunit
    xt = x_unit or (xf if keep else (conventional_for(xf) or xf))
    yt = y_unit or (yf if keep else (conventional_for(yf) or yf))

    for name, frm, to in (("x", xf, xt), ("y", yf, yt)):
        if try_resolve(frm) is None:
            notes.append("%s unit %r not recognised - left unchanged" % (name, frm))

    fx = fy = 1.0
    if try_resolve(xf) is not None and try_resolve(xt) is not None:
        fx = factor(xf, xt)
    else:
        xt = xf
    if try_resolve(yf) is not None and try_resolve(yt) is not None:
        fy = factor(yf, yt)
    else:
        yt = yf

    for c in exp.curves:
        if c.xunit != xf or c.yunit != yf:
            notes.append("curve %r has different units (%s, %s) - converted separately"
                         % (c.label, c.xunit, c.yunit))
            cfx = factor(c.xunit, xt) if try_resolve(c.xunit) else 1.0
            cfy = factor(c.yunit, yt) if try_resolve(c.yunit) else 1.0
        else:
            cfx, cfy = fx, fy
        if cfx != 1.0:
            c.x = [v * cfx for v in c.x]
        if cfy != 1.0:
            c.y = [v * cfy for v in c.y]
        c.xunit, c.yunit = xt, yt

    for mk in exp.markers:
        t = xt if mk["axis"] == "x" else yt
        if try_resolve(mk["unit"]) is not None and try_resolve(t) is not None:
            try:
                mk["value"] *= factor(mk["unit"], t)
                mk["unit"] = t
            except UnitError:
                pass
    return xf, xt, yf, yt, notes


def header_lines(exp, xf, xt, yf, yt, source):
    out = ["Converted by qpyplotter_convert %s" % __version__,
           "source      : %s" % source]
    if exp.title:
        out.append("plot        : %s" % exp.title)
    out.append("x           : %s -> %s%s"
               % (xf, xt, "" if xf == xt else "   (x %.12g)" % factor(xf, xt)
                  if try_resolve(xf) and try_resolve(xt) else ""))
    out.append("y           : %s -> %s%s"
               % (yf, yt, "" if yf == yt else "   (x %.12g)" % factor(yf, yt)
                  if try_resolve(yf) and try_resolve(yt) else ""))
    for mk in exp.markers:
        out.append("%-12s: %.10g %s" % (mk["label"], mk["value"], mk["unit"]))
    return out


def fmt(v, precision):
    return ("%." + str(precision) + "g") % v


def write_wide(exp, path, delim, precision, comment, no_header, hash_header=False):
    n = len(exp.curves[0].x)
    with io.open(path, "w", encoding="utf-8") as fh:
        if not no_header:
            for line in comment:
                fh.write("# %s\n" % line)
            cols = ["%s [%s]" % ("x", exp.curves[0].xunit)]
            cols += ["%s [%s]" % (c.label, c.yunit) for c in exp.curves]
            fh.write(("# " if hash_header else "") + delim.join(cols) + "\n")
        for i in range(n):
            row = [fmt(exp.curves[0].x[i], precision)]
            row += [fmt(c.y[i], precision) for c in exp.curves]
            fh.write(delim.join(row) + "\n")
    return n, len(exp.curves) + 1


def write_single(curve, path, delim, precision, comment, no_header, hash_header=False):
    with io.open(path, "w", encoding="utf-8") as fh:
        if not no_header:
            for line in comment:
                fh.write("# %s\n" % line)
            fh.write(("# " if hash_header else "") +
                     delim.join(["x [%s]" % curve.xunit,
                                 "%s [%s]" % (curve.label, curve.yunit)]) + "\n")
        for a, b in zip(curve.x, curve.y):
            fh.write(delim.join([fmt(a, precision), fmt(b, precision)]) + "\n")
    return len(curve.x), 2


def safe(name):
    return re.sub(r"[^A-Za-z0-9._+-]+", "_", name).strip("_") or "curve"


def is_empty(curve):
    """QuantumATK sometimes writes a curve that is entirely nan."""
    for v in curve.y:
        if v == v and abs(v) != float("inf"):
            return False
    return True


def convert_file(path, args):
    exp = Export(path)
    if not exp.ok:
        return {"path": path, "error": "no curve blocks found "
                "(is this a QuantumATK plot export?)"}
    xf, xt, yf, yt, notes = convert_export(exp, args.x_unit, args.y_unit, args.keep_units)

    empty = [c.label for c in exp.curves if is_empty(c)]
    if empty:
        if getattr(args, "drop_empty", False):
            exp.curves = [c for c in exp.curves if not is_empty(c)]
            notes.append("dropped all-nan curve(s): %s" % ", ".join(empty))
            if not exp.curves:
                return {"path": path, "error": "every curve in this file is nan"}
        else:
            notes.append("all-nan curve(s) in the source: %s  "
                         "(use --drop-empty to leave them out)" % ", ".join(empty))
    delim = DELIMS.get(args.format, ",")
    hash_header = args.format in ("dat", "txt")
    ext = "csv" if args.format == "csv" else ("tsv" if args.format == "tsv" else args.format)
    outdir = args.outdir or os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    stem = os.path.splitext(os.path.basename(path))[0]
    comment = header_lines(exp, xf, xt, yf, yt, os.path.basename(path))
    written = []

    split = args.split or not exp.shared_x()
    if split and len(exp.curves) > 1:
        if not args.split:
            notes.append("curves are on different x grids - written as separate files")
        for c in exp.curves:
            p = os.path.join(outdir, "%s_%s.%s" % (stem, safe(c.label), ext))
            rows, cols = write_single(c, p, delim, args.precision, comment,
                                      args.no_header, hash_header)
            written.append((p, rows, cols))
    else:
        p = args.output or os.path.join(outdir, "%s_converted.%s" % (stem, ext))
        rows, cols = write_wide(exp, p, delim, args.precision, comment,
                                args.no_header, hash_header)
        written.append((p, rows, cols))

    return {"path": path, "title": exp.title, "curves": len(exp.curves),
            "x": (xf, xt), "y": (yf, yt), "written": written, "notes": notes,
            "markers": exp.markers}


# ---------------------------------------------------------------------------
# drag-and-drop page (optional)
# ---------------------------------------------------------------------------
PAGE = u"""<!doctype html><html><head><meta charset="utf-8">
<title>QuantumATK unit converter</title><style>
:root{color-scheme:dark}
body{background:#12151a;color:#dfe4ec;font:14px/1.5 "Segoe UI",system-ui,sans-serif;
 margin:0;padding:28px;display:flex;flex-direction:column;align-items:center}
h1{font-size:17px;font-weight:600;margin:0 0 4px}
p.sub{color:#8b94a5;margin:0 0 20px;font-size:13px}
#drop{width:min(700px,92vw);border:2px dashed #2b323d;border-radius:10px;padding:44px 20px;
 text-align:center;color:#8b94a5;background:#181c23;transition:.15s;cursor:pointer}
#drop.hot{border-color:#4da3ff;background:#1d2735;color:#dfe4ec}
.opts{width:min(700px,92vw);display:flex;gap:14px;flex-wrap:wrap;margin:16px 0}
label{font-size:12px;color:#8b94a5;display:flex;flex-direction:column;gap:4px}
select,input{background:#1f242d;color:#dfe4ec;border:1px solid #2b323d;border-radius:5px;
 padding:5px 8px;font-size:13px;min-width:150px}
#out{width:min(700px,92vw);margin-top:18px}
.card{background:#181c23;border:1px solid #2b323d;border-radius:8px;padding:12px 14px;margin-bottom:10px}
.card b{color:#fff}.ok{color:#4cc38a}.err{color:#ef6f6f}.warn{color:#e5a54b}
.conv{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:#8fd0ff}
a.dl{display:inline-block;margin-top:8px;background:#2b7fd4;color:#fff;text-decoration:none;
 padding:5px 12px;border-radius:5px;font-size:12.5px}
pre{background:#12151a;border:1px solid #2b323d;border-radius:6px;padding:8px;overflow:auto;
 font-size:11.5px;color:#8b94a5;max-height:170px;margin:8px 0 0}
</style></head><body>
<h1>QuantumATK unit converter</h1>
<p class="sub">Drop the .txt files exported from NanoLab. They are converted out of atomic
units and handed back as plain data for your own plotter. Nothing leaves this machine.</p>
<div class="opts">
 <label>x unit<select id="xu"><option value="">auto (conventional)</option></select></label>
 <label>y unit<select id="yu"><option value="">auto (conventional)</option></select></label>
 <label>format<select id="fm"><option>csv</option><option>tsv</option><option>dat</option></select></label>
</div>
<div id="drop">Drop .txt files here, or click to choose
<input id="pick" type="file" multiple accept=".txt,.dat,.csv" style="display:none"></div>
<div id="out"></div>
<script>
const $=(i)=>document.getElementById(i), out=$("out");
fetch("/units").then(r=>r.json()).then(u=>{
  for(const [dim,list] of Object.entries(u)){
    for(const s of [$("xu"),$("yu")]){
      const g=document.createElement("optgroup"); g.label=dim;
      list.forEach(n=>{const o=document.createElement("option");o.value=n;o.textContent=n;g.appendChild(o);});
      s.appendChild(g);
    }
  }
});
const drop=$("drop");
drop.onclick=()=>$("pick").click();
$("pick").onchange=e=>send([...e.target.files]);
drop.ondragover=e=>{e.preventDefault();drop.classList.add("hot");};
drop.ondragleave=()=>drop.classList.remove("hot");
drop.ondrop=e=>{e.preventDefault();drop.classList.remove("hot");send([...e.dataTransfer.files]);};
async function send(files){
  for(const f of files){
    const text=await f.text();
    const card=document.createElement("div");card.className="card";
    card.innerHTML="<b>"+f.name+"</b><br><span class='warn'>converting…</span>";
    out.prepend(card);
    try{
      const r=await fetch("/convert",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({name:f.name,text:text,x_unit:$("xu").value,
                             y_unit:$("yu").value,format:$("fm").value})});
      const j=await r.json();
      if(j.error){card.innerHTML="<b>"+f.name+"</b><br><span class='err'>"+j.error+"</span>";continue;}
      const blob=new Blob([j.data],{type:"text/plain"});
      const url=URL.createObjectURL(blob);
      card.innerHTML="<b>"+f.name+"</b> <span class='ok'>converted</span>"+
        "<div class='conv'>x: "+j.x[0]+" &rarr; "+j.x[1]+"<br>y: "+j.y[0]+" &rarr; "+j.y[1]+"</div>"+
        "<div style='color:#8b94a5;font-size:12px;margin-top:4px'>"+j.curves+
        " curve(s), "+j.rows+" rows</div>"+
        (j.notes.length?"<div class='warn' style='font-size:12px'>"+j.notes.join("<br>")+"</div>":"")+
        "<pre>"+j.preview.replace(/</g,"&lt;")+"</pre>";
      const a=document.createElement("a");a.className="dl";a.href=url;a.download=j.filename;
      a.textContent="Download "+j.filename;card.appendChild(a);
    }catch(err){card.innerHTML="<b>"+f.name+"</b><br><span class='err'>"+err.message+"</span>";}
  }
}
</script></body></html>"""


def serve(port=8766, open_browser=True):
    import json
    import tempfile
    try:
        from http.server import BaseHTTPRequestHandler, HTTPServer
    except ImportError:
        from BaseHTTPServer import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype):
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/units":
                groups = {}
                for k, (dim, _f) in sorted(UNITS.items()):
                    groups.setdefault(dim, []).append(k)
                return self._send(200, json.dumps(groups), "application/json")
            return self._send(200, PAGE, "text/html; charset=utf-8")

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0) or 0)
            req = json.loads(self.rfile.read(n).decode("utf-8"))
            tmp = os.path.join(tempfile.gettempdir(),
                               "qatk_%d_%s" % (os.getpid(), safe(req.get("name", "in.txt"))))
            with io.open(tmp, "w", encoding="utf-8") as fh:
                fh.write(req.get("text", ""))
            outdir = tempfile.mkdtemp(prefix="qatk_conv_")
            args = argparse.Namespace(
                x_unit=req.get("x_unit") or None, y_unit=req.get("y_unit") or None,
                keep_units=False, format=req.get("format", "csv"), outdir=outdir,
                output=None, precision=10, no_header=False, split=False,
                drop_empty=bool(req.get("drop_empty", False)))
            try:
                res = convert_file(tmp, args)
            except Exception as exc:
                return self._send(200, json.dumps({"error": str(exc)}), "application/json")
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            if res.get("error"):
                return self._send(200, json.dumps({"error": res["error"]}), "application/json")
            p, rows, cols = res["written"][0]
            with io.open(p, "r", encoding="utf-8") as fh:
                data = fh.read()
            payload = {"x": list(res["x"]), "y": list(res["y"]),
                       "curves": res["curves"], "rows": rows, "notes": res["notes"],
                       "filename": os.path.basename(p),
                       "preview": "\n".join(data.splitlines()[:12]), "data": data}
            self._send(200, json.dumps(payload), "application/json")

    httpd = HTTPServer(("127.0.0.1", port), H)
    url = "http://127.0.0.1:%d/" % port
    sys.stderr.write("qpyplotter_convert drag-and-drop page at %s  (Ctrl-C to stop)\n" % url)
    if open_browser:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("\nstopped\n")


# ---------------------------------------------------------------------------
def list_units(dim=None):
    groups = {}
    for k, (d, f) in UNITS.items():
        groups.setdefault(d, []).append((k, f))
    for d in sorted(groups):
        if dim and d != dim:
            continue
        print("%s  (conventional: %s)" % (d, CONVENTIONAL.get(d, "-")))
        for k, f in sorted(groups[d], key=lambda t: -t[1]):
            print("    %-20s" % k)
        print()


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Convert QuantumATK text exports out of atomic units.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               '  python qpyplotter_convert.py "EDD 1d.txt"\n'
               "  python qpyplotter_convert.py *.txt --outdir converted\n"
               "  python qpyplotter_convert.py PDOS_Fe.txt --y-unit states/eV --format dat\n"
               "  python qpyplotter_convert.py --serve\n")
    p.add_argument("files", nargs="*", help="QuantumATK .txt exports (globs allowed)")
    p.add_argument("-o", "--output", help="output file (single input only)")
    p.add_argument("-d", "--outdir", help="output folder (default: next to the input)")
    p.add_argument("-f", "--format", default="csv", choices=["csv", "tsv", "dat", "txt"])
    p.add_argument("--x-unit", help="target unit for the x column (default: conventional)")
    p.add_argument("--y-unit", help="target unit for the y column (default: conventional)")
    p.add_argument("--keep-units", action="store_true",
                   help="do not convert, just reformat as a table")
    p.add_argument("--split", action="store_true", help="one output file per curve")
    p.add_argument("--drop-empty", action="store_true",
                   help="leave out curves that are entirely nan")
    p.add_argument("--no-header", action="store_true", help="numbers only, no comment header")
    p.add_argument("--precision", type=int, default=10, help="significant digits (default 10)")
    p.add_argument("-q", "--quiet", action="store_true")
    p.add_argument("--serve", action="store_true", help="open the drag-and-drop page")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--list-units", nargs="?", const="", metavar="DIMENSION",
                   help="print the unit table and exit")
    p.add_argument("--version", action="version", version="qpyplotter_convert " + __version__)
    a = p.parse_args(argv)

    if a.list_units is not None:
        list_units(a.list_units or None)
        return 0
    if a.serve:
        serve(a.port)
        return 0
    paths = []
    for f in a.files:
        hits = glob.glob(f)
        paths.extend(hits if hits else [f])
    if not paths:
        p.print_help()
        return 1
    if a.output and len(paths) > 1:
        sys.stderr.write("-o works with a single input file; use --outdir instead\n")
        return 2

    failures = 0
    for path in paths:
        if not os.path.isfile(path):
            print("%s: not found" % path)
            failures += 1
            continue
        try:
            res = convert_file(path, a)
        except Exception as exc:
            print("%s: %s" % (path, exc))
            failures += 1
            continue
        if res.get("error"):
            print("%s: %s" % (os.path.basename(path), res["error"]))
            failures += 1
            continue
        if a.quiet:
            for w, _r, _c in res["written"]:
                print(w)
            continue
        print("%s" % os.path.basename(path))
        if res["title"]:
            print("    plot    : %s" % res["title"])
        print("    curves  : %d" % res["curves"])
        print("    x       : %-16s -> %s" % res["x"])
        print("    y       : %-16s -> %s" % res["y"])
        for mk in res["markers"]:
            print("    %-8s: %.6g %s" % (mk["label"][:8], mk["value"], mk["unit"]))
        for n in res["notes"]:
            print("    note    : %s" % n)
        for w, rows, cols in res["written"]:
            print("    wrote   : %s  (%d rows x %d columns)" % (w, rows, cols))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
