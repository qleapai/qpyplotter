# -*- coding: utf-8 -*-
"""
Unit registry and conversion engine for qpyplotter.

Each unit is (factor_to_SI, offset, plain_label, mathtext_label):
    value_SI = value * factor + offset
Conversion:
    v_dst = (v_src * f_src + o_src - o_dst) / f_dst

Constants: CODATA 2018.
"""
from __future__ import unicode_literals
from collections import OrderedDict

# --------------------------------------------------------------------------
# CODATA 2018 constants (SI)
# --------------------------------------------------------------------------
E_CHARGE   = 1.602176634e-19
H_PLANCK   = 6.62607015e-34
HBAR       = 1.054571817e-34
C_LIGHT    = 299792458.0
K_BOLTZ    = 1.380649e-23
N_AVOGADRO = 6.02214076e23
HARTREE_J  = 4.3597447222071e-18
BOHR_M     = 5.29177210903e-11
M_ELECTRON = 9.1093837015e-31
AMU_KG     = 1.66053906660e-27
MU_B       = 9.2740100783e-24
EPS0       = 8.8541878128e-12
DEBYE_CM   = 3.33564095198e-30
G0_S       = 7.748091729e-5

PI         = 3.14159265358979323846
TWOPI      = 2.0 * PI
RYDBERG_J  = HARTREE_J / 2.0
BOHR3      = BOHR_M ** 3
AU_TIME    = HBAR / HARTREE_J
AU_EFIELD  = HARTREE_J / (E_CHARGE * BOHR_M)
AU_PRESS   = HARTREE_J / BOHR3
AU_VELOC   = BOHR_M / AU_TIME
AU_CURRENT = E_CHARGE / AU_TIME
AU_BFIELD  = HBAR / (E_CHARGE * BOHR_M ** 2)
FOURPIEPS0 = 4.0 * PI * EPS0
AU_POLARIZ = FOURPIEPS0 * BOHR3

HARTREE_EV = HARTREE_J / E_CHARGE
RYDBERG_EV = HARTREE_EV / 2.0
BOHR_ANG   = BOHR_M * 1e10

ANGSTROM = u"Å"


def _u(factor, label, math=None, offset=0.0, aliases=()):
    return {"f": float(factor), "o": float(offset), "label": label,
            "math": label if math is None else math, "aliases": tuple(aliases)}


UNITS = OrderedDict()

UNITS["energy"] = OrderedDict([
    ("Hartree",  _u(HARTREE_J, "Hartree", "Ha", aliases=("Ha", "hartree", "au", "a.u.", "atomic", "E_h"))),
    ("mHartree", _u(HARTREE_J * 1e-3, "mHartree", "mHa")),
    ("Rydberg",  _u(RYDBERG_J, "Rydberg", "Ry", aliases=("Ry", "ry", "rydberg"))),
    ("eV",       _u(E_CHARGE, "eV", "eV", aliases=("ev", "electronvolt"))),
    ("meV",      _u(E_CHARGE * 1e-3, "meV", "meV")),
    ("keV",      _u(E_CHARGE * 1e3, "keV", "keV")),
    ("J",        _u(1.0, "J", "J", aliases=("joule",))),
    ("kJ/mol",   _u(1000.0 / N_AVOGADRO, "kJ/mol", "kJ mol$^{-1}$", aliases=("kJ/Mol",))),
    ("kcal/mol", _u(4184.0 / N_AVOGADRO, "kcal/mol", "kcal mol$^{-1}$", aliases=("kCal/mol", "kcal/Mol"))),
    ("cm^-1",    _u(H_PLANCK * C_LIGHT * 100.0, "cm^-1", "cm$^{-1}$", aliases=("1/cm", "cm-1", "wavenumber"))),
    ("THz",      _u(H_PLANCK * 1e12, "THz", "THz")),
    ("Hz",       _u(H_PLANCK, "Hz", "Hz")),
    ("rad/s",    _u(HBAR, "rad/s", "rad s$^{-1}$")),
    ("K",        _u(K_BOLTZ, "K", "K", aliases=("kelvin",))),
    ("erg",      _u(1e-7, "erg", "erg")),
    ("nm(photon)", _u(0.0, "nm(photon)", "nm")),
])

