# -*- coding: utf-8 -*-
"""
Matplotlib renderer driven by a JSON spec.

Rendering happens server side, so the browser needs no plotting library and
the preview is pixel-identical to the exported PDF/EPS that goes in the paper.
"""
from __future__ import unicode_literals

import io
import logging
import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt              # noqa: E402
from matplotlib.ticker import AutoMinorLocator, MaxNLocator   # noqa: E402


class _SubsetNoise(logging.Filter):
    """Silence 'meta NOT subset; don't know how to subset; dropped'.

    When a TrueType font is embedded in a PDF or EPS, matplotlib drops the
    OpenType tables it cannot subset. 'meta' holds language metadata, not
    glyphs, so nothing is lost from the figure and the message is noise.
    """

    def filter(self, record):
        return "don't know how to subset" not in record.getMessage()


logging.getLogger("fontTools.subset").addFilter(_SubsetNoise())

CM = 1.0 / 2.54

# Journal-ish presets: (width_cm, height_cm, font_size, line_width, dpi)
PRESETS = {
    "publication_single": {"width_cm": 8.5, "height_cm": 6.5, "font_size": 8,
                           "line_width": 1.0, "dpi": 600, "font_family": "Arial"},
    "publication_double": {"width_cm": 17.8, "height_cm": 8.0, "font_size": 8,
                           "line_width": 1.0, "dpi": 600, "font_family": "Arial"},
    "acs_single": {"width_cm": 8.25, "height_cm": 6.0, "font_size": 8,
                   "line_width": 1.0, "dpi": 600, "font_family": "Arial"},
    "nature_single": {"width_cm": 8.9, "height_cm": 6.5, "font_size": 7,
                      "line_width": 0.75, "dpi": 600, "font_family": "Arial"},
    "presentation": {"width_cm": 20.0, "height_cm": 12.0, "font_size": 14,
                     "line_width": 2.0, "dpi": 200, "font_family": "Arial"},
    "poster": {"width_cm": 26.0, "height_cm": 16.0, "font_size": 18,
               "line_width": 2.5, "dpi": 300, "font_family": "Arial"},
    "screen": {"width_cm": 16.0, "height_cm": 10.0, "font_size": 11,
               "line_width": 1.4, "dpi": 110, "font_family": "DejaVu Sans"},
}

DEFAULT_COLORS = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00",
                  "#56B4E9", "#F0E442", "#000000", "#8C564B", "#7F7F7F"]


def _g(d, key, default=None):
    if not isinstance(d, dict):
        return default
    v = d.get(key, default)
    return default if v is None else v


def _apply_rc(fig_spec):
    preset = PRESETS.get(_g(fig_spec, "style", "screen"), PRESETS["screen"])
    fs = float(_g(fig_spec, "font_size", preset["font_size"]))
    fam = _g(fig_spec, "font_family", preset["font_family"])
    lw = float(_g(fig_spec, "line_width", preset["line_width"]))
    plt.rcdefaults()
    matplotlib.rcParams.update({
        "font.size": fs,
        "font.family": "sans-serif",
        "font.sans-serif": [fam, "Arial", "Helvetica", "DejaVu Sans"],
        "mathtext.fontset": "dejavusans",
        "axes.linewidth": float(_g(fig_spec, "axes_linewidth", max(0.6, lw * 0.8))),
        "axes.labelsize": fs,
        "axes.titlesize": fs * 1.05,
        "xtick.labelsize": fs * 0.92,
        "ytick.labelsize": fs * 0.92,
        "legend.fontsize": fs * 0.9,
        "lines.linewidth": lw,
        "xtick.direction": _g(fig_spec, "tick_direction", "in"),
        "ytick.direction": _g(fig_spec, "tick_direction", "in"),
        "xtick.top": bool(_g(fig_spec, "ticks_all_sides", True)),
        "ytick.right": bool(_g(fig_spec, "ticks_all_sides", True)),
        "savefig.bbox": "tight",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    })
    return preset, fs, lw


