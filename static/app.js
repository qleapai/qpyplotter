/* qpyplotter - front end.
   No external libraries: the figure is rendered by matplotlib on the server
   and returned as an image, so the preview is identical to the exported PDF. */
"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, cls, txt) => { const n = document.createElement(tag);
  if (cls) n.className = cls; if (txt !== undefined) n.textContent = txt; return n; };

const PALETTES = {
  okabe: ["#0072B2","#D55E00","#009E73","#CC79A7","#E69F00","#56B4E9","#F0E442","#000000","#8C564B","#7F7F7F"],
  tab10: ["#1f77b4","#ff7f0e","#2ca02c","#d62728","#9467bd","#8c564b","#e377c2","#7f7f7f","#bcbd22","#17becf"],
  warm:  ["#7f0000","#b30000","#d7301f","#ef6548","#fc8d59","#fdbb84","#fdd49e","#fee8c8","#c994c7","#dd1c77"],
  mono:  ["#000000","#404040","#6b6b6b","#909090","#b4b4b4","#2b2b2b","#575757","#7d7d7d","#a3a3a3","#c9c9c9"],
};

const S = {
  registry: null, constants: [], presets: {},
  file: null, desc: null, item: null, traces: [], selected: [],
  seriesOverrides: {}, lastDir: null, busy: false, pending: false,
};

/* ------------------------------------------------------------------ utils */
async function api(route, body) {
  const r = await fetch(route, { method: "POST", headers: {"Content-Type":"application/json"},
                                 body: JSON.stringify(body || {}) });
  const ct = r.headers.get("Content-Type") || "";
  if (ct.indexOf("application/json") >= 0) {
    const j = await r.json();
    if (!r.ok || j.error) throw new Error(j.error || ("HTTP " + r.status));
    return j;
  }
  if (!r.ok) throw new Error("HTTP " + r.status);
  return { blob: await r.blob(), info: r.headers.get("X-Plot-Info") };
}
function msg(text, cls) {
  const m = $("msg"); m.className = "msg " + (cls || ""); m.textContent = text || "";
}
function num(id) { const v = $(id).value; return v === "" ? null : parseFloat(v); }
function palette() { return PALETTES[$("palette").value] || PALETTES.okabe; }
function dimUnits(dim) {
  if (!S.registry) return [];
  const d = S.registry.find((r) => r.dim === dim);
  return d ? d.units : [];
}
function fillUnitSelect(sel, dim, current, extraDims) {
  sel.innerHTML = "";
  const dims = [dim].concat(extraDims || []).filter(Boolean);
  let any = false;
  dims.forEach((dm) => {
    const entry = S.registry.find((r) => r.dim === dm);
    if (!entry) return;
    const grp = document.createElement("optgroup");
    grp.label = entry.label;
    entry.units.forEach((u) => {
      const o = document.createElement("option");
      o.value = u.key; o.textContent = u.label;
      grp.appendChild(o); any = true;
    });
    sel.appendChild(grp);
  });
  if (!any) { const o = document.createElement("option"); o.value = current || "";
              o.textContent = current || "(no unit)"; sel.appendChild(o); }
  if (current) sel.value = current;
  return any;
}

/* ------------------------------------------------------------- file browser */
async function browse(dir) {
  const data = await api("/api/browse", { dir: dir });
  S.lastDir = data.dir;
  const body = $("modal-body"); body.innerHTML = "";
  const crumbs = el("div", "crumbs", data.dir === "@drives" ? "This computer" : data.dir);
  body.appendChild(crumbs);
  if (data.parent) {
    const up = el("div", "fs-row");
    up.appendChild(el("span", "ic", "↑"));
    up.appendChild(el("span", "", ".. up one level"));
    up.onclick = () => browse(data.parent);
    body.appendChild(up);
  }
  if (data.dir !== "@drives") {
    const dr = el("div", "fs-row");
    dr.appendChild(el("span", "ic", "■"));
    dr.appendChild(el("span", "", "drives"));
    dr.onclick = () => browse("@drives");
    body.appendChild(dr);
  }
  (data.entries || []).forEach((e) => {
    const row = el("div", "fs-row");
    row.appendChild(el("span", "ic", e.type === "dir" ? "▸" : "●"));
    row.appendChild(el("span", "", e.name));
    if (e.size) row.appendChild(el("span", "sz", (e.size/1048576).toFixed(1) + " MB"));
    row.onclick = () => (e.type === "dir" ? browse(e.path) : openFile(e.path));
    body.appendChild(row);
  });
  $("modal-title").textContent = "Open file";
  $("modal").classList.remove("hidden");
}

