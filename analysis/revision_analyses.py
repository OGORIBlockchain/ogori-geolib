"""Revision analyses for CLFS-D-26-00210 (round V2).

Reads ../data and writes ../data/phan_tich_v2.json plus ../figures. Every number quoted in the revised manuscript that is not a gas measurement comes from
this script. Run:  python3 analysis/revision_analyses.py   (needs numpy, matplotlib)

Sections
  A  geometry (same formulation as the JavaScript client in ogori-geolib/test/latency_client.mjs)
  B  independent re-derivation of the 25 main-set distances
  C  cross-lens labels (Table 3) and the decision-band proposition, checked on a threshold grid
  D  implementation drift: labels that depend on which distance implementation is used
  E  label stability under GNSS error (Monte Carlo)
  F  interval estimates
  G  Dak Lak: rescoring under the bound plot version vs the plot currently attached to the lot
  H  cost model from measured gas (Hardhat) and production gas (OGORI chain receipts)
  I  anchoring lag between capture and block time
"""
import csv, json, math, os, sys, datetime as dt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
FIG = os.path.join(HERE, "..", "figures")
os.makedirs(FIG, exist_ok=True)
R = 6371008.0
LENSES = {"producer-v1": (50, 100), "eudr-v1": (30, 80), "cb-v1": (20, 50)}
LAB = "GYR"
out = {}

# ------------------------------------------------------------------ A geometry
def rad(x):
    return x * math.pi / 180.0

def hav(alat, alon, blat, blon):
    dp, dl = rad(blat - alat) / 2, rad(blon - alon) / 2
    x = math.sin(dp) ** 2 + math.cos(rad(alat)) * math.cos(rad(blat)) * math.sin(dl) ** 2
    return 2 * R * math.asin(math.sqrt(x))

def ring(verts):
    v = [tuple(p) for p in verts]
    if v[0] == v[-1]:
        v = v[:-1]
    return [(lat, lon) for lon, lat in v]

def contains(qlat, qlon, poly):
    c = False
    n = len(poly)
    for i in range(n):
        alat, alon = poly[i]
        blat, blon = poly[(i + 1) % n]
        if (alon > qlon) != (blon > qlon):
            cr = (blat - alat) * (qlon - alon) - (blon - alon) * (qlat - alat)
            if (cr > 0) if blon > alon else (cr < 0):
                c = not c
    return c

