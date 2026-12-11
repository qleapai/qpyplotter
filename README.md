# qpyplotter

QuantumATK data out of atomic units — converted, plotted, and exported in the
formats you actually publish and post-process with.

Runs entirely on your machine (`127.0.0.1`), no internet. The GUI needs
**numpy, h5py, matplotlib**; the command-line converter needs nothing at all
beyond the Python standard library.

```bash
python qpyplotter.py                   # GUI at http://127.0.0.1:8765/
python qpyplotter.py convert FILE...   # convert .txt exports, no GUI
```

Windows: double-click `qpyplotter.bat` for the GUI, or drag `.txt` files onto
`convert.bat`.

---

## 1. The converter (no plotting)

`qpyplotter_convert.py` is a **single standalone file, standard library only**.
Copy it anywhere; it does not need the rest of qpyplotter.

```bash
python qpyplotter_convert.py "EDD 1d.txt"
```

```
EDD 1d.txt
    plot    : cartesian_a
    curves  : 2
    x       : Bohr             -> Angstrom
    y       : 1/Bohr**3        -> e/Angstrom^3
    note    : all-nan curve(s) in the source: Avg(#0)  (use --drop-empty to leave them out)
    wrote   : EDD 1d_converted.csv  (233 rows x 3 columns)
```

The output carries its own provenance, so a file is still self-explaining a
year later:

```
# Converted by qpyplotter_convert 1.0
# source      : EDD 1d.txt
# plot        : cartesian_a
# x           : Bohr -> Angstrom   (x 0.529177210903)
# y           : 1/Bohr**3 -> e/Angstrom^3   (x 6.7483344946)
x [Angstrom],#0 [e/Angstrom^3]
0,0.0001226303573
0.1051171675,0.0001344341367
```

Options:

| flag | effect |
|---|---|
| `-d, --outdir DIR` | write elsewhere (default: beside the input) |
| `-f, --format` | `csv`, `tsv`, `dat`, `txt` |
| `--x-unit`, `--y-unit` | pick the target explicitly instead of the conventional default |
| `--keep-units` | do not convert, just reformat as a table |
| `--split` | one file per curve instead of one wide table |
| `--drop-empty` | leave out curves that are entirely `nan` |
| `--no-header` | numbers only |
| `--precision N` | significant digits (default 10) |
| `--list-units [DIM]` | print the unit table |
| `--serve` | drag-and-drop page on port 8766 |

Curves on different x grids are written as separate files automatically rather
than being silently interpolated onto each other.

## 2. The GUI (convert + plot + export)

`python qpyplotter.py` opens a browser. It reads:

* **QuantumATK / NanoLab HDF5** (`nlsave` output, `*_results.hdf5`) —
  configurations, DOS and projected DOS (`Fe; l = 2` → `Fe d`), band
  structures, and any 3D grid object. Plus every other stored quantity in the
  file, each with its own unit, behind "Every other stored quantity".
* **NanoLab plot exports** (`.txt`) with the `Bohr , 1/Bohr**3` header.
* **Plain tables** — csv / dat / whitespace columns.

Figures are rendered by matplotlib **on the server**, so the browser preview is
the same file you export — no second rendering path to disagree with the PDF
that goes in the paper.

**Export formats**

| what | formats |
|---|---|
| figure | PNG, **SVG**, PDF, EPS, TIFF — any DPI, 600 default |
| converted data | CSV, TSV, DAT (spaces), JSON |
| reproducibility | standalone Python script that rebuilds the figure |
| volumetric | Gaussian `.cube`, VASP `CHGCAR`, XCrySDen `.xsf`, VESTA `.grd` |
| structure | POSCAR, CIF, XYZ, XSF |

SVG and EPS keep text as text (`svg.fonttype: none`, `pdf/ps.fonttype: 42`), so
labels stay editable in Illustrator or Inkscape.

