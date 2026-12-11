# -*- coding: utf-8 -*-
"""
Writers that turn QuantumATK data into formats other tools actually read.

Volumetric (EDD / electron density / potentials)  ->  VESTA, VMD, XCrySDen:
    * Gaussian cube        (.cube)   - VESTA, VMD, Avogadro, Multiwfn
    * VASP CHGCAR/PARCHG   (CHGCAR)  - VESTA (isosurface + 2D slice)
    * XCrySDen 3D grid     (.xsf)    - VESTA, XCrySDen
    * VESTA native grid    (.grd)    - VESTA

Structures -> POSCAR / CIF / XYZ / XSF.

Analysis of grids -> planar average, macroscopic average, 2D slices,
integrated charge transfer.

All grid maths is done on the QuantumATK-native (Bohr-based) cell; the target
unit for the values, and the length unit of the exported cell, are explicit.
"""
from __future__ import unicode_literals

import numpy as np

from . import units as U

BOHR_ANG = U.BOHR_ANG


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def cell_in(cell_bohr, length_unit):
    return U.convert(np.asarray(cell_bohr, dtype=float), "length", "Bohr", length_unit)


def cell_volume(cell, ):
    return abs(float(np.linalg.det(np.asarray(cell, dtype=float))))


def convert_values(values, dim, src_unit, dst_unit):
    if dim is None or dst_unit is None or src_unit == dst_unit:
        return np.asarray(values, dtype=float)
    return U.convert(np.asarray(values, dtype=float), dim, src_unit, dst_unit)


def _fmt_rows(flat, per_line, fmt):
    out = []
    n = len(flat)
    for i in range(0, n, per_line):
        out.append(" ".join(fmt % v for v in flat[i:i + per_line]))
    return "\n".join(out)


# --------------------------------------------------------------------------
# Gaussian cube
# --------------------------------------------------------------------------
def write_cube(fh, values, cell_bohr, structure=None, origin_bohr=None,
               comment1="QuantumATK export", comment2="", value_scale=1.0):
    """Gaussian cube. Lengths are Bohr (the format's own convention).

    ``values`` is indexed [i, j, k] along the three cell vectors; cube stores
    i slowest, k fastest, which matches C order, so a plain ravel() is right.
    """
    v = np.asarray(values, dtype=float) * float(value_scale)
    ni, nj, nk = v.shape
    cell = np.asarray(cell_bohr, dtype=float)
    o = np.zeros(3) if origin_bohr is None else np.asarray(origin_bohr, dtype=float)
    if structure and len(structure.get("elements", [])):
        z = structure["z"]
        pos = np.asarray(structure["positions"], dtype=float) / BOHR_ANG   # Ang -> Bohr
    else:
        z, pos = [], np.zeros((0, 3))
    lines = [comment1, comment2 or "values in %s" % "grid units"]
    lines.append("%5d %12.6f %12.6f %12.6f" % (len(z), o[0], o[1], o[2]))
    for n, vec in zip((ni, nj, nk), cell):
        d = vec / float(n)
        lines.append("%5d %12.6f %12.6f %12.6f" % (n, d[0], d[1], d[2]))
    for zi, p in zip(z, pos):
        lines.append("%5d %12.6f %12.6f %12.6f %12.6f" % (zi, float(zi), p[0], p[1], p[2]))
    fh.write("\n".join(lines) + "\n")
    fh.write(_fmt_rows(v.ravel(order="C"), 6, "%13.5E") + "\n")


# --------------------------------------------------------------------------
# VASP CHGCAR / PARCHG
# --------------------------------------------------------------------------
def write_chgcar(fh, values, cell_bohr, structure, title="QuantumATK export",
                 multiply_by_volume=True, value_scale=1.0):
    """VASP CHGCAR, the format VESTA is happiest with for charge densities.

    VASP stores rho * V_cell, and VESTA divides by the cell volume when it
    reads the file; keep ``multiply_by_volume=True`` so the numbers VESTA
    displays are the density in the unit you asked for.
    """
    v = np.asarray(values, dtype=float) * float(value_scale)
    cell_ang = cell_in(cell_bohr, "Angstrom")
    vol = cell_volume(cell_ang)
    if multiply_by_volume:
        v = v * vol
    if not structure or not len(structure.get("elements", [])):
        raise ValueError("CHGCAR needs the atomic structure")
    syms = list(structure["elements"])
    pos = np.asarray(structure["positions"], dtype=float)
    frac = np.linalg.solve(np.asarray(cell_ang, dtype=float).T, pos.T).T % 1.0
    order = sorted(range(len(syms)), key=lambda i: (syms[i], i))
    groups, counts = [], []
    for i in order:
        if groups and groups[-1] == syms[i]:
            counts[-1] += 1
        else:
            groups.append(syms[i])
            counts.append(1)
    out = [title, "1.0"]
    for row in cell_ang:
        out.append("  %21.16f %21.16f %21.16f" % tuple(row))
    out.append("   " + "  ".join(groups))
    out.append("   " + "  ".join(str(c) for c in counts))
    out.append("Direct")
    for i in order:
        out.append("  %19.16f %19.16f %19.16f" % tuple(frac[i]))
    out.append("")
    ni, nj, nk = v.shape
    out.append(" %5d %5d %5d" % (ni, nj, nk))
    fh.write("\n".join(out) + "\n")
    # CHGCAR runs the first index fastest -> Fortran order
    fh.write(_fmt_rows(v.ravel(order="F"), 5, "%17.11E") + "\n")


