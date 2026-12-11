# -*- coding: utf-8 -*-
"""
Readers for QuantumATK output.

Three input families are supported:

1. QuantumATK / NanoLab HDF5 (``nlsave`` output, ``*_results.hdf5``).
   Layout discovered from real files::

       /<ClassName>_<n>/                       one saved object
           __annotation__            (attrs: annotation)
           <field>/array/data        ndarray
           <field>/unit/data         b'eV'            <- unit is IN the file
           GridValues/data/<i>/data              flat 3D grid, one per spin
           GridValues/data/<i>/grid_descriptor/ni|nj|nk
           GridValues/data/<i>/grid_descriptor/unit_cell/u0|u1|u2/data   (Bohr)
           GridValues/unit/unit_name/data       b'1/Bohr**3'
           projections/<i>/BaseProjection/label/data   b'Fe; l = 2'
       /__metadata__/contents        list of object paths

   Because the unit string is stored next to every array, the source unit
   never has to be guessed -- it is read and mapped through units.qatk_unit().

2. QuantumATK plot exports (``.txt`` written by the NanoLab plot windows),
   whose header carries a units row, e.g. ``Bohr , 1/Bohr**3``.

3. Plain tables (csv / dat / txt) and arbitrary HDF5, as a generic fallback.
"""
from __future__ import unicode_literals

import os
import re
import numpy as np

from . import units as U

try:
    import h5py
except ImportError:                                   # pragma: no cover
    h5py = None


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def _s(v):
    """Decode an HDF5 scalar to str."""
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    if isinstance(v, np.ndarray) and v.shape == ():
        return _s(v[()])
    return v if isinstance(v, str) else str(v)


def _numsort(keys):
    """h5py returns '0','1','10','2' -- sort numerically when possible."""
    try:
        return sorted(keys, key=lambda k: int(k))
    except (ValueError, TypeError):
        return sorted(keys)


def _attr(obj, name, default=None):
    v = obj.attrs.get(name, default)
    return _s(v) if isinstance(v, bytes) else v


def _is_dataset(o):
    return h5py is not None and isinstance(o, h5py.Dataset)


def _is_group(o):
    return h5py is not None and isinstance(o, h5py.Group)


class PQ(object):
    """A QuantumATK PhysicalQuantity: values + the unit string stored with it."""

    __slots__ = ("name", "path", "values", "unit_raw", "dim", "unit")

    def __init__(self, name, path, values, unit_raw):
        self.name = name
        self.path = path
        self.values = values
        self.unit_raw = unit_raw
        self.dim, self.unit = U.qatk_unit(unit_raw, name)

    @property
    def shape(self):
        return tuple(np.shape(self.values))

    def to(self, target_unit):
        if self.dim is None or target_unit is None:
            return np.asarray(self.values)
        return U.convert(np.asarray(self.values, dtype=float),
                         self.dim, self.unit, target_unit)

    def info(self):
        return {"name": self.name, "path": self.path, "shape": list(self.shape),
                "unit_raw": self.unit_raw, "dim": self.dim, "unit": self.unit,
                "target": U.NATIVE_DEFAULTS.get(self.dim, (self.unit, self.unit))[1]
                          if self.dim else self.unit}


def read_pq(group, name=None):
    """Read a PhysicalQuantity group -> PQ, or None if it is not one."""
    if not _is_group(group):
        return None
    unit_raw = None
    if "unit" in group:
        u = group["unit"]
        if _is_dataset(u):
            unit_raw = _s(u[()])
        elif _is_group(u):
            if "data" in u and _is_dataset(u["data"]):
                unit_raw = _s(u["data"][()])
            elif "unit_name" in u:
                un = u["unit_name"]
                if _is_group(un) and "data" in un:
                    unit_raw = _s(un["data"][()])
                elif _is_dataset(un):
                    unit_raw = _s(un[()])
    arr = None
    if "array" in group and _is_group(group["array"]) and "data" in group["array"]:
        arr = group["array"]["data"]
    elif "data" in group and _is_dataset(group["data"]):
        arr = group["data"]
    if arr is None:
        return None
    if arr.dtype == object or arr.dtype.kind in "SU":
        return None
    nm = name or group.name.rstrip("/").split("/")[-1]
    return PQ(nm, group.name, arr[()], unit_raw if unit_raw is not None else "")