async function openFile(path) {
  $("modal").classList.add("hidden");
  msg("loading " + path + " …");
  try {
    const d = await api("/api/open", { path: path });
    S.file = path; S.desc = d; S.item = null; S.selected = []; S.seriesOverrides = {};
    $("cur-file").textContent = path;
    $("cur-file").classList.remove("muted");
    renderObjects();
    msg("loaded " + d.items.length + " convertible items from " + d.file, "ok");
  } catch (e) { msg("could not open: " + e.message, "err"); }
}

/* ------------------------------------------------------------ item listing */
function itemNode(it) {
  const d = el("div", "item");
  const t = el("span", "t");
  const badge = { xy: "curve", grid: "grid", structure: "structure",
                  array: "array", scalar: "value" }[it.kind] || it.kind;
  t.appendChild(el("span", "badge " + (it.kind === "scalar" ? "array" : it.kind), badge));
  t.appendChild(document.createTextNode(it.label));
  d.appendChild(t);
  const sub = [];
  if (it.kind === "scalar") sub.push((+it.value).toPrecision(8) + " " + (it.unit_raw || ""));
  else if (it.unit_raw) sub.push("stored as " + it.unit_raw);
  if (it.shape && it.shape.length) sub.push("shape " + it.shape.join("×"));
  if (it.annotation && it.kind !== "array" && it.kind !== "scalar") sub.push(it.annotation);
  if (sub.length) d.appendChild(el("span", "s", sub.join("  ·  ")));
  d.onclick = () => selectItem(it, d);
  return d;
}

function renderObjects() {
  const box = $("obj-list"); box.innerHTML = "";
  const order = { xy: 0, grid: 1, structure: 2 };
  const main = S.desc.items.filter((i) => i.kind in order)
    .sort((a, b) => (order[a.kind] - order[b.kind]) || a.label.localeCompare(b.label));
  const raw = S.desc.items.filter((i) => !(i.kind in order))
    .sort((a, b) => a.label.localeCompare(b.label));
  main.forEach((it) => box.appendChild(itemNode(it)));

  if (!raw.length) return;
  const det = document.createElement("details");
  const sum = document.createElement("summary");
  sum.textContent = "Every other stored quantity (" + raw.length + ")";
  sum.className = "rawsum";
  det.appendChild(sum);
  const filt = el("input"); filt.type = "text"; filt.className = "rawfilter";
  filt.placeholder = "filter, e.g. fermi, coordinates, mass";
  det.appendChild(filt);
  const holder = el("div");
  const draw = () => {
    holder.innerHTML = "";
    const q = filt.value.toLowerCase();
    raw.filter((i) => !q || i.label.toLowerCase().indexOf(q) >= 0)
       .slice(0, 400).forEach((it) => holder.appendChild(itemNode(it)));
  };
  filt.oninput = draw;
  draw();
  det.appendChild(holder);
  box.appendChild(det);
}

function selectItem(item, node) {
  document.querySelectorAll("#obj-list .item").forEach((n) => n.classList.remove("sel"));
  if (node) node.classList.add("sel");
  S.item = item; S.seriesOverrides = {};
  if (item.kind === "grid") { setupGrid(item); showTab("tab-grid"); }
  else if (item.kind === "structure") { setupStructure(item); showTab("tab-grid"); }
  else if (item.kind === "scalar") { setupScalar(item); showTab("tab-units"); }
  else { setupXY(item); showTab("tab-units"); }
}

/* ---------------------------------------------------------------- xy items */
function setupXY(item) {
  S.traces = item.traces || [];
  S.selected = S.traces.slice(0, Math.min(6, S.traces.length)).map((t) => t.index);
  renderTraces();
  const xdim = item.x.dim, ydim = item.y.dim;
  fillUnitSelect($("x-unit"), xdim, defaultTarget(xdim, item.x.unit));
  fillUnitSelect($("y-unit"), ydim, defaultTarget(ydim, item.y.unit));
  $("x-shift").parentElement.style.display = (xdim === "energy") ? "" : "none";
  nativeInfo(item);
  $("g-comp").parentElement.style.display = "none";
  render();
}
function defaultTarget(dim, native) {
  const e = S.registry.find((r) => r.dim === dim);
  return e ? e.target : native;
}
function nativeInfo(item) {
  const b = $("native-info"); b.innerHTML = "";
  const add = (h, v) => { const p = el("div"); p.innerHTML = h + " <b>" + v + "</b>"; b.appendChild(p); };
  if (item.kind === "xy") {
    add("X stored in file as", item.x.unit_raw || "(none)");
    add("Y stored in file as", item.y.unit_raw || "(none)");
    const m = item.meta || {};
    if (m.fermi_level)
      add("Fermi level (absolute)", (+m.fermi_level.value).toPrecision(8) + " " + m.fermi_level.unit);
    if (m.energy_zero && m.fermi_level &&
        Math.abs(m.energy_zero.value - m.fermi_level.value) < 1e-12) {
      const w = el("div", "warn"); w.textContent = "Energies in this object are already referenced to E_F (E_F = 0).";
      b.appendChild(w);
    }
    if (m.direct_band_gap)
      add("direct band gap", (+m.direct_band_gap.value).toPrecision(5) + " " + m.direct_band_gap.unit);
  } else if (item.kind === "array") {
    add("stored in file as", item.unit_raw || "(none)");
    add("shape", (item.shape || []).join(" × "));
  }
}