UNITS["length"] = OrderedDict([
    ("Bohr",     _u(BOHR_M, "Bohr", "$a_0$", aliases=("bohr", "a0", "au", "a.u.", "atomic"))),
    ("Angstrom", _u(1e-10, "Angstrom", ANGSTROM, aliases=("Ang", "ang", "A", "angstrom", ANGSTROM))),
    ("nm",       _u(1e-9, "nm", "nm")),
    ("pm",       _u(1e-12, "pm", "pm")),
    ("um",       _u(1e-6, "um", "$\\mu$m", aliases=("micron",))),
    ("mm",       _u(1e-3, "mm", "mm")),
    ("cm",       _u(1e-2, "cm", "cm")),
    ("m",        _u(1.0, "m", "m", aliases=("Meter", "meter"))),
])

UNITS["force"] = OrderedDict([
    ("Hartree/Bohr", _u(HARTREE_J / BOHR_M, "Hartree/Bohr", "Ha $a_0^{-1}$", aliases=("Ha/Bohr", "au", "atomic"))),
    ("Rydberg/Bohr", _u(RYDBERG_J / BOHR_M, "Rydberg/Bohr", "Ry $a_0^{-1}$", aliases=("Ry/Bohr",))),
    ("eV/Angstrom",  _u(E_CHARGE / 1e-10, "eV/Angstrom", "eV " + ANGSTROM + "$^{-1}$", aliases=("eV/Ang", "eV/A"))),
    ("meV/Angstrom", _u(E_CHARGE * 1e-3 / 1e-10, "meV/Angstrom", "meV " + ANGSTROM + "$^{-1}$", aliases=("meV/Ang",))),
    ("eV/Bohr",      _u(E_CHARGE / BOHR_M, "eV/Bohr", "eV $a_0^{-1}$")),
    ("Hartree/Angstrom", _u(HARTREE_J / 1e-10, "Hartree/Angstrom", "Ha " + ANGSTROM + "$^{-1}$", aliases=("Hartree/Ang",))),
    ("nN", _u(1e-9, "nN", "nN")),
    ("pN", _u(1e-12, "pN", "pN")),
    ("N",  _u(1.0, "N", "N")),
])

UNITS["pressure"] = OrderedDict([
    ("Hartree/Bohr^3", _u(AU_PRESS, "Hartree/Bohr^3", "Ha $a_0^{-3}$", aliases=("Ha/Bohr^3", "au", "atomic"))),
    ("Rydberg/Bohr^3", _u(AU_PRESS / 2.0, "Rydberg/Bohr^3", "Ry $a_0^{-3}$")),
    ("eV/Angstrom^3",  _u(E_CHARGE / 1e-30, "eV/Angstrom^3", "eV " + ANGSTROM + "$^{-3}$", aliases=("eV/Ang^3",))),
    ("GPa",  _u(1e9, "GPa", "GPa")),
    ("MPa",  _u(1e6, "MPa", "MPa")),
    ("Mbar", _u(1e11, "Mbar", "Mbar")),
    ("kbar", _u(1e8, "kbar", "kbar")),
    ("bar",  _u(1e5, "bar", "bar")),
    ("atm",  _u(101325.0, "atm", "atm")),
    ("Pa",   _u(1.0, "Pa", "Pa", aliases=("N/m^2",))),
])

UNITS["time"] = OrderedDict([
    ("au_time", _u(AU_TIME, "au_time", "$\\hbar/E_h$", aliases=("au", "atomic", "a.u."))),
    ("fs", _u(1e-15, "fs", "fs")),
    ("ps", _u(1e-12, "ps", "ps")),
    ("ns", _u(1e-9, "ns", "ns")),
    ("us", _u(1e-6, "us", "$\\mu$s")),
    ("s",  _u(1.0, "s", "s", aliases=("Second", "second"))),
])

UNITS["velocity"] = OrderedDict([
    ("Bohr/au_time", _u(AU_VELOC, "Bohr/au_time", "$a_0 E_h/\\hbar$", aliases=("au", "atomic"))),
    ("Angstrom/fs",  _u(1e5, "Angstrom/fs", ANGSTROM + " fs$^{-1}$", aliases=("Ang/fs",))),
    ("Angstrom/ps",  _u(1e2, "Angstrom/ps", ANGSTROM + " ps$^{-1}$", aliases=("Ang/ps",))),
    ("nm/ps",        _u(1e3, "nm/ps", "nm ps$^{-1}$")),
    ("km/s",         _u(1e3, "km/s", "km s$^{-1}$")),
    ("m/s",          _u(1.0, "m/s", "m s$^{-1}$")),
])

UNITS["mass"] = OrderedDict([
    ("m_e", _u(M_ELECTRON, "m_e", "$m_e$", aliases=("au", "atomic", "electron_mass"))),
    ("amu", _u(AMU_KG, "amu", "amu", aliases=("u", "Da", "g/mol", "atomic_mass_unit"))),
    ("kg",  _u(1.0, "kg", "kg")),
    ("g",   _u(1e-3, "g", "g")),
])