def render(spec, fmt="png", dpi=None):
    """Render a full figure spec -> bytes."""
    fig_spec = _g(spec, "figure", {})
    preset, fs, lw = _apply_rc(fig_spec)
    w = float(_g(fig_spec, "width_cm", preset["width_cm"])) * CM
    h = float(_g(fig_spec, "height_cm", preset["height_cm"])) * CM
    out_dpi = float(dpi or _g(fig_spec, "dpi", preset["dpi"]))

    fig = plt.figure(figsize=(w, h), dpi=out_dpi)
    mode = _g(spec, "mode", "xy")
    panels = _g(spec, "panels", None)

    try:
        if mode == "band_dos" and panels:
            ratio = float(_g(spec, "width_ratio", 2.5))
            gs = fig.add_gridspec(1, 2, width_ratios=[ratio, 1.0], wspace=0.06)
            ax1 = fig.add_subplot(gs[0, 0])
            ax2 = fig.add_subplot(gs[0, 1], sharey=ax1)
            _draw(ax1, panels[0], lw)
            _draw(ax2, panels[1], lw)
            plt.setp(ax2.get_yticklabels(), visible=False)
            ax2.set_ylabel("")
        elif mode == "heatmap":
            ax = fig.add_subplot(111)
            _draw_heatmap(fig, ax, spec)
        else:
            ax = fig.add_subplot(111)
            _draw(ax, spec, lw)
        if bool(_g(fig_spec, "tight", True)):
            fig.tight_layout(pad=float(_g(fig_spec, "pad", 0.3)))
        buf = io.BytesIO()
        fig.savefig(buf, format=fmt, dpi=out_dpi,
                    transparent=bool(_g(fig_spec, "transparent", False)),
                    facecolor="none" if _g(fig_spec, "transparent", False)
                    else _g(fig_spec, "facecolor", "white"))
        return buf.getvalue()
    finally:
        plt.close(fig)


# --------------------------------------------------------------------------
def _draw(ax, spec, lw):
    axes = _g(spec, "axes", {})
    series = _g(spec, "series", [])
    twin = None

    for i, s in enumerate(series):
        if not _g(s, "visible", True):
            continue
        target = ax
        if _g(s, "axis", "left") == "right":
            if twin is None:
                twin = ax.twinx()
            target = twin
        x = np.asarray(_g(s, "x", []), dtype=float)
        y = np.asarray(_g(s, "y", []), dtype=float)
        if x.size == 0 or y.size == 0:
            continue
        y = y * float(_g(s, "scale", 1.0)) + float(_g(s, "offset", 0.0))
        if _g(s, "swap_xy", False):
            x, y = y, x
        color = _g(s, "color", DEFAULT_COLORS[i % len(DEFAULT_COLORS)])
        kw = dict(color=color,
                  linestyle=_g(s, "linestyle", "-"),
                  linewidth=float(_g(s, "linewidth", lw)),
                  alpha=float(_g(s, "alpha", 1.0)),
                  label=_g(s, "label", None),
                  zorder=int(_g(s, "zorder", 2)))
        marker = _g(s, "marker", "")
        if marker and marker != "none":
            kw["marker"] = marker
            kw["markersize"] = float(_g(s, "markersize", 3.0))
            kw["markevery"] = int(_g(s, "markevery", 1)) or 1
            kw["markerfacecolor"] = _g(s, "markerfacecolor", color)
            kw["markeredgewidth"] = float(_g(s, "markeredgewidth", 0.6))
        if _g(s, "style", "line") == "scatter":
            target.scatter(x, y, s=float(_g(s, "markersize", 4.0)) ** 2,
                           c=color, alpha=float(_g(s, "alpha", 1.0)),
                           label=_g(s, "label", None),
                           edgecolors=_g(s, "markeredgecolor", "none"),
                           zorder=int(_g(s, "zorder", 2)))
        else:
            target.plot(x, y, **kw)
        if _g(s, "fill", False):
            base = float(_g(s, "fill_base", 0.0))
            fa = float(_g(s, "fill_alpha", 0.25))
            fc = _g(s, "fill_color", color)
            if _g(s, "swap_xy", False):
                target.fill_betweenx(y, base, x, color=fc, alpha=fa, linewidth=0,
                                     zorder=int(_g(s, "zorder", 2)) - 1)
            else:
                target.fill_between(x, base, y, color=fc, alpha=fa, linewidth=0,
                                    zorder=int(_g(s, "zorder", 2)) - 1)

    for ln in _g(spec, "lines", []):
        kw = dict(color=_g(ln, "color", "0.35"),
                  linestyle=_g(ln, "linestyle", "--"),
                  linewidth=float(_g(ln, "linewidth", 0.8)),
                  alpha=float(_g(ln, "alpha", 1.0)),
                  zorder=int(_g(ln, "zorder", 1)))
        lab = _g(ln, "label", None)
        if lab:
            kw["label"] = lab
        if _g(ln, "type", "v") == "v":
            ax.axvline(float(_g(ln, "value", 0.0)), **kw)
        else:
            ax.axhline(float(_g(ln, "value", 0.0)), **kw)

    for sp in _g(spec, "spans", []):
        f = ax.axvspan if _g(sp, "type", "v") == "v" else ax.axhspan
        f(float(_g(sp, "start", 0.0)), float(_g(sp, "end", 0.0)),
          color=_g(sp, "color", "#cccccc"), alpha=float(_g(sp, "alpha", 0.25)),
          linewidth=0, zorder=0)

    for t in _g(spec, "texts", []):
        ax.text(float(_g(t, "x", 0.0)), float(_g(t, "y", 0.0)), _g(t, "text", ""),
                fontsize=_g(t, "fontsize", None), color=_g(t, "color", "black"),
                ha=_g(t, "ha", "left"), va=_g(t, "va", "bottom"),
                transform=ax.transAxes if _g(t, "axes_fraction", False) else ax.transData,
                zorder=10)

    _style_axes(ax, axes)
    if twin is not None:
        _style_axes(twin, _g(spec, "axes_right", {}), is_twin=True)

    leg = _g(spec, "legend", {})
    if bool(_g(leg, "show", True)):
        handles, labels = ax.get_legend_handles_labels()
        if twin is not None:
            h2, l2 = twin.get_legend_handles_labels()
            handles += h2
            labels += l2
        if labels:
            ax.legend(handles, labels,
                      loc=_g(leg, "loc", "best"),
                      ncol=int(_g(leg, "ncol", 1)),
                      frameon=bool(_g(leg, "frameon", False)),
                      fontsize=_g(leg, "fontsize", None),
                      title=_g(leg, "title", None) or None,
                      handlelength=float(_g(leg, "handlelength", 1.6)),
                      columnspacing=float(_g(leg, "columnspacing", 1.0)),
                      labelspacing=float(_g(leg, "labelspacing", 0.3)),
                      borderpad=float(_g(leg, "borderpad", 0.3)))