function renderTraces() {
  const box = $("trace-list"); box.innerHTML = "";
  const filt = ($("trace-filter").value || "").toLowerCase();
  const pal = palette();
  let shown = 0;
  S.traces.forEach((t) => {
    if (filt && t.label.toLowerCase().indexOf(filt) < 0) return;
    shown++;
    const lab = el("label");
    const cb = el("input"); cb.type = "checkbox"; cb.checked = S.selected.indexOf(t.index) >= 0;
    // Only the swatches and the counter are refreshed on toggle: rebuilding
    // the whole list would throw away the scroll position, which matters when
    // an object has 112 projections.
    cb.onchange = () => {
      if (cb.checked) { if (S.selected.indexOf(t.index) < 0) S.selected.push(t.index); }
      else S.selected = S.selected.filter((i) => i !== t.index);
      S.selected.sort((a, b) => a - b);
      refreshSwatches(); buildSeriesEditor(); render();
    };
    const sw = el("span", "swatch");
    sw.dataset.idx = t.index;
    lab.appendChild(cb); lab.appendChild(sw); lab.appendChild(el("span", "", t.label));
    box.appendChild(lab);
  });
  $("trace-count").textContent = shown ? "(" + S.selected.length + " of " + S.traces.length + ")" : "";
  refreshSwatches();
  buildSeriesEditor();
}

function syncChecks() {
  document.querySelectorAll("#trace-list .swatch").forEach((sw) => {
    const cb = sw.parentElement.querySelector("input");
    if (cb) cb.checked = S.selected.indexOf(parseInt(sw.dataset.idx, 10)) >= 0;
  });
}

function refreshSwatches() {
  const pal = palette();
  document.querySelectorAll("#trace-list .swatch").forEach((sw) => {
    const pos = S.selected.indexOf(parseInt(sw.dataset.idx, 10));
    sw.style.background = pos >= 0
      ? ((S.seriesOverrides[pos] && S.seriesOverrides[pos].color) || pal[pos % pal.length])
      : "transparent";
  });
  $("trace-count").textContent = S.traces.length
    ? "(" + S.selected.length + " of " + S.traces.length + ")" : "";
}

/* ------------------------------------------------- single stored values */
async function setupScalar(item) {
  S.traces = []; S.selected = [];
  $("trace-list").innerHTML = ""; $("trace-count").textContent = "";
  const ok = fillUnitSelect($("y-unit"), item.dim, defaultTarget(item.dim, item.unit));
  nativeInfo(item);
  const area = $("plot-area"); area.innerHTML = "";
  const card = el("div", "native");
  card.style.maxWidth = "460px";
  const line = (h, v) => { const p = el("div"); p.innerHTML = h + " <b>" + v + "</b>"; card.appendChild(p); };
  line("quantity", item.label);
  line("stored value", (+item.value).toPrecision(12) + " " + (item.unit_raw || ""));
  if (ok && item.dim) {
    const target = $("y-unit").value;
    try {
      const r = await api("/api/convert", { value: item.value, dim: item.dim,
                                            from: item.unit, to: target });
      line("converted", r.result.toPrecision(12) + " " + r.label);
      const table = document.createElement("table"); table.className = "conv";
      table.innerHTML = "<tr><th>unit</th><th>value</th></tr>";
      for (const u of dimUnits(item.dim)) {
        const rr = await api("/api/convert", { value: item.value, dim: item.dim,
                                               from: item.unit, to: u.key });
        const tr = document.createElement("tr");
        tr.innerHTML = "<td>" + u.label + "</td><td class='num'>" +
                       rr.result.toPrecision(9) + "</td>";
        table.appendChild(tr);
      }
      card.appendChild(table);
    } catch (e) { line("conversion", e.message); }
  }
  area.appendChild(card);
  msg("");
}