UNITS["charge"] = OrderedDict([
    ("e",  _u(E_CHARGE, "e", "$e$", aliases=("au", "atomic", "elementary_charge"))),
    ("C",  _u(1.0, "C", "C", aliases=("Coulomb", "coulomb"))),
    ("mC", _u(1e-3, "mC", "mC")),
    ("uC", _u(1e-6, "uC", "$\\mu$C")),
])

UNITS["dipole"] = OrderedDict([
    ("e*Bohr",     _u(E_CHARGE * BOHR_M, "e*Bohr", "$e\\,a_0$", aliases=("au", "atomic", "e*bohr"))),
    ("e*Angstrom", _u(E_CHARGE * 1e-10, "e*Angstrom", "$e$ " + ANGSTROM, aliases=("e*Ang",))),
    ("Debye",      _u(DEBYE_CM, "Debye", "D", aliases=("D", "debye"))),
    ("C*m",        _u(1.0, "C*m", "C m")),
])

UNITS["efield"] = OrderedDict([
    ("Hartree/(e*Bohr)", _u(AU_EFIELD, "Hartree/(e*Bohr)", "$E_h/(e a_0)$", aliases=("au", "atomic", "V/Bohr"))),
    ("V/Angstrom", _u(1e10, "V/Angstrom", "V " + ANGSTROM + "$^{-1}$", aliases=("V/Ang",))),
    ("V/nm",   _u(1e9, "V/nm", "V nm$^{-1}$")),
    ("MV/cm",  _u(1e8, "MV/cm", "MV cm$^{-1}$")),
    ("kV/cm",  _u(1e5, "kV/cm", "kV cm$^{-1}$")),
    ("V/m",    _u(1.0, "V/m", "V m$^{-1}$")),
])

UNITS["potential"] = OrderedDict([
    ("Hartree/e", _u(HARTREE_EV, "Hartree/e", "Ha $e^{-1}$", aliases=("au", "atomic"))),
    ("Rydberg/e", _u(RYDBERG_EV, "Rydberg/e", "Ry $e^{-1}$")),
    ("V",  _u(1.0, "V", "V", aliases=("Volt", "volt", "eV/e"))),
    ("mV", _u(1e-3, "mV", "mV")),
    ("kV", _u(1e3, "kV", "kV")),
])

UNITS["charge_density"] = OrderedDict([
    ("e/Bohr^3",     _u(E_CHARGE / BOHR3, "e/Bohr^3", "$e\\,a_0^{-3}$", aliases=("au", "atomic"))),
    ("e/Angstrom^3", _u(E_CHARGE / 1e-30, "e/Angstrom^3", "$e$ " + ANGSTROM + "$^{-3}$", aliases=("e/Ang^3",))),
    ("e/nm^3",       _u(E_CHARGE / 1e-27, "e/nm^3", "$e$ nm$^{-3}$")),
    ("C/m^3",        _u(1.0, "C/m^3", "C m$^{-3}$")),
    ("C/cm^3",       _u(1e6, "C/cm^3", "C cm$^{-3}$")),
])

UNITS["number_density"] = OrderedDict([
    ("1/Bohr^3",     _u(1.0 / BOHR3, "1/Bohr^3", "$a_0^{-3}$", aliases=("au", "atomic", "Bohr^-3"))),
    ("1/Angstrom^3", _u(1e30, "1/Angstrom^3", ANGSTROM + "$^{-3}$", aliases=("1/Ang^3", "Ang^-3"))),
    ("1/nm^3",       _u(1e27, "1/nm^3", "nm$^{-3}$")),
    ("1/cm^3",       _u(1e6, "1/cm^3", "cm$^{-3}$")),
    ("1/m^3",        _u(1.0, "1/m^3", "m$^{-3}$")),
    # "electrons per volume" spellings: QuantumATK writes 1/Bohr**3 for what
    # everyone else prints as e/Bohr^3 -- same number, so same factor here.
    ("e/Bohr^3",     _u(1.0 / BOHR3, "e/Bohr^3", "$e\\,a_0^{-3}$")),
    ("e/Angstrom^3", _u(1e30, "e/Angstrom^3", "$e$ " + ANGSTROM + "$^{-3}$", aliases=("e/Ang^3",))),
    ("e/nm^3",       _u(1e27, "e/nm^3", "$e$ nm$^{-3}$")),
])