# --------------------------------------------------------------------------
# XCrySDen / XSF
# --------------------------------------------------------------------------
def write_xsf(fh, values, cell_bohr, structure, origin_bohr=None,
              value_scale=1.0, data_name="QuantumATK_grid"):
    """XSF 3D datagrid (Angstrom). Grid is written with the periodic image
    repeated, i.e. n+1 points per axis, which is what XSF/VESTA expect."""
    v = np.asarray(values, dtype=float) * float(value_scale)
    cell = cell_in(cell_bohr, "Angstrom")
    o = np.zeros(3) if origin_bohr is None else cell_in(origin_bohr, "Angstrom")
    lines = ["CRYSTAL", "PRIMVEC"]
    for row in cell:
        lines.append("  %14.8f %14.8f %14.8f" % tuple(row))
    if structure and len(structure.get("elements", [])):
        lines.append("PRIMCOORD")
        lines.append("  %d 1" % len(structure["elements"]))
        for zi, p in zip(structure["z"], np.asarray(structure["positions"], dtype=float)):
            lines.append("  %3d %14.8f %14.8f %14.8f" % (zi, p[0], p[1], p[2]))
    ni, nj, nk = v.shape
    w = np.empty((ni + 1, nj + 1, nk + 1), dtype=float)
    w[:ni, :nj, :nk] = v
    w[ni, :, :] = w[0, :, :]
    w[:, nj, :] = w[:, 0, :]
    w[:, :, nk] = w[:, :, 0]
    lines.append("BEGIN_BLOCK_DATAGRID_3D")
    lines.append("  %s" % data_name)
    lines.append("  BEGIN_DATAGRID_3D_%s" % data_name)
    lines.append("    %d %d %d" % (ni + 1, nj + 1, nk + 1))
    lines.append("    %14.8f %14.8f %14.8f" % tuple(o))
    for row in cell:
        lines.append("    %14.8f %14.8f %14.8f" % tuple(row))
    fh.write("\n".join(lines) + "\n")
    fh.write(_fmt_rows(w.ravel(order="F"), 6, "%15.7E") + "\n")
    fh.write("  END_DATAGRID_3D\nEND_BLOCK_DATAGRID_3D\n")


# --------------------------------------------------------------------------
# VESTA native .grd
# --------------------------------------------------------------------------
def write_grd(fh, values, cell_bohr, title="QuantumATK export", value_scale=1.0):
    v = np.asarray(values, dtype=float) * float(value_scale)
    cell = cell_in(cell_bohr, "Angstrom")
    a, b, c = [float(np.linalg.norm(r)) for r in cell]
    def ang(u, w):
        return float(np.degrees(np.arccos(np.dot(u, w) / (np.linalg.norm(u) * np.linalg.norm(w)))))
    alpha, beta, gamma = ang(cell[1], cell[2]), ang(cell[0], cell[2]), ang(cell[0], cell[1])
    ni, nj, nk = v.shape
    fh.write("%s\n" % title)
    fh.write("%10.6f %10.6f %10.6f %10.4f %10.4f %10.4f\n" % (a, b, c, alpha, beta, gamma))
    fh.write("%d %d %d\n" % (ni, nj, nk))
    fh.write(_fmt_rows(v.ravel(order="F"), 6, "%15.7E") + "\n")