/* -------------------------------------------------------------- grid items */
function setupGrid(item) {
  S.traces = []; S.selected = [];
  $("trace-list").innerHTML = ""; $("trace-count").textContent = "";
  const comp = $("g-comp"); comp.parentElement.style.display = "";
  comp.innerHTML = "";
  const comps = item.components || ["all"];
  if (comps.length > 1) {
    [["sum", "sum (total density)"], ["difference", "difference (spin density)"],
     ["0", comps[0]], ["1", comps[1]]].forEach(([v, l]) => {
      const o = document.createElement("option"); o.value = v; o.textContent = l; comp.appendChild(o);
    });
  } else {
    const o = document.createElement("option"); o.value = "0"; o.textContent = comps[0]; comp.appendChild(o);
  }
  fillUnitSelect($("g-unit"), item.dim, defaultTarget(item.dim, item.unit),
                 (item.dim === "number_density") ? ["charge_density"] : []);
  gridInfo();
  toggleGridControls();
  render();
}

async function gridInfo() {
  const b = $("grid-info");
  b.textContent = "reading grid …";
  try {
    const d = await api("/api/grid_info", gridSource());
    b.innerHTML = "";
    const add = (h, v) => { const p = el("div"); p.innerHTML = h + " <b>" + v + "</b>"; b.appendChild(p); };
    add("grid", d.shape.join(" × ") + "  (" + d.stats.n_voxels.toLocaleString() + " points)");
    add("stored as", d.unit_raw + "  → shown in " + d.unit);
    add("value range", d.stats.min.toPrecision(4) + " … " + d.stats.max.toPrecision(4));
    if (d.stats.electrons !== undefined)
      add("integrates to", d.stats.electrons.toFixed(4) + " e" +
          (Math.abs(d.stats.electrons) < 1e-3 ? "  (charge conserving)" : ""));
    if (d.stats.electrons_gained !== undefined)
      add("electrons gained / lost", d.stats.electrons_gained.toFixed(3) + " / " +
          d.stats.electrons_lost.toFixed(3));
    add("cell volume", d.stats.cell_volume_ang3.toFixed(2) + " Å³");
    add("structure", d.formula + "  (" + d.n_atoms + " atoms)");
  } catch (e) { b.textContent = "grid error: " + e.message; }
}

function toggleGridControls() {
  const mode = $("g-mode").value;
  const slice = mode === "slice";
  $("lbl-macro").style.display = (mode === "planar") ? "" : "none";
  $("lbl-frac").style.display = slice ? "" : "none";
  $("row-cmap").style.display = slice ? "" : "none";
  $("row-clip").style.display = slice ? "" : "none";
  $("g-axis").previousSibling;
}

function setupStructure(item) {
  S.traces = []; S.selected = [];
  $("trace-list").innerHTML = ""; $("trace-count").textContent = "";
  $("grid-info").innerHTML = "<div>" + item.label + "</div><div><b>" +
    (item.formula || "") + "</b></div><div>Use the structure buttons below to export.</div>";
  $("plot-area").innerHTML = '<div class="placeholder">' + item.label +
    " — export it as POSCAR / CIF / XYZ / XSF from the Grid / VESTA tab.</div>";
  msg("");
}

/* ------------------------------------------------------------- request spec */
function gridSource() {
  const item = S.item;
  const comp = $("g-comp").value;
  return {
    path: S.file, object: item.object,
    component: (comp === "sum" || comp === "difference") ? comp : parseInt(comp, 10),
    unit: $("g-unit").value, length_unit: $("g-lunit").value,
  };
}

function buildSource() {
  const item = S.item;
  if (!item) return null;
  if (item.kind === "grid") {
    const mode = $("g-mode").value;
    const s = gridSource();
    s.kind = (mode === "slice") ? "slice" : mode;
    s.axis = $("g-axis").value;
    s.normal = $("g-axis").value;
    if (mode === "slice") s.fraction = parseFloat($("g-frac").value);
    if (mode === "planar") s.macro_period = parseFloat($("g-macro").value) || 0;
    return s;
  }
  if (item.kind !== "xy") return null;
  const custom = num("x-shift-custom");
  let shift = $("x-shift").value;
  if (custom !== null && custom !== 0) shift = custom;
  const mirror = [];
  if ($("spin-mirror").checked) S.selected.forEach((idx, i) => { if (i % 2 === 1) mirror.push(idx); });
  return {
    kind: "xy", path: S.file, item_id: item.id, traces: S.selected,
    x_unit: $("x-unit").value, y_unit: $("y-unit").value,
    x_shift: shift, broaden_fwhm: parseFloat($("broaden").value) || 0,
    normalize_by: parseFloat($("normalize").value) || 1,
    sum_traces: $("sum-traces").checked, spin_mirror: mirror,
    fermi_line: $("fermi-line").checked,
  };
}