UNITS["dos"] = OrderedDict([
    ("states/Hartree", _u(1.0 / HARTREE_J, "states/Hartree", "states Ha$^{-1}$",
                          aliases=("1/Hartree", "1/Ha", "au", "atomic", "Hartree^-1"))),
    ("states/Rydberg", _u(1.0 / RYDBERG_J, "states/Rydberg", "states Ry$^{-1}$", aliases=("1/Rydberg", "1/Ry"))),
    ("states/eV",      _u(1.0 / E_CHARGE, "states/eV", "states eV$^{-1}$", aliases=("1/eV", "eV^-1"))),
    ("states/meV",     _u(1e3 / E_CHARGE, "states/meV", "states meV$^{-1}$", aliases=("1/meV",))),
    ("states/J",       _u(1.0, "states/J", "states J$^{-1}$", aliases=("1/J",))),
])

UNITS["wavevector"] = OrderedDict([
    ("1/Bohr",       _u(1.0 / BOHR_M, "1/Bohr", "$a_0^{-1}$", aliases=("au", "atomic", "Bohr^-1"))),
    ("1/Angstrom",   _u(1e10, "1/Angstrom", ANGSTROM + "$^{-1}$", aliases=("1/Ang", "Ang^-1"))),
    ("1/nm",         _u(1e9, "1/nm", "nm$^{-1}$")),
    ("2pi/Angstrom", _u(TWOPI * 1e10, "2pi/Angstrom", "2$\\pi$/" + ANGSTROM)),
    ("2pi/Bohr",     _u(TWOPI / BOHR_M, "2pi/Bohr", "2$\\pi/a_0$")),
    ("1/m",          _u(1.0, "1/m", "m$^{-1}$")),
])

UNITS["conductance"] = OrderedDict([
    ("G0",       _u(G0_S, "G0", "$G_0$", aliases=("2e^2/h", "quantum"))),
    ("e^2/hbar", _u(E_CHARGE ** 2 / HBAR, "e^2/hbar", "$e^2/\\hbar$", aliases=("au", "atomic"))),
    ("S",  _u(1.0, "S", "S", aliases=("Siemens", "siemens"))),
    ("mS", _u(1e-3, "mS", "mS")),
    ("uS", _u(1e-6, "uS", "$\\mu$S")),
    ("nS", _u(1e-9, "nS", "nS")),
])

UNITS["current"] = OrderedDict([
    ("au_current", _u(AU_CURRENT, "au_current", "$eE_h/\\hbar$", aliases=("au", "atomic"))),
    ("A",  _u(1.0, "A", "A", aliases=("Ampere", "ampere"))),
    ("mA", _u(1e-3, "mA", "mA")),
    ("uA", _u(1e-6, "uA", "$\\mu$A")),
    ("nA", _u(1e-9, "nA", "nA")),
    ("pA", _u(1e-12, "pA", "pA")),
])

UNITS["temperature"] = OrderedDict([
    ("K",  _u(1.0, "K", "K", aliases=("Kelvin", "kelvin"))),
    ("mK", _u(1e-3, "mK", "mK")),
    ("degC", _u(1.0, "degC", "$^\\circ$C", offset=273.15, aliases=("C", "Celsius"))),
    ("Hartree(kB)", _u(HARTREE_J / K_BOLTZ, "Hartree(kB)", "Ha", aliases=("au",))),
    ("eV(kB)",      _u(E_CHARGE / K_BOLTZ, "eV(kB)", "eV")),
    ("meV(kB)",     _u(E_CHARGE * 1e-3 / K_BOLTZ, "meV(kB)", "meV")),
])

UNITS["angle"] = OrderedDict([
    ("deg",  _u(PI / 180.0, "deg", "$^\\circ$", aliases=("degree", "Degrees", "degrees"))),
    ("rad",  _u(1.0, "rad", "rad", aliases=("Radians", "radians"))),
    ("mrad", _u(1e-3, "mrad", "mrad")),
])

UNITS["magnetic_moment"] = OrderedDict([
    ("mu_B",      _u(MU_B, "mu_B", "$\\mu_B$", aliases=("bohr_magneton", "muB"))),
    ("au_moment", _u(2.0 * MU_B, "au_moment", "$\\hbar e/m_e$", aliases=("au", "atomic"))),
    ("J/T",       _u(1.0, "J/T", "J T$^{-1}$")),
    ("A*m^2",     _u(1.0, "A*m^2", "A m$^2$")),
])

UNITS["magnetic_field"] = OrderedDict([
    ("au_bfield", _u(AU_BFIELD, "au_bfield", "$\\hbar/(ea_0^2)$", aliases=("au", "atomic"))),
    ("T",  _u(1.0, "T", "T", aliases=("Tesla", "tesla"))),
    ("mT", _u(1e-3, "mT", "mT")),
    ("G",  _u(1e-4, "G", "G", aliases=("Gauss",))),
])