# --------------------------------------------------------------------------
# structures
# --------------------------------------------------------------------------
def write_poscar(fh, structure, title=None, direct=True):
    cell = np.asarray(structure["cell"], dtype=float)
    syms = list(structure["elements"])
    pos = np.asarray(structure["positions"], dtype=float)
    order = sorted(range(len(syms)), key=lambda i: (syms[i], i))
    groups, counts = [], []
    for i in order:
        if groups and groups[-1] == syms[i]:
            counts[-1] += 1
        else:
            groups.append(syms[i])
            counts.append(1)
    out = [title or structure.get("formula", "structure"), "1.0"]
    for row in cell:
        out.append("  %21.16f %21.16f %21.16f" % tuple(row))
    out.append("   " + "  ".join(groups))
    out.append("   " + "  ".join(str(c) for c in counts))
    if direct:
        frac = np.linalg.solve(cell.T, pos.T).T % 1.0
        out.append("Direct")
        for i in order:
            out.append("  %19.16f %19.16f %19.16f" % tuple(frac[i]))
    else:
        out.append("Cartesian")
        for i in order:
            out.append("  %19.16f %19.16f %19.16f" % tuple(pos[i]))
    fh.write("\n".join(out) + "\n")


def write_xyz(fh, structure, comment=None):
    syms = structure["elements"]
    pos = np.asarray(structure["positions"], dtype=float)
    cell = structure.get("cell")
    if comment is None:
        if cell is not None:
            comment = 'Lattice="%s" Properties=species:S:1:pos:R:3' % \
                      " ".join("%.8f" % x for x in np.asarray(cell).ravel())
        else:
            comment = structure.get("formula", "")
    fh.write("%d\n%s\n" % (len(syms), comment))
    for s, p in zip(syms, pos):
        fh.write("%-3s %15.8f %15.8f %15.8f\n" % (s, p[0], p[1], p[2]))


def write_cif(fh, structure, title="QuantumATK export"):
    cell = np.asarray(structure["cell"], dtype=float)
    a, b, c = [float(np.linalg.norm(r)) for r in cell]
    def ang(u, w):
        return float(np.degrees(np.arccos(np.dot(u, w) / (np.linalg.norm(u) * np.linalg.norm(w)))))
    alpha, beta, gamma = ang(cell[1], cell[2]), ang(cell[0], cell[2]), ang(cell[0], cell[1])
    frac = np.linalg.solve(cell.T, np.asarray(structure["positions"], dtype=float).T).T % 1.0
    out = ["data_%s" % title.replace(" ", "_"),
           "_symmetry_space_group_name_H-M   'P 1'",
           "_symmetry_Int_Tables_number      1",
           "_cell_length_a    %.8f" % a, "_cell_length_b    %.8f" % b,
           "_cell_length_c    %.8f" % c, "_cell_angle_alpha %.6f" % alpha,
           "_cell_angle_beta  %.6f" % beta, "_cell_angle_gamma %.6f" % gamma,
           "_cell_volume      %.6f" % cell_volume(cell),
           "loop_", " _atom_site_label", " _atom_site_type_symbol",
           " _atom_site_fract_x", " _atom_site_fract_y", " _atom_site_fract_z",
           " _atom_site_occupancy"]
    counter = {}
    for s, f in zip(structure["elements"], frac):
        counter[s] = counter.get(s, 0) + 1
        out.append(" %-6s %-3s %11.8f %11.8f %11.8f  1.0"
                   % ("%s%d" % (s, counter[s]), s, f[0], f[1], f[2]))
    fh.write("\n".join(out) + "\n")


def write_xsf_structure(fh, structure):
    cell = np.asarray(structure["cell"], dtype=float)
    out = ["CRYSTAL", "PRIMVEC"]
    for row in cell:
        out.append("  %14.8f %14.8f %14.8f" % tuple(row))
    out.append("PRIMCOORD")
    out.append("  %d 1" % len(structure["elements"]))
    for zi, p in zip(structure["z"], np.asarray(structure["positions"], dtype=float)):
        out.append("  %3d %14.8f %14.8f %14.8f" % (zi, p[0], p[1], p[2]))
    fh.write("\n".join(out) + "\n")


# --------------------------------------------------------------------------
# grid analysis
# --------------------------------------------------------------------------
AXIS_INDEX = {"a": 0, "b": 1, "c": 2, "x": 0, "y": 1, "z": 2, 0: 0, 1: 1, 2: 2}


def planar_average(values, cell_bohr, axis="c", length_unit="Angstrom"):
    """Average over the two planes perpendicular to ``axis``.

    Returns (distance, average). Distance runs along the chosen lattice
    vector, expressed in ``length_unit``.
    """
    ax = AXIS_INDEX[axis]
    v = np.asarray(values, dtype=float)
    other = tuple(i for i in (0, 1, 2) if i != ax)
    avg = v.mean(axis=other)
    cell = cell_in(cell_bohr, length_unit)
    L = float(np.linalg.norm(cell[ax]))
    n = avg.size
    d = np.arange(n, dtype=float) * (L / n)
    return d, avg


