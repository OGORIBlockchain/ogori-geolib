# Usage: python3 analysis/plot_audit.py data/chain_audit.json data/plot_registrations.json
# For every plot (land) record carried in the anchored event documents, fetch the plot's own
# registration transaction, retrieve the registration document it anchors, check its SHA-256,
# and store the registered geometry next to the geometry carried by the event documents.
import json, re, sys, hashlib, subprocess, urllib.request, time
RPC = "https://explorer.ogori.one/api/eth-rpc"
def rpc(method, params):
    req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"content-type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))["result"]
def get(url):
    return subprocess.run(["curl", "-sf", "-m", "60", url], capture_output=True, check=True).stdout
chain = json.load(open(sys.argv[1], encoding="utf-8"))
lands = {}
for a in chain["anchors"]:
    L = a.get("land")
    if L:
        g = [[c["latitude"], c["longitude"]] for c in L["coordinates"]]
        rec = lands.setdefault(L["id"], {"id": L["id"], "name": L.get("name"), "registrationTx": L.get("txHash"), "embeddedVersions": []})
        if g not in rec["embeddedVersions"]:
            rec["embeddedVersions"].append(g)
for rec in lands.values():
    t = rpc("eth_getTransactionByHash", [rec["registrationTx"]])
    txt = "".join(chr(b) if 32 <= b < 127 else "|" for b in bytes.fromhex(t["input"][2:]))
    url = re.search(r"https://datavendor\.ogori\.vn/metadata/[0-9]+/([0-9a-f]{64})\.json", txt)
    body = get(url.group(0))
    doc = json.loads(body)
    rec["registrationBlock"] = int(t["blockNumber"], 16)
    rec["registrationDocDigest"] = url.group(1)
    rec["registrationDocSha256Matches"] = hashlib.sha256(body).hexdigest() == url.group(1)
    rec["registeredGeometry"] = [[c["latitude"], c["longitude"]] for c in doc["coordinates"]]
    rec["embeddedEqualsRegistered"] = [v == rec["registeredGeometry"] for v in rec["embeddedVersions"]]
    time.sleep(0.5)
json.dump(sorted(lands.values(), key=lambda r: r["id"]), open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
for r in sorted(lands.values(), key=lambda r: r["id"]):
    print(r["id"], r["name"], "block", r["registrationBlock"], "sha ok", r["registrationDocSha256Matches"], "embedded==registered", r["embeddedEqualsRegistered"])