UNITS["area"] = OrderedDict([
    ("Bohr^2",     _u(BOHR_M ** 2, "Bohr^2", "$a_0^2$", aliases=("au", "atomic"))),
    ("Angstrom^2", _u(1e-20, "Angstrom^2", ANGSTROM + "$^2$", aliases=("Ang^2",))),
    ("nm^2",       _u(1e-18, "nm^2", "nm$^2$")),
    ("cm^2",       _u(1e-4, "cm^2", "cm$^2$")),
    ("m^2",        _u(1.0, "m^2", "m$^2$")),
])

UNITS["volume"] = OrderedDict([
    ("Bohr^3",     _u(BOHR3, "Bohr^3", "$a_0^3$", aliases=("au", "atomic"))),
    ("Angstrom^3", _u(1e-30, "Angstrom^3", ANGSTROM + "$^3$", aliases=("Ang^3",))),
    ("nm^3",       _u(1e-27, "nm^3", "nm$^3$")),
    ("cm^3",       _u(1e-6, "cm^3", "cm$^3$")),
    ("m^3",        _u(1.0, "m^3", "m$^3$")),
])

UNITS["seebeck"] = OrderedDict([
    ("kB/e", _u(K_BOLTZ / E_CHARGE, "kB/e", "$k_B/e$", aliases=("au", "atomic"))),
    ("V/K",  _u(1.0, "V/K", "V K$^{-1}$")),
    ("mV/K", _u(1e-3, "mV/K", "mV K$^{-1}$")),
    ("uV/K", _u(1e-6, "uV/K", "$\\mu$V K$^{-1}$")),
])

UNITS["thermal_conductance"] = OrderedDict([
    ("W/K",  _u(1.0, "W/K", "W K$^{-1}$")),
    ("nW/K", _u(1e-9, "nW/K", "nW K$^{-1}$")),
    ("pW/K", _u(1e-12, "pW/K", "pW K$^{-1}$")),
])

UNITS["mobility"] = OrderedDict([
    ("cm^2/(V*s)", _u(1e-4, "cm^2/(V*s)", "cm$^2$ V$^{-1}$ s$^{-1}$")),
    ("m^2/(V*s)",  _u(1.0, "m^2/(V*s)", "m$^2$ V$^{-1}$ s$^{-1}$")),
])

UNITS["polarizability"] = OrderedDict([
    ("au_polariz", _u(AU_POLARIZ, "au_polariz", "a.u.", aliases=("au", "atomic"))),
    ("Angstrom^3", _u(FOURPIEPS0 * 1e-30, "Angstrom^3", ANGSTROM + "$^3$", aliases=("Ang^3",))),
    ("C*m^2/V",    _u(1.0, "C*m^2/V", "C m$^2$ V$^{-1}$")),
])

UNITS["dimensionless"] = OrderedDict([
    ("-",       _u(1.0, "-", "")),
    ("percent", _u(0.01, "percent", "%")),
    ("ppm",     _u(1e-6, "ppm", "ppm")),
])

# dimension -> (native atomic-unit key, recommended publication key)
NATIVE_DEFAULTS = OrderedDict([
    ("energy",          ("Hartree", "eV")),
    ("length",          ("Bohr", "Angstrom")),
    ("force",           ("Hartree/Bohr", "eV/Angstrom")),
    ("pressure",        ("Hartree/Bohr^3", "GPa")),
    ("time",            ("au_time", "fs")),
    ("velocity",        ("Bohr/au_time", "Angstrom/fs")),
    ("mass",            ("amu", "amu")),
    ("charge",          ("e", "e")),
    ("dipole",          ("e*Bohr", "Debye")),
    ("efield",          ("Hartree/(e*Bohr)", "V/Angstrom")),
    ("potential",       ("Hartree/e", "V")),
    ("charge_density",  ("e/Bohr^3", "e/Angstrom^3")),
    ("number_density",  ("1/Bohr^3", "1/Angstrom^3")),
    ("dos",             ("states/Hartree", "states/eV")),
    ("wavevector",      ("1/Bohr", "1/Angstrom")),
    ("conductance",     ("e^2/hbar", "G0")),
    ("current",         ("au_current", "uA")),
    ("temperature",     ("K", "K")),
    ("angle",           ("deg", "deg")),
    ("magnetic_moment", ("au_moment", "mu_B")),
    ("magnetic_field",  ("au_bfield", "T")),
    ("area",            ("Bohr^2", "Angstrom^2")),
    ("volume",          ("Bohr^3", "Angstrom^3")),
    ("seebeck",         ("kB/e", "uV/K")),
    ("thermal_conductance", ("W/K", "nW/K")),
    ("mobility",        ("m^2/(V*s)", "cm^2/(V*s)")),
    ("polarizability",  ("au_polariz", "Angstrom^3")),
    ("dimensionless",   ("-", "-")),
])

