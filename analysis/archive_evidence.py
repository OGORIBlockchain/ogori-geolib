# Archive the off-chain evidence documents anchored by the three lot contracts.
#
# For every log of the three lot contracts on the public OGORI chain, the anchored URL of each
# evidence document is read from the log data, the document is downloaded byte for byte, and its
# SHA-256 is checked against the digest in the URL (which is also the anchored digest).
# Verified documents are written to data/evidence/<lot>/<sha256>.json with an index
# data/evidence/index.json. Documents are stored exactly as served, so a third party can
# recompute the digests offline:  sha256sum data/evidence/*/*.json
#
# Run (needs network access to the public RPC and the document host):
#   python3 analysis/archive_evidence.py
import hashlib, json, os, re, subprocess, time, urllib.request

RPC = "https://explorer.ogori.one/api/eth-rpc"
LOTS = {"BaSao": "0xD3415B6246aa99cd6978C019583AbD5515d6D303",
        "NutriGreen": "0x8334050Cdaecdddc926A16169e5e81533798306f",
        "DakLak": "0x5027faAC1fe6C9a448bFC35fE3242E365488cF9d"}
URL_RE = re.compile(r"(https://datavendor\.ogori\.vn/metadata/[0-9]+/([0-9a-f]{64})\.json)")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "evidence")


def rpc(method, params):
    err = None
    for k in range(4):
        try:
            req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                                                               "params": params}).encode(),
                                         headers={"content-type": "application/json"})
            return json.load(urllib.request.urlopen(req, timeout=60))["result"]
        except Exception as e:  # retry transient network errors
            err = e
            time.sleep(2 * (k + 1))
    raise err


def get(url):
    err = None
    for k in range(4):
        try:
            return subprocess.run(["curl", "-sf", "-m", "60", url], capture_output=True, check=True).stdout
        except Exception as e:
            err = e
            time.sleep(2 * (k + 1))
    raise err


index = []
for lot, addr in LOTS.items():
    os.makedirs(os.path.join(OUT, lot), exist_ok=True)
    for log in rpc("eth_getLogs", [{"address": addr, "fromBlock": "0x0", "toBlock": "latest"}]):
        txt = "".join(chr(b) if 32 <= b < 127 else "|" for b in bytes.fromhex(log["data"][2:]))
        for url, digest in URL_RE.findall(txt):
            body = get(url)
            sha = hashlib.sha256(body).hexdigest()
            ok = sha == digest
            if ok:
                with open(os.path.join(OUT, lot, f"{digest}.json"), "wb") as f:
                    f.write(body)
            index.append({"lot": lot, "lotContract": addr, "tx": log["transactionHash"],
                          "block": int(log["blockNumber"], 16), "url": url, "sha256": sha,
                          "matchesAnchoredDigest": ok, "bytes": len(body),
                          "file": f"{lot}/{digest}.json" if ok else None})
with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
    json.dump(index, f, indent=1)
print("documents", len(index), "verified", sum(d["matchesAnchoredDigest"] for d in index))