def _style_axes(ax, axes, is_twin=False):
    if _g(axes, "xlabel"):
        ax.set_xlabel(_g(axes, "xlabel"))
    if _g(axes, "ylabel"):
        ax.set_ylabel(_g(axes, "ylabel"))
    if _g(axes, "title"):
        ax.set_title(_g(axes, "title"))
    if _g(axes, "xlog", False):
        ax.set_xscale("log")
    if _g(axes, "ylog", False):
        ax.set_yscale("log")
    xlim = _g(axes, "xlim")
    if xlim and len(xlim) == 2 and None not in xlim and "" not in xlim:
        ax.set_xlim(float(xlim[0]), float(xlim[1]))
    ylim = _g(axes, "ylim")
    if ylim and len(ylim) == 2 and None not in ylim and "" not in ylim:
        ax.set_ylim(float(ylim[0]), float(ylim[1]))
    if _g(axes, "invert_x", False):
        ax.invert_xaxis()
    if _g(axes, "invert_y", False):
        ax.invert_yaxis()

    ticks = _g(axes, "xticks_values")
    if ticks:
        ax.set_xticks([float(t) for t in ticks])
        labs = _g(axes, "xticks_labels")
        if labs:
            ax.set_xticklabels(labs)
    else:
        nb = _g(axes, "xticks_max")
        if nb:
            ax.xaxis.set_major_locator(MaxNLocator(int(nb)))
    nb = _g(axes, "yticks_max")
    if nb:
        ax.yaxis.set_major_locator(MaxNLocator(int(nb)))

    if bool(_g(axes, "minor_ticks", True)) and not _g(axes, "xlog", False):
        ax.xaxis.set_minor_locator(AutoMinorLocator(int(_g(axes, "minor_n", 2))))
    if bool(_g(axes, "minor_ticks", True)) and not _g(axes, "ylog", False):
        ax.yaxis.set_minor_locator(AutoMinorLocator(int(_g(axes, "minor_n", 2))))
    ax.tick_params(which="major", length=float(_g(axes, "tick_len", 3.5)),
                   width=float(_g(axes, "tick_width", 0.8)))
    ax.tick_params(which="minor", length=float(_g(axes, "tick_len", 3.5)) * 0.55,
                   width=float(_g(axes, "tick_width", 0.8)) * 0.85)

    if bool(_g(axes, "grid", False)):
        ax.grid(True, which="major", color=_g(axes, "grid_color", "0.85"),
                linestyle=_g(axes, "grid_style", "-"),
                linewidth=float(_g(axes, "grid_width", 0.5)),
                alpha=float(_g(axes, "grid_alpha", 1.0)), zorder=0)
        ax.set_axisbelow(True)

    if not is_twin:
        for side in ("top", "right", "bottom", "left"):
            if not bool(_g(axes, "spine_" + side, True)):
                ax.spines[side].set_visible(False)