def dist_seg(qlat, qlon, a, b):
    mlat = math.pi * R / 180
    mlon = mlat * math.cos(rad(qlat))
    ax, ay = (a[1] - qlon) * mlon, (a[0] - qlat) * mlat
    dx, dy = (b[1] - qlon) * mlon - ax, (b[0] - qlat) * mlat - ay
    dd = dx * dx + dy * dy
    t = 0 if dd == 0 else (-ax * dx - ay * dy) / dd
    t = max(0.0, min(1.0, t))
    return hav(qlat, qlon, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

def edge_dist(qlat, qlon, poly):
    n = len(poly)
    return min(dist_seg(qlat, qlon, poly[i], poly[(i + 1) % n]) for i in range(n))

def locate(qlat, qlon, poly):
    inside = contains(qlat, qlon, poly)
    e = edge_dist(qlat, qlon, poly)
    return inside, (0.0 if inside else e), e  # inside flag, distance d(e,P), distance to boundary

def label(d, g, y):
    return "G" if d <= g else ("Y" if d <= y else "R")

# vectorised versions for Monte Carlo
def contains_v(qlat, qlon, poly):
    c = np.zeros(qlat.shape, dtype=bool)
    n = len(poly)
    for i in range(n):
        alat, alon = poly[i]
        blat, blon = poly[(i + 1) % n]
        crosses = (alon > qlon) != (blon > qlon)
        cr = (blat - alat) * (qlon - alon) - (blon - alon) * (qlat - alat)
        side = (cr > 0) if blon > alon else (cr < 0)
        c ^= crosses & side
    return c

def edge_dist_v(qlat, qlon, poly):
    mlat = math.pi * R / 180
    mlon = mlat * np.cos(np.radians(qlat))
    best = np.full(qlat.shape, np.inf)
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ax, ay = (a[1] - qlon) * mlon, (a[0] - qlat) * mlat
        dx, dy = (b[1] - qlon) * mlon - ax, (b[0] - qlat) * mlat - ay
        dd = dx * dx + dy * dy
        t = np.where(dd == 0, 0, (-ax * dx - ay * dy) / np.where(dd == 0, 1, dd))
        t = np.clip(t, 0, 1)
        plat, plon = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        dp, dl = np.radians(plat - qlat) / 2, np.radians(plon - qlon) / 2
        x = np.sin(dp) ** 2 + np.cos(np.radians(qlat)) * np.cos(np.radians(plat)) * np.sin(dl) ** 2
        best = np.minimum(best, 2 * R * np.arcsin(np.sqrt(x)))
    return best

# ------------------------------------------------------------------ data
rows = list(csv.DictReader(open(os.path.join(DATA, "events_raw.csv"), encoding="utf-8")))
polys = json.load(open(os.path.join(DATA, "polygons.json"), encoding="utf-8"))
bench = json.load(open(os.path.join(DATA, "benchmark_results.json")))
ctx = json.load(open(os.path.join(DATA, "context_results.json")))
chain = json.load(open(os.path.join(DATA, "chain_audit.json"), encoding="utf-8"))
geolib = {(f["lot"], f["event"]): f["onchainMetres"] for f in bench["field"]}
P = {k: ring(polys[k]["vertices"]) for k in ("BaSao", "NutriGreen")}
P["DakLak_current"] = ring(polys["DakLak"]["vertices"])
P["DakLak_previous"] = ring(polys["DakLak"]["previous_parcel"]["vertices"])
main = [r for r in rows if r["lot"] in ("BaSao", "NutriGreen")]

# ------------------------------------------------------------------ B re-derivation
B = []
for r in main:
    lat, lon = float(r["lat"]), float(r["lon"])
    inside, d, e = locate(lat, lon, P[r["lot"]])
    B.append({"lot": r["lot"], "event": int(r["event_no"]), "system": int(r["dist_m_system"]),
              "geolib": geolib[(r["lot"], int(r["event_no"]))], "python": round(d, 2),
              "inside": inside, "boundaryDistance": round(e, 2)})
diff_sys = [abs(b["python"] - b["system"]) for b in B]
out["B_rederivation"] = {
    "n": len(B),
    "containmentAgreementWithSystem": sum((b["system"] == 0) == b["inside"] for b in B),
    "maxAbsDiffPythonVsSystem_m": round(max(diff_sys), 2),
    "meanAbsDiffPythonVsSystem_m": round(sum(diff_sys) / len(B), 3),
    "insideEvents": sum(b["inside"] for b in B),
    "insideBoundaryDistance_m_min_median_max": [
        round(min(b["boundaryDistance"] for b in B if b["inside"]), 1),
        round(float(np.median([b["boundaryDistance"] for b in B if b["inside"]])), 1),
        round(max(b["boundaryDistance"] for b in B if b["inside"]), 1)],
    "events": B,
}
d_sys = np.array([b["system"] for b in B], dtype=float)
d_geo = np.array([b["geolib"] for b in B], dtype=float)

# ------------------------------------------------------------------ C labels and proposition
lab = {L: [label(d, *LENSES[L]) for d in d_sys] for L in LENSES}
cross = json.load(open(os.path.join(DATA, "crosslens_real.json")))
out["C_table3_matches_released_matrix"] = all(
    lab["producer-v1"][i] == c["producer"] and lab["eudr-v1"][i] == c["eudr"] and lab["cb-v1"][i] == c["cb"]
    for i, c in enumerate(cross))
counts = {L: {k: lab[L].count(k) for k in LAB} for L in LENSES}
out["C_label_counts"] = counts

def changed(d, a, b):
    (g1, y1), (g2, y2) = a, b
    return sum(label(x, g1, y1) != label(x, g2, y2) for x in d)

def band_mass(d, a, b):
    (g1, y1), (g2, y2) = a, b
    lo_g, hi_g, lo_y, hi_y = min(g1, g2), max(g1, g2), min(y1, y2), max(y1, y2)
    return sum((lo_g < x <= hi_g) or (lo_y < x <= hi_y) for x in d)

pairs = {f"{a}->{b}": changed(d_sys, LENSES[a], LENSES[b]) for a in LENSES for b in LENSES if a < b}
out["C_pairwise_changes"] = pairs
# exhaustive check of the proposition on an integer grid, against producer-v1 and between random pairs
GMAX, YMAX = 120, 200
grid = [(g, y) for g in range(0, GMAX + 1) for y in range(g, YMAX + 1)]
ref = LENSES["producer-v1"]
mism = 0
surface = np.full((GMAX + 1, YMAX + 1), np.nan)
for g, y in grid:
    c = changed(d_sys, (g, y), ref)
    if c != band_mass(d_sys, (g, y), ref):
        mism += 1
    surface[g, y] = c / len(d_sys)
rng = np.random.default_rng(20261214)
for _ in range(20000):
    a = grid[rng.integers(len(grid))]
    b = grid[rng.integers(len(grid))]
    if changed(d_sys, a, b) != band_mass(d_sys, a, b):
        mism += 1
vals = np.array([surface[g, y] for g, y in grid])
out["C_proposition_check"] = {"gridPairs": len(grid), "randomPairs": 20000, "mismatches": mism}
out["C_surface_vs_producer"] = {
    "shareOfGridWithZeroChange": round(float(np.mean(vals == 0)), 4),
    "shareOfGridWithChangeAtLeast20pct": round(float(np.mean(vals >= 0.2)), 4),
    "maxShareChanged": round(float(vals.max()), 3),
    "maxPossible_outsideEvents": int(np.sum(d_sys > 0)),
    "zeroChangeRegion_note": "theta_G in [26,50] and theta_Y in [51,100] (any pair) leaves all 25 labels unchanged",
}
zero_region_ok = all(changed(d_sys, (g, y), ref) == 0 for g in range(26, 51) for y in range(max(g, 51), 101))
out["C_surface_vs_producer"]["zeroChangeRegionVerified"] = zero_region_ok

# ------------------------------------------------------------------ D implementation drift
drift_events = [(b["lot"], b["event"], b["system"], b["geolib"]) for b in B if b["system"] != b["geolib"]]
drift_pairs = sum(any(label(s, g, y) != label(o, g, y) for s, o in zip(d_sys, d_geo)) for g, y in grid)
out["D_implementation_drift"] = {
    "eventsWithDifferentRoundedDistance": drift_events,
    "gridPairsWithAtLeastOneImplementationDependentLabel": drift_pairs,
    "shareOfGrid": round(drift_pairs / len(grid), 4),
    "affectsTheThreeStudyLenses": any(label(s, *LENSES[L]) != label(o, *LENSES[L]) for L in LENSES for s, o in zip(d_sys, d_geo)),
    "criticalThresholds_m": sorted({t for _, _, s, o in drift_events for t in range(int(min(s, o)), int(max(s, o)))}),
}

# ------------------------------------------------------------------ E GNSS Monte Carlo
SIGMAS = [2.5, 5.0, 10.0]
NDRAW = 20000
E = {}
stab_rows = []
for s in SIGMAS:
    rng = np.random.default_rng(int(s * 1000) + 7)
    per_lens = {L: {"expectedRelabelled": 0.0, "eventsBelow95": 0} for L in LENSES}
    sens_prob = []
    pe_prob = []
    for i, r in enumerate(main):
        lat, lon = float(r["lat"]), float(r["lon"])
        poly = P[r["lot"]]
        mlat = math.pi * R / 180
        mlon = mlat * math.cos(rad(lat))
        qlat = lat + rng.normal(0, s, NDRAW) / mlat
        qlon = lon + rng.normal(0, s, NDRAW) / mlon
        ins = contains_v(qlat, qlon, poly)
        dd = np.where(ins, 0.0, edge_dist_v(qlat, qlon, poly))
        labs = {}
        for L, (g, y) in LENSES.items():
            nominal = label(d_sys[i], g, y)
            lv = np.where(dd <= g, "G", np.where(dd <= y, "Y", "R"))
            labs[L] = lv
            p_same = float(np.mean(lv == nominal))
            per_lens[L]["expectedRelabelled"] += 1 - p_same
            per_lens[L]["eventsBelow95"] += p_same < 0.95
            if d_sys[i] > 0:
                stab_rows.append({"sigma": s, "lot": r["lot"], "event": int(r["event_no"]), "d": d_sys[i], "lens": L, "pSame": round(p_same, 4)})
        sens_prob.append(float(np.mean(labs["producer-v1"] != labs["cb-v1"])))
        pe_prob.append(float(np.mean(labs["producer-v1"] != labs["eudr-v1"])))
    for L in LENSES:
        per_lens[L]["expectedRelabelled"] = round(per_lens[L]["expectedRelabelled"], 2)
    E[str(s)] = {"perLens": per_lens,
                 "expectedLensSensitive_producer_vs_cb": round(sum(sens_prob), 2),
                 "expectedLensSensitiveShare": round(sum(sens_prob) / len(main), 3),
                 "expectedLensSensitive_producer_vs_eudr": round(sum(pe_prob), 2),
                 "pAtLeastOne_producer_vs_eudr": round(1 - float(np.prod([1 - q for q in pe_prob])), 3)}
out["E_gnss"] = {"sigmaPerAxis_m": SIGMAS, "draws": NDRAW, "results": E, "outsideEventStability": stab_rows}

# ------------------------------------------------------------------ F intervals
def wilson(k, n, z=1.959964):
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]