DIM_LABELS = {
    "energy": "Energy", "length": "Length", "force": "Force",
    "pressure": "Pressure / stress", "time": "Time", "velocity": "Velocity",
    "mass": "Mass", "charge": "Charge", "dipole": "Dipole moment",
    "efield": "Electric field", "potential": "Electrostatic potential",
    "charge_density": "Charge density", "number_density": "Number / electron density",
    "dos": "Density of states", "wavevector": "Wavevector / k-point",
    "conductance": "Conductance", "current": "Current",
    "temperature": "Temperature", "angle": "Angle",
    "magnetic_moment": "Magnetic moment", "magnetic_field": "Magnetic field",
    "area": "Area", "volume": "Volume", "seebeck": "Seebeck coefficient",
    "thermal_conductance": "Thermal conductance", "mobility": "Mobility",
    "polarizability": "Polarizability", "dimensionless": "Dimensionless",
}

# Quantity name -> physical dimension, for auto-detection from HDF5 field names.
QUANTITY_DIM = OrderedDict([
    ("energies", "energy"), ("energy", "energy"), ("fermi_level", "energy"),
    ("energy_zero", "energy"), ("direct_band_gap", "energy"),
    ("indirect_band_gap", "energy"), ("band_gap", "energy"),
    ("eigenvalues", "energy"), ("total_energy", "energy"),
    ("chemical_potential", "energy"), ("frequencies", "energy"),
    ("density_of_states", "dos"), ("projected_density_of_states", "dos"),
    ("cartesian_coordinates", "length"), ("fractional_coordinates", "dimensionless"),
    ("primitive_vectors", "length"), ("convential_vectors", "length"),
    ("conventional_vectors", "length"), ("origin_vector", "length"),
    ("atomic_masses", "mass"), ("forces", "force"), ("stress", "pressure"),
    ("velocities", "velocity"), ("times", "time"), ("time", "time"),
    ("kpoints", "dimensionless"), ("transmission", "dimensionless"),
    ("current", "current"), ("voltage", "potential"), ("dipole_moment", "dipole"),
])


def _norm(s):
    s = str(s).strip()
    s = s.replace("**", "^").replace(" ", "")
    return s.lower()


_ALIAS = {}
for _dim, _tab in UNITS.items():
    _ALIAS[_dim] = {}
    for _k, _s in _tab.items():
        _ALIAS[_dim][_norm(_k)] = _k
        for _a in _s["aliases"]:
            _ALIAS[_dim].setdefault(_norm(_a), _k)


def resolve_unit(dim, name):
    if dim not in UNITS:
        raise KeyError("unknown dimension %r" % (dim,))
    if name in UNITS[dim]:
        return name
    k = _ALIAS[dim].get(_norm(name))
    if k is None:
        raise KeyError("unknown unit %r for dimension %r" % (name, dim))
    return k


def has_unit(dim, name):
    try:
        resolve_unit(dim, name)
        return True
    except KeyError:
        return False


