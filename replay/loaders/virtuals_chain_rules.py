"""Applique R-FUND-k et R-LOOP (k <= 2) au Virtuals Revenue Network.

Pour chaque (époque, agent, acheteur) payé, avec C = portefeuilles contrôlés par
l'agent (portefeuille de l'agent, propriétaire, portefeuilles associés, et ceux des
autres agents du même propriétaire) :

  R-FUND-k : un transfert C -> acheteur (1 saut) ou C -> X -> acheteur (2 sauts,
             le second transfert après le premier) a lieu entre
             [début de l'époque - 30 jours, fin de l'époque].
  R-LOOP   : même chemin, mais entre ]fin de l'époque, fin + 7 jours] :
             l'argent revient à l'acheteur après la période récompensée.

Un intermédiaire X est ignoré s'il est un « hub » : contrat ACP connu, ou adresse
qui envoie à plus de HUB_FANOUT acheteurs distincts ou reçoit de plus de HUB_FANIN
portefeuilles contrôlés distincts dans les données. Ce paramètre est publié avec le
résultat : il rend la règle déterministe et rejouable.

Chaque verdict cite les hashes de transactions du chemin.

Usage : python3 -I replay/loaders/virtuals_chain_rules.py <raw> <transfers.csv> <out>
"""

import csv
import json
import os
import sys
from bisect import bisect_left
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from virtuals_analyze import load_epoch, low, SHARED_OWNER_MAX  # noqa: E402

FUND_WINDOW = 30 * 86400
LOOP_WINDOW = 7 * 86400
HUB_FANOUT = 25
HUB_FANIN = 10
KNOWN_HUBS = {
    "0x6a1fe26d54ab0d3e1e3168f2e0c0cda5cc0a0a4a",  # ACP v1
    "0xa6c9ba866992cfd7fd6460ba912bfa405ada9df0",  # ACP v2
    "0x238e541bfefd82238730d00a2208e5497f1832e0",  # ACP v2.0 Core
    "0x90717828d78731313cb350d6a58b0f91668ea702",  # FundTransferHook
    "0x0000000000000000000000000000000000000000",
}