out["F_intervals"] = {
    "producer_vs_cb_5of25": wilson(5, 25),
    "producer_vs_eudr_0of25": wilson(0, 25),
    "producer_vs_cb_amongOutside_5of10": wilson(5, 10),
    "byLot": {"BaSao_3of22": wilson(3, 22), "NutriGreen_2of3": wilson(2, 3)},
}

# ------------------------------------------------------------------ G Dak Lak context
by_event = {}
for a in chain["anchors"]:
    for im in a.get("images", []):
        by_event.setdefault((a["lot"], round(im["lat"], 12), round(im["lon"], 12), (im.get("time") or "")[:16]), a)
G = []
for r in rows:
    if r["lot"] != "DakLak":
        continue
    lat, lon = float(r["lat"]), float(r["lon"])
    a = by_event.get(("DakLak", round(lat, 12), round(lon, 12), r["datetime"].replace(" ", "T")))
    bound = None
    if a and a.get("land"):
        bound = "DakLak_previous" if a["land"]["id"] == 83 else "DakLak_current"
    cur = locate(lat, lon, P["DakLak_current"])
    rowg = {"event": int(r["event_no"]), "system": int(r["dist_m_system"]), "anchored": bool(a),
            "boundPlotId": a["land"]["id"] if a and a.get("land") else None,
            "currentPlot_m": round(cur[1]), "boundPlot_m": None}
    if bound:
        rowg["boundPlot_m"] = round(locate(lat, lon, P[bound])[1])
    G.append(rowg)
