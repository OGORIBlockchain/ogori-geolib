"""Supplementary robustness checks for CLFS-D-26-00210 (round V2).

Run:   python3 analysis/supplementary_checks.py [--offline]
Writes data/supplementary_checks.json. Reads only files in data/ and, unless --offline is
given, the public OGORI JSON-RPC endpoint and the three public lookup pages. With --offline,
sections L and M are copied unchanged from the previous data/supplementary_checks.json.

Sections
  J  every geotagged capture in the anchored evidence documents of plots 191 and 91, under the three lenses
  K  intra-record dispersion: spread of the images held by one anchored evidence document
  L  the transaction hashes shown on the lookup pages (events_raw.csv, tx_hash), checked over JSON-RPC
  M  the public lookup pages as served today (server-rendered HTML), with Dak Lak steps 1 and 2 in detail

The geometry functions below are copied verbatim from revision_analyses.py (same haversine-to-segment
formulation, R = 6,371,008 m, ray-casting containment). That module is not imported because importing it
re-runs the whole analysis and rewrites its outputs and the manuscript figures; instead the copies are
compared with the originals through the AST at run time (J.geometryCheck).
Labels use the distance rounded half up to the whole metre, which is what the lookup pages display and what
the lens analysis of the paper uses (dist_m_system); J.geometryCheck confirms that this rounding reproduces
dist_m_system for all 25 main-set events. Unrounded and truncated distances are reported as sensitivity.
"""
import ast, csv, hashlib, html, json, math, os, re, ssl, sys, time, urllib.request
import datetime as dt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
OUT = os.path.join(DATA, "supplementary_checks.json")
OFFLINE = "--offline" in sys.argv
R = 6371008.0
LENSES = {"producer-v1": (50, 100), "eudr-v1": (30, 80), "cb-v1": (20, 50)}
PAIRS = [("producer-v1", "cb-v1"), ("producer-v1", "eudr-v1"), ("eudr-v1", "cb-v1")]
LAB = "GYR"
LOT_CONTRACT = {"BaSao": "0xD3415B6246aa99cd6978C019583AbD5515d6D303",
                "NutriGreen": "0x8334050Cdaecdddc926A16169e5e81533798306f",
                "DakLak": "0x5027faAC1fe6C9a448bFC35fE3242E365488cF9d"}
LOT_ID = {"BaSao": "600122", "NutriGreen": "600070", "DakLak": "600067"}
RPC_URL = "https://explorer.ogori.one/api/eth-rpc"
PAGE = "https://scan.ogori.vn/raw-product/{}/{}"
ICT = dt.timezone(dt.timedelta(hours=7))
out = {"generatedBy": "analysis/supplementary_checks.py",
       "runAtUTC": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


# ------------------------------------------------------------------ geometry (verbatim from revision_analyses.py)
def rad(x):
    return x * math.pi / 180.0

def hav(alat, alon, blat, blon):
    dp, dl = rad(blat - alat) / 2, rad(blon - alon) / 2
    x = math.sin(dp) ** 2 + math.cos(rad(alat)) * math.cos(rad(blat)) * math.sin(dl) ** 2
    return 2 * R * math.asin(math.sqrt(x))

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

def wilson(k, n, z=1.959964):
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]

def ring(verts):
    v = [tuple(p) for p in verts]
    if v[0] == v[-1]:
        v = v[:-1]
    return [(lat, lon) for lon, lat in v]
# ------------------------------------------------------------------ end of verbatim copy

COPIED = ["rad", "hav", "contains", "dist_seg", "edge_dist", "locate", "label", "wilson", "ring"]