# --------------------------------------------------------------------------
# QuantumATK HDF5 source
# --------------------------------------------------------------------------
GRID_CLASSES = (
    "ElectronDifferenceDensity", "ElectronDensity", "ElectrostaticDifferencePotential",
    "EffectivePotential", "ExternalPotential", "LocalDensityOfStates",
    "PotentialOfMeanForce", "ChargeDensity", "SpinDensity", "ElectronLocalizationFunction",
    "TotalDensity", "GridValues", "InducedDensity", "WaveFunction", "ElectrostaticPotential",
)
DOS_CLASSES = ("ProjectedDensityOfStates", "DensityOfStates", "LocalDensityOfStates")
BAND_CLASSES = ("Bandstructure", "BandStructure", "PhononBandstructure",
                "EffectiveBandStructure", "ElectronBandstructure")
CONFIG_CLASSES = ("BulkConfiguration", "MoleculeConfiguration", "DeviceConfiguration",
                  "SurfaceConfiguration", "AtomicConfiguration")

# Grid unit_cell vectors are stored in Bohr by QuantumATK.
GRID_CELL_UNIT = "Bohr"

ELEMENTS = [
    "X", "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si",
    "P", "S", "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni",
    "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr", "Nb", "Mo",
    "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba",
    "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb",
    "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi", "Po",
    "At", "Rn", "Fr", "Ra", "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf",
    "Es", "Fm", "Md", "No", "Lr", "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds", "Rg", "Cn",
    "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
]
L_NAMES = {0: "s", 1: "p", 2: "d", 3: "f", 4: "g"}