def macroscopic_average(d, avg, period):
    """Running average over one ``period`` (same unit as ``d``) -- the standard
    smoothing for work-function / band-offset plots. Periodic wrap-around."""
    n = avg.size
    if n < 2 or period <= 0:
        return avg.copy()
    step = float(d[1] - d[0])
    w = max(1, int(round(period / step)))
    if w >= n:
        return np.full(n, float(avg.mean()))
    kernel = np.ones(w) / float(w)
    ext = np.concatenate([avg[-w:], avg, avg[:w]])
    sm = np.convolve(ext, kernel, mode="same")
    return sm[w:w + n]


def line_profile(values, cell_bohr, axis="c", i=None, j=None, length_unit="Angstrom"):
    """1D cut through the grid along one axis at fixed indices on the others."""
    ax = AXIS_INDEX[axis]
    v = np.asarray(values, dtype=float)
    other = [k for k in (0, 1, 2) if k != ax]
    idx = [slice(None)] * 3
    picks = [i, j]
    for k, o in enumerate(other):
        idx[o] = v.shape[o] // 2 if picks[k] is None else int(picks[k])
    prof = v[tuple(idx)]
    cell = cell_in(cell_bohr, length_unit)
    L = float(np.linalg.norm(cell[ax]))
    d = np.arange(prof.size, dtype=float) * (L / prof.size)
    return d, prof


def slice_2d(values, cell_bohr, normal="c", index=None, fraction=None,
             length_unit="Angstrom"):
    """2D cut perpendicular to ``normal``. Returns (X, Y, Z) for pcolormesh."""
    ax = AXIS_INDEX[normal]
    v = np.asarray(values, dtype=float)
    n = v.shape[ax]
    if index is None:
        index = int(round((0.5 if fraction is None else float(fraction)) * (n - 1)))
    index = max(0, min(n - 1, int(index)))
    plane = np.take(v, index, axis=ax)
    other = [k for k in (0, 1, 2) if k != ax]
    cell = cell_in(cell_bohr, length_unit)
    u1, u2 = cell[other[0]], cell[other[1]]
    n1, n2 = plane.shape
    f1 = np.arange(n1, dtype=float)[:, None] / n1
    f2 = np.arange(n2, dtype=float)[None, :] / n2
    # real-space coordinates in the slice plane (handles non-orthogonal cells)
    e1 = u1 / np.linalg.norm(u1)
    e2p = u2 - np.dot(u2, e1) * e1
    e2 = e2p / np.linalg.norm(e2p)
    X = f1 * np.dot(u1, e1) + f2 * np.dot(u2, e1)
    Y = f1 * np.dot(u1, e2) + f2 * np.dot(u2, e2)
    return X, Y, plane, index


def grid_stats(values, cell_bohr, dim, src_unit, dst_unit):
    """Min/max/mean in the requested unit, plus the physically meaningful
    integral. For densities the integral is reported as an electron count,
    which is unit-independent and is the number worth quoting in a paper."""
    v = convert_values(values, dim, src_unit, dst_unit)
    vol_ang3 = cell_volume(cell_in(cell_bohr, "Angstrom"))
    nvox = float(v.size)
    out = {"min": float(v.min()), "max": float(v.max()), "mean": float(v.mean()),
           "abs_max": float(np.abs(v).max()),
           "integral": float(v.sum()) * vol_ang3 / nvox,
           "integral_unit": "%s * Angstrom^3" % dst_unit,
           "cell_volume_ang3": vol_ang3, "n_voxels": int(v.size)}
    si_unit = {"number_density": "1/m^3", "charge_density": "C/m^3"}.get(dim)
    if si_unit:
        vs = convert_values(values, dim, src_unit, si_unit)
        vol_si = vol_ang3 * 1e-30
        n_e = float(vs.sum()) * vol_si / nvox
        if dim == "charge_density":
            n_e = n_e / U.E_CHARGE
        out["electrons"] = n_e
        out["electrons_gained"] = float(vs[vs > 0].sum()) * vol_si / nvox / \
            (U.E_CHARGE if dim == "charge_density" else 1.0)
        out["electrons_lost"] = float(vs[vs < 0].sum()) * vol_si / nvox / \
            (U.E_CHARGE if dim == "charge_density" else 1.0)
    return out