def same_functions():
    def defs(path):
        tree = ast.parse(open(path, encoding="utf-8").read())
        return {n.name: ast.dump(n) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    a, b = defs(os.path.join(HERE, "revision_analyses.py")), defs(os.path.abspath(__file__))
    return {f: a.get(f) == b.get(f) for f in COPIED}

def rnd(d):
    """Round half up to the whole metre (the lookup pages show integer metres)."""
    return math.floor(d + 0.5)

def emb_ring(land):
    v = [(c["latitude"], c["longitude"]) for c in land["coordinates"]]
    if v[0] == v[-1]:
        v = v[:-1]
    return v

def ptime(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None) if s else None

def q(vals, p):
    return round(float(np.percentile(vals, p)), 1)

def sha256_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# ------------------------------------------------------------------ data
rows = list(csv.DictReader(open(os.path.join(DATA, "events_raw.csv"), encoding="utf-8")))
polys = json.load(open(os.path.join(DATA, "polygons.json"), encoding="utf-8"))
chain = json.load(open(os.path.join(DATA, "chain_audit.json"), encoding="utf-8"))
prev = json.load(open(os.path.join(DATA, "phan_tich_v2.json"), encoding="utf-8"))
A = chain["anchors"]
main = [r for r in rows if r["lot"] in ("BaSao", "NutriGreen")]

def doc_id(a):
    return int(json.loads(a["payload"])["id"]) if a.get("payload") else None

out["inputs"] = {f: sha256_file(os.path.join(DATA, f)) for f in
                 ("chain_audit.json", "events_raw.csv", "polygons.json", "phan_tich_v2.json")}

# ledger state recorded in chain_audit.json
mb = max(A, key=lambda a: a["block"])
out["ledgerStateInChainAudit"] = {
    "anchorsInFile": len(A),
    "documentsWithMetadata": sum(1 for a in A if a.get("urlDigest")),
    "imagesInFile": sum(len(a.get("images") or []) for a in A),
    "distinctImageHashesInFile": len({im["hash"] for a in A for im in (a.get("images") or [])}),
    "highestBlock": mb["block"], "highestBlockLot": mb["lot"], "highestBlockTx": mb["tx"],
    "latestAnchorTimeUTC": dt.datetime.fromtimestamp(mb["blockTime"], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "latestAnchorTimeICT": dt.datetime.fromtimestamp(mb["blockTime"], ICT).strftime("%Y-%m-%d %H:%M:%S"),
    "highestBlockPerLot": {lot: max(a["block"] for a in A if a["lot"] == lot) for lot in LOT_CONTRACT},
    "note": "chain_audit.json was produced by kiem_chuoi.py with eth_getLogs fromBlock 0 to 'latest' on the day it ran; "
            "highestBlock is the last anchor of the three lot contracts in that file, not the chain head (see L.chainHead).",
}


# ------------------------------------------------------------------ J  all captures on plots 191 and 91
# geometry check: verbatim copy, and rounding of the Python distance reproduces the production distances
P_main = {k: ring(polys[k]["vertices"]) for k in ("BaSao", "NutriGreen")}
prevB = {(e["lot"], e["event"]): e for e in prev["B_rederivation"]["events"]}
chk = []
for r in main:
    ins, d, e = locate(float(r["lat"]), float(r["lon"]), P_main[r["lot"]])
    chk.append((round(d, 2) == prevB[(r["lot"], int(r["event_no"]))]["python"], rnd(d) == int(r["dist_m_system"])))
J = {"geometryCheck": {
    "functionsIdenticalToPhanTichV2": same_functions(),
    "mainSet_pythonDistanceEqualsPhanTichV2": sum(a for a, _ in chk),
    "mainSet_roundHalfUpEqualsSystemDistance": sum(b for _, b in chk),
    "n": len(chk)}}

docs = [a for a in A if a.get("land") and a["land"]["id"] in (191, 91) and a.get("images")]
key = {191: "BaSao", 91: "NutriGreen"}
geo = {}
for pid in (191, 91):
    g = {json.dumps(a["land"]["coordinates"]) for a in docs if a["land"]["id"] == pid}
    one = emb_ring(next(a["land"] for a in docs if a["land"]["id"] == pid))
    geo[pid] = {"documents": sum(a["land"]["id"] == pid for a in docs), "distinctGeometries": len(g),
                "vertices": len(one), "equalsPolygonsJson": one == ring(polys[key[pid]]["vertices"])}
J["embeddedPlots"] = geo

# main-set matching on the kiem_chuoi.py key (same lot, identical coordinates, same capture minute), keeping
# every hit; kiem_chuoi.py keeps only the first hit
hits, first = {}, {}
for r in main:
    lat, lon, minute, ev = float(r["lat"]), float(r["lon"]), r["datetime"].replace(" ", "T"), int(r["event_no"])
    for ai, a in enumerate(A):
        if a["lot"] != r["lot"]:
            continue
        for ii, im in enumerate(a.get("images") or []):
            if abs(im["lat"] - lat) < 1e-12 and abs(im["lon"] - lon) < 1e-12 and (im.get("time") or "")[:16] == minute:
                hits.setdefault((ai, ii), []).append(ev)
                first.setdefault((r["lot"], ev), (ai, ii))
ev_docs = {}
for (ai, ii), evs in hits.items():
    for ev in evs:
        ev_docs.setdefault((A[ai]["lot"], ev), set()).add(doc_id(A[ai]))

caps = []
for a in docs:
    ai = A.index(a)
    poly = emb_ring(a["land"])
    for ii, im in enumerate(a["images"]):
        ins, d, e = locate(im["lat"], im["lon"], poly)
        row = {"lot": a["lot"], "plot": a["land"]["id"], "doc": doc_id(a), "tx": a["tx"], "block": a["block"],
               "image": ii, "nImagesInDoc": len(a["images"]), "imageHash": im["hash"], "time": im["time"],
               "lat": im["lat"], "lon": im["lon"], "inside": ins, "d_m": round(d, 2), "d_rounded": rnd(d),
               "boundary_m": round(e, 2), "mainEvents": hits.get((ai, ii))}
        for L, (g, y) in LENSES.items():
            row[L] = label(rnd(d), g, y)
            row[L + "_unrounded"] = label(d, g, y)
            row[L + "_truncated"] = label(math.floor(d), g, y)
        caps.append(row)

# the same photograph (same image hash) can sit in two anchored documents
by_hash = {}
for c in caps:
    by_hash.setdefault(c["imageHash"], []).append(c["doc"])
shared = {}
for h, ds in by_hash.items():
    if len(ds) > 1:
        shared[tuple(ds)] = shared.get(tuple(ds), 0) + 1
J["repeatedImages"] = {
    "imageEntries": len(caps), "distinctImages": len(by_hash), "entriesRepeatingAnEarlierDocument": len(caps) - len(by_hash),
    "documentPairs": [{"documents": list(k), "sharedImages": v} for k, v in shared.items()],
    "note": "a later document re-includes the photographs of an earlier one and adds new ones; capture-level figures "
            "count each distinct image once (first occurrence), document-level figures use every document"}

def summarise(es):
    seen = {}
    for c in es:
        seen.setdefault(c["imageHash"], c)
    cs = list(seen.values())
    n = len(cs)
    dlist = sorted({c["doc"] for c in es})
    s = {"documents": len(dlist), "imageEntries": len(es), "distinctImages": n,
         "inside": sum(c["inside"] for c in cs), "outside": sum(not c["inside"] for c in cs)}
    outd = [c["d_rounded"] for c in cs if not c["inside"]]
    if outd:
        s["outsideDistance_m_min_median_max"] = [min(outd), float(np.median(outd)), max(outd)]
    s["labelCounts"] = {L: {k: sum(c[L] == k for c in cs) for k in LAB} for L in LENSES}
    s["changes"] = {}
    for a, b in PAIRS:
        ch = [c for c in cs if c[a] != c[b]]
        che = [c for c in es if c[a] != c[b]]
        dch = sorted({c["doc"] for c in che})
        s["changes"][f"{a}->{b}"] = {
            "images": len(ch), "share": round(len(ch) / n, 4), "wilson95": wilson(len(ch), n),
            "imageEntries": len(che), "entryShare": round(len(che) / len(es), 4), "entryWilson95": wilson(len(che), len(es)),
            "documentsWithAtLeastOneChange": len(dch), "documentShare": round(len(dch) / len(dlist), 4),
            "documentWilson95": wilson(len(dch), len(dlist)),
            "changedDistances_m": sorted(c["d_rounded"] for c in ch)}
    s["documentsWithMixedLabels"] = {L: sum(len({c[L] for c in es if c["doc"] == d}) > 1 for d in dlist) for L in LENSES}
    return s

J["all"] = summarise(caps)
J["byLot"] = {lot: summarise([c for c in caps if c["lot"] == lot]) for lot in ("BaSao", "NutriGreen")}

in_main = [c for c in caps if c["mainEvents"]]
main_docs = sorted({c["doc"] for c in in_main})
main_hashes = {c["imageHash"] for c in in_main}
beyond = [c for c in caps if not c["mainEvents"]]
beyond_hashes = {c["imageHash"] for c in beyond}
J["relationToMainSet"] = {
    "mainEventsMatched": len(ev_docs),
    "eventsMatchingMoreThanOneDocument": [{"lot": k[0], "event": k[1], "documents": sorted(v)} for k, v in sorted(ev_docs.items()) if len(v) > 1],
    "documentsUnderFirstHitRule_kiemChuoi": len({doc_id(A[ai]) for ai, _ in first.values()}),
    "documentsHoldingAMainEventImage": len(main_docs),
    "imageEntriesThatAreMainEvents": len(in_main),
    "distinctImagesThatAreMainEvents": len(main_hashes),
    "documentsWithoutAMainEvent": sorted({c["doc"] for c in caps} - set(main_docs)),
    "imageIndexOfMainEventInItsDocument": {str(k): sum(c["image"] == k for c in in_main) for k in sorted({c["image"] for c in in_main})},
    "mainEventLabelsReproduced": all(
        c[L] == label(int(next(r["dist_m_system"] for r in main if r["lot"] == c["lot"] and int(r["event_no"]) == ev)), *LENSES[L])
        for c in in_main for ev in c["mainEvents"] for L in LENSES),
    "mainEventImages": summarise(in_main),
    "imagesBeyondMainSet": summarise(beyond),
    "distinctImagesBeyondMainSet_inDocumentsHoldingAMainEvent": len({c["imageHash"] for c in beyond if c["doc"] in main_docs}),
    "distinctImagesBeyondMainSet_onlyInOtherDocuments": len({c["imageHash"] for c in beyond if c["doc"] not in main_docs}
                                                             - {c["imageHash"] for c in beyond if c["doc"] in main_docs}),
}
J["roundingSensitivity"] = {
    L: {"unroundedDiffers": sum(c[L] != c[L + "_unrounded"] for c in caps),
        "truncatedDiffers": sum(c[L] != c[L + "_truncated"] for c in caps),
        "cases": [{"doc": c["doc"], "image": c["image"], "d_m": c["d_m"], "rounded": c[L], "unrounded": c[L + "_unrounded"],
                   "truncated": c[L + "_truncated"]} for c in caps if len({c[L], c[L + "_unrounded"], c[L + "_truncated"]}) > 1]}
    for L in LENSES}
J["captures"] = [{k: v for k, v in c.items() if not k.endswith(("_unrounded", "_truncated"))} for c in caps]
out["J_all_captures"] = J

# ------------------------------------------------------------------ K  intra-record dispersion
recs = []
for a in A:
    ims = a.get("images") or []
    if len(ims) < 2:
        continue
    best = (-1, None)
    for i in range(len(ims)):
        for j in range(i + 1, len(ims)):
            dd = hav(ims[i]["lat"], ims[i]["lon"], ims[j]["lat"], ims[j]["lon"])
            if dd > best[0]:
                best = (dd, (i, j))
    ts = [ptime(im.get("time")) for im in ims]
    i, j = best[1]
    recs.append({"lot": a["lot"], "doc": doc_id(a), "tx": a["tx"], "plot": a["land"]["id"] if a.get("land") else None,
                 "nImages": len(ims), "maxPairwise_m": round(best[0], 1), "pair": [i, j],
                 "pairTimeGap_s": round(abs((ts[j] - ts[i]).total_seconds()), 1) if ts[i] and ts[j] else None,
                 "span_s": round((max(ts) - min(ts)).total_seconds(), 1) if all(ts) else None,
                 "holdsMainEvent": doc_id(a) in main_docs})

def disp(rs):
    m = [r["maxPairwise_m"] for r in rs]
    sp = [r["span_s"] for r in rs if r["span_s"] is not None]
    return {"documents": len(rs), "images": sum(r["nImages"] for r in rs),
            "maxPairwise_m": {"median": q(m, 50), "q1": q(m, 25), "q3": q(m, 75), "max": round(max(m), 1),
                              "over20m": sum(x > 20 for x in m), "over50m": sum(x > 50 for x in m)},
            "timeSpan_s": {"median": q(sp, 50), "q1": q(sp, 25), "q3": q(sp, 75), "max": round(max(sp), 1)},
            "over50m": [{k: r[k] for k in ("lot", "doc", "nImages", "maxPairwise_m", "pairTimeGap_s", "span_s", "holdsMainEvent")}
                        for r in sorted(rs, key=lambda r: -r["maxPairwise_m"]) if r["maxPairwise_m"] > 50]}

repeat_docs = {k["documents"][1] for k in J["repeatedImages"]["documentPairs"]}
K = {"method": "maximum pairwise haversine distance between the images of one anchored document; time span = latest minus "
               "earliest image time; quartiles by numpy.percentile (linear interpolation)",
     "allPlots": disp(recs),
     "plots191and91": disp([r for r in recs if r["plot"] in (191, 91)]),
     "excludingDocumentsThatRepeatAnEarlierDocument": disp([r for r in recs if r["doc"] not in repeat_docs]),
     "documentsHoldingAMainEvent": disp([r for r in recs if r["holdsMainEvent"]]),
     "byLot": {lot: disp([r for r in recs if r["lot"] == lot]) for lot in sorted({r["lot"] for r in recs})},
     "plotsOfDocumentsWithTwoOrMoreImages": sorted({str(r["plot"]) for r in recs}),
     "documentsThatRepeatAnEarlierDocument": sorted(repeat_docs)}
a565 = [a for a in A if doc_id(a) == 565]
if a565:
    a = a565[0]
    ims = a["images"]
    poly = emb_ring(a["land"])
    gap = (ptime(ims[1]["time"]) - ptime(ims[0]["time"])).total_seconds()
    pd_ = hav(ims[0]["lat"], ims[0]["lon"], ims[1]["lat"], ims[1]["lon"])
    K["doc565"] = {
        "lot": a["lot"], "tx": a["tx"], "block": a["block"], "plot": a["land"]["id"], "nImages": len(ims),
        "images": [{"time": im["time"], "lat": im["lat"], "lon": im["lon"], "inside": locate(im["lat"], im["lon"], poly)[0],
                    "d_m": round(locate(im["lat"], im["lon"], poly)[1], 1), "boundary_m": round(locate(im["lat"], im["lon"], poly)[2], 1),
                    "labels": {L: label(rnd(locate(im["lat"], im["lon"], poly)[1]), *LENSES[L]) for L in LENSES}} for im in ims],
        "pairDistance_m": round(pd_, 1), "timeGap_s": round(gap, 2), "impliedSpeed_m_per_s": round(pd_ / gap, 1),
        "impliedSpeed_km_per_h": round(pd_ / gap * 3.6, 1), "holdsMainEvent": 565 in main_docs}
K["documents"] = recs
out["K_intra_record_dispersion"] = K

# ------------------------------------------------------------------ network helpers
CTX = ssl.create_default_context(cafile="/root/.ccr/ca-bundle.crt") if os.path.exists("/root/.ccr/ca-bundle.crt") else ssl.create_default_context()
NCALL = [0]

def rpc(method, params):
    err = None
    for k in range(3):
        try:
            NCALL[0] += 1
            req = urllib.request.Request(RPC_URL, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                         headers={"content-type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=120, context=CTX))
            if "error" in r:
                return {"ok": False, "error": r["error"]}
            return {"ok": True, "result": r.get("result")}
        except Exception as e:
            err = repr(e)
            time.sleep(2 * (k + 1))
    return {"ok": False, "error": err}

def fetch(url):
    req = urllib.request.Request(url, headers={"user-agent": "Mozilla/5.0 (compatible; research-reproduction-check)"})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as f:
        return f.status, f.headers.get("content-type"), f.read()

def log_fields(lg):
    raw = bytes.fromhex(lg["data"][2:])
    txt = "".join(chr(b) if 32 <= b < 127 else "|" for b in raw)
    pid = re.findall(r'\{"id":"([0-9]+)","type":"[a-zA-Z_]+","rawProductId":"([0-9]+)"\}', txt)
    dg = re.findall(r"https://datavendor\.ogori\.vn/metadata/[0-9]+/([0-9a-f]{64})\.json", txt)
    tp = lg["topics"]
    return {"address": lg["address"], "topic0": tp[0] if tp else None, "topics": tp,
            "indexedProductId": int(tp[2], 16) if len(tp) > 2 and int(tp[2], 16) < 10 ** 9 else None,
            "docId": int(pid[0][0]) if pid else None, "rawProductId": pid[0][1] if pid else None,
            "documentDigest": dg[0] if dg else None}

def shown_m(text):
    if not text:
        return None
    if "Trong vùng đất" in text:
        return 0
    mm = re.search(r"(\d+)\s*m", text)
    return int(mm.group(1)) if mm else None

# ------------------------------------------------------------------ M  lookup pages as served now
def parse_page(body):
    s = body.decode("utf-8", "replace")
    buf = ""
    for c in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', s, flags=re.S):
        try:
            buf += json.loads('"' + c + '"')
        except Exception:
            buf += c
    tl = []
    i = buf.find('"timelines":')
    if i >= 0:
        tl, _ = json.JSONDecoder().raw_decode(buf[i + len('"timelines":'):])
    txmap = []
    m = re.search(r'"txMap":"\$Q([0-9a-f]+)"', buf)
    if m:
        m2 = re.search(r"(?:^|\n)" + m.group(1) + r":(\[)", buf)
        if m2:
            txmap, _ = json.JSONDecoder().raw_decode(buf[m2.start(1):])
    # visible text, one segment per "Bước N" marker (newest first on the page)
    marks = list(re.finditer(r"Bước<!-- --> <!-- -->(\d+)<!-- --> · <!-- -->([^<]+)</p>", s))
    vis = {}
    for k, mk in enumerate(marks):
        seg = s[mk.end(): marks[k + 1].start() if k + 1 < len(marks) else len(s)]
        seg = re.sub(r"<svg.*?</svg>", "", seg, flags=re.S)
        loc = re.search(r'title="Xem trên bản đồ · ([0-9.\-]+), ([0-9.\-]+)"[^>]*>([^<]+)</button>', seg)
        plot = re.search(r"<span[^>]*>([^<]+)<!-- --> · <!-- -->([^<]+)</span>", seg)
        link = re.search(r'href="([^"]+)"[^>]*>Bản ghi blockchain', seg)
        vis[int(mk.group(1))] = {"shownTime": html.unescape(mk.group(2)),
                                 "shownLatLon": [float(loc.group(1)), float(loc.group(2))] if loc else None,
                                 "shownLocationText": html.unescape(loc.group(3)) if loc else None,
                                 "shownPlot": [html.unescape(plot.group(1)), html.unescape(plot.group(2))] if plot else None,
                                 "blockchainLink": link.group(1) if link else None}
    steps = []
    for n, t in enumerate(tl, start=1):
        ims = t.get("images") or []
        L = t.get("land") if isinstance(t.get("land"), dict) else None
        v = vis.get(n, {})
        steps.append({"step": n, "doc": t.get("id"), "content": t.get("content"),
                      "imageTimes": [im.get("time") for im in ims],
                      "images": [(im.get("gps_latitude"), im.get("gps_longitude")) for im in ims],
                      "lat": ims[0].get("gps_latitude") if ims else None, "lon": ims[0].get("gps_longitude") if ims else None,
                      "landId": L.get("id") if L else None, "landName": L.get("name") if L else None,
                      "landCoordinates": [(c["latitude"], c["longitude"]) for c in L.get("coordinates", [])] if L else None,
                      "txHash": t.get("txHash") if t.get("txHash") not in (None, "$undefined") else None,
                      "visibleMatchesStep": bool(v.get("shownLatLon") and ims and
                                                 abs(v["shownLatLon"][0] - ims[0]["gps_latitude"]) < 1e-6 and
                                                 abs(v["shownLatLon"][1] - ims[0]["gps_longitude"]) < 1e-6),
                      **v})
    return steps, txmap

anchor_tx = {a["tx"].lower(): a for a in A}
anchor_doc = {doc_id(a): a for a in A if doc_id(a) is not None}
plot_reg_tx = {a["land"]["txHash"].lower(): a["land"]["id"] for a in A if a.get("land") and a["land"].get("txHash")}

if OFFLINE:
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    out["L_displayed_tx_hashes"] = old.get("L_displayed_tx_hashes")
    out["M_lookup_pages"] = old.get("M_lookup_pages")
else:
    M = {"fetchedAtUTC": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "pages": {}}
    pages = {}
    for lot in ("DakLak", "BaSao", "NutriGreen"):
        url = PAGE.format(LOT_ID[lot], LOT_CONTRACT[lot])
        try:
            st, ct, body = fetch(url)
            steps, txmap = parse_page(body)
            pages[lot] = steps
            csv_lot = [r for r in rows if r["lot"] == lot]
            pg = {"url": url, "httpStatus": st, "contentType": ct, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                  "serverRendered": bool(steps), "steps": len(steps), "eventsInCsv": len(csv_lot),
                  "stepsWithVisibleTextMatched": sum(s["visibleMatchesStep"] for s in steps),
                  "stepsWithTxHashInData": [(s["step"], s["doc"], s["txHash"]) for s in steps if s["txHash"]],
                  "blockchainLinks": {"toExecutorAddress": sum(str(s.get("blockchainLink")).startswith("/address/") for s in steps),
                                      "toTransaction": [(s["step"], s["doc"], s["blockchainLink"][4:]) for s in steps
                                                        if str(s.get("blockchainLink")).startswith("/tx/")]},
                  "txMap": txmap,
                  "txMapEntriesForThisLot": [e for e in txmap if any(s["doc"] == e[0] for s in steps)]}
            # does the page still show the CSV values? (step n <-> event n, checked on coordinates)
            agree = []
            for r in csv_lot:
                n = int(r["event_no"])
                s = steps[n - 1] if n <= len(steps) else None
                same_pt = bool(s and s["lat"] is not None and abs(s["lat"] - float(r["lat"])) < 1e-9 and abs(s["lon"] - float(r["lon"])) < 1e-9)
                agree.append({"event": n, "doc": (s or {}).get("doc"), "sameCoordinates": same_pt, "csvDistance": int(r["dist_m_system"]),
                              "shownDistance": shown_m((s or {}).get("shownLocationText")),
                              "csvTx": r["tx_hash"] if r["tx_hash"].startswith("0x") else None, "pageTx": (s or {}).get("txHash")})
            pg["csvComparison"] = {"eventsWithSameCoordinates": sum(x["sameCoordinates"] for x in agree),
                                   "eventsWithSameDistance": sum(x["shownDistance"] == x["csvDistance"] for x in agree),
                                   "csvEventsWithTx": sum(bool(x["csvTx"]) for x in agree),
                                   "csvTxStillInPageStepData": sum(bool(x["csvTx"]) and x["csvTx"] == x["pageTx"] for x in agree),
                                   "csvTxStillLinkedOnPage": sum(bool(x["csvTx"]) and any(t[2].lower() == x["csvTx"].lower() for t in pg["blockchainLinks"]["toTransaction"]) for x in agree),
                                   "rows": agree}
            # production distance shown for each step vs our recomputation for its first image, against the plot in the step data
            xs = []
            for s in steps:
                if s["lat"] is None or not s["landCoordinates"]:
                    continue
                poly = s["landCoordinates"][:-1] if s["landCoordinates"][0] == s["landCoordinates"][-1] else s["landCoordinates"]
                ours = [rnd(locate(la, lo, poly)[1]) for la, lo in s["images"]]
                xs.append({"step": s["step"], "doc": s["doc"], "landId": s["landId"], "shown": shown_m(s.get("shownLocationText")),
                           "firstImage": ours[0], "allImages": ours})
            pg["shownVsRecomputedFirstImage"] = {
                "steps": len(xs), "equal": sum(x["shown"] == x["firstImage"] for x in xs),
                "withinOneMetre": sum(x["shown"] is not None and abs(x["shown"] - x["firstImage"]) <= 1 for x in xs),
                "sameInsideOutside": sum(x["shown"] is not None and (x["shown"] == 0) == (x["firstImage"] == 0) for x in xs),
                "shownEqualsNoImageButFirst": sum(x["shown"] != x["firstImage"] and x["shown"] in x["allImages"] for x in xs),
                "differences": [x for x in xs if x["shown"] != x["firstImage"]]}
            pg["stepsBeyondCsv"] = [{k: s.get(k) for k in ("step", "doc", "imageTimes", "landId", "shownLocationText", "shownPlot", "blockchainLink")}
                                    for s in steps[len(csv_lot):]]
            M["pages"][lot] = pg
        except Exception as e:
            M["pages"][lot] = {"url": url, "error": repr(e)}
    # Dak Lak steps 1 and 2 in detail: what plot and distance the page shows, and our recomputation
    dl = pages.get("DakLak") or []
    P83 = next((emb_ring(a["land"]) for a in A if a.get("land") and a["land"]["id"] == 83), None)
    P106 = next((emb_ring(a["land"]) for a in A if a.get("land") and a["land"]["id"] == 106), None)
    det = []
    for s in dl[:2]:
        lat, lon = s["lat"], s["lon"]
        det.append({k: s.get(k) for k in ("step", "doc", "content", "imageTimes", "lat", "lon", "landId", "landName", "shownTime",
                                         "shownLocationText", "shownPlot", "blockchainLink", "txHash", "visibleMatchesStep")} | {
            "pageLandEqualsChainAuditPlot83": s["landCoordinates"] == [tuple(p) for p in P83] if P83 else None,
            "recomputed_toPlot83_m": rnd(locate(lat, lon, P83)[1]) if P83 else None,
            "recomputed_toPlot106_embedded_m": rnd(locate(lat, lon, P106)[1]) if P106 else None,
            "anchoredDocumentInChainAudit": s["doc"] in anchor_doc})
    M["daklakSteps1and2"] = det
    M["note"] = ("Pages are Next.js server-rendered HTML; the step data (React Server Components payload) and the visible text "
                 "are both in the HTML, so no browser rendering was needed. The plot name/area is printed on the newest step of "
                 "each run of consecutive steps with the same plot. The rendered page (Playwright, Chromium) was saved for the record.")
    shot = os.path.join(HERE, "..", "figures", "lookup_daklak_2026-12-16.png")
    if os.path.exists(shot):
        M["screenshot"] = {"path": "figures/lookup_daklak_2026-12-16.png", "sha256": sha256_file(shot)}
    out["M_lookup_pages"] = M

    # ---------------------------------------------------------------- L  displayed transaction hashes
    L = {"rpc": RPC_URL}
    cid, head = rpc("eth_chainId", []), rpc("eth_blockNumber", [])
    L["chainHead"] = {"chainId": int(cid["result"], 16) if cid["ok"] else cid, "blockNumber": int(head["result"], 16) if head["ok"] else head}
    if head["ok"]:
        hb = rpc("eth_getBlockByNumber", [head["result"], False])
        if hb["ok"]:
            L["chainHead"]["timeUTC"] = dt.datetime.fromtimestamp(int(hb["result"]["timestamp"], 16), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    newlogs = {}
    for lot, addr in LOT_CONTRACT.items():
        fb = out["ledgerStateInChainAudit"]["highestBlockPerLot"][lot] + 1
        r = rpc("eth_getLogs", [{"address": addr, "fromBlock": hex(fb), "toBlock": "latest"}])
        newlogs[lot] = {"fromBlock": fb, "logs": len(r["result"]) if r["ok"] else None, "error": None if r["ok"] else r["error"],
                        "items": [{"block": int(x["blockNumber"], 16), "tx": x["transactionHash"]} | {
                            k: v for k, v in log_fields(x).items() if k in ("topic0", "docId", "documentDigest")} for x in r["result"]] if r["ok"] else None}
    L["lotContractLogsAfterChainAudit"] = newlogs

    sample = []
    for r in rows:
        if r["tx_hash"].startswith("0x"):
            sample.append(("events_raw.csv", r["lot"], int(r["event_no"]), None, r["tx_hash"]))
    for lot, pg in M["pages"].items():
        for st_, dc, txh in pg.get("stepsWithTxHashInData", []):
            sample.append(("lookup page step data", lot, st_, dc, txh))
        for st_, dc, txh in pg.get("blockchainLinks", {}).get("toTransaction", []):
            if not any(x[4].lower() == txh.lower() for x in sample):
                sample.append(("lookup page link", lot, st_, dc, txh))
    blk_cache, code_cache = {}, {}
    ca_event_tx = {(e["lot"], e["event"]): e["anchoredTx"] for e in chain["events"] if e.get("anchoredTx")}
    res = []
    for src, lot, ev, dc, h in sample:
        t, rc = rpc("eth_getTransactionByHash", [h]), rpc("eth_getTransactionReceipt", [h])
        row = {"source": src, "lot": lot, "eventOrStep": ev, "pageDoc": dc, "hash": h}
        if not (t["ok"] and rc["ok"]):
            row |= {"exists": None, "error": [t.get("error"), rc.get("error")]}
            res.append(row)
            continue
        if t["result"] is None:
            row |= {"exists": False}
            res.append(row)
            continue
        tx, re_ = t["result"], rc["result"]
        bn = int(tx["blockNumber"], 16)
        if bn not in blk_cache:
            b = rpc("eth_getBlockByNumber", [tx["blockNumber"], False])
            blk_cache[bn] = int(b["result"]["timestamp"], 16) if b["ok"] and b["result"] else None
        to = (tx.get("to") or "").lower()
        if to and to not in code_cache:
            c = rpc("eth_getCode", [to, "latest"])
            code_cache[to] = (len(c["result"]) - 2) // 2 if c["ok"] and c["result"] else None
        logs = [log_fields(x) for x in (re_ or {}).get("logs", [])]
        ldoc = logs[0]["docId"] if logs else None
        # the lot-contract anchoring transaction of the document named in this transaction's log
        a_named = anchor_doc.get(ldoc) if ldoc is not None else None
        # for CSV events: the documents hit by the coordinate + minute key, and the one kiem_chuoi.py kept (first hit)
        key_docs, fh = None, None
        if src == "events_raw.csv":
            r = next(r for r in rows if r["lot"] == lot and int(r["event_no"]) == ev)
            key_docs = sorted({doc_id(a) for a in A if a["lot"] == lot for im in (a.get("images") or [])
                               if abs(im["lat"] - float(r["lat"])) < 1e-12 and abs(im["lon"] - float(r["lon"])) < 1e-12
                               and (im.get("time") or "")[:16] == r["datetime"].replace(" ", "T")})
            fh = ca_event_tx.get((lot, ev))
        row |= {"exists": True, "block": bn, "blockTimeUTC": dt.datetime.fromtimestamp(blk_cache[bn], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if blk_cache[bn] else None,
                "from": tx["from"], "to": tx.get("to"), "toCodeBytes": code_cache.get(to), "toIsLotContract": to == LOT_CONTRACT[lot].lower(),
                "inputSelector": tx["input"][:10], "inputBytes": (len(tx["input"]) - 2) // 2, "nonce": int(tx["nonce"], 16),
                "status": (re_ or {}).get("status"), "gasUsed": int(re_["gasUsed"], 16) if re_ else None, "logs": logs,
                "isAnchoringTxOfADocumentInChainAudit": h.lower() in anchor_tx,
                "isPlotRegistrationTxInChainAudit": plot_reg_tx.get(h.lower()),
                "docNamedInLog": ldoc,
                "docsMatchedByCoordinatesAndMinute": key_docs,
                "docUnderFirstHitRule": doc_id(anchor_tx[fh.lower()]) if fh else None}
        if a_named:
            ta = rpc("eth_getTransactionByHash", [a_named["tx"]])
            if ta["ok"] and ta["result"]:
                x = ta["result"]
                row["lotAnchoringTxOfNamedDoc"] = {"tx": a_named["tx"], "block": int(x["blockNumber"], 16), "from": x["from"], "to": x.get("to"),
                                                   "inputSelector": x["input"][:10], "documentDigest": a_named.get("urlDigest")}
                row["blockDelta_displayedMinusLotAnchor"] = bn - int(x["blockNumber"], 16)
                row["sameSenderAsLotAnchor"] = tx["from"].lower() == x["from"].lower()
                row["sameDigestAsLotAnchor"] = logs[0]["documentDigest"] == a_named.get("urlDigest")
            else:
                row["lotAnchoringTxOfNamedDoc"] = {"tx": a_named["tx"], "error": ta.get("error") or "not found"}
        res.append(row)
    ok = [x for x in res if x.get("exists")]
    anch = [x for x in ok if x.get("lotAnchoringTxOfNamedDoc", {}).get("block")]
    L["queried"] = len(res)
    L["summary"] = {
        "exist": len(ok), "notFound": sum(x.get("exists") is False for x in res), "callFailed": sum(x.get("exists") is None for x in res),
        "statusSuccess": sum(x["status"] == "0x1" for x in ok),
        "byToAddress": {a: sum(x["to"] == a for x in ok) for a in sorted({x["to"] for x in ok})},
        "toIsLotContract": sum(x["toIsLotContract"] for x in ok),
        "byInputSelector": {s: sum(x["inputSelector"] == s for x in ok) for s in sorted({x["inputSelector"] for x in ok})},
        "byLogTopic0": {t: sum(any(lg["topic0"] == t for lg in x["logs"]) for x in ok) for t in sorted({lg["topic0"] for x in ok for lg in x["logs"]})},
        "isAnchoringTxOfADocumentInChainAudit": sum(x["isAnchoringTxOfADocumentInChainAudit"] for x in ok),
        "isPlotRegistrationTx": sum(bool(x["isPlotRegistrationTxInChainAudit"]) for x in ok),
        "namingADocumentAnchoredInALotContract": len(anch),
        "sameDigestAsLotAnchor": sum(bool(x.get("sameDigestAsLotAnchor")) for x in anch),
        "sameSenderAsLotAnchor": sum(bool(x.get("sameSenderAsLotAnchor")) for x in anch),
        "blockDelta_displayedMinusLotAnchor": {str(d): sum(x["blockDelta_displayedMinusLotAnchor"] == d for x in anch)
                                               for d in sorted({x["blockDelta_displayedMinusLotAnchor"] for x in anch})},
        "lotAnchorSelectors": sorted({x["lotAnchoringTxOfNamedDoc"]["inputSelector"] for x in anch}),
        "csvEventsWhoseLoggedDocIsTheFirstHitDoc": sum(x["docNamedInLog"] == x["docUnderFirstHitRule"] for x in ok if x["source"] == "events_raw.csv"),
        "csvEventsWhoseLoggedDocIsAmongKeyHits": sum(x["docNamedInLog"] in (x["docsMatchedByCoordinatesAndMinute"] or []) for x in ok if x["source"] == "events_raw.csv"),
        "csvEventsWhoseLoggedDocDiffersFromFirstHitDoc": [(x["lot"], x["eventOrStep"], x["docNamedInLog"], x["docUnderFirstHitRule"], x["docsMatchedByCoordinatesAndMinute"])
                                                         for x in ok if x["source"] == "events_raw.csv" and x["docNamedInLog"] != x["docUnderFirstHitRule"]],
        "rpcCallsSoFar": NCALL[0]}
    L["transactions"] = res

    # all records of the shared contract that the displayed hashes point to, split by product id (topic 2)
    shared_to = sorted({x["to"].lower() for x in ok if not x["toIsLotContract"]})
    plat = {}
    for addr in shared_to:
        r = rpc("eth_getLogs", [{"address": addr, "fromBlock": "0x0", "toBlock": "latest"}])
        if not r["ok"]:
            plat[addr] = {"error": r["error"]}
            continue
        allp = [log_fields(x) | {"block": int(x["blockNumber"], 16), "tx": x["transactionHash"]} for x in r["result"]]
        per = {}
        for lot in LOT_CONTRACT:
            mine = [x for x in allp if x["indexedProductId"] == int(LOT_ID[lot])]
            lot_dg = {a["urlDigest"] for a in A if a["lot"] == lot and a.get("urlDigest")}
            pl_dg = {x["documentDigest"] for x in mine if x["documentDigest"]}
            per[lot] = {"records": len(mine), "byTopic0": {t: sum(x["topic0"] == t for x in mine) for t in sorted({x["topic0"] for x in mine})},
                        "recordsNamingADocumentDigest": len(pl_dg),
                        "lotContractDocumentsWithMetadata": len(lot_dg),
                        "lotContractDocumentsWithASharedContractRecordOfSameDigest": len(lot_dg & pl_dg),
                        "sharedContractDigestsWithoutLotContractAnchor": [{"digest": g, "topic0": [x["topic0"] for x in mine if x["documentDigest"] == g]}
                                                                          for g in sorted(pl_dg - lot_dg)],
                        "productCreationRecords": [{"block": x["block"], "tx": x["tx"], "topics": x["topics"]} for x in mine
                                                   if x["topic0"].startswith("0xda24a489")]}
        plat[addr] = {"logs": len(allp), "byTopic0": {t: sum(x["topic0"] == t for x in allp) for t in sorted({x["topic0"] for x in allp})},
                      "codeBytes": code_cache.get(addr), "perLot": per}
    L["sharedContractRecords"] = plat

    # main-set mapping when each event is assigned to the document named by its displayed hash
    named = {(x["lot"], x["eventOrStep"]): x["docNamedInLog"] for x in ok if x["source"] == "events_raw.csv"}
    mp = []
    for r in main:
        k = (r["lot"], int(r["event_no"]))
        d_first = doc_id(A[first[k][0]]) if k in first else None
        d = named.get(k) or d_first
        a = anchor_doc.get(d)
        cap = dt.datetime.strptime(r["datetime"], "%Y-%m-%d %H:%M").replace(tzinfo=ICT)
        mp.append({"lot": k[0], "event": k[1], "docFirstHit": d_first, "docNamedByDisplayedHash": named.get(k), "doc": d,
                   "lotAnchorTx": a["tx"] if a else None, "gasUsed": a["gasUsed"] if a else None,
                   "lag_min": round((dt.datetime.fromtimestamp(a["blockTime"], ICT) - cap).total_seconds() / 60, 1) if a else None})
    lags = [m["lag_min"] for m in mp if m["lag_min"] is not None]
    txs = {m["lotAnchorTx"]: m["gasUsed"] for m in mp if m["lotAnchorTx"]}
    L["mainSetMappingByDisplayedHash"] = {
        "documents": len({m["doc"] for m in mp}), "lotAnchoringTransactions": len(txs), "lotAnchoringGasTotal": sum(txs.values()),
        "anchoringLag_min": {"n": len(lags), "min": min(lags), "median": round(float(np.median(lags)), 1), "max": max(lags)},
        "phanTichV2_for_comparison": {"mainSetAnchoringTransactions": prev["H_cost"]["mainSetAnchoringTransactions"],
                                      "productionAnchoringGas_mainSet_total": prev["H_cost"]["productionAnchoringGas_mainSet_total"],
                                      "anchoringLag_min": prev["I_anchoring_lag_min_mainSet"]},
        "eventsReassigned": [m for m in mp if m["docFirstHit"] != m["doc"]],
        "rows": mp}
    L["summary"]["rpcCalls"] = NCALL[0]
    out["L_displayed_tx_hashes"] = L

json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False,
          default=lambda o: bool(o) if isinstance(o, np.bool_) else (int(o) if isinstance(o, np.integer) else float(o)))

# ------------------------------------------------------------------ console summary
def drop(d, keys=("captures", "documents", "rows", "transactions", "txMap", "items", "changedDistances_m", "over50m")):
    if isinstance(d, dict):
        return {k: drop(v, keys) for k, v in d.items() if k not in keys}
    return d
print(json.dumps(drop(out), indent=1, ensure_ascii=False, default=str)[:60000])