class QatkHDF5(object):
    kind = "qatk_hdf5"

    def __init__(self, path):
        if h5py is None:
            raise RuntimeError("h5py is required to read HDF5 files")
        self.path = path
        self.h5 = h5py.File(path, "r")
        self._items = None

    def close(self):
        try:
            self.h5.close()
        except Exception:
            pass

    # -- discovery ---------------------------------------------------------
    def object_names(self):
        return [k for k in self.h5.keys() if not k.startswith("__")]

    def _walk_pqs(self, group, out, prefix="", depth=0, maxdepth=6):
        """Collect every PhysicalQuantity below a group."""
        if depth > maxdepth:
            return
        for k in group:
            o = group[k]
            if not _is_group(o):
                continue
            pq = read_pq(o, k)
            if pq is not None:
                out.append(pq)
                continue
            if k in ("MetatextObject", "__annotation__", "calculator"):
                continue
            self._walk_pqs(o, out, prefix + "/" + k, depth + 1, maxdepth)

    def items(self):
        """Curated list of plottable / convertible items."""
        if self._items is not None:
            return self._items
        items = []
        for name in self.object_names():
            g = self.h5[name]
            cls = name.rsplit("_", 1)[0]
            ann = ""
            if "__annotation__" in g:
                ann = _attr(g["__annotation__"], "annotation", "") or ""
            base = {"object": name, "cls": cls, "annotation": ann}

            if any(c in cls for c in DOS_CLASSES):
                items.extend(self._dos_items(name, g, base))
            elif any(c in cls for c in BAND_CLASSES):
                items.extend(self._band_items(name, g, base))
            if "GridValues" in g:
                items.append(self._grid_item(name, g, base))
            if any(c in cls for c in CONFIG_CLASSES) or "bravais_lattice" in g:
                items.append(self._struct_item(name, g, base))
            # generic: every PQ in the object is convertible on its own
            pqs = []
            self._walk_pqs(g, pqs)
            seen = set()
            prefix = "/%s/" % name
            for pq in pqs:
                if pq.values is None or pq.path in seen:
                    continue
                seen.add(pq.path)
                shp = pq.shape
                if len(shp) > 2:
                    continue
                rel = pq.path[len(prefix):] if pq.path.startswith(prefix) else pq.name
                # QuantumATK keeps redundant "last_updated_*" copies of the
                # lattice and positions; they would double every entry.
                if "last_updated" in rel or rel.startswith("Analysis/"):
                    continue
                short = rel.replace("/", ".")
                entry = {
                    "id": "pq:" + pq.path, "kind": "array",
                    "label": "%s / %s" % (name, short),
                    "object": name, "cls": cls, "annotation": ann,
                    "shape": list(shp), "dim": pq.dim, "unit": pq.unit,
                    "unit_raw": pq.unit_raw,
                    "target": U.NATIVE_DEFAULTS.get(pq.dim, (pq.unit, pq.unit))[1] if pq.dim else pq.unit,
                    "path": pq.path, "family": "array",
                    "x": {"name": "index", "dim": "dimensionless", "unit": "-",
                          "unit_raw": "", "n": int(shp[0]) if shp else 0},
                    "y": {"name": short, "dim": pq.dim, "unit": pq.unit,
                          "unit_raw": pq.unit_raw},
                    "meta": {},
                }
                if len(shp) == 0:
                    entry["kind"] = "scalar"
                    entry["value"] = float(np.ravel(pq.values)[0])
                    entry["traces"] = []
                elif len(shp) == 1:
                    entry["traces"] = [{"index": 0, "label": short}]
                else:
                    entry["traces"] = [{"index": i, "label": "%s [%d]" % (short, i)}
                                       for i in range(shp[0])]
                items.append(entry)
        self._items = items
        return items

    # -- DOS ---------------------------------------------------------------
    def _dos_labels(self, g):
        labels = []
        if "projections" in g:
            pr = g["projections"]
            for k in _numsort(list(pr.keys())):
                node = pr[k]
                lab = None
                if "BaseProjection" in node and "label" in node["BaseProjection"]:
                    lab = _s(node["BaseProjection"]["label"]["data"][()])
                if lab is None:
                    lab = "projection %s" % k
                # 'Fe; l = 2' -> 'Fe d'
                m = re.match(r"^\s*([A-Za-z]+)\s*;\s*l\s*=\s*(\d+)\s*(?:;\s*m\s*=\s*(-?\d+))?\s*$", lab)
                if m:
                    el, l, mq = m.group(1), int(m.group(2)), m.group(3)
                    pretty = "%s %s" % (el, L_NAMES.get(l, "l=%d" % l))
                    if mq is not None:
                        pretty += " (m=%s)" % mq
                    lab = pretty
                labels.append(lab)
        return labels

    def _dos_items(self, name, g, base):
        out = []
        e = read_pq(g["energies"], "energies") if "energies" in g else None
        if e is None:
            return out
        fermi = read_pq(g["fermi_level"], "fermi_level") if "fermi_level" in g else None
        ezero = read_pq(g["energy_zero"], "energy_zero") if "energy_zero" in g else None
        meta = {}
        if fermi is not None:
            meta["fermi_level"] = {"value": float(np.ravel(fermi.values)[0]),
                                   "unit": fermi.unit, "dim": fermi.dim}
        if ezero is not None:
            meta["energy_zero"] = {"value": float(np.ravel(ezero.values)[0]),
                                   "unit": ezero.unit, "dim": ezero.dim}
        for gap in ("direct_band_gap", "indirect_band_gap"):
            if gap in g:
                p = read_pq(g[gap], gap)
                if p is not None:
                    meta[gap] = {"value": float(np.ravel(p.values)[0]),
                                 "unit": p.unit, "dim": p.dim}

        labels = self._dos_labels(g)
        for field, kindlab in (("projected_density_of_states", "projected"),
                               ("density_of_states", "total")):
            if field not in g:
                continue
            d = read_pq(g[field], field)
            if d is None:
                continue
            vals = np.atleast_2d(np.asarray(d.values))
            if vals.shape[-1] != np.size(e.values) and vals.shape[0] == np.size(e.values):
                vals = vals.T
            n = vals.shape[0]
            if kindlab == "total":
                tr = [{"index": i, "label": "Total" if n == 1 else "Total %d" % i}
                      for i in range(n)]
            else:
                tr = [{"index": i, "label": labels[i] if i < len(labels) else "proj %d" % i}
                      for i in range(n)]
            item = dict(base)
            item.update({
                "id": "dos:%s:%s" % (name, field), "kind": "xy",
                "label": "%s - %s DOS (%d curve%s)" % (name, kindlab, n, "" if n == 1 else "s"),
                "x": {"name": "Energy", "dim": e.dim, "unit": e.unit,
                      "unit_raw": e.unit_raw, "n": int(np.size(e.values))},
                "y": {"name": "DOS", "dim": d.dim, "unit": d.unit, "unit_raw": d.unit_raw},
                "traces": tr, "meta": meta, "family": "dos",
            })
            out.append(item)
        return out

    # -- band structure ----------------------------------------------------
    def _band_items(self, name, g, base):
        out = []
        cand = None
        for key in ("_bands", "bands", "eigenvalues", "energies", "_energies"):
            if key in g:
                p = read_pq(g[key], key)
                if p is not None and np.asarray(p.values).ndim >= 2:
                    cand = p
                    break
        if cand is None:
            pqs = []
            self._walk_pqs(g, pqs)
            for p in pqs:
                if np.asarray(p.values).ndim == 2 and p.dim == "energy":
                    cand = p
                    break
        if cand is None:
            return out
        vals = np.asarray(cand.values)
        if vals.ndim > 2:
            vals = vals.reshape(vals.shape[0], -1)
        nk, nb = vals.shape
        meta = {}
        if "fermi_level" in g:
            p = read_pq(g["fermi_level"], "fermi_level")
            if p is not None:
                meta["fermi_level"] = {"value": float(np.ravel(p.values)[0]),
                                       "unit": p.unit, "dim": p.dim}
        labels, ticks = self._route(g, nk)
        item = dict(base)
        item.update({
            "id": "band:%s:%s" % (name, cand.name), "kind": "xy",
            "label": "%s - band structure (%d bands, %d k-points)" % (name, nb, nk),
            "x": {"name": "k-point", "dim": "dimensionless", "unit": "-",
                  "unit_raw": "", "n": int(nk)},
            "y": {"name": "Energy", "dim": cand.dim, "unit": cand.unit,
                  "unit_raw": cand.unit_raw},
            "traces": [{"index": i, "label": "band %d" % (i + 1)} for i in range(nb)],
            "meta": meta, "family": "bands",
            "ticks": ticks, "tick_labels": labels, "path": cand.path,
        })
        out.append(item)
        return out

    def _route(self, g, nk):
        """High-symmetry point labels, if the object stores a route."""
        labels, ticks = [], []
        for key in ("route", "_route", "symmetry_labels"):
            if key in g and _is_group(g[key]):
                node = g[key]
                for k in _numsort(list(node.keys())):
                    try:
                        v = node[k]
                        if _is_group(v) and "data" in v:
                            labels.append(_s(v["data"][()]))
                        elif _is_dataset(v):
                            labels.append(_s(v[()]))
                    except Exception:
                        pass
                break
        if labels:
            n = len(labels)
            ticks = [int(round(i * (nk - 1) / float(max(n - 1, 1)))) for i in range(n)]
        return labels, ticks

    # -- grids -------------------------------------------------------------
    def _grid_item(self, name, g, base):
        gv = g["GridValues"]
        unit_raw = ""
        if "unit" in gv:
            u = gv["unit"]
            if "unit_name" in u:
                un = u["unit_name"]
                unit_raw = _s(un["data"][()]) if _is_group(un) else _s(un[()])
            elif "data" in u:
                unit_raw = _s(u["data"][()])
        dim, unit = U.qatk_unit(unit_raw, "grid")
        comps = _numsort(list(gv["data"].keys())) if "data" in gv else []
        shape, cell = None, None
        if comps:
            d0 = gv["data"][comps[0]]
            gd = d0["grid_descriptor"]
            shape = [int(gd["ni"][()]), int(gd["nj"][()]), int(gd["nk"][()])]
            uc = gd["unit_cell"]
            cell = [list(map(float, uc["u%d" % i]["data"][()])) for i in range(3)]
        spin_names = self._spin_names(g, len(comps))
        item = dict(base)
        item.update({
            "id": "grid:%s" % name, "kind": "grid",
            "label": "%s - 3D grid %s" % (name, "x".join(map(str, shape)) if shape else ""),
            "shape": shape, "cell_bohr": cell, "n_components": len(comps),
            "components": spin_names,
            "dim": dim, "unit": unit, "unit_raw": unit_raw,
            "target": U.NATIVE_DEFAULTS.get(dim, (unit, unit))[1] if dim else unit,
            "family": "grid",
        })
        return item

    def _spin_names(self, g, n):
        if n <= 1:
            return ["all"]
        up_is_sum = False
        gv = g.get("GridValues")
        if gv is not None and "up_component_is_sum" in gv:
            try:
                up_is_sum = bool(int(gv["up_component_is_sum"]["data"][()]))
            except Exception:
                pass
        if n == 2:
            return ["sum", "difference"] if up_is_sum else ["up", "down"]
        return ["component %d" % i for i in range(n)]

    # -- structure ---------------------------------------------------------
    def _struct_item(self, name, g, base):
        s = self.structure(name)
        item = dict(base)
        item.update({
            "id": "struct:%s" % name, "kind": "structure",
            "label": "%s - structure (%d atoms)" % (name, len(s["elements"]) if s else 0),
            "formula": s["formula"] if s else "", "family": "structure",
        })
        return item

    def _find_config(self, group):
        """Locate the AtomicConfiguration node inside an object."""
        if "AtomicConfiguration" in group:
            return group["AtomicConfiguration"], group
        if "Analysis" in group and "configuration" in group["Analysis"]:
            cfg = group["Analysis"]["configuration"]
            if "AtomicConfiguration" in cfg:
                return cfg["AtomicConfiguration"], cfg
        return None, None

    def structure(self, object_name):
        """Atoms + lattice, in Angstrom."""
        if object_name not in self.h5:
            return None
        g = self.h5[object_name]
        cfg, holder = self._find_config(g)
        if cfg is None:
            return None
        coords = read_pq(cfg["cartesian_coordinates"], "cartesian_coordinates") \
            if "cartesian_coordinates" in cfg else None
        if coords is None:
            return None
        pos = np.asarray(coords.to("Angstrom"), dtype=float).reshape(-1, 3)
        z = np.asarray(cfg["elements"]["atomic_numbers"]["data"][()], dtype=int).ravel()
        syms = [ELEMENTS[i] if 0 <= i < len(ELEMENTS) else "X" for i in z]
        cell = None
        bl = None
        for holder_node in (holder, g):
            if holder_node is not None and "bravais_lattice" in holder_node:
                bl = holder_node["bravais_lattice"]
                break
        if bl is not None and "BravaisLattice" in bl:
            for key in ("primitive_vectors", "convential_vectors", "conventional_vectors"):
                if key in bl["BravaisLattice"]:
                    p = read_pq(bl["BravaisLattice"][key], key)
                    if p is not None:
                        cell = np.asarray(p.to("Angstrom"), dtype=float).reshape(3, 3)
                        break
        masses = None
        if "atomic_masses" in cfg:
            p = read_pq(cfg["atomic_masses"], "atomic_masses")
            if p is not None:
                masses = np.asarray(p.to("amu"), dtype=float).ravel()
        order, counts = [], {}
        for sym in syms:
            if sym not in counts:
                order.append(sym)
                counts[sym] = 0
            counts[sym] += 1
        formula = "".join("%s%d" % (s, counts[s]) if counts[s] > 1 else s for s in order)
        return {"elements": syms, "z": z.tolist(), "positions": pos,
                "cell": cell, "masses": masses, "formula": formula,
                "n_atoms": len(syms)}

    # -- data access -------------------------------------------------------
    def xy(self, item_id):
        """Return (x_pq_like_dict, Y matrix, item) for an 'xy' item."""
        item = self._by_id(item_id)
        if item is None:
            raise KeyError("unknown item %s" % item_id)
        if item_id.startswith("dos:"):
            _, name, field = item_id.split(":", 2)
            g = self.h5[name]
            e = read_pq(g["energies"], "energies")
            d = read_pq(g[field], field)
            x = np.asarray(e.values, dtype=float).ravel()
            y = np.atleast_2d(np.asarray(d.values, dtype=float))
            if y.shape[-1] != x.size and y.shape[0] == x.size:
                y = y.T
            return x, y, item, e, d
        if item_id.startswith("band:"):
            p = _pq_at(self.h5, item["path"])
            vals = np.asarray(p.values, dtype=float)
            if vals.ndim > 2:
                vals = vals.reshape(vals.shape[0], -1)
            y = vals.T                      # (nbands, nk)
            x = np.arange(vals.shape[0], dtype=float)
            xp = PQ("k-point", "", x, "")
            return x, y, item, xp, p
        if item_id.startswith("pq:"):
            p = _pq_at(self.h5, item["path"])
            vals = np.asarray(p.values, dtype=float)
            if vals.ndim == 0:
                vals = vals.reshape(1)
            if vals.ndim == 1:
                y = vals.reshape(1, -1)
            else:
                y = vals.reshape(vals.shape[0], -1)
            x = np.arange(y.shape[1], dtype=float)
            return x, y, item, PQ("index", "", x, ""), p
        raise ValueError("item %s is not an xy item" % item_id)

    def array(self, path):
        return _pq_at(self.h5, path)

    def grid(self, object_name, component=0):
        """Full 3D grid array + cell (Bohr) + unit info."""
        g = self.h5[object_name]
        gv = g["GridValues"]
        comps = _numsort(list(gv["data"].keys()))
        node = gv["data"][comps[int(component)]]
        gd = node["grid_descriptor"]
        ni, nj, nk = int(gd["ni"][()]), int(gd["nj"][()]), int(gd["nk"][()])
        flat = np.asarray(node["data"][()], dtype=float)
        vals = flat.reshape(ni, nj, nk)
        uc = gd["unit_cell"]
        cell = np.array([list(map(float, uc["u%d" % i]["data"][()])) for i in range(3)])
        origin = np.zeros(3)
        if "origo" in uc:
            origin = np.asarray(uc["origo"]["data"][()], dtype=float).ravel()
        unit_raw = ""
        if "unit" in gv and "unit_name" in gv["unit"]:
            un = gv["unit"]["unit_name"]
            unit_raw = _s(un["data"][()]) if _is_group(un) else _s(un[()])
        dim, unit = U.qatk_unit(unit_raw, "grid")
        return {"values": vals, "cell_bohr": cell, "origin_bohr": origin,
                "shape": (ni, nj, nk), "dim": dim, "unit": unit, "unit_raw": unit_raw,
                "structure": self.structure(object_name)}

    def _by_id(self, item_id):
        for it in self.items():
            if it["id"] == item_id:
                return it
        return None

    def describe(self):
        objs = []
        for name in self.object_names():
            g = self.h5[name]
            ann = ""
            if "__annotation__" in g:
                ann = _attr(g["__annotation__"], "annotation", "") or ""
            objs.append({"name": name, "cls": name.rsplit("_", 1)[0], "annotation": ann})
        return {"kind": self.kind, "path": self.path,
                "file": os.path.basename(self.path),
                "objects": objs, "items": self.items()}