def iso_ts(s):
    import datetime as dt
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def main(raw, transfers_path, out):
    eps = {e["epochNumber"]: e for e in json.load(open(os.path.join(raw, "epochs.json")))["data"]}
    epochs = {n: load_epoch(raw, n) for n in sorted(eps)}

    all_ctrl, all_buyers = set(), set()
    for agents in epochs.values():
        for a in agents.values():
            all_ctrl |= ({a["wallet"], a["owner"]} | a["assoc"]) - {""}
            all_buyers |= set(a["buyers"])

    incoming = defaultdict(list)     # acheteur -> [(ts, src, tx, montant, actif)]
    ctrl_out_to = defaultdict(list)  # X -> [(ts, contrôlé, tx)]   transferts sortant d'un portefeuille contrôlé
    fanout, fanin = defaultdict(set), defaultdict(set)
    with open(transfers_path) as f:
        for r in csv.DictReader(f):
            s, d, ts = low(r["sender"]), low(r["recipient"]), int(r["timestamp"])
            if d in all_buyers:
                incoming[d].append((ts, s, r["tx_hash"], float(r["amount"]), r["asset"]))
                fanout[s].add(d)
            if s in all_ctrl:
                ctrl_out_to[d].append((ts, s, r["tx_hash"], float(r["amount"]), r["asset"]))
                fanin[d].add(s)
    for k in incoming:
        incoming[k].sort()
    for k in ctrl_out_to:
        ctrl_out_to[k].sort()
    hubs = set(KNOWN_HUBS)
    hubs |= {x for x, s in fanout.items() if len(s) > HUB_FANOUT and x not in all_ctrl}
    hubs |= {x for x, s in fanin.items() if len(s) > HUB_FANIN and x not in all_ctrl}

    def funding(buyer, C, t0, t1):
        """Somme des USDC arrivés chez l'acheteur depuis C (1 saut) ou via un intermédiaire
        financé par C (2 sauts, plafonné à ce que C a envoyé à l'intermédiaire avant), avec le
        dernier saut dans [t0, t1]. Renvoie (usdc, preuves, sauts max, lien ETH)."""
        usdc, ev, hops, eth = 0.0, [], 0, False
        budget = {}  # intermédiaire -> USDC reçus de C, restant à imputer
        for ts, src, tx, amt, asset in incoming.get(buyer, []):
            if ts < t0 or ts > t1:
                continue
            if src in C:
                if asset == "USDC":
                    usdc += amt
                    ev.append(tx)
                    hops = max(hops, 1)
                else:
                    eth = True
                continue
            if src in hubs or asset != "USDC":
                continue
            if src not in budget:
                lst = ctrl_out_to.get(src, [])
                i = bisect_left(lst, (t0, "", "", 0.0, ""))
                got, txs = 0.0, []
                for ts1, c, tx1, a1, as1 in lst[i:]:
                    if ts1 > t1:
                        break
                    if c in C and as1 == "USDC" and ts1 <= ts:
                        got += a1
                        txs.append(tx1)
                budget[src] = [got, txs]
            got, txs = budget[src]
            if got > 0:
                take = min(amt, got)
                budget[src][0] -= take
                usdc += take
                ev.extend(txs[:1] + [tx])
                hops = 2
        return usdc, ev[:6], hops, eth

    results = []
    for n, agents in epochs.items():
        ep = eps[n]
        start, end = iso_ts(ep["startsAt"]), iso_ts(ep["endsAt"])
        pool = ep["finalizationStepData"]["CALC_PRIZE_POOL"]["totalPrizePoolUsdc"]
        by_owner = defaultdict(set)
        for a in agents.values():
            if a["owner"]:
                by_owner[a["owner"]].add(a["id"])
        shared = {o for o, s in by_owner.items() if len(s) > SHARED_OWNER_MAX}
        for o in shared:
            del by_owner[o]
        for a in agents.values():
            C = {a["wallet"]} | a["assoc"] | ({a["owner"]} if a["owner"] not in shared else set())
            for sib in by_owner.get(a["owner"], ()):
                s = agents[sib]
                C |= {s["wallet"], s["owner"]} | s["assoc"]
            C -= {""}
            total_spend = sum(a["buyers"].values()) or 0.0
            for buyer, spend in a["buyers"].items():
                if buyer in C or spend <= 0:
                    continue  # déjà compté par R-SELF
                f_usdc, f_ev, f_h, f_eth = funding(buyer, C, start - FUND_WINDOW, end)
                l_usdc, l_ev, l_h, l_eth = funding(buyer, C, end + 1, end + LOOP_WINDOW)
                if not (f_usdc or l_usdc or f_eth or l_eth):
                    continue
                results.append({
                    "epoch": n, "agent": a["name"], "agent_id": a["id"], "buyer": buyer, "spend": spend,
                    "fund_usdc": round(f_usdc, 6), "fund_ratio": f_usdc / spend, "fund_hops": f_h,
                    "loop_usdc": round(l_usdc, 6), "loop_ratio": l_usdc / spend, "loop_hops": l_h,
                    "eth_link": f_eth or l_eth, "evidence": f_ev + l_ev,
                    "agent_pool_usd": pool * a["pct"] / 100, "agent_spend_total": total_spend,
                })

    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "virtuals_chain_hits.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["epoch", "agent", "agent_id", "buyer", "spend", "fund_usdc", "fund_ratio", "fund_hops",
                    "loop_usdc", "loop_ratio", "loop_hops", "eth_link", "evidence"])
        for r in results:
            w.writerow([r["epoch"], r["agent"], r["agent_id"], r["buyer"], r["spend"], r["fund_usdc"],
                        round(r["fund_ratio"], 4), r["fund_hops"], r["loop_usdc"], round(r["loop_ratio"], 4),
                        r["loop_hops"], int(r["eth_link"]), " ".join(r["evidence"])])

    def classify(r, th):
        if r["fund_ratio"] >= th:
            return "R-FUND-k"
        if r["loop_ratio"] >= th:
            return "R-LOOP"
        return "A-LINK"

    summary = {"params": {"fund_window_days": 30, "loop_window_days": 7, "k_max": 2, "hub_fanout": HUB_FANOUT,
                          "hub_fanin": HUB_FANIN, "shared_owner_max": SHARED_OWNER_MAX, "hubs_excluded": len(hubs),
                          "materiality_main": 0.5, "materiality_sensitivity": [0.1, 0.5, 0.9],
                          "note": "Seuls les USDC comptent comme financement ; un transfert ETH est un lien (A-LINK)."},
               "epochs": []}
    for n in sorted(epochs):
        agents = epochs[n]
        pool = eps[n]["finalizationStepData"]["CALC_PRIZE_POOL"]["totalPrizePoolUsdc"]
        rows = [r for r in results if r["epoch"] == n]
        e = {"epoch": n, "pool_usd": round(pool, 2), "linked_pairs": len(rows),
             "linked_spend": round(sum(r["spend"] for r in rows), 2)}
        for th in (0.1, 0.5, 0.9):
            hit = [r for r in rows if classify(r, th) != "A-LINK"]
            by_agent = defaultdict(float)
            for r in hit:
                by_agent[r["agent_id"]] += r["spend"]
            prorata = sum(pool * agents[aid]["pct"] / 100 * sp / (sum(agents[aid]["buyers"].values()) or 1)
                          for aid, sp in by_agent.items())
            e[f"th{int(th * 100)}"] = {
                "pairs": len(hit), "fund": sum(1 for r in hit if classify(r, th) == "R-FUND-k"),
                "loop": sum(1 for r in hit if classify(r, th) == "R-LOOP"),
                "two_hop": sum(1 for r in hit if max(r["fund_hops"], r["loop_hops"]) == 2),
                "flagged_spend": round(sum(r["spend"] for r in hit), 2), "agents": len(by_agent),
                "pool_usd_prorata": round(prorata, 2),
                "top_agents": [{"agent": agents[aid]["name"], "agent_id": aid, "flagged_spend": round(sp, 2),
                                "spend_total": round(sum(agents[aid]["buyers"].values()), 2),
                                "agent_pool_usd": round(pool * agents[aid]["pct"] / 100, 2)}
                               for aid, sp in sorted(by_agent.items(), key=lambda t: -t[1])[:15]],
            }
        summary["epochs"].append(e)
    json.dump(summary, open(os.path.join(out, "virtuals_chain_summary.json"), "w"), indent=1, ensure_ascii=False)
    tot = {th: 0.0 for th in (10, 50, 90)}
    for e in summary["epochs"]:
        line = f"E{e['epoch']} pool ${e['pool_usd']:,.0f} | liens {e['linked_pairs']} (${e['linked_spend']:,.0f})"
        for th in (10, 50, 90):
            x = e[f"th{th}"]
            tot[th] += x["pool_usd_prorata"]
            line += f" | {th}%: {x['pairs']} paires, ${x['flagged_spend']:,.0f} dépense, ~${x['pool_usd_prorata']:,.0f} pool"
        print(line)
    print("TOTAL pool au prorata :", {k: round(v) for k, v in tot.items()}, "| hubs exclus :", len(hubs))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
