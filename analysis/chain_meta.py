"""Read-only check of the accounts that sent the anchoring transactions and of the node version.

Reads data/chain_audit.json, calls eth_getTransactionByHash for every anchoring transaction on the
public RPC, decodes the extra-data of the latest block (RLP: version, client, Go, OS) and writes
data/chain_meta.json. Usage: python3 analysis/chain_meta.py
"""
import collections, json, subprocess, pathlib

RPC = "https://explorer.ogori.one/api/eth-rpc"
ROOT = pathlib.Path(__file__).resolve().parents[1]


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    out = subprocess.run(["curl", "-s", "-m", "30", "-H", "Content-Type: application/json",
                          "-d", body, RPC], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["result"]


def decode_extra(hexstr):
    b = bytes.fromhex(hexstr[2:])[:32]
    # vanity part: RLP list of [version bytes, client, go, os]
    i = 1
    items = []
    while i < len(b) and b[i] != 0:
        ln = b[i] - 0x80
        items.append(b[i + 1:i + 1 + ln])
        i += 1 + ln
    ver = ".".join(str(x) for x in items[0]) if items else ""
    return {"version": ver, "client": items[1].decode() if len(items) > 1 else "",
            "go": items[2].decode() if len(items) > 2 else ""}


def main():
    audit = json.loads((ROOT / "data" / "chain_audit.json").read_text())
    senders = collections.defaultdict(collections.Counter)
    for a in audit["anchors"]:
        tx = rpc("eth_getTransactionByHash", [a["tx"]])
        senders[a["lot"]][tx["from"]] += 1
    blk = rpc("eth_getBlockByNumber", ["latest", False])
    out = {
        "anchorSenders": {lot: dict(c) for lot, c in senders.items()},
        "latestBlock": int(blk["number"], 16),
        "baseFeePerGasPresent": "baseFeePerGas" in blk,
        "node": decode_extra(blk["extraData"]),
        "note": "One sending account per lot; the transaction signature authenticates that account, not the capturing device.",
    }
    (ROOT / "data" / "chain_meta.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