# QuantumATK unit strings -> (dimension, unit key). Checked before the generic
# alias lookup, because e.g. "1/Hartree" is a DOS unit, not an energy unit.
QATK_UNIT_MAP = OrderedDict([
    ("hartree", ("energy", "Hartree")), ("ha", ("energy", "Hartree")),
    ("ev", ("energy", "eV")), ("mev", ("energy", "meV")),
    ("rydberg", ("energy", "Rydberg")), ("ry", ("energy", "Rydberg")),
    ("joule", ("energy", "J")), ("j", ("energy", "J")),
    ("kj/mol", ("energy", "kJ/mol")), ("kcal/mol", ("energy", "kcal/mol")),
    ("1/cm", ("energy", "cm^-1")), ("cm^-1", ("energy", "cm^-1")),
    ("thz", ("energy", "THz")), ("hz", ("energy", "Hz")),
    ("bohr", ("length", "Bohr")), ("ang", ("length", "Angstrom")),
    ("angstrom", ("length", "Angstrom")), ("nm", ("length", "nm")),
    ("meter", ("length", "m")), ("m", ("length", "m")),
    ("1/hartree", ("dos", "states/Hartree")), ("1/ev", ("dos", "states/eV")),
    ("1/rydberg", ("dos", "states/Rydberg")), ("1/mev", ("dos", "states/meV")),
    ("1/bohr^3", ("number_density", "1/Bohr^3")),
    ("1/ang^3", ("number_density", "1/Angstrom^3")),
    ("1/angstrom^3", ("number_density", "1/Angstrom^3")),
    ("1/nm^3", ("number_density", "1/nm^3")),
    ("e/bohr^3", ("charge_density", "e/Bohr^3")),
    ("e/ang^3", ("charge_density", "e/Angstrom^3")),
    ("bohr^3", ("volume", "Bohr^3")), ("ang^3", ("volume", "Angstrom^3")),
    ("bohr^2", ("area", "Bohr^2")), ("ang^2", ("area", "Angstrom^2")),
    ("1/bohr", ("wavevector", "1/Bohr")), ("1/ang", ("wavevector", "1/Angstrom")),
    ("1/nm", ("wavevector", "1/nm")),
    ("hartree/bohr", ("force", "Hartree/Bohr")),
    ("ev/ang", ("force", "eV/Angstrom")),
    ("rydberg/bohr", ("force", "Rydberg/Bohr")),
    ("hartree/bohr^3", ("pressure", "Hartree/Bohr^3")),
    ("ev/ang^3", ("pressure", "eV/Angstrom^3")),
    ("gpa", ("pressure", "GPa")), ("pa", ("pressure", "Pa")),
    ("bar", ("pressure", "bar")), ("kbar", ("pressure", "kbar")),
    ("amu", ("mass", "amu")), ("kg", ("mass", "kg")),
    ("deg", ("angle", "deg")), ("degrees", ("angle", "deg")),
    ("rad", ("angle", "rad")), ("radians", ("angle", "rad")),
    ("second", ("time", "s")), ("s", ("time", "s")),
    ("fs", ("time", "fs")), ("ps", ("time", "ps")), ("ns", ("time", "ns")),
    ("ang/fs", ("velocity", "Angstrom/fs")), ("m/s", ("velocity", "m/s")),
    ("volt", ("potential", "V")), ("v", ("potential", "V")),
    ("ev/e", ("potential", "V")), ("hartree/e", ("potential", "Hartree/e")),
    ("v/ang", ("efield", "V/Angstrom")), ("v/m", ("efield", "V/m")),
    ("e", ("charge", "e")), ("coulomb", ("charge", "C")), ("c", ("charge", "C")),
    ("debye", ("dipole", "Debye")), ("e*bohr", ("dipole", "e*Bohr")),
    ("e*ang", ("dipole", "e*Angstrom")),
    ("siemens", ("conductance", "S")), ("ampere", ("current", "A")),
    ("a", ("current", "A")), ("kelvin", ("temperature", "K")),
    ("k", ("temperature", "K")), ("tesla", ("magnetic_field", "T")),
    ("bohr_magneton", ("magnetic_moment", "mu_B")),
    ("", ("dimensionless", "-")), ("none", ("dimensionless", "-")),
    ("1", ("dimensionless", "-")),
])


def qatk_unit(unit_string, quantity_name=None):
    """Map a QuantumATK unit string (e.g. '1/Bohr**3') to (dim, unit_key).

    Returns (None, raw_string) when nothing matches, so the caller can fall
    back to a manual choice in the GUI.
    """
    if unit_string is None:
        unit_string = ""
    key = _norm(unit_string)
    if key in QATK_UNIT_MAP:
        return QATK_UNIT_MAP[key]
    if quantity_name:
        dim = QUANTITY_DIM.get(str(quantity_name).lower())
        if dim and has_unit(dim, unit_string):
            return (dim, resolve_unit(dim, unit_string))
    for dim in UNITS:
        if key in _ALIAS[dim] and _ALIAS[dim][key] not in ("au", "atomic"):
            return (dim, _ALIAS[dim][key])
    return (None, str(unit_string))


def factor(dim, src, dst):
    s = UNITS[dim][resolve_unit(dim, src)]
    d = UNITS[dim][resolve_unit(dim, dst)]
    return s["f"] / d["f"]


# Physically meaningful cross-dimension conversions, as SI multipliers.
# Electron density <-> charge density differ only by the elementary charge.
BRIDGES = {
    ("number_density", "charge_density"): E_CHARGE,
    ("charge_density", "number_density"): 1.0 / E_CHARGE,
    ("dos", "dos"): 1.0,
}

# Dimensions the GUI should offer together for one quantity.
RELATED_DIMS = {
    "number_density": ["number_density", "charge_density"],
    "charge_density": ["charge_density", "number_density"],
}