function buildStyle() {
  const axes = {
    xlabel: $("ax-xlabel").value || null, ylabel: $("ax-ylabel").value || null,
    title: $("ax-title").value || null,
    xlog: $("ax-xlog").checked, ylog: $("ax-ylog").checked,
    invert_x: $("ax-invx").checked, invert_y: $("ax-invy").checked,
    grid: $("ax-grid").checked, minor_ticks: $("ax-minor").checked,
    spine_top: $("sp-top").checked, spine_right: $("sp-right").checked,
  };
  const xm = num("ax-xmin"), xM = num("ax-xmax");
  if (xm !== null && xM !== null) axes.xlim = [xm, xM];
  const ym = num("ax-ymin"), yM = num("ax-ymax");
  if (ym !== null && yM !== null) axes.ylim = [ym, yM];
  if (num("ax-nxticks")) axes.xticks_max = num("ax-nxticks");
  if (num("ax-nyticks")) axes.yticks_max = num("ax-nyticks");

  return {
    figure: {
      style: $("fig-style").value,
      width_cm: parseFloat($("fig-w").value), height_cm: parseFloat($("fig-h").value),
      font_size: parseFloat($("fig-fs").value), line_width: parseFloat($("fig-lw").value),
      font_family: $("fig-font").value, tick_direction: $("tick-dir").value,
      ticks_all_sides: $("ticks-all").checked, transparent: $("fig-transparent").checked,
    },
    axes: axes,
    legend: { show: $("leg-show").checked, loc: $("leg-loc").value,
              ncol: parseInt($("leg-ncol").value, 10) || 1, frameon: $("leg-frame").checked },
    series_defaults: {
      style: $("ser-style").value, linestyle: $("ser-ls").value,
      marker: $("ser-marker").value, markersize: parseFloat($("ser-ms").value),
      alpha: parseFloat($("ser-alpha").value),
      fill: $("ser-fill").checked, fill_alpha: parseFloat($("ser-fillalpha").value),
    },
    series: S.seriesOverrides,
    palette: palette(),
    heatmap: {
      cmap: $("g-cmap").value, levels: parseInt($("g-levels").value, 10) || 41,
      clip_quantile: parseFloat($("g-clip").value) || 1.0,
      symmetric: $("g-sym").checked, style: "pcolormesh",
    },
  };
}

function buildRequest(extra) {
  const src = buildSource();
  if (!src) return null;
  return Object.assign({ source: src, style: buildStyle() }, extra || {});
}

/* ------------------------------------------------------------------ render */
let renderTimer = null;
function render() { clearTimeout(renderTimer); renderTimer = setTimeout(doRender, 140); }

async function doRender() {
  const req = buildRequest({ fmt: "png", dpi: 130 });
  if (!req) return;
  if (S.busy) { S.pending = true; return; }
  S.busy = true;
  $("plot-status").textContent = "rendering …";
  try {
    const out = await api("/api/render", req);
    const url = URL.createObjectURL(out.blob);
    const area = $("plot-area"); area.innerHTML = "";
    const img = new Image(); img.src = url;
    img.onload = () => URL.revokeObjectURL(url);
    area.appendChild(img);
    let info = {};
    try { info = JSON.parse(out.info || "{}"); } catch (e) {}
    $("plot-status").textContent = info.n_series
      ? info.n_series + " curve(s), " + info.n_points + " points · " +
        info.y_src + " → " + info.y_unit
      : (info.slice_index !== undefined ? "slice index " + info.slice_index : "ready");
    msg("");
  } catch (e) {
    $("plot-status").textContent = "error";
    msg(e.message, "err");
  } finally {
    S.busy = false;
    if (S.pending) { S.pending = false; doRender(); }
  }
}