anch = [g for g in G if g["anchored"]]
def same_verdict(a, b):
    return (a == 0) == (b == 0) and abs(a - b) <= 1
out["G_daklak"] = {
    "events": len(G),
    "anchoredAndMatched": len(anch),
    "notLocatedOnChain": [g["event"] for g in G if not g["anchored"]],
    "currentPlot_reversals_all19": [g["event"] for g in G if (g["system"] == 0) != (g["currentPlot_m"] == 0)],
    "boundPlot_agreement_anchored": sum(same_verdict(g["system"], g["boundPlot_m"]) for g in anch),
    "currentPlot_agreement_anchored": sum(same_verdict(g["system"], g["currentPlot_m"]) for g in anch),
    "rows": G,
    "plotDigests": ctx["digests"]["plots"],
}

# ------------------------------------------------------------------ G2 same plot id, edited geometry
def area_m2(poly):
    lat0 = sum(p[0] for p in poly) / len(poly)
    ml = math.pi * R / 180
    mo = ml * math.cos(rad(lat0))
    xy = [(p[1] * mo, p[0] * ml) for p in poly]
    return abs(sum(xy[i][0] * xy[(i + 1) % len(xy)][1] - xy[(i + 1) % len(xy)][0] * xy[i][1] for i in range(len(xy)))) / 2

regs = {r["id"]: r for r in json.load(open(os.path.join(DATA, "plot_registrations.json"), encoding="utf-8"))}
r106 = regs[106]
reg_g = [tuple(p) for p in r106["registeredGeometry"]]
emb_g = [tuple(p) for p in r106["embeddedVersions"][0]]
shift = [hav(a[0], a[1], b[0], b[1]) for a, b in zip(reg_g, emb_g)]
G2 = []
for r in rows:
    if r["lot"] != "DakLak":
        continue
    lat, lon = float(r["lat"]), float(r["lon"])
    G2.append({"event": int(r["event_no"]), "embedded106_m": round(locate(lat, lon, emb_g)[1]),
               "registered106_m": round(locate(lat, lon, reg_g)[1])})