def _pq_at(h5, path):
    node = h5[path.rstrip("/")]
    # path may point at the PQ group itself, or at .../array/data
    if _is_dataset(node):
        parent = h5[path.rsplit("/", 2)[0]]
        pq = read_pq(parent)
        if pq is not None:
            return pq
        return PQ(path.split("/")[-1], path, node[()], "")
    pq = read_pq(node)
    if pq is None:
        raise KeyError("not a physical quantity: %s" % path)
    return pq


# --------------------------------------------------------------------------
# QuantumATK plot-export .txt
# --------------------------------------------------------------------------
_BLOCK_RE = re.compile(r"^\s*(\w+)\((.*)\)\s*$")
_COUNT_RE = re.compile(r"^\s*xData\s*\[(\d+)\]\s*,\s*yData\s*\[(\d+)\]")
_SINGLE_RE = re.compile(r"^\s*([xy])Data\s*=\s*([-\deE\.\+]+)\s*(\S*)\s*$")


class QatkText(object):
    """Parser for the .txt files exported from NanoLab plot windows."""

    kind = "qatk_txt"

    def __init__(self, path):
        self.path = path
        self.title = ""
        self.blocks = []      # [{label, kind, x, y, xunit, yunit}]
        self.markers = []     # [{label, axis, value, unit}]
        self._parse()

    def _parse(self):
        with open(self.path, "r") as fh:
            lines = fh.read().splitlines()
        i = 0
        while i < len(lines) and set(lines[i].strip()) <= set("-"):
            i += 1
        if i < len(lines):
            self.title = lines[i].strip()
            i += 1
        cur = None
        while i < len(lines):
            line = lines[i]
            m = _BLOCK_RE.match(line)
            if m:
                kind, label = m.group(1), m.group(2)
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                sm = _SINGLE_RE.match(nxt)
                if sm:
                    self.markers.append({"label": label, "kind": kind,
                                         "axis": sm.group(1),
                                         "value": float(sm.group(2)),
                                         "unit_raw": sm.group(3)})
                    i += 2
                    continue
                cm = _COUNT_RE.match(nxt)
                if cm:
                    units = lines[i + 2] if i + 2 < len(lines) else ""
                    parts = [p.strip() for p in units.split(",")]
                    xu = parts[0] if parts else ""
                    yu = parts[1] if len(parts) > 1 else ""
                    cur = {"label": label, "kind": kind, "x": [], "y": [],
                           "xunit_raw": xu, "yunit_raw": yu}
                    self.blocks.append(cur)
                    i += 3
                    continue
                i += 1
                continue
            if cur is not None and "," in line:
                parts = line.split(",")
                try:
                    cur["x"].append(float(parts[0]))
                    cur["y"].append(float(parts[1]))
                except (ValueError, IndexError):
                    cur = None
                i += 1
                continue
            i += 1
        for b in self.blocks:
            b["x"] = np.array(b["x"], dtype=float)
            b["y"] = np.array(b["y"], dtype=float)
            b["xdim"], b["xunit"] = U.qatk_unit(b["xunit_raw"])
            b["ydim"], b["yunit"] = U.qatk_unit(b["yunit_raw"])

    def items(self):
        if not self.blocks:
            return []
        b0 = self.blocks[0]
        meta = {}
        for mk in self.markers:
            if mk["axis"] == "x" and "fermi" in mk["label"].lower():
                dim, unit = U.qatk_unit(mk["unit_raw"])
                meta["fermi_level"] = {"value": mk["value"], "unit": unit, "dim": dim}
        return [{
            "id": "txt:all", "kind": "xy", "family": "txt",
            "label": "%s (%d curve%s)" % (self.title or os.path.basename(self.path),
                                          len(self.blocks), "" if len(self.blocks) == 1 else "s"),
            "object": os.path.basename(self.path), "cls": "QuantumATK text export",
            "annotation": self.title,
            "x": {"name": "X", "dim": b0["xdim"], "unit": b0["xunit"],
                  "unit_raw": b0["xunit_raw"], "n": int(b0["x"].size)},
            "y": {"name": "Y", "dim": b0["ydim"], "unit": b0["yunit"],
                  "unit_raw": b0["yunit_raw"]},
            "traces": [{"index": i, "label": b["label"]} for i, b in enumerate(self.blocks)],
            "meta": meta,
        }]

    def xy(self, item_id):
        item = self.items()[0]
        x = self.blocks[0]["x"]
        n = x.size
        rows = []
        for b in self.blocks:
            yy = b["y"]
            if yy.size != n:
                yy = np.interp(x, b["x"], b["y"])
            rows.append(yy)
        y = np.array(rows)
        xp = PQ("X", "", x, self.blocks[0]["xunit_raw"])
        yp = PQ("Y", "", y, self.blocks[0]["yunit_raw"])
        return x, y, item, xp, yp

    def describe(self):
        return {"kind": self.kind, "path": self.path,
                "file": os.path.basename(self.path),
                "objects": [{"name": os.path.basename(self.path),
                             "cls": "QuantumATK text export", "annotation": self.title}],
                "items": self.items()}

    def close(self):
        pass