/* --------------------------------------------------------- series overrides */
function buildSeriesEditor() {
  const box = $("series-editor"); box.innerHTML = "";
  const pal = palette();
  const labels = S.selected.map((i) => {
    const t = S.traces.find((t) => t.index === i); return t ? t.label : "trace " + i;
  });
  if ($("sum-traces").checked && labels.length) {
    box.appendChild(el("p", "muted", "Curves are summed into one — per-curve styling is disabled."));
    return;
  }
  labels.forEach((lab, n) => {
    const ov = S.seriesOverrides[n] || (S.seriesOverrides[n] = {});
    const card = el("div", "sedit");
    const hd = el("div", "hd");
    const col = el("input"); col.type = "color"; col.value = ov.color || pal[n % pal.length];
    col.oninput = () => { ov.color = col.value; refreshSwatches(); render(); };
    const name = el("input"); name.type = "text"; name.value = ov.label !== undefined ? ov.label : lab;
    name.oninput = () => { ov.label = name.value; render(); };
    hd.appendChild(col); hd.appendChild(name);
    card.appendChild(hd);
    const gr = el("div", "gr");
    const mk = (labelText, key, type, opts) => {
      const l = el("label", null); l.appendChild(document.createTextNode(labelText));
      let inp;
      if (type === "select") {
        inp = document.createElement("select");
        opts.forEach(([v, t]) => { const o = document.createElement("option");
          o.value = v; o.textContent = t; inp.appendChild(o); });
        if (ov[key] !== undefined) inp.value = ov[key];
      } else {
        inp = document.createElement("input"); inp.type = "number"; inp.step = "0.1";
        if (ov[key] !== undefined) inp.value = ov[key];
      }
      inp.onchange = () => {
        const v = (type === "select") ? inp.value : parseFloat(inp.value);
        if (inp.value === "" || (type !== "select" && isNaN(v))) delete ov[key]; else ov[key] = v;
        render();
      };
      l.appendChild(inp); gr.appendChild(l);
    };
    mk("width", "linewidth", "number");
    mk("style", "linestyle", "select",
       [["", "default"], ["-", "solid"], ["--", "dashed"], ["-.", "dash-dot"], [":", "dotted"]]);
    mk("y-scale", "scale", "number");
    mk("y-offset", "offset", "number");
    card.appendChild(gr);
    box.appendChild(card);
  });
}

/* ------------------------------------------------------------------ exports */
function outDir() { return $("out-dir").value || null; }

async function exportFigure() {
  const req = buildRequest({ fmt: $("exp-fmt").value,
                             dpi: parseInt($("exp-dpi").value, 10) || 600,
                             out_dir: outDir(), filename: suggestName() });
  if (!req) return msg("nothing selected", "warn");
  try {
    const r = await api("/api/export_figure", req);
    msg("figure written: " + r.path + "  (" + (r.bytes/1024).toFixed(0) + " kB)", "ok");
  } catch (e) { msg(e.message, "err"); }
}
async function exportData() {
  const req = buildRequest({ fmt: $("exp-data-fmt").value,
                             out_dir: outDir(), filename: suggestName() });
  if (!req) return msg("nothing selected", "warn");
  try {
    const r = await api("/api/export_data", req);
    msg("data written: " + r.path + "  (" + r.rows + " rows × " + r.columns +
        " columns)\n\n" + r.preview.split("\n").slice(0, 9).join("\n"), "ok");
  } catch (e) { msg(e.message, "err"); }
}
async function exportScript() {
  const req = buildRequest({ fmt: $("exp-fmt").value,
                             dpi: parseInt($("exp-dpi").value, 10) || 600,
                             out_dir: outDir(), filename: suggestName() });
  if (!req) return msg("nothing selected", "warn");
  try {
    const r = await api("/api/export_script", req);
    msg("script written: " + r.path, "ok");
  } catch (e) { msg(e.message, "err"); }
}
function suggestName() {
  if (!S.item) return "figure";
  return (S.item.id || "figure").replace(/[:\/\\]/g, "_");
}

async function exportGrid(fmt) {
  if (!S.item || S.item.kind !== "grid") return msg("select a 3D grid object first", "warn");
  const s = gridSource();
  s.format = fmt; s.out_dir = outDir();
  s.multiply_by_volume = $("g-volmul").checked;
  msg("writing " + fmt + " … (large grids take a few seconds)");
  try {
    const r = await api("/api/export_grid", s);
    msg("wrote " + r.path + "  (" + (r.bytes/1048576).toFixed(1) + " MB, values in " + r.unit +
        ")\nOpen it directly in VESTA.", "ok");
  } catch (e) { msg(e.message, "err"); }
}
async function exportStructure(fmt) {
  if (!S.item) return msg("select an object first", "warn");
  try {
    const r = await api("/api/export_structure",
      { path: S.file, object: S.item.object, format: fmt, out_dir: outDir() });
    msg("wrote " + r.path + "  (" + r.formula + ", " + r.n_atoms + " atoms)", "ok");
  } catch (e) { msg(e.message, "err"); }
}