def find_dim(unit_name):
    """Which dimension owns this unit name? Returns None if unknown."""
    for dim in UNITS:
        if _norm(unit_name) in _ALIAS[dim] and _ALIAS[dim][_norm(unit_name)] not in ("au", "atomic"):
            return dim
    return None


def convert(value, dim, src, dst):
    """Convert a scalar or numpy array between two units.

    Normally both units belong to ``dim``. If ``dst`` belongs to a related
    dimension (electron density <-> charge density) the bridging constant is
    applied instead of failing.
    """
    if dim is None or src is None or dst is None or src == dst:
        return value
    if dim not in UNITS:
        return value
    if not has_unit(dim, dst):
        dim2 = find_dim(dst)
        bridge = BRIDGES.get((dim, dim2))
        if bridge is None:
            raise KeyError("cannot convert %r (%s) to %r" % (src, dim, dst))
        s = UNITS[dim][resolve_unit(dim, src)]
        d = UNITS[dim2][resolve_unit(dim2, dst)]
        return value * (s["f"] * bridge / d["f"])
    s = UNITS[dim][resolve_unit(dim, src)]
    d = UNITS[dim][resolve_unit(dim, dst)]
    if s["f"] == 0.0 or d["f"] == 0.0:
        return _photon(value, s, d)
    if s["o"] == 0.0 and d["o"] == 0.0:
        return value * (s["f"] / d["f"])
    return (value * s["f"] + s["o"] - d["o"]) / d["f"]


def _photon(value, s, d):
    import numpy as np
    v = np.asarray(value, dtype=float)
    hc = H_PLANCK * C_LIGHT
    if s["f"] == 0.0 and d["f"] == 0.0:
        return value
    if s["f"] == 0.0:
        return (hc / (v * 1e-9)) / d["f"]
    return hc / (v * s["f"]) * 1e9


def unit_label(dim, unit, mathtext=True):
    if dim is None or dim not in UNITS or not has_unit(dim, unit):
        dim = find_dim(unit)
        if dim is None:
            return str(unit)
    spec = UNITS[dim][resolve_unit(dim, unit)]
    return spec["math"] if mathtext else spec["label"]


def axis_label(quantity, dim, unit, mathtext=True):
    lab = unit_label(dim, unit, mathtext)
    if not lab or lab == "-":
        return quantity
    return "%s (%s)" % (quantity, lab)


def registry_payload():
    out = []
    for dim, tab in UNITS.items():
        nat, tgt = NATIVE_DEFAULTS.get(dim, (list(tab)[0], list(tab)[0]))
        out.append({
            "dim": dim, "label": DIM_LABELS.get(dim, dim),
            "native": nat, "target": tgt,
            "units": [{"key": k, "label": v["label"], "math": v["math"],
                       "factor": v["f"], "offset": v["o"]} for k, v in tab.items()],
        })
    return out


CONSTANTS = OrderedDict([
    ("Hartree -> eV", HARTREE_EV),
    ("Rydberg -> eV", RYDBERG_EV),
    ("Bohr -> Angstrom", BOHR_ANG),
    ("Hartree/Bohr -> eV/Angstrom", factor("force", "Hartree/Bohr", "eV/Angstrom")),
    ("Rydberg/Bohr -> eV/Angstrom", factor("force", "Rydberg/Bohr", "eV/Angstrom")),
    ("Hartree/Bohr^3 -> GPa", factor("pressure", "Hartree/Bohr^3", "GPa")),
    ("Rydberg/Bohr^3 -> GPa", factor("pressure", "Rydberg/Bohr^3", "GPa")),
    ("eV/Angstrom^3 -> GPa", factor("pressure", "eV/Angstrom^3", "GPa")),
    ("states/Hartree -> states/eV", factor("dos", "states/Hartree", "states/eV")),
    ("1/Bohr^3 -> 1/Angstrom^3", factor("number_density", "1/Bohr^3", "1/Angstrom^3")),
    ("au_time -> fs", factor("time", "au_time", "fs")),
    ("e*Bohr -> Debye", factor("dipole", "e*Bohr", "Debye")),
    ("Hartree -> cm^-1", factor("energy", "Hartree", "cm^-1")),
    ("eV -> cm^-1", factor("energy", "eV", "cm^-1")),
    ("eV -> THz", factor("energy", "eV", "THz")),
    ("eV -> kJ/mol", factor("energy", "eV", "kJ/mol")),
    ("eV -> kcal/mol", factor("energy", "eV", "kcal/mol")),
    ("kB (eV/K)", K_BOLTZ / E_CHARGE),
    ("au E-field -> V/Angstrom", factor("efield", "Hartree/(e*Bohr)", "V/Angstrom")),
])