Plot controls: journal presets (ACS / Nature single and double column,
presentation, poster), size in cm, font family and size, line widths, tick
direction and minor ticks, spines, grid, axis limits, log and inverted axes,
legend placement and columns, per-curve colour / width / dash / label / scale /
offset, colour-blind-safe palettes, fill under curves, Gaussian broadening,
per-atom normalisation, curve summing, spin up/down mirroring, Fermi line.

## Why the units matter

QuantumATK stores results in atomic units and mixes conventions inside a single
object. From a real `*_results.hdf5`:

| quantity | stored as | what you want |
|---|---|---|
| `energies` | `eV` | eV |
| `density_of_states` | `1/Hartree` | states eV⁻¹ |
| `fermi_level` | `Hartree` | eV |
| `ElectronDifferenceDensity` grid | `1/Bohr**3` | e Å⁻³ |
| grid cell vectors | Bohr | Å |
| `cartesian_coordinates` | `Ang` | Å |

Nothing is guessed: **the unit string is stored next to every array**, and both
tools read it.

28 dimensions, 153 units in the GUI. Energy (Hartree, Rydberg, eV, meV, J,
kJ/mol, kcal/mol, cm⁻¹, THz, K), length, force, pressure, time, velocity, mass,
charge, dipole, electric field, potential, electron and charge density, DOS,
wavevector, conductance, current, temperature, angle, magnetic moment and
field, area, volume, Seebeck, thermal conductance, mobility, polarizability.

CODATA 2018, checked against the standard values:

```
Hartree -> eV                 27.211386246
Rydberg -> eV                 13.605693123
Bohr -> Angstrom               0.529177211
Hartree/Bohr -> eV/Angstrom   51.42206748
Hartree/Bohr^3 -> GPa      29421.0157
states/Hartree -> states/eV    0.0367493222
1/Bohr^3 -> 1/Angstrom^3       6.7483344946
```

The **Unit calculator** button converts any number between any two units and
prints the whole reference table.

## Volumetric data → VESTA

Pick a grid object, choose the spin component (`sum`, `difference`, `up`,
`down`) and the value unit, then export. The cell and the atoms travel with the
file, so VESTA renders the charge density difference on the structure directly.
CHGCAR is written with the VASP convention (values multiplied by the cell
volume) so VESTA's own division by volume returns the density in your chosen
unit.

Grid analysis: planar average along a, b or c, macroscopic average with a
chosen period (work functions, band offsets), line profiles, and 2D slices as
heat maps with a symmetric diverging scale. Every grid reports its integral in
electrons — for a charge-density difference the spin sum must come out at zero.

## Analysis

Band centre (first moment — the d-band centre when a d PDOS is selected), RMS
band width, integrated states, position of the maximum, and the Fermi level and
band gaps in both native and converted units.

## Batch

**Batch convert all** walks a whole HDF5 and writes into `<file>_converted/`:
every curve object as CSV in conventional units, every structure as
POSCAR + CIF + XYZ, and every grid as `.cube`.

## Layout

```
qpyplotter/
  qpyplotter.py             launcher: GUI, or `convert` subcommand
  qpyplotter_convert.py     standalone converter, stdlib only, copyable alone
  qpyplotter.bat            Windows: GUI
  convert.bat               Windows: drag .txt files onto it
  qpyplotter/
    units.py                unit registry, CODATA 2018, QuantumATK unit strings
    qatkio.py               HDF5 / .txt / table readers
    exporters.py            cube, CHGCAR, XSF, grd, POSCAR, CIF, XYZ + grid maths
    plotting.py             matplotlib renderer driven by a JSON spec
    pipeline.py             conversion, series building, analysis
    scriptgen.py            reproducible script writer
    server.py               stdlib HTTP server
  static/                   index.html, app.js, style.css
  bridge/qpyplotter_dump.py optional, runs inside atkpython for exotic objects
```

## Notes

* Source files are opened read only; nothing is written back into them.
* Large grids (95 × 101 × 233) take a few seconds as text; a CHGCAR that size
  is about 42 MB.
* If `energy_zero` equals `fermi_level`, the object's energies are already
  relative to E_F and the GUI says so rather than shifting them twice.
