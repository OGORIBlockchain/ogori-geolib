# Usage: python3 analysis/chain_audit.py data/events_raw.csv data/chain_audit.json
# Audit of the three lot contracts on the public OGORI chain: which field events are anchored,
# whether the anchored SHA-256 matches the off-chain metadata document, and production gas.
import json, re, sys, hashlib, csv, urllib.request, time
RPC = "https://explorer.ogori.one/api/eth-rpc"
def rpc(method, params):
    for k in range(4):
        try:
            req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(), headers={"content-type":"application/json"})
            return json.load(urllib.request.urlopen(req, timeout=60))["result"]
        except Exception as e:
            time.sleep(2*(k+1)); err = e
    raise err
import subprocess
def get(url):
    for k in range(4):
        try:
            return subprocess.run(["curl","-sf","-m","60",url],capture_output=True,check=True).stdout
        except Exception as e:
            time.sleep(2*(k+1)); err = e
    raise err
lots = {"BaSao":"0xD3415B6246aa99cd6978C019583AbD5515d6D303","NutriGreen":"0x8334050Cdaecdddc926A16169e5e81533798306f","DakLak":"0x5027faAC1fe6C9a448bFC35fE3242E365488cF9d"}
csvp, outp = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(csvp, encoding="utf-8")))
out = {"anchors": [], "events": []}
blk_ts = {}
for lot, addr in lots.items():
    logs = rpc("eth_getLogs", [{"address": addr, "fromBlock": "0x0", "toBlock": "latest"}])
    for l in logs:
        raw = bytes.fromhex(l["data"][2:])
        txt = "".join(chr(b) if 32 <= b < 127 else "|" for b in raw)
        urls = re.findall(r"https://datavendor\.ogori\.vn/metadata/[0-9]+/([0-9a-f]{64})\.json", txt)
        hashes = re.findall(r"\|@?([0-9a-f]{64})\|", txt)
        info = re.findall(r'\{"id":"[0-9]+","type":"[a-zA-Z_]+","rawProductId":"[0-9]+"\}', txt)
        bn = int(l["blockNumber"], 16)
        if bn not in blk_ts:
            blk_ts[bn] = int(rpc("eth_getBlockByNumber", [l["blockNumber"], False])["timestamp"], 16)
        rc = rpc("eth_getTransactionReceipt", [l["transactionHash"]])
        for i, u in enumerate(urls):
            out["anchors"].append({"lot": lot, "tx": l["transactionHash"], "block": bn, "blockTime": blk_ts[bn],
                                   "gasUsed": int(rc["gasUsed"], 16), "urlDigest": u,
                                   "anchoredHash": hashes[i] if i < len(hashes) else None,
                                   "payload": info[i] if i < len(info) else None, "topic0": l["topics"][0]})
        if not urls:
            out["anchors"].append({"lot": lot, "tx": l["transactionHash"], "block": bn, "blockTime": blk_ts[bn],
                                   "gasUsed": int(rc["gasUsed"], 16), "urlDigest": None, "payload": info[0] if info else None,
                                   "topic0": l["topics"][0], "ascii": re.sub(r"\|+", "|", txt)[:200]})
# fetch each anchored metadata document and check its SHA-256 against the anchored digest
for lot, addr in lots.items():
    logs = rpc("eth_getLogs", [{"address": addr, "fromBlock": "0x0", "toBlock": "latest"}])
    for l in logs:
        txt = "".join(chr(b) if 32 <= b < 127 else "|" for b in bytes.fromhex(l["data"][2:]))
        for m in re.finditer(r"(https://datavendor\.ogori\.vn/metadata/[0-9]+/([0-9a-f]{64})\.json)", txt):
            url, dg = m.group(1), m.group(2)
            body = get(url)
            sha = hashlib.sha256(body).hexdigest()
            try:
                doc = json.loads(body)
            except Exception:
                doc = {}
            data = doc.get("data", {}) if isinstance(doc, dict) else {}
            imgs = data.get("images", []) if isinstance(data, dict) else []
            for a in out["anchors"]:
                if a.get("urlDigest") == dg and a["tx"] == l["transactionHash"]:
                    a["sha256OfDocument"] = sha
                    a["hashMatches"] = (sha == a.get("anchoredHash")) and (sha == dg)
                    a["type"] = doc.get("type")
                    a["dataKeys"] = sorted(data.keys()) if isinstance(data, dict) else None
                    a["images"] = [{"lat": im["coordinates"]["latitude"], "lon": im["coordinates"]["longitude"], "time": im.get("time"), "hash": im.get("hash")} for im in imgs if im.get("coordinates")]
                    a["hasLand"] = isinstance(data, dict) and ("land" in data)
                    if a["hasLand"]:
                        a["land"] = data["land"]
# map CSV events to anchors by coordinates
# one-to-one: a re-anchored document can repeat an earlier document's first capture, so an
# anchor already assigned to an earlier event of the lot is skipped (events and anchors are
# both in chronological order)
used = set()
for r in rows:
    lat, lon = float(r["lat"]), float(r["lon"])
    hit = None
    for a in out["anchors"]:
        if a["lot"] != r["lot"] or a["tx"] in used:
            continue
        for im in a.get("images", []):
            # coordinates AND capture minute: some captures taken hours apart share coordinates
            if (abs(im["lat"] - lat) < 1e-12 and abs(im["lon"] - lon) < 1e-12
                    and (im.get("time") or "")[:16] == r["datetime"].replace(" ", "T")):
                hit = a; break
        if hit: break
    if hit:
        used.add(hit["tx"])
    out["events"].append({"lot": r["lot"], "event": int(r["event_no"]), "csv_tx": r["tx_hash"][:12],
                          "anchoredTx": hit["tx"] if hit else None, "block": hit["block"] if hit else None,
                          "blockTime": hit["blockTime"] if hit else None, "captured": r["datetime"],
                          "hashMatches": hit.get("hashMatches") if hit else None, "gasUsed": hit["gasUsed"] if hit else None,
                          "hasLand": hit.get("hasLand") if hit else None})
json.dump(out, open(outp, "w"), indent=1, ensure_ascii=False)
print("anchors", len(out["anchors"]), "with metadata", sum(1 for a in out["anchors"] if a.get("urlDigest")))
print("hash matches", sum(1 for a in out["anchors"] if a.get("hashMatches")))
print("events mapped", sum(1 for e in out["events"] if e["anchoredTx"]), "/", len(out["events"]))
for e in out["events"]:
    print(e["lot"], e["event"], e["csv_tx"], "->", (e["anchoredTx"] or "NONE")[:12], e["captured"], e["blockTime"], e["hashMatches"], e["gasUsed"], e["hasLand"])
