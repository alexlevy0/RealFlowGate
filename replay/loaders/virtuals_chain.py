"""Récupère sur Base (via HyperSync) les transferts nécessaires à R-FUND-k et R-LOOP
pour le replay Virtuals :
  - USDC reçus par les acheteurs ;
  - USDC envoyés par les portefeuilles contrôlés par les agents (agent, propriétaire,
    portefeuilles associés) ;
  - ETH envoyés directement (transactions de premier niveau) dans les mêmes deux sens.

Fenêtre : 2026-01-12 -> 2026-04-01 (blocs 40 693 327 -> 44 106 127), soit 30 jours
avant la 1re époque et 9 jours après la dernière.

Usage : python3 -I replay/loaders/virtuals_chain.py <raw> <sortie transfers.csv>
"""

import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hypersync as hs  # noqa: E402

USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
FROM_BLOCK, TO_BLOCK = 40693327, 44106127
TS0 = 1768176001  # horodatage du bloc FROM_BLOCK ; 2 s par bloc sur toute la fenêtre (vérifié aux bornes)
CHUNK = 20000  # un seul filtre : le coût serveur dépend du balayage USDC, pas du nombre d'adresses


def ts_of(block):
    return TS0 + 2 * (block - FROM_BLOCK)


def low(x):
    return (x or "").strip().lower()


def pad(a):
    return "0x" + "0" * 24 + a[2:]


def unpad(t):
    return "0x" + t[-40:]


def address_sets(raw):
    buyers, ctrl = set(), set()
    for n in range(1, 6):
        for a in json.load(open(os.path.join(raw, f"ranking_{n}.json")))["data"]:
            if (a.get("prizePoolPercentage") or 0) <= 0:
                continue
            v = a.get("virtual") or {}
            ctrl |= {low(a.get("agentWalletAddress")), low(a.get("ownerAddress")),
                     low(v.get("sentientWalletAddress")), low(v.get("daoAddress")), low(v.get("walletAddress"))}
    for p in glob.glob(os.path.join(raw, "buyers", "*.json")):
        for b in (json.load(open(p)).get("data") or {}).get("buyerLeaderboard") or []:
            buyers.add(low(b["walletAddress"]))
    ok = lambda a: len(a) == 42 and a.startswith("0x") and all(c in "0123456789abcdef" for c in a[2:])
    bad = sorted(a for a in (buyers | ctrl) if not ok(a))
    if bad:
        print(f"{len(bad)} adresses invalides ignorées : {bad[:5]}", flush=True)
    return sorted(a for a in buyers if ok(a)), sorted(a for a in ctrl if ok(a))


def _int(x):
    return int(x, 16) if isinstance(x, str) and x.startswith("0x") else int(x)


def fetch_usdc(addrs, side, w, seen):
    """side = 2 : destinataire dans addrs ; side = 1 : émetteur dans addrs."""
    for i in range(0, len(addrs), CHUNK):
        part = [pad(a) for a in addrs[i:i + CHUNK]]
        topics = [[TRANSFER], [], []]
        topics[side] = part
        body = {"logs": [{"address": [USDC], "topics": topics}],
                "field_selection": {"log": ["block_number", "transaction_hash", "log_index", "topic1", "topic2", "data"]}}
        n = 0
        for batch in hs.stream(body, FROM_BLOCK, TO_BLOCK):
            for lg in batch.get("logs", []):
                key = (lg["transaction_hash"], _int(lg["log_index"]))
                if key in seen:
                    continue
                seen.add(key)
                blk = _int(lg["block_number"])
                w.writerow([lg["transaction_hash"], key[1], blk, ts_of(blk), unpad(lg["topic1"]), unpad(lg["topic2"]),
                            _int(lg["data"] or "0x0") / 1e6, "USDC"])
                n += 1
        print(f"USDC side={side} chunk {i // CHUNK + 1}/{-(-len(addrs) // CHUNK)} : {n} transferts", flush=True)


def fetch_eth(addrs, field, w, seen):
    for i in range(0, len(addrs), CHUNK):
        part = addrs[i:i + CHUNK]
        body = {"transactions": [{field: part}],
                "field_selection": {"transaction": ["block_number", "hash", "from", "to", "value", "status"]}}
        n = 0
        for batch in hs.stream(body, FROM_BLOCK, TO_BLOCK):
            for tx in batch.get("transactions", []):
                v = _int(tx.get("value") or "0x0")
                if v == 0 or (tx.get("status") is not None and _int(tx["status"]) != 1):
                    continue
                key = (tx["hash"], -1)
                if key in seen:
                    continue
                seen.add(key)
                blk = _int(tx["block_number"])
                w.writerow([tx["hash"], -1, blk, ts_of(blk), low(tx["from"]), low(tx.get("to")), v / 1e18, "ETH"])
                n += 1
        print(f"ETH {field} chunk {i // CHUNK + 1}/{-(-len(addrs) // CHUNK)} : {n} transferts", flush=True)


def main(raw, out, passes="1234"):
    buyers, ctrl = address_sets(raw)
    print(f"{len(buyers)} acheteurs, {len(ctrl)} portefeuilles contrôlés", flush=True)
    # garde-fou : les bornes de la fenêtre suivent bien 2 s par bloc
    assert hs.block_ts(FROM_BLOCK) == TS0 and hs.block_ts(TO_BLOCK) == ts_of(TO_BLOCK)
    seen = set()
    fresh = not os.path.exists(out) or passes.startswith("1")
    if not fresh:  # reprise : on garde les lignes déjà écrites et on évite les doublons
        with open(out) as f:
            for r in csv.DictReader(f):
                seen.add((r["tx_hash"], int(r["log_index"])))
    with open(out, "w" if fresh else "a", newline="") as f:
        w = csv.writer(f)
        if fresh:
            w.writerow(["tx_hash", "log_index", "block", "timestamp", "sender", "recipient", "amount", "asset"])
        if "1" in passes:
            fetch_usdc(buyers, 2, w, seen)
        if "2" in passes:
            fetch_usdc(ctrl, 1, w, seen)
        if "3" in passes:
            fetch_eth(buyers, "to", w, seen)
        if "4" in passes:
            fetch_eth(ctrl, "from", w, seen)
    print("FIN", len(seen), "transferts", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(sys.argv[3:4]))