# --------------------------------------------------------------------------
# generic table / generic HDF5
# --------------------------------------------------------------------------
class TableFile(object):
    kind = "table"

    def __init__(self, path):
        self.path = path
        self.columns, self.data = self._read()

    def _read(self):
        with open(self.path, "r") as fh:
            raw = fh.read().splitlines()
        rows, header = [], None
        for line in raw:
            t = line.strip()
            if not t or t.startswith("#"):
                if header is None and t.startswith("#"):
                    header = t.lstrip("#").replace(",", " ").split()
                continue
            parts = re.split(r"[,;\t]+|\s+", t)
            try:
                rows.append([float(p) for p in parts if p != ""])
            except ValueError:
                header = [p for p in parts if p != ""]
        if not rows:
            raise ValueError("no numeric data in %s" % self.path)
        n = min(len(r) for r in rows)
        arr = np.array([r[:n] for r in rows], dtype=float)
        if not header or len(header) != n:
            header = ["col%d" % i for i in range(n)]
        return header, arr

    def items(self):
        return [{
            "id": "table:all", "kind": "xy", "family": "table",
            "label": "%s (%d columns x %d rows)" % (os.path.basename(self.path),
                                                    self.data.shape[1], self.data.shape[0]),
            "object": os.path.basename(self.path), "cls": "table", "annotation": "",
            "x": {"name": self.columns[0], "dim": None, "unit": "", "unit_raw": "",
                  "n": int(self.data.shape[0])},
            "y": {"name": "value", "dim": None, "unit": "", "unit_raw": ""},
            "traces": [{"index": i, "label": self.columns[i + 1]}
                       for i in range(self.data.shape[1] - 1)],
            "meta": {}, "columns": self.columns,
        }]

    def xy(self, item_id):
        x = self.data[:, 0]
        y = self.data[:, 1:].T
        return x, y, self.items()[0], PQ("x", "", x, ""), PQ("y", "", y, "")

    def describe(self):
        return {"kind": self.kind, "path": self.path,
                "file": os.path.basename(self.path),
                "objects": [{"name": os.path.basename(self.path), "cls": "table",
                             "annotation": ", ".join(self.columns)}],
                "items": self.items()}

    def close(self):
        pass


def is_qatk_hdf5(path):
    if h5py is None:
        return False
    try:
        with h5py.File(path, "r") as f:
            keys = list(f.keys())
            if "__metadata__" in keys:
                return True
            for k in keys:
                o = f[k]
                if _is_group(o) and "class" in o.attrs:
                    return True
    except Exception:
        return False
    return False


def open_source(path):
    """Dispatch on file type."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".hdf5", ".h5", ".nc4"):
        return QatkHDF5(path)
    if ext in (".txt", ".dat", ".csv", ".xy"):
        with open(path, "r") as fh:
            head = fh.read(4096)
        if "xData" in head or head.lstrip().startswith("-" * 20):
            return QatkText(path)
        return TableFile(path)
    raise ValueError("unsupported file type: %s" % ext)