out["G2_plot106_geometry_edit"] = {
    "registrationDocSha256Matches": {k: v["registrationDocSha256Matches"] for k, v in regs.items()},
    "embeddedEqualsRegistered": {k: v["embeddedEqualsRegistered"] for k, v in regs.items()},
    "area_registered_ha": round(area_m2(reg_g) / 1e4, 1),
    "area_embedded_ha": round(area_m2(emb_g) / 1e4, 1),
    "vertexShift_m": [round(x) for x in shift],
    "verdictChanges_insideOutside": [g["event"] for g in G2 if (g["embedded106_m"] == 0) != (g["registered106_m"] == 0)],
    "verdictChanges_amongEventsBoundTo106": [g["event"] for g in G2 if g["event"] >= 3 and (g["embedded106_m"] == 0) != (g["registered106_m"] == 0)],
    "maxDistanceChange_outsideEvents_m": max(abs(g["embedded106_m"] - g["registered106_m"]) for g in G2 if g["embedded106_m"] > 0 and g["registered106_m"] > 0),
    "rows": G2,
}

# Algorithm 1, lines 10-11: compare the plot embedded in each anchored evidence document with the
# anchored registration of the same plot id; a mismatch is flagged (PLOT_GEOMETRY_MISMATCH), not fatal.
flags = []
for r in rows:
    a = by_event.get((r["lot"], round(float(r["lat"]), 12), round(float(r["lon"]), 12), r["datetime"].replace(" ", "T")))
    if not a or not a.get("land"):
        continue
    L = a["land"]
    emb = [[c["latitude"], c["longitude"]] for c in L["coordinates"]]
    flags.append({"lot": r["lot"], "event": int(r["event_no"]), "plot": L["id"],
                  "registrationDocVerified": regs[L["id"]]["registrationDocSha256Matches"],
                  "plotGeometryMismatch": emb != regs[L["id"]]["registeredGeometry"]})
out["G3_algorithm1_registration_check"] = {
    "anchoredEventsChecked": len(flags),
    "flagged": [(f["lot"], f["event"], f["plot"]) for f in flags if f["plotGeometryMismatch"]],
    "flaggedCount": sum(f["plotGeometryMismatch"] for f in flags),
    "registrationDocsUnverified": sum(not f["registrationDocVerified"] for f in flags),
}

# ------------------------------------------------------------------ H cost model
prod_gas = sorted({a["gasUsed"] for a in chain["anchors"] if a.get("urlDigest")})
main_anch = []
for r in main:
    a = by_event.get((r["lot"], round(float(r["lat"]), 12), round(float(r["lon"]), 12), r["datetime"].replace(" ", "T")))
    main_anch.append(a)
main_txs = {a["tx"]: a["gasUsed"] for a in main_anch if a}
lens_cost = ctx["lenses"]["cb-v1"]
publish = bench["lens"]["publishGas"]
out["H_cost"] = {
    "mainSetEventsVerifiedOnChain": sum(1 for a in main_anch if a),
    "mainSetAnchoringTransactions": len(main_txs),
    "productionAnchoringGasPerTx_distinct": prod_gas,
    "productionAnchoringGas_mainSet_total": sum(main_txs.values()),
    "coupled_addOneLens_register": lens_cost["registerGas"],
    "coupled_addOneLens_regradeOnChain": lens_cost["gradeGas"],
    "coupled_addOneLens_total": lens_cost["total"],
    "coupled_viewOnly_addOneLens": ctx["baseline"]["landRegistryDeployGas"] + lens_cost["registerGas"],
    "auditLens_addOneLens": publish,
    "ratio_total": round(lens_cost["total"] / publish, 1),
    "ratio_viewOnly": round((ctx["baseline"]["landRegistryDeployGas"] + lens_cost["registerGas"]) / publish, 1),
    "publishShareOfOneAnchoringTx": round(publish / min(prod_gas), 4),
    "contextBindPerEvent": ctx["context"]["bindGasPerEvent"],
    "contextBindBatch25": ctx["context"]["bindBatch_25"],
}