# --------------------------------------------------------------------------
def _draw_heatmap(fig, ax, spec):
    hm = _g(spec, "heatmap", {})
    axes = _g(spec, "axes", {})
    X = np.asarray(_g(hm, "X", []), dtype=float)
    Y = np.asarray(_g(hm, "Y", []), dtype=float)
    Z = np.asarray(_g(hm, "Z", []), dtype=float)
    cmap = _g(hm, "cmap", "RdBu_r")
    vmin, vmax = _g(hm, "vmin"), _g(hm, "vmax")
    if bool(_g(hm, "symmetric", True)) and vmin is None and vmax is None:
        m = float(np.nanmax(np.abs(Z))) or 1.0
        q = float(_g(hm, "clip_quantile", 1.0))
        if 0 < q < 1:
            m = float(np.nanquantile(np.abs(Z), q)) or m
        vmin, vmax = -m, m
    vmin = None if vmin in ("", None) else float(vmin)
    vmax = None if vmax in ("", None) else float(vmax)

    style = _g(hm, "style", "filled_contour")
    levels = int(_g(hm, "levels", 41))
    if style == "pcolormesh":
        im = ax.pcolormesh(X, Y, Z, cmap=cmap, vmin=vmin, vmax=vmax,
                           shading=_g(hm, "shading", "auto"),
                           rasterized=True)
    else:
        lv = np.linspace(vmin if vmin is not None else float(np.nanmin(Z)),
                         vmax if vmax is not None else float(np.nanmax(Z)), levels)
        im = ax.contourf(X, Y, Z, levels=lv, cmap=cmap, extend="both")
        for c in im.collections:
            c.set_rasterized(True)
    if bool(_g(hm, "contour_lines", False)):
        nl = int(_g(hm, "contour_n", 10))
        ax.contour(X, Y, Z, levels=nl, colors=_g(hm, "contour_color", "k"),
                   linewidths=float(_g(hm, "contour_width", 0.4)))
    if bool(_g(hm, "colorbar", True)):
        cb = fig.colorbar(im, ax=ax, pad=float(_g(hm, "cbar_pad", 0.02)),
                          fraction=float(_g(hm, "cbar_fraction", 0.046)),
                          aspect=float(_g(hm, "cbar_aspect", 20)))
        if _g(hm, "cbar_label"):
            cb.set_label(_g(hm, "cbar_label"))
        cb.ax.tick_params(direction="out", length=2.5)
        cb.outline.set_linewidth(0.6)
    if bool(_g(hm, "equal_aspect", True)):
        ax.set_aspect("equal")

    for at in _g(hm, "atoms", []):
        ax.plot(float(at["x"]), float(at["y"]), marker="o",
                markersize=float(at.get("size", 5)), color=at.get("color", "k"),
                markeredgecolor="white", markeredgewidth=0.5,
                linestyle="none", zorder=5)
        if at.get("label"):
            ax.annotate(at["label"], (float(at["x"]), float(at["y"])),
                        textcoords="offset points", xytext=(3, 3),
                        fontsize=matplotlib.rcParams["font.size"] * 0.8, zorder=6)
    _style_axes(ax, axes)


ELEMENT_COLORS = {
    "H": "#FFFFFF", "C": "#909090", "N": "#3050F8", "O": "#FF0D0D", "F": "#90E050",
    "Na": "#AB5CF2", "Mg": "#8AFF00", "Al": "#BFA6A6", "Si": "#F0C8A0", "P": "#FF8000",
    "S": "#FFFF30", "Cl": "#1FF01F", "K": "#8F40D4", "Ca": "#3DFF00", "Ti": "#BFC2C7",
    "V": "#A6A6AB", "Cr": "#8A99C7", "Mn": "#9C7AC7", "Fe": "#E06633", "Co": "#F090A0",
    "Ni": "#50D050", "Cu": "#C88033", "Zn": "#7D80B0", "Nb": "#73C2C9", "Mo": "#54B5B5",
    "Ru": "#248F8F", "Rh": "#0A7D8C", "Pd": "#006985", "Ag": "#C0C0C0", "Cd": "#FFD98F",
    "Ba": "#00C900", "Pt": "#D0D0E0", "Au": "#FFD123", "Bi": "#9E4FB5",
}