async function batchConvert() {
  if (!S.file) return msg("open a file first", "warn");
  msg("converting every object in the file …");
  try {
    const r = await api("/api/batch", { path: S.file, out_dir: outDir(),
                                        grid_format: "cube", grids: true });
    msg("wrote " + r.n_written + " files to " + r.out_dir +
        (r.skipped.length ? "\nskipped: " + r.skipped.join(", ") : ""), "ok");
  } catch (e) { msg(e.message, "err"); }
}

/* ---------------------------------------------------------------- analysis */
async function analyse() {
  const src = buildSource();
  if (!src || src.kind !== "xy") return msg("analysis works on curve data", "warn");
  const req = Object.assign({}, src, { range_lo: num("an-lo"), range_hi: num("an-hi") });
  try {
    const r = await api("/api/analysis", req);
    const box = $("analysis-out"); box.innerHTML = "";
    if (r.fermi_level) {
      const p = el("p", "muted");
      p.innerHTML = "Fermi level: <b>" + (+r.fermi_level.value_native).toPrecision(8) + " " +
        r.fermi_level.unit_native + "</b> = <b>" + (+r.fermi_level.value).toPrecision(8) +
        " " + r.fermi_level.unit + "</b>";
      box.appendChild(p);
    }
    const t = document.createElement("table");
    t.innerHTML = "<tr><th>curve</th><th>centre (" + r.x_unit + ")</th><th>width</th>" +
      "<th>∫ states</th><th>max at</th></tr>";
    r.curves.forEach((c) => {
      const tr = document.createElement("tr");
      const f = (v) => (v === undefined || v === null) ? "–" : (+v).toFixed(4);
      tr.innerHTML = "<td>" + c.label + "</td><td class='num'>" + f(c.band_centre) +
        "</td><td class='num'>" + f(c.band_width_rms) + "</td><td class='num'>" +
        f(c.integrated_states) + "</td><td class='num'>" + f(c.x_at_max) + "</td>";
      t.appendChild(tr);
    });
    box.appendChild(t);
    msg("analysis done — band centre is the first moment of |curve| over the chosen range.", "ok");
  } catch (e) { msg(e.message, "err"); }
}

/* -------------------------------------------------------- unit calculator */
function openConverter() {
  const body = $("modal-body"); body.innerHTML = "";
  const wrap = el("div");
  const dimSel = document.createElement("select");
  S.registry.forEach((r) => { const o = document.createElement("option");
    o.value = r.dim; o.textContent = r.label; dimSel.appendChild(o); });
  const from = document.createElement("select"), to = document.createElement("select");
  const val = document.createElement("input"); val.type = "number"; val.value = "1"; val.step = "any";
  const out = el("div", "native", "");
  const fillFT = () => {
    const e = S.registry.find((r) => r.dim === dimSel.value);
    [from, to].forEach((sel) => { sel.innerHTML = "";
      e.units.forEach((u) => { const o = document.createElement("option");
        o.value = u.key; o.textContent = u.label; sel.appendChild(o); }); });
    from.value = e.native; to.value = e.target;
    calc();
  };
  const calc = async () => {
    try {
      const r = await api("/api/convert", { value: parseFloat(val.value) || 0,
        dim: dimSel.value, from: from.value, to: to.value });
      out.innerHTML = "<b>" + (+val.value) + " " + from.value + " = " +
        r.result.toPrecision(10) + " " + r.label + "</b><br>conversion factor " +
        r.factor.toPrecision(12);
    } catch (e) { out.textContent = e.message; }
  };
  [dimSel].forEach((n) => n.onchange = fillFT);
  [from, to].forEach((n) => n.onchange = calc);
  val.oninput = calc;
  const mk = (t, node) => { const l = el("label", null, t); l.appendChild(node); wrap.appendChild(l); };
  mk("Physical quantity", dimSel);
  mk("Value", val);
  mk("From", from);
  mk("To", to);
  wrap.appendChild(out);
  const h = el("h3", null, "Reference factors (CODATA 2018)");
  wrap.appendChild(h);
  const t = document.createElement("table"); t.className = "conv";
  t.innerHTML = "<tr><th>conversion</th><th>factor</th></tr>";
  S.constants.forEach((c) => {
    const tr = document.createElement("tr");
    tr.innerHTML = "<td>" + c.name + "</td><td class='num'>" + (+c.value).toPrecision(12) + "</td>";
    t.appendChild(tr);
  });
  wrap.appendChild(t);
  body.appendChild(wrap);
  $("modal-title").textContent = "Unit calculator";
  $("modal").classList.remove("hidden");
  fillFT();
}

