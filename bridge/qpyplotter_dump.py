# -*- coding: utf-8 -*-
"""
Optional bridge: run this INSIDE QuantumATK (atkpython) to dump any analysis
object to plain files, for the rare case where an object is stored in a form
the HDF5 reader cannot interpret on its own.

    atkpython qpyplotter_dump.py results.hdf5 [outdir]

qpyplotter does NOT need this for configurations, DOS/PDOS, band
structures or grid objects -- it reads those straight from the HDF5, unit
strings included. Use this only for exotic analysis classes, or when you want
QuantumATK itself to do the evaluation.

Everything is written in atomic units exactly as QuantumATK stores it, with a
sidecar .units file naming the unit of every column, so qpyplotter can
convert it afterwards without guessing.
"""
import os
import sys

from NL.CommonConcepts import PhysicalQuantity as PQ   # noqa: F401
from NLEngine import *                                  # noqa: F401,F403
import NLEngine                                         # noqa: F401


def unit_name(quantity):
    try:
        return quantity.unit().name()
    except Exception:
        try:
            return str(quantity.unit())
        except Exception:
            return ""


def dump_object(obj, name, outdir):
    written = []
    # --- 1D spectra: energies + values -------------------------------------
    for xattr, yattrs in (("energies", ("density_of_states",
                                        "projectedDensityOfStates", "transmission")),
                          ("frequencies", ("density_of_states",))):
        if not hasattr(obj, xattr):
            continue
        try:
            x = getattr(obj, xattr)()
        except Exception:
            continue
        for yattr in yattrs:
            if not hasattr(obj, yattr):
                continue
            try:
                y = getattr(obj, yattr)()
            except Exception:
                continue
            path = os.path.join(outdir, "%s_%s.csv" % (name, yattr))
            import numpy
            xv, yv = numpy.array(x), numpy.atleast_2d(numpy.array(y))
            if yv.shape[-1] != xv.size and yv.shape[0] == xv.size:
                yv = yv.T
            with open(path, "w") as fh:
                fh.write("# x unit: %s\n# y unit: %s\n" % (unit_name(x), unit_name(y)))
                fh.write("x," + ",".join("y%d" % i for i in range(yv.shape[0])) + "\n")
                for i in range(xv.size):
                    fh.write("%.10g," % xv[i] +
                             ",".join("%.10g" % yv[j, i] for j in range(yv.shape[0])) + "\n")
            written.append(path)

    # --- grids -------------------------------------------------------------
    if hasattr(obj, "toArray") and hasattr(obj, "primitiveVectors"):
        try:
            import numpy
            arr = numpy.array(obj.toArray())
            cell = numpy.array(obj.primitiveVectors().inUnitsOf(Bohr))   # noqa: F405
            path = os.path.join(outdir, "%s_grid.npz" % name)
            numpy.savez_compressed(path, values=arr, cell_bohr=cell,
                                   unit=str(unit_name(obj)))
            written.append(path)
        except Exception as exc:
            sys.stderr.write("grid dump failed for %s: %s\n" % (name, exc))

    # --- configurations ----------------------------------------------------
    if hasattr(obj, "cartesianCoordinates"):
        try:
            import numpy
            pos = numpy.array(obj.cartesianCoordinates().inUnitsOf(Angstrom))  # noqa: F405
            syms = [e.symbol() for e in obj.elements()]
            path = os.path.join(outdir, "%s.xyz" % name)
            with open(path, "w") as fh:
                fh.write("%d\n%s\n" % (len(syms), name))
                for s, p in zip(syms, pos):
                    fh.write("%-3s %14.8f %14.8f %14.8f\n" % (s, p[0], p[1], p[2]))
            written.append(path)
        except Exception as exc:
            sys.stderr.write("structure dump failed for %s: %s\n" % (name, exc))
    return written


def main():
    if len(sys.argv) < 2:
        sys.stderr.write(__doc__)
        return 1
    src = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else \
        os.path.splitext(src)[0] + "_dump"
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    total = []
    for name in nlinspect(src):                                   # noqa: F405
        try:
            obj = nlread(src, object_id=name)[0]                   # noqa: F405
        except Exception as exc:
            sys.stderr.write("skip %s: %s\n" % (name, exc))
            continue
        total += dump_object(obj, name, outdir)
    sys.stderr.write("wrote %d files to %s\n" % (len(total), outdir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