# ------------------------------------------------------------------ I anchoring lag
ICT = dt.timezone(dt.timedelta(hours=7))
lags = []
for r, a in zip(main, main_anch):
    if a:
        cap = dt.datetime.strptime(r["datetime"], "%Y-%m-%d %H:%M").replace(tzinfo=ICT)
        lags.append((dt.datetime.fromtimestamp(a["blockTime"], ICT) - cap).total_seconds() / 60)
out["I_anchoring_lag_min_mainSet"] = {"n": len(lags), "min": round(min(lags), 1), "median": round(float(np.median(lags)), 1), "max": round(max(lags), 1)}

json.dump(out, open(os.path.join(DATA, "phan_tich_v2.json"), "w"), indent=1, ensure_ascii=False, default=lambda o: bool(o) if isinstance(o, np.bool_) else float(o))

# ------------------------------------------------------------------ figures
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
INK, MUTED = "#1f2328", "#6e7781"

# Figure 3: threshold space
fig, ax = plt.subplots(figsize=(5.2, 3.6), dpi=300)
from matplotlib.colors import ListedColormap, BoundaryNorm
levels = sorted(set(np.round(vals * 25).astype(int)))
cmap = plt.get_cmap("Blues", max(levels) + 1)
im = ax.imshow(surface * 25, origin="lower", aspect="auto", cmap=cmap, vmin=-0.5, vmax=max(levels) + 0.5,
               extent=[-0.5, YMAX + 0.5, -0.5, GMAX + 0.5], interpolation="nearest")
cb = fig.colorbar(im, ax=ax, ticks=range(0, max(levels) + 1), fraction=0.046, pad=0.03)
cb.set_label("Events relabelled vs producer-v1 (of 25)", color=INK)
for L, (g, y) in LENSES.items():
    ax.plot(y, g, marker="o", ms=5, mfc="white", mec=INK, mew=1.2)
    ax.annotate(L, (y, g), xytext=(6, 4), textcoords="offset points", color=INK, fontsize=7.5)
ax.set_xlabel(r"Yellow threshold $\theta_Y$ (m)", color=INK)
ax.set_ylabel(r"Green threshold $\theta_G$ (m)", color=INK)
ax.set_xlim(0, YMAX); ax.set_ylim(0, GMAX)
ax.tick_params(colors=MUTED)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "fig3_threshold_space.png"))
plt.close(fig)

# Figure 4: stability of the ten outside events under GNSS error, per lens (dots only: events are discrete)
fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.6), dpi=300, sharey=True)
shades = {2.5: "#9ecae1", 5.0: "#4292c6", 10.0: "#08306b"}
offs = {2.5: -0.6, 5.0: 0.0, 10.0: 0.6}
for ax, L in zip(axes, LENSES):
    g, y = LENSES[L]
    for t in (g, y):
        if t <= 60:
            ax.axvline(t, color=MUTED, lw=0.8, ls=(0, (2, 2)))
    for s in SIGMAS:
        pts = [(x["d"] + offs[s], x["pSame"]) for x in stab_rows if x["sigma"] == s and x["lens"] == L]
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=11, color=shades[s], edgecolors="white", linewidths=0.4, label=f"σ = {s:g} m", zorder=3)
    ax.set_title(f"{L} ({g}/{y} m)", fontsize=8, color=INK)
    ax.set_xlim(5, 58)
    ax.set_ylim(0.45, 1.03)
    ax.tick_params(colors=MUTED)
axes[1].set_xlabel("Recorded distance outside the plot (m)", color=INK)
axes[0].set_ylabel("P(label unchanged)", color=INK)
axes[0].legend(frameon=False, fontsize=7, loc="lower left")
fig.tight_layout()
fig.savefig(os.path.join(FIG, "fig4_gnss_stability.png"))
plt.close(fig)

print(json.dumps({k: v for k, v in out.items() if k not in ("B_rederivation", "E_gnss", "G_daklak")}, indent=1, default=str))
print(json.dumps({k: v for k, v in out["B_rederivation"].items() if k != "events"}, indent=1, default=str))
print(json.dumps(out["E_gnss"]["results"], indent=1))
print(json.dumps({k: v for k, v in out["G_daklak"].items() if k not in ("rows",)}, indent=1))
for g in out["G_daklak"]["rows"]:
    print(g)