/* ------------------------------------------------------------------- wiring */
function showTab(id) {
  document.querySelectorAll(".tabs button").forEach((b) =>
    b.classList.toggle("active", b.dataset.tab === id));
  document.querySelectorAll(".tabpane").forEach((p) =>
    p.classList.toggle("active", p.id === id));
}

function applyPreset() {
  const p = S.presets[$("fig-style").value];
  if (!p) return;
  $("fig-w").value = p.width_cm; $("fig-h").value = p.height_cm;
  $("fig-fs").value = p.font_size; $("fig-lw").value = p.line_width;
  $("fig-font").value = p.font_family;
  $("exp-dpi").value = p.dpi;
  render();
}

async function init() {
  const r = await fetch("/api/units"); const d = await r.json();
  S.registry = d.registry; S.constants = d.constants; S.presets = d.presets;
  const sel = $("fig-style");
  Object.keys(d.presets).forEach((k) => {
    const o = document.createElement("option"); o.value = k;
    o.textContent = k.replace(/_/g, " "); sel.appendChild(o);
  });
  sel.value = "publication_single"; applyPreset();

  $("btn-browse").onclick = () => browse(S.lastDir || null);
  $("modal-close").onclick = () => $("modal").classList.add("hidden");
  $("modal").onclick = (e) => { if (e.target.id === "modal") $("modal").classList.add("hidden"); };
  $("btn-converter").onclick = openConverter;
  $("btn-batch").onclick = batchConvert;
  $("btn-export-fig").onclick = exportFigure;
  $("btn-export-data").onclick = exportData;
  $("btn-export-script").onclick = exportScript;
  $("btn-analyse").onclick = analyse;
  document.querySelectorAll(".tabs button").forEach((b) => b.onclick = () => showTab(b.dataset.tab));
  document.querySelectorAll("[data-gfmt]").forEach((b) => b.onclick = () => exportGrid(b.dataset.gfmt));
  document.querySelectorAll("[data-sfmt]").forEach((b) => b.onclick = () => exportStructure(b.dataset.sfmt));
  $("fig-style").onchange = applyPreset;
  $("trace-filter").oninput = renderTraces;
  $("tr-all").onclick = () => { S.selected = S.traces.map((t) => t.index); refreshSwatches(); syncChecks(); buildSeriesEditor(); render(); };
  $("tr-none").onclick = () => { S.selected = []; refreshSwatches(); syncChecks(); buildSeriesEditor(); render(); };
  $("palette").onchange = () => { S.seriesOverrides = {}; refreshSwatches(); buildSeriesEditor(); render(); };
  $("g-mode").onchange = () => { toggleGridControls(); render(); };
  $("g-frac").oninput = () => { $("g-frac-val").textContent = (+$("g-frac").value).toFixed(3); render(); };
  ["g-comp", "g-unit", "g-axis", "g-lunit"].forEach((id) =>
    $(id).onchange = () => { if (S.item && S.item.kind === "grid") gridInfo(); render(); });

  const live = ["x-unit","y-unit","x-shift","x-shift-custom","broaden","normalize","sum-traces",
    "spin-mirror","fermi-line","fig-w","fig-h","fig-fs","fig-lw","fig-font","tick-dir","ticks-all",
    "fig-transparent","ser-style","ser-ls","ser-marker","ser-alpha","ser-ms","ser-fill","ser-fillalpha",
    "leg-show","leg-loc","leg-ncol","leg-frame","ax-xlabel","ax-ylabel","ax-title","ax-xmin","ax-xmax",
    "ax-ymin","ax-ymax","ax-xlog","ax-ylog","ax-invx","ax-invy","ax-grid","ax-minor","ax-nxticks",
    "ax-nyticks","sp-top","sp-right","g-macro","g-cmap","g-levels","g-clip","g-sym"];
  live.forEach((id) => {
    const n = $(id); if (!n) return;
    const ev = (n.type === "checkbox" || n.tagName === "SELECT") ? "change" : "input";
    n.addEventListener(ev, () => { if (id === "sum-traces") buildSeriesEditor(); render(); });
  });
  msg("Ready. Open a QuantumATK results file to begin.", "ok");
}

init();
